"""独立管理员只读查询接口：真实认证、隔离数据库和字段白名单验收。"""
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.security import hash_password

BASE = "/api/admin-directory"
ITEM_KEYS = {
    "id",
    "username",
    "kind",
    "access",
    "created_at",
    "last_login_at",
    "plan_expires_at",
    "gate_required",
    "survey_done",
    "share_visits",
    "share_required",
    "has_session",
}
SUMMARY_KEYS = {"total", "admins", "ready", "pending", "expired", "inactive", "valid_sessions"}
RESPONSE_KEYS = {"page", "page_size", "total", "as_of", "summary", "items"}
KINDS = {"admin", "test", "trial", "paid", "forever", "free"}
ACCESSES = {"ready", "pending", "expired", "inactive"}


@pytest.fixture(autouse=True)
def reset_directory_rate_limits():
    from app.routers import directory

    directory.reset_login_rate_limits()
    yield
    directory.reset_login_rate_limits()


def _strong_password():
    return "Aa1!" + uuid.uuid4().hex + uuid.uuid4().hex[:8]


def _web_password():
    return "Aa1!" + uuid.uuid4().hex


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _has_chinese(text):
    return isinstance(text, str) and any(0x4E00 <= ord(ch) <= 0x9FFF for ch in text)


def _iso_tz(value):
    assert isinstance(value, str) and value, "时间字段应为非空 ISO 字符串"
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    assert parsed.tzinfo is not None and parsed.utcoffset() is not None
    return parsed


def _assert_no_store(response):
    assert "no-store" in (response.headers.get("cache-control") or "").lower()


def _assert_shape(payload):
    assert set(payload) == RESPONSE_KEYS
    assert isinstance(payload["page"], int) and not isinstance(payload["page"], bool)
    assert isinstance(payload["page_size"], int) and not isinstance(payload["page_size"], bool)
    assert isinstance(payload["total"], int) and not isinstance(payload["total"], bool)
    assert payload["total"] >= 0 and 1 <= payload["page_size"] <= 100
    _iso_tz(payload["as_of"])
    summary = payload["summary"]
    assert set(summary) == SUMMARY_KEYS
    for key in SUMMARY_KEYS:
        value = summary[key]
        assert isinstance(value, int) and not isinstance(value, bool) and value >= 0
    assert summary["ready"] + summary["pending"] + summary["expired"] + summary["inactive"] == summary["total"]
    assert summary["valid_sessions"] <= summary["total"]
    assert isinstance(payload["items"], list)
    for item in payload["items"]:
        assert set(item) == ITEM_KEYS
        assert isinstance(item["id"], int) and not isinstance(item["id"], bool)
        assert isinstance(item["username"], str) and item["username"]
        assert item["kind"] in KINDS and item["access"] in ACCESSES
        _iso_tz(item["created_at"])
        if item["last_login_at"] is not None:
            _iso_tz(item["last_login_at"])
        if item["plan_expires_at"] is not None:
            _iso_tz(item["plan_expires_at"])
        assert isinstance(item["gate_required"], bool)
        assert isinstance(item["survey_done"], bool)
        assert isinstance(item["share_visits"], int) and not isinstance(item["share_visits"], bool)
        assert item["share_visits"] >= 0
        assert isinstance(item["share_required"], int) and not isinstance(item["share_required"], bool)
        assert item["share_required"] >= 0
        assert isinstance(item["has_session"], bool)


def _directory_users(client, token, **params):
    params.setdefault("page_size", 100)
    r = client.get(BASE + "/users", headers=_auth(token), params=params)
    assert r.status_code == 200, r.status_code
    _assert_no_store(r)
    data = r.json()
    _assert_shape(data)
    return data


def _raw_users(client, token, **params):
    return client.get(BASE + "/users", headers=_auth(token), params=params)


def _find(data, user_id):
    found = [item for item in data["items"] if item["id"] == user_id]
    assert len(found) == 1
    return found[0]


def _register(client, username, **extra):
    password = extra.pop("password", None) or _web_password()
    payload = {
        "username": username,
        "password": password,
        "device_id": str(uuid.uuid4()),
        "device_name": "测试设备",
    }
    payload.update(extra)
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.status_code
    data = r.json()
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"], password


def _create_admin(username):
    from app.admin_accounts import create_admin

    password = _strong_password()
    user_id = create_admin(username, password)
    return user_id, password


def _tool_login(client, username, password):
    return client.post(BASE + "/login", json={"username": username, "password": password})


def _tool_session(client, username, password):
    r = _tool_login(client, username, password)
    assert r.status_code == 200, r.status_code
    _assert_no_store(r)
    data = r.json()
    assert set(data) == {"token", "expires_at", "username", "version"}
    assert data["username"] == username and data["version"] == 1
    assert isinstance(data["token"], str) and len(data["token"]) >= 20
    parsed = _iso_tz(data["expires_at"])
    assert parsed > datetime.now(timezone.utc)
    return data["token"], data


def _web_login(client, username, password):
    r = client.post(
        "/api/auth/login",
        json={
            "username": username,
            "password": password,
            "device_id": str(uuid.uuid4()),
            "device_name": "网页验收端",
            "force": True,
        },
    )
    assert r.status_code == 200, r.status_code
    return r.json()


def _survey_answers(client, token):
    r = client.get("/api/access/status", headers=_auth(token))
    assert r.status_code == 200, r.status_code
    status = r.json()
    return {q["id"]: (q.get("options") or ["很好"])[0] for q in status["survey_questions"]}


def _submit_survey(client, token, improve=None):
    answers = _survey_answers(client, token)
    if improve is not None:
        answers["improve"] = improve
    r = client.post("/api/access/survey", headers=_auth(token), json={"answers": answers})
    assert r.status_code == 200, r.status_code


def _clear_gate_records(*user_ids):
    """把合成账号还原成历史用户：无 registration_gates/问卷/分享记录，全部豁免。"""
    with closing(db.connect()) as conn, conn:
        for user_id in user_ids:
            conn.execute("DELETE FROM registration_gates WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM questionnaire_responses WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM share_visits WHERE user_id = ?", (user_id,))


def _set_gate_state(user_id, *, visits=0, survey=False, gate=True):
    """在临时库构造真实 registration_gates 记录与分享/问卷进度。"""
    with closing(db.connect()) as conn, conn:
        if gate:
            conn.execute("INSERT OR IGNORE INTO registration_gates (user_id) VALUES (?)", (user_id,))
        else:
            conn.execute("DELETE FROM registration_gates WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM share_visits WHERE user_id = ?", (user_id,))
        for index in range(visits):
            conn.execute(
                "INSERT INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
                (user_id, f"visitor-{user_id}-{index}", "2026-01-01T00:00:00+00:00"),
            )
        if not survey:
            conn.execute("DELETE FROM questionnaire_responses WHERE user_id = ?", (user_id,))


def test_directory_v1_routes_are_limited_to_four_operations():
    from app.routers import directory

    assert {(method, route.path) for route in directory.router.routes for method in route.methods} == {
        ("GET", BASE + "/info"),
        ("POST", BASE + "/login"),
        ("GET", BASE + "/users"),
        ("POST", BASE + "/logout"),
    }


def test_info_and_empty_db_first_web_account_is_not_admin(client):
    r = client.get(BASE + "/info")
    assert r.status_code == 200
    assert r.json() == {"service": "gaoshu-ai-study", "version": 1}
    _assert_no_store(r)
    assert "users" not in r.text and "summary" not in r.text

    token, user, password = _register(client, "first_student")
    assert user["is_admin"] is False and user["plan"] == "forever"
    assert user["plan_expires_at"] is None and user["discount_percent"] == 0
    assert client.get("/api/auth/me", headers=_auth(token)).status_code == 200

    # 普通网页账号（即便首号且密码正确）不能登录独立管理工具
    r = _tool_login(client, "first_student", password)
    assert r.status_code == 401
    _assert_no_store(r)
    detail = r.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == "login_failed" and _has_chinese(detail["message"])

    # 无令牌、无管理员时查询接口一律拒绝
    r = client.get(BASE + "/users")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "unauthorized"
    _assert_no_store(r)

    admin_id, admin_password = _create_admin("管理员甲")
    tool_token, _ = _tool_session(client, "管理员甲", admin_password)
    data = _directory_users(client, tool_token)
    assert data["page"] == 1 and data["page_size"] == 100
    by_name = {item["username"]: item for item in data["items"]}
    assert set(by_name) == {"first_student", "管理员甲"}
    student_item = by_name["first_student"]
    assert student_item["id"] == user["id"]
    assert student_item["kind"] == "forever" and student_item["access"] == "ready"
    assert student_item["created_at"] == user["created_at"]
    # 网页注册自动建立会话，但尚未通过网页登录，last_login_at 仍为 null
    assert student_item["has_session"] is True and student_item["last_login_at"] is None
    assert student_item["gate_required"] is True and student_item["share_required"] == 3
    assert student_item["survey_done"] is True and student_item["share_visits"] == 3
    admin_item = by_name["管理员甲"]
    assert admin_item["id"] == admin_id and admin_item["kind"] == "admin"
    assert admin_item["access"] == "ready" and admin_item["gate_required"] is False
    assert admin_item["plan_expires_at"] is None
    assert admin_item["survey_done"] is False and admin_item["share_visits"] == 0
    assert admin_item["has_session"] is False and admin_item["last_login_at"] is None
    summary = data["summary"]
    assert summary == {
        "total": 2,
        "admins": 1,
        "ready": 2,
        "pending": 0,
        "expired": 0,
        "inactive": 0,
        "valid_sessions": 1,
    }


def test_two_admins_each_login_and_web_admin_list_excludes_admins(client):
    admin1_id, password1 = _create_admin("管理员甲")
    admin2_id, password2 = _create_admin("管理员乙")
    with pytest.raises(ValueError, match="名额已满"):
        _create_admin("管理员丙")

    token1, data1 = _tool_session(client, "管理员甲", password1)
    token2, data2 = _tool_session(client, "管理员乙", password2)
    assert token1 != token2
    assert data1["username"] == "管理员甲" and data2["username"] == "管理员乙"

    student_token, student, _ = _register(client, "student_one")
    assert client.get("/api/auth/me", headers=_auth(student_token)).status_code == 200

    # 两位管理员都通过真实网页登录（独立管理员工具不挤占网页会话）
    web_admin1 = _web_login(client, "管理员甲", password1)["token"]
    # 管理员乙没有网页会话，管理员甲网页登录后 has_session 为真
    for tool_token in (token1, token2):
        data = _directory_users(client, tool_token)
        assert {item["id"] for item in data["items"]} == {admin1_id, admin2_id, student["id"]}
        assert data["summary"]["total"] == 3 and data["summary"]["admins"] == 2
        assert data["summary"]["valid_sessions"] == 2  # student_one 自动会话 + 管理员甲网页会话
        admins = [item for item in data["items"] if item["kind"] == "admin"]
        assert {item["id"] for item in admins} == {admin1_id, admin2_id}
        for item in admins:
            assert item["access"] == "ready" and item["gate_required"] is False
            assert item["plan_expires_at"] is None
            assert item["survey_done"] is False and item["share_visits"] == 0
        state = {item["id"]: item["has_session"] for item in admins}
        assert state == {admin1_id: True, admin2_id: False}

    # 普通网页后台管理接口仍排除管理员，只列普通学生
    r = client.get("/api/admin/users", headers=_auth(web_admin1))
    assert r.status_code == 200, r.status_code
    web_users = r.json()["users"]
    assert [item["id"] for item in web_users] == [student["id"]]


def test_login_failures_are_uniform_and_neutral(client):
    from app.admin_accounts import revoke_admin

    admin_id, admin_password = _create_admin("管理员甲")
    _register(client, "ordinary_student")
    revoked_id, revoked_password = _create_admin("待撤管理员")
    revoke_admin("待撤管理员", "test")

    cases = [
        ("ordinary_student", "not-the-password"),
        ("管理员甲", _strong_password()),
        ("不存在用户", _strong_password()),
        ("待撤管理员", revoked_password),
    ]
    # 普通账号使用自己的真实密码也应被中性拒绝
    ordinary_password = None
    cases.append(("ordinary_student", None))

    responses = []
    for username, password in cases[:4]:
        r = _tool_login(client, username, password)
        assert r.status_code == 401
        _assert_no_store(r)
        body = r.json()
        assert set(body) == {"detail"} and set(body["detail"]) == {"code", "message"}
        assert body["detail"]["code"] == "login_failed"
        assert _has_chinese(body["detail"]["message"])
        assert password not in r.text and username not in body["detail"]["message"]
        responses.append(body)

    # 单独注册并核对：普通账号密码正确也被同一中性提示拒绝
    _, _, ordinary_password = _register(client, "ordinary_second")
    r = _tool_login(client, "ordinary_second", ordinary_password)
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "login_failed"
    assert ordinary_password not in r.text
    assert set(r.json()["detail"]) == {"code", "message"}
    assert all(item == responses[0] for item in responses)
    assert r.json()["detail"]["message"] == responses[0]["detail"]["message"]

    # 登录参数缺失/类型错误统一 422 invalid_request 中文提示
    r = client.post(BASE + "/login", json={"username": "管理员甲"})
    assert r.status_code == 422
    _assert_no_store(r)
    detail = r.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == "invalid_request" and _has_chinese(detail["message"])

    # 失败尝试没有撤销有效管理员账号的正常登录能力
    token, _ = _tool_session(client, "管理员甲", admin_password)
    assert client.get(BASE + "/users", headers=_auth(token)).status_code == 200


def test_login_rate_limit_account_window(client, monkeypatch):
    from app.routers import directory

    admin_id, password = _create_admin("管理员甲")
    clock = [1000.0]
    monkeypatch.setattr(directory, "_monotonic", lambda: clock[0])

    for _ in range(directory.LOGIN_ACCOUNT_MAX_FAILURES):
        r = _tool_login(client, "管理员甲", _strong_password())
        assert r.status_code == 401
    r = _tool_login(client, "管理员甲", password)
    assert r.status_code == 429
    _assert_no_store(r)
    detail = r.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == "rate_limited" and _has_chinese(detail["message"])
    assert int(r.headers["retry-after"]) >= 1

    # 被限流拒绝的请求不增加失败计数；窗口内仍拒绝，窗口过后恢复
    clock[0] += directory.LOGIN_ACCOUNT_WINDOW_SECONDS - 1
    assert _tool_login(client, "管理员甲", password).status_code == 429
    clock[0] += 2
    token, _ = _tool_session(client, "管理员甲", password)
    assert client.get(BASE + "/users", headers=_auth(token)).status_code == 200


def test_login_rate_limit_source_window(client, monkeypatch):
    from app.routers import directory

    admin_id, password = _create_admin("管理员甲")
    clock = [2000.0]
    monkeypatch.setattr(directory, "_monotonic", lambda: clock[0])

    for index in range(directory.LOGIN_SOURCE_MAX_FAILURES):
        r = _tool_login(client, f"限流用户{index}", _strong_password())
        assert r.status_code == 401, index
    # 来源桶达到上限后，即使正确账号密码也被 429 拒绝
    r = _tool_login(client, "管理员甲", password)
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) >= 1
    # 被限流请求不新增失败次数；来源窗口过后恢复
    assert _tool_login(client, "管理员甲", _strong_password()).status_code == 429
    clock[0] += directory.LOGIN_SOURCE_WINDOW_SECONDS + 1
    token, _ = _tool_session(client, "管理员甲", password)
    assert client.get(BASE + "/users", headers=_auth(token)).status_code == 200


def test_unreviewed_legacy_database_rejects_directory_access(tmp_path, monkeypatch):
    monkeypatch.setenv("GAOSHU_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "0")
    monkeypatch.setenv("GAOSHU_SECRET_KEY", "")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(config, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(config, "SECRET_PATH", tmp_path / "secret.key")
    monkeypatch.setattr(config, "LOCAL_SETUP_PATH", tmp_path / "apikey_setup.json")
    monkeypatch.setattr(db, "DB_PATH", config.DB_PATH)

    legacy_password = _strong_password()
    # 只在临时副本构造未审核旧库：user_version=0 且存在旧管理员角色
    with closing(sqlite3.connect(db.DB_PATH)) as conn, conn:
        conn.executescript(db.SCHEMA)
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, 1, ?, 'admin', ?)",
            ("旧管理员", hash_password(legacy_password), "LEGACYOLD", "2025-01-01T00:00:00+00:00"),
        )
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0

    guest = TestClient(app, base_url="https://testserver")  # 不经 lifespan，验证绕过启动时也不签发或接受令牌
    try:
        r = guest.get(BASE + "/info")
        assert r.status_code == 200 and r.json()["version"] == 1
        _assert_no_store(r)
        r = guest.get(BASE + "/users")
        assert r.status_code == 401 and r.json()["detail"]["code"] == "unauthorized"
        _assert_no_store(r)
        r = guest.get(BASE + "/users", headers=_auth("not-a-real-token"))
        assert r.status_code == 401 and r.json()["detail"]["code"] == "unauthorized"
        r = _tool_login(guest, "旧管理员", legacy_password)
        assert r.status_code == 401
        _assert_no_store(r)
        assert r.json()["detail"]["code"] == "login_failed"
        assert legacy_password not in r.text
    finally:
        guest.close()

    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM admin_directory_sessions").fetchone()[0] == 0
        assert conn.execute("SELECT is_admin FROM users WHERE username = '旧管理员'").fetchone()[0] == 1


def test_tool_and_web_tokens_are_not_interchangeable(client):
    admin_id, password = _create_admin("管理员甲")
    tool_token, _ = _tool_session(client, "管理员甲", password)
    tool_headers = _auth(tool_token)

    # 工具令牌不能访问网页个人/管理接口，也不能当网页会话登出
    for path in (
        "/api/auth/me", "/api/account", "/api/admin/overview", "/api/admin/users",
        "/api/admin/surveys", "/api/admin/activity", "/api/admin/ai-history",
        "/api/activity/events", "/api/activity/ai/latest", "/api/activity/ai/sessions",
        "/api/activity/ai/history", "/api/access/status", "/api/materials",
    ):
        r = client.get(path, headers=tool_headers)
        assert r.status_code == 401
    assert client.post("/api/activity/report", headers=tool_headers, json={"days": 7}).status_code == 401
    assert client.post("/api/activity/event", headers=tool_headers, json={"action": "read"}).status_code == 401
    assert client.post("/api/preflight", headers=tool_headers, json={"deep": False}).status_code == 401
    assert client.post("/api/auth/logout", headers=tool_headers).status_code == 401

    web_token = _web_login(client, "管理员甲", password)["token"]
    assert client.get("/api/auth/me", headers=_auth(web_token)).status_code == 200

    # 网页令牌不能访问独立管理工具接口
    for path in (BASE + "/users", BASE + "/logout"):
        r = client.request("POST" if path.endswith("logout") else "GET", path, headers=_auth(web_token))
        assert r.status_code == 401
        _assert_no_store(r)
        assert r.json()["detail"]["code"] == "unauthorized"

    # 令牌放 URL/其他请求头不被接受
    for params in ({"token": tool_token}, {"access_token": tool_token}, {"authorization": f"Bearer {tool_token}"}):
        r = client.get(BASE + "/users", params=params)
        assert r.status_code == 401
    assert client.get(BASE + "/users", headers={"X-Admin-Token": tool_token}).status_code == 401
    assert client.get(BASE + "/users", headers={"Cookie": f"token={tool_token}"}).status_code == 401

    # 工具登出只撤销工具会话，不影响同一管理员的网页会话
    r = client.post(BASE + "/logout", headers=tool_headers)
    assert r.status_code == 200, r.status_code
    assert r.json() == {"ok": True}
    _assert_no_store(r)
    assert client.get(BASE + "/users", headers=tool_headers).status_code == 401
    assert client.get("/api/auth/me", headers=_auth(web_token)).status_code == 200

    # 网页登出也不撤销新建立的工具会话
    tool_token2, _ = _tool_session(client, "管理员甲", password)
    assert client.post("/api/auth/logout", headers=_auth(web_token)).status_code == 200
    assert client.get("/api/auth/me", headers=_auth(web_token)).status_code == 401
    assert client.get(BASE + "/users", headers=_auth(tool_token2)).status_code == 200


def test_web_registration_visible_and_last_login_is_web_only(client):
    admin_id, admin_password = _create_admin("管理员甲")
    tool_token, _ = _tool_session(client, "管理员甲", admin_password)

    user_password = _web_password()
    r = client.post(
        "/api/auth/register",
        json={
            "username": "new_student",
            "password": user_password,
            "device_id": str(uuid.uuid4()),
            "device_name": "学生设备",
            "recovery_question": "测试问题",
            "recovery_answer": "测试答案",
        },
    )
    assert r.status_code == 200, r.status_code
    registered = r.json()
    student_id = registered["user"]["id"]
    assert registered["user"]["is_admin"] is False

    data = _directory_users(client, tool_token)
    item = _find(data, student_id)
    assert item["username"] == "new_student" and item["kind"] == "forever"
    assert item["created_at"] == registered["user"]["created_at"]
    assert item["has_session"] is True and item["last_login_at"] is None
    assert item["gate_required"] is True and item["survey_done"] is True and item["share_visits"] == 3
    admin_item = _find(data, admin_id)
    assert admin_item["kind"] == "admin"
    assert admin_item["last_login_at"] is None and admin_item["has_session"] is False

    # 工具再次登录不更新网页 last_login_at
    tool_token2, _ = _tool_session(client, "管理员甲", admin_password)
    admin_item = _find(_directory_users(client, tool_token2), admin_id)
    assert admin_item["last_login_at"] is None and admin_item["has_session"] is False

    # 显式网页登录才写入 last_login_at，并保持 has_session
    r = client.post(
        "/api/auth/login",
        json={
            "username": "new_student",
            "password": user_password,
            "device_id": str(uuid.uuid4()),
            "force": True,
        },
    )
    assert r.status_code == 200, r.status_code
    web_token = r.json()["token"]
    item = _find(_directory_users(client, tool_token2), student_id)
    assert item["has_session"] is True
    login_at = _iso_tz(item["last_login_at"])
    assert login_at <= datetime.now(timezone.utc) + timedelta(seconds=5)

    # 网页登出后 has_session 变假，last_login_at 保留
    assert client.post("/api/auth/logout", headers=_auth(web_token)).status_code == 200
    item = _find(_directory_users(client, tool_token2), student_id)
    assert item["has_session"] is False and item["last_login_at"] is not None


def test_pagination_over_100_and_summary_invariant(client):
    admin1_id, admin1_password = _create_admin("管理员甲")
    admin2_id, admin2_password = _create_admin("管理员乙")
    student_password = _web_password()
    student_ids = []
    for index in range(100):
        _, user, _ = _register(client, f"student_{index:03d}", password=student_password)
        student_ids.append(user["id"])
    tool_token, _ = _tool_session(client, "管理员甲", admin1_password)
    expected_ids = sorted([admin1_id, admin2_id, *student_ids], reverse=True)
    assert len(expected_ids) == 102

    # 默认分页 page=1/page_size=50
    r = _raw_users(client, tool_token)
    assert r.status_code == 200
    _assert_no_store(r)
    first = r.json()
    _assert_shape(first)
    assert first["page"] == 1 and first["page_size"] == 50
    assert first["total"] == 102 and len(first["items"]) == 50
    assert [item["id"] for item in first["items"]] == expected_ids[:50]
    expected_summary = {
        "total": 102,
        "admins": 2,
        "ready": 102,
        "pending": 0,
        "expired": 0,
        "inactive": 0,
        "valid_sessions": 100,
    }
    assert first["summary"] == expected_summary

    # 跨过 100 条：page_size=100 两页无遗漏、无重复，按 ID 倒序稳定分页
    collected = []
    for page, expected_len in ((1, 100), (2, 2), (3, 0)):
        r = _raw_users(client, tool_token, page=page, page_size=100)
        assert r.status_code == 200
        _assert_no_store(r)
        part = r.json()
        _assert_shape(part)
        assert part["page"] == page and part["page_size"] == 100
        assert part["total"] == 102 and len(part["items"]) == expected_len
        assert part["summary"] == expected_summary
        collected.extend(item["id"] for item in part["items"])
    assert collected == expected_ids
    assert len(set(collected)) == 102

    # 小页遍历：每页 7 条也得到同一顺序和完整集合
    small = []
    page = 1
    while True:
        r = _raw_users(client, tool_token, page=page, page_size=7)
        assert r.status_code == 200
        part = r.json()
        _assert_shape(part)
        assert part["summary"] == expected_summary
        if not part["items"]:
            break
        small.extend(item["id"] for item in part["items"])
        page += 1
    assert page == 16 and small == expected_ids


def test_search_and_filters_and_summary_invariant(client):
    admin1_id, admin1_password = _create_admin("管理员甲")
    admin2_id, admin2_password = _create_admin("管理员乙")
    web_admin = _web_login(client, "管理员甲", admin1_password)["token"]

    # 全部经真实注册创建；client 适配自动补齐注册前 3 位访客并提交问卷。
    _, alpha, _ = _register(client, "AlphaUser")
    _, alphabeta, _ = _register(client, "alphabeta")
    _, zhangsan, _ = _register(client, "张三")
    _, lisi, _ = _register(client, "李四")
    _, under_score, _ = _register(client, "under_score")
    _, under_x, _ = _register(client, "underXscore")

    # AlphaUser 保留 registration_gates 并移除访客/问卷 → 新人 pending。
    _set_gate_state(alpha["id"], visits=0, survey=False, gate=True)
    # 其余 5 位还原为历史账号（无 registration_gates），用 SQL 模拟旧套餐/到期类型；
    # 按新规则历史一律 ready，旧到期/免费值只保留展示。
    _clear_gate_records(alphabeta["id"], zhangsan["id"], lisi["id"], under_score["id"], under_x["id"])
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2999-01-01T00:00:00+00:00' WHERE id = ?",
            (alphabeta["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'month', plan_expires_at = '2999-01-01T00:00:00+00:00' WHERE id = ?",
            (zhangsan["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'forever', plan_expires_at = NULL WHERE id = ?",
            (lisi["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'free', plan_expires_at = NULL WHERE id = ?",
            (under_score["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (under_x["id"],),
        )

    tool_token, _ = _tool_session(client, "管理员甲", admin1_password)
    data = _directory_users(client, tool_token)
    _assert_shape(data)
    by_name = {item["username"]: item for item in data["items"]}
    assert set(by_name) == {"管理员甲", "管理员乙", "AlphaUser", "alphabeta", "张三", "李四", "under_score", "underXscore"}
    assert by_name["管理员甲"]["access"] == "ready" and by_name["管理员甲"]["kind"] == "admin"
    assert by_name["管理员乙"]["access"] == "ready" and by_name["管理员乙"]["kind"] == "admin"
    assert by_name["管理员乙"]["has_session"] is False and by_name["管理员甲"]["has_session"] is True
    assert by_name["AlphaUser"]["kind"] == "forever" and by_name["AlphaUser"]["access"] == "pending"
    assert by_name["AlphaUser"]["gate_required"] is True
    assert by_name["AlphaUser"]["survey_done"] is False and by_name["AlphaUser"]["share_visits"] == 0
    for name, kind in (
        ("alphabeta", "trial"),
        ("张三", "paid"),
        ("李四", "forever"),
        ("under_score", "free"),
        ("underXscore", "trial"),
    ):
        assert by_name[name]["kind"] == kind, name
        assert by_name[name]["access"] == "ready", name
        assert by_name[name]["gate_required"] is False, name
    assert by_name["under_score"]["plan_expires_at"] is None
    assert by_name["underXscore"]["plan_expires_at"] is not None
    assert _iso_tz(by_name["underXscore"]["plan_expires_at"]).year == 2000
    assert by_name["under_score"]["survey_done"] is False

    summary = data["summary"]
    assert summary == {
        "total": 8,
        "admins": 2,
        "ready": 7,
        "pending": 1,
        "expired": 0,
        "inactive": 0,
        "valid_sessions": 7,
    }

    # 搜索：中文子串、ASCII 不区分大小写、字面通配符、数字 ID 精确匹配
    cases = [
        ({"q": "张"}, {"张三"}),
        ({"q": "管理"}, {"管理员甲", "管理员乙"}),
        ({"q": "ALPHA"}, {"AlphaUser", "alphabeta"}),
        ({"q": "alphauser"}, {"AlphaUser"}),
        ({"q": "_"}, {"under_score"}),
        ({"q": "%"}, set()),
        ({"q": "under_score"}, {"under_score"}),
        ({"q": "under"}, {"under_score", "underXscore"}),
        ({"q": str(alpha["id"])}, {"AlphaUser"}),
        ({"q": str(admin1_id)}, {"管理员甲"}),
        ({"q": str(admin2_id)}, {"管理员乙"}),
        ({"q": "999999"}, set()),
        ({"q": "a" * 64}, set()),
    ]
    for params, expected_names in cases:
        result = _directory_users(client, tool_token, **params)
        assert result["summary"] == summary
        assert {item["username"] for item in result["items"]} == expected_names, params
        assert result["total"] == len(expected_names), params

    # 筛选：旧 kind 枚举仍可传；历史到期/免费都归 ready；新人有标记才 pending。
    filter_cases = [
        ({"kind": "admin"}, {"管理员甲", "管理员乙"}),
        ({"kind": "test"}, set()),
        ({"kind": "trial"}, {"alphabeta", "underXscore"}),
        ({"kind": "paid"}, {"张三"}),
        ({"kind": "forever"}, {"李四", "AlphaUser"}),
        ({"kind": "free"}, {"under_score"}),
        ({"access": "ready"}, {"管理员甲", "管理员乙", "alphabeta", "张三", "李四", "under_score", "underXscore"}),
        ({"access": "pending"}, {"AlphaUser"}),
        ({"access": "expired"}, set()),
        ({"access": "inactive"}, set()),
        ({"session": "valid"}, {"管理员甲", "AlphaUser", "alphabeta", "张三", "李四", "under_score", "underXscore"}),
        ({"session": "none"}, {"管理员乙"}),
        ({"kind": "trial", "access": "ready"}, {"alphabeta", "underXscore"}),
        ({"kind": "forever", "access": "pending", "session": "valid", "q": "alpha"}, {"AlphaUser"}),
        ({"kind": "all", "access": "all", "session": "all", "q": "李"}, {"李四"}),
    ]
    for params, expected_names in filter_cases:
        result = _directory_users(client, tool_token, **params)
        assert result["summary"] == summary, params
        assert {item["username"] for item in result["items"]} == expected_names, params
        assert result["total"] == len(expected_names), params
        for item in result["items"]:
            if params.get("kind", "all") != "all":
                assert item["kind"] == params["kind"]
            if params.get("access", "all") != "all":
                assert item["access"] == params["access"]
            if params.get("session") == "valid":
                assert item["has_session"] is True
            if params.get("session") == "none":
                assert item["has_session"] is False

    # 筛选后的分页稳定：total 是命中总数，items 按 ID 倒序跨页取全。
    ready_ids = {
        admin1_id: "管理员甲",
        admin2_id: "管理员乙",
        alphabeta["id"]: "alphabeta",
        zhangsan["id"]: "张三",
        lisi["id"]: "李四",
        under_score["id"]: "under_score",
        under_x["id"]: "underXscore",
    }
    expected_order = [ready_ids[uid] for uid in sorted(ready_ids, reverse=True)]
    seen = []
    page = 1
    while True:
        r = _raw_users(client, tool_token, page=page, page_size=2, access="ready")
        assert r.status_code == 200
        _assert_shape(r.json())
        part = r.json()
        assert part["summary"] == summary and part["total"] == 7
        if not part["items"]:
            break
        seen.extend(item["username"] for item in part["items"])
        page += 1
    assert page == 5 and seen == expected_order
def test_state_matrix_gate_on_and_summary(client):
    admin1_id, admin1_password = _create_admin("管理员甲")
    admin2_id, admin2_password = _create_admin("管理员乙")

    # 管理员甲：真实网页登录，另在临时副本拟合历史字段/旧问卷与访问记录以验证管理员豁免与进度清零。
    web_admin = _web_login(client, "管理员甲", admin1_password)["token"]
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET email = ?, recovery_question = ?, recovery_answer_hash = ?, "
            "referral_code = ?, plan = ?, plan_expires_at = ?, discount_percent = 23 WHERE id = ?",
            (
                "legacy_admin@example.invalid",
                "旧密保问题",
                hash_password("旧密保答案"),
                "LEGACYADMIN",
                "trial",
                "2000-01-01T00:00:00+00:00",
                admin1_id,
            ),
        )
        conn.execute(
            "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (admin1_id, '{"source": "其他", "purpose": "期末", "improve": "历史记录"}',
             "2025-01-01T00:00:00+00:00", "2025-01-01T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
            (admin1_id, "legacy-visitor", "2025-01-01T00:00:00+00:00"),
        )

    # 新人：保留真实 registration_gates，分别构造未填问卷/未分享/部分分享/完成等状态。
    _, fresh, _ = _register(client, "fresh_auto")
    _set_gate_state(fresh["id"], visits=0, survey=False, gate=True)
    _, survey_only, _ = _register(client, "survey_only")
    _set_gate_state(survey_only["id"], visits=0, survey=True, gate=True)
    _, share_partial, _ = _register(client, "share_partial")
    _set_gate_state(share_partial["id"], visits=2, survey=False, gate=True)
    _, complete, _ = _register(client, "complete_user")
    _set_gate_state(complete["id"], visits=3, survey=True, gate=True)
    _, forever_ready, _ = _register(client, "forever_ready")
    _set_gate_state(forever_ready["id"], visits=3, survey=True, gate=True)

    # 历史账号：无 registration_gates；用 SQL 模拟旧套餐/到期/免费状态，全部直接 ready。
    _, trial_active, _ = _register(client, "trial_active")
    _, trial_expired, _ = _register(client, "trial_expired")
    _, paid_ready, _ = _register(client, "paid_ready")
    _, free_inactive, _ = _register(client, "free_inactive")
    _, empty_plan_inactive, _ = _register(client, "empty_plan_inactive")
    _, paid_no_expiry, _ = _register(client, "paid_no_expiry")
    _clear_gate_records(
        trial_active["id"], trial_expired["id"], paid_ready["id"],
        free_inactive["id"], empty_plan_inactive["id"], paid_no_expiry["id"],
    )
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2999-01-01T00:00:00+00:00' WHERE id = ?",
            (trial_active["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (trial_expired["id"],),
        )
        conn.execute(
            "UPDATE users SET plan = 'month', plan_expires_at = '2999-01-01T00:00:00+00:00' WHERE id = ?",
            (paid_ready["id"],),
        )
        conn.execute("UPDATE users SET plan = 'free', plan_expires_at = NULL WHERE id = ?", (free_inactive["id"],))
        conn.execute("UPDATE users SET plan = '', plan_expires_at = NULL WHERE id = ?", (empty_plan_inactive["id"],))
        conn.execute("UPDATE users SET plan = 'month', plan_expires_at = NULL WHERE id = ?", (paid_no_expiry["id"],))

    # 会话状态：登出/过期/撤销；新人均带 registration_gates 且未完成门槛 → pending。
    logged_out_token, logged_out, _ = _register(client, "logged_out")
    _set_gate_state(logged_out["id"], visits=0, survey=False, gate=True)
    assert client.post("/api/auth/logout", headers=_auth(logged_out_token)).status_code == 200
    _, expired_session, _ = _register(client, "expired_web_session")
    _set_gate_state(expired_session["id"], visits=0, survey=False, gate=True)
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00' WHERE user_id = ?",
            (expired_session["id"],),
        )
    _, revoked_session, _ = _register(client, "revoked_web_session")
    _set_gate_state(revoked_session["id"], visits=0, survey=False, gate=True)
    with closing(db.connect()) as conn, conn:
        conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (revoked_session["id"],))
    explicit_password = _web_password()
    _, explicit_login, _ = _register(client, "explicit_login", password=explicit_password)
    _set_gate_state(explicit_login["id"], visits=0, survey=False, gate=True)
    r = client.post(
        "/api/auth/login",
        json={"username": "explicit_login", "password": explicit_password, "device_id": str(uuid.uuid4()), "force": True},
    )
    assert r.status_code == 200, r.status_code

    tool_token, _ = _tool_session(client, "管理员甲", admin1_password)
    tool_token2, _ = _tool_session(client, "管理员乙", admin2_password)
    data = _directory_users(client, tool_token)
    assert data["summary"]["total"] == 17
    # 另一位管理员也能读取全部名单
    assert _directory_users(client, tool_token2)["summary"] == data["summary"]

    expected = {
        "管理员甲": ("admin", "ready", False, False, 0, True),
        "管理员乙": ("admin", "ready", False, False, 0, False),
        "fresh_auto": ("forever", "pending", True, False, 0, True),
        "survey_only": ("forever", "pending", True, True, 0, True),
        "share_partial": ("forever", "pending", True, False, 2, True),
        "complete_user": ("forever", "ready", True, True, 3, True),
        "trial_active": ("trial", "ready", False, False, 0, True),
        "trial_expired": ("trial", "ready", False, False, 0, True),
        "forever_ready": ("forever", "ready", True, True, 3, True),
        "paid_ready": ("paid", "ready", False, False, 0, True),
        "free_inactive": ("free", "ready", False, False, 0, True),
        "empty_plan_inactive": ("free", "ready", False, False, 0, True),
        "paid_no_expiry": ("paid", "ready", False, False, 0, True),
        "logged_out": ("forever", "pending", True, False, 0, False),
        "expired_web_session": ("forever", "pending", True, False, 0, False),
        "revoked_web_session": ("forever", "pending", True, False, 0, False),
        "explicit_login": ("forever", "pending", True, False, 0, True),
    }
    assert {item["username"] for item in data["items"]} == set(expected)
    new_accounts = {
        "fresh_auto", "survey_only", "share_partial", "complete_user", "forever_ready",
        "logged_out", "expired_web_session", "revoked_web_session", "explicit_login",
    }
    for item in data["items"]:
        kind, access, gate_required, survey_done, share_visits, has_session = expected[item["username"]]
        assert item["kind"] == kind and item["access"] == access, item["username"]
        assert item["gate_required"] is gate_required
        assert item["survey_done"] is survey_done
        assert item["share_visits"] == share_visits
        assert item["has_session"] is has_session
        assert item["share_required"] == 3
        if item["kind"] == "admin":
            assert item["plan_expires_at"] is None
            assert item["last_login_at"] is None or item["username"] == "管理员甲"
        if item["username"] in new_accounts:
            assert item["plan_expires_at"] is None
        if item["username"] in ("logged_out", "expired_web_session", "revoked_web_session", "fresh_auto"):
            assert item["last_login_at"] is None
        if item["username"] == "explicit_login":
            assert item["last_login_at"] is not None
        if item["username"] in ("free_inactive", "empty_plan_inactive", "paid_no_expiry"):
            assert item["plan_expires_at"] is None
        if item["username"] in ("trial_active", "trial_expired", "paid_ready"):
            assert item["plan_expires_at"] is not None
        if item["username"] == "trial_expired":
            assert _iso_tz(item["plan_expires_at"]).year == 2000
    admin1 = next(item for item in data["items"] if item["id"] == admin1_id)
    assert admin1["survey_done"] is False and admin1["share_visits"] == 0
    assert admin1["plan_expires_at"] is None and admin1["has_session"] is True
    admin2 = next(item for item in data["items"] if item["id"] == admin2_id)
    assert admin2["has_session"] is False and admin2["last_login_at"] is None

    summary = data["summary"]
    assert summary == {
        "total": 17,
        "admins": 2,
        "ready": 10,
        "pending": 7,
        "expired": 0,
        "inactive": 0,
        "valid_sessions": 13,
    }

    # 实际状态与筛选结果一致：旧 expired/inactive 枚举仍可传但命中为 0。
    for access, expected_total in (("ready", 10), ("pending", 7), ("expired", 0), ("inactive", 0)):
        part = _directory_users(client, tool_token, access=access)
        assert part["total"] == expected_total == summary[access]
        assert part["summary"] == summary
        assert len(part["items"]) == expected_total
        assert all(item["access"] == access for item in part["items"])
def test_default_gate_always_on_and_historical_progress_reported(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "0")
    admin_id, admin_password = _create_admin("管理员甲")
    tool_token, _ = _tool_session(client, "管理员甲", admin_password)
    fresh_token, fresh, _ = _register(client, "gate_off_fresh")
    _set_gate_state(fresh["id"], visits=0, survey=False, gate=True)
    history_token, history, _ = _register(client, "gate_off_history")
    # 历史用户只需没有 registration_gates；历史问卷与 2 次访客继续如实展示。
    _set_gate_state(history["id"], visits=2, survey=True, gate=False)

    fresh_status = client.get("/api/access/status", headers=_auth(fresh_token)).json()
    assert fresh_status["gate_enabled"] is True and fresh_status["gate_required"] is True
    assert fresh_status["gate_done"] is False and fresh_status["share_required"] == 3
    assert fresh_status["share_visits"] == 0 and fresh_status["survey_done"] is False
    assert client.get("/api/taxonomy", headers=_auth(fresh_token)).status_code == 403
    history_status = client.get("/api/access/status", headers=_auth(history_token)).json()
    assert history_status["gate_enabled"] is True and history_status["gate_required"] is False
    assert history_status["gate_done"] is True and history_status["share_required"] == 3
    assert history_status["share_visits"] == 2 and history_status["survey_done"] is True
    assert client.get("/api/taxonomy", headers=_auth(history_token)).status_code == 200

    data = _directory_users(client, tool_token)
    fresh_item = _find(data, fresh["id"])
    assert fresh_item["kind"] == "forever" and fresh_item["access"] == "pending"
    assert fresh_item["gate_required"] is True
    assert fresh_item["survey_done"] is False and fresh_item["share_visits"] == 0
    assert fresh_item["share_required"] == 3
    history_item = _find(data, history["id"])
    assert history_item["kind"] == "forever" and history_item["access"] == "ready"
    assert history_item["gate_required"] is False
    assert history_item["survey_done"] is True
    assert history_item["share_visits"] == 2 and history_item["share_required"] == 3
    admin_item = _find(data, admin_id)
    assert admin_item["kind"] == "admin" and admin_item["access"] == "ready"
    assert data["summary"]["ready"] == 2 and data["summary"]["pending"] == 1
def test_whitelist_fields_and_sensitive_data_not_exposed(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    monkeypatch.setattr("app.llm.validate_config", lambda cfg: (True, "验证通过"))
    admin_id, admin_password = _create_admin("管理员甲")
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET email = ?, recovery_question = ?, recovery_answer_hash = ?, "
            "referral_code = ?, plan = 'trial', plan_expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (
                "admin-marker@example.invalid",
                "管理员密保问题标记",
                hash_password("管理员密保答案标记"),
                "ADMINSECRETREF",
                admin_id,
            ),
        )

    email_marker = "privacy-marker@example.invalid"
    recovery_question = "密保问题标记-不可外泄"
    recovery_answer = "密保答案标记-不可外泄"
    survey_marker = "问卷自由文本标记-不可外泄"
    device_marker = "设备名称标记-不可外泄"
    api_key_marker = "sk-marker-secret-1234567890"

    user_password = _web_password()
    _, user, _ = _register(
        client,
        "privacy_student",
        password=user_password,
        email=email_marker,
        recovery_question=recovery_question,
        recovery_answer=recovery_answer,
        device_name=device_marker,
    )
    login = client.post(
        "/api/auth/login",
        json={"username": "privacy_student", "password": user_password, "device_id": str(uuid.uuid4()), "force": True},
    )
    assert login.status_code == 200, login.status_code
    client_token = login.json()["token"]
    _submit_survey(client, client_token, improve=survey_marker)
    r = client.put(
        "/api/account/key",
        headers=_auth(client_token),
        json={
            "provider": "custom",
            "base_url": "https://example.com/v1",
            "model": "mock-model",
            "api_key": api_key_marker,
        },
    )
    assert r.status_code == 200, r.status_code

    # 在临时库中写入真实格式的活动和对话，确保目录不会在新增日志表后携带摘要。
    from app import activity

    activity_marker = "activity-private-marker"
    chat_marker = "chat-private-marker"
    activity.log_event(user["id"], "page", "read", activity_marker)
    activity.log_ai_turn(user["id"], "private-session", "teacher", chat_marker, "private-answer")
    assert activity.recent_events(user["id"])[0]["detail"] == activity_marker
    assert activity.ai_sessions(user["id"], "teacher")[0]["preview"] == chat_marker

    # 一位没有额外敏感字段的管理员执行查询
    operator_id, operator_password = _create_admin("管理员乙")
    tool_token, _ = _tool_session(client, "管理员乙", operator_password)
    r = client.get(BASE + "/users", headers=_auth(tool_token), params={"page_size": 100})
    assert r.status_code == 200
    _assert_no_store(r)
    payload = r.json()
    _assert_shape(payload)
    assert set(payload) == {"page", "page_size", "total", "as_of", "summary", "items"}

    sensitive_markers = [
        email_marker,
        recovery_question,
        recovery_answer,
        survey_marker,
        activity_marker,
        chat_marker,
        "private-session",
        "private-answer",
        device_marker,
        api_key_marker,
        "admin-marker@example.invalid",
        "管理员密保问题标记",
        "管理员密保答案标记",
        "ADMINSECRETREF",
        user["referral_code"],
        "pbkdf2",
        "password_hash",
        "recovery_answer_hash",
        "api_key",
        "answers_json",
        "admin_directory_sessions",
        "token_hash",
        "device_id",
        "device_name",
        "referral_code",
        tool_token,
        "email",
    ]
    text = r.text
    for marker in sensitive_markers:
        assert marker not in text, marker
    assert '"plan"' not in text and '"answers"' not in text and '"is_admin"' not in text
    assert "问卷自由文本" not in text
    # 管理员合规字段仍可见且有脱敏后的到期显示
    item = _find(payload, user["id"])
    assert item["username"] == "privacy_student" and item["kind"] == "forever"
    assert item["survey_done"] is True and item["share_visits"] == 3
    assert item["gate_required"] is True and item["plan_expires_at"] is None
    admin_item = _find(payload, admin_id)
    assert admin_item["kind"] == "admin" and admin_item["access"] == "ready"
    assert admin_item["plan_expires_at"] is None


def test_logout_reset_recovers_web_password_change_and_revoke_invalidate(client):
    from app import admin_accounts

    admin1_id, password1 = _create_admin("管理员甲")
    admin2_id, password2 = _create_admin("管理员乙")

    token1, _ = _tool_session(client, "管理员甲", password1)
    token2, _ = _tool_session(client, "管理员乙", password2)
    # 同一管理员再次登录替换旧工具会话，不影响另一位管理员
    token1_new, _ = _tool_session(client, "管理员甲", password1)
    assert client.get(BASE + "/users", headers=_auth(token1)).status_code == 401
    assert client.get(BASE + "/users", headers=_auth(token1_new)).status_code == 200
    assert client.get(BASE + "/users", headers=_auth(token2)).status_code == 200

    # 工具登出
    r = client.post(BASE + "/logout", headers=_auth(token1_new))
    assert r.status_code == 200 and r.json() == {"ok": True}
    _assert_no_store(r)
    r = client.get(BASE + "/users", headers=_auth(token1_new))
    assert r.status_code == 401 and r.json()["detail"]["code"] == "unauthorized"
    assert client.post(BASE + "/logout", headers=_auth(token1_new)).status_code == 401

    # 服务端 CLI 重置密码：旧工具令牌失效，旧密码不能登录，新密码可登录
    token1_reset, _ = _tool_session(client, "管理员甲", password1)
    password1_new = _strong_password()
    admin_accounts.reset_password("管理员甲", password1_new, admin=True)
    assert client.get(BASE + "/users", headers=_auth(token1_reset)).status_code == 401
    assert _tool_login(client, "管理员甲", password1).status_code == 401
    token1_newer, _ = _tool_session(client, "管理员甲", password1_new)
    assert client.get(BASE + "/users", headers=_auth(token1_newer)).status_code == 200
    assert client.get(BASE + "/users", headers=_auth(token2)).status_code == 200

    # 管理员通过网页自行改密：工具会话与旧网页会话全部失效
    web = _web_login(client, "管理员甲", password1_new)["token"]
    password1_final = _strong_password()
    r = client.post(
        "/api/auth/change_password",
        headers=_auth(web),
        json={"old_password": password1_new, "new_password": password1_final},
    )
    assert r.status_code == 200, r.status_code
    assert client.get(BASE + "/users", headers=_auth(token1_newer)).status_code == 401
    assert client.get("/api/auth/me", headers=_auth(web)).status_code == 401
    assert _tool_login(client, "管理员甲", password1_new).status_code == 401
    token1_final, _ = _tool_session(client, "管理员甲", password1_final)

    # 撤权：被撤管理员的工具令牌立即失效，旧密码不能登录；另一位管理员不受影响
    admin_accounts.revoke_admin("管理员乙", "test")
    assert client.get(BASE + "/users", headers=_auth(token2)).status_code == 401
    r = _tool_login(client, "管理员乙", password2)
    assert r.status_code == 401 and r.json()["detail"]["code"] == "login_failed"

    data = _directory_users(client, token1_final)
    revoked_item = _find(data, admin2_id)
    assert revoked_item["kind"] == "test" and revoked_item["access"] == "ready"
    assert data["summary"]["admins"] == 1 and data["summary"]["total"] == 2
    assert _find(data, admin1_id)["kind"] == "admin"


def test_same_admin_web_and_tool_sessions_do_not_displace_each_other(client):
    admin_id, password = _create_admin("管理员甲")
    tool1, _ = _tool_session(client, "管理员甲", password)
    # 仅工具登录不产生网页会话，也不写 last_login_at
    item = _find(_directory_users(client, tool1), admin_id)
    assert item["has_session"] is False and item["last_login_at"] is None

    # 网页登录不挤走工具会话
    web1 = _web_login(client, "管理员甲", password)["token"]
    assert client.get("/api/auth/me", headers=_auth(web1)).status_code == 200
    assert client.get(BASE + "/users", headers=_auth(tool1)).status_code == 200
    item = _find(_directory_users(client, tool1), admin_id)
    assert item["has_session"] is True and item["last_login_at"] is not None
    first_login_at = item["last_login_at"]

    # 另一台设备强制网页登录：旧网页会话被挤走，工具会话仍在
    web2 = _web_login(client, "管理员甲", password)["token"]
    assert client.get("/api/auth/me", headers=_auth(web1)).status_code == 401
    assert client.get("/api/auth/me", headers=_auth(web2)).status_code == 200
    assert client.get(BASE + "/users", headers=_auth(tool1)).status_code == 200
    item = _find(_directory_users(client, tool1), admin_id)
    assert item["has_session"] is True and _iso_tz(item["last_login_at"]) >= _iso_tz(first_login_at)

    # 网页登出只把 has_session 变假，工具令牌继续可用
    assert client.post("/api/auth/logout", headers=_auth(web2)).status_code == 200
    item = _find(_directory_users(client, tool1), admin_id)
    assert item["has_session"] is False and item["last_login_at"] is not None
    assert client.get(BASE + "/users", headers=_auth(tool1)).status_code == 200

    # 工具重新登录替换旧工具令牌，但不挤走同一账号的新网页会话
    web3 = _web_login(client, "管理员甲", password)["token"]
    tool2, _ = _tool_session(client, "管理员甲", password)
    assert client.get(BASE + "/users", headers=_auth(tool1)).status_code == 401
    assert client.get(BASE + "/users", headers=_auth(tool2)).status_code == 200
    assert client.get("/api/auth/me", headers=_auth(web3)).status_code == 200
    item = _find(_directory_users(client, tool2), admin_id)
    assert item["has_session"] is True


def test_session_expiry_boundaries_for_tool_and_web(client):
    admin_id, password = _create_admin("管理员甲")
    tool, _ = _tool_session(client, "管理员甲", password)

    # 工具会话按服务端时钟判断：未来有效，过去失效
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE admin_directory_sessions SET expires_at = ? WHERE user_id = ?",
            ("2999-01-01T00:00:00+00:00", admin_id),
        )
    assert client.get(BASE + "/users", headers=_auth(tool)).status_code == 200
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE admin_directory_sessions SET expires_at = ? WHERE user_id = ?",
            ((datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat(timespec="seconds"), admin_id),
        )
    r = client.get(BASE + "/users", headers=_auth(tool))
    assert r.status_code == 401
    _assert_no_store(r)
    assert r.json()["detail"]["code"] == "unauthorized"
    token2, _ = _tool_session(client, "管理员甲", password)
    assert client.get(BASE + "/users", headers=_auth(token2)).status_code == 200

    # 网页会话边界：有效/撤销/过期/未来；has_session 只表示存在未撤销未过期网页会话
    _, student, _ = _register(client, "session_student")
    item = _find(_directory_users(client, token2), student["id"])
    assert item["has_session"] is True

    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET expires_at = ? WHERE user_id = ?",
            ((datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(timespec="seconds"), student["id"]),
        )
    assert _find(_directory_users(client, token2), student["id"])["has_session"] is True

    with closing(db.connect()) as conn, conn:
        conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (student["id"],))
    assert _find(_directory_users(client, token2), student["id"])["has_session"] is False

    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET revoked = 0, expires_at = ? WHERE user_id = ?",
            ((datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat(timespec="seconds"), student["id"]),
        )
    assert _find(_directory_users(client, token2), student["id"])["has_session"] is False

    data = _directory_users(client, token2)
    _iso_tz(data["as_of"])
    assert data["summary"]["valid_sessions"] == 0


def test_server_rejects_non_loopback_http_and_ignores_forged_headers(client):
    admin_id, password = _create_admin("管理员甲")
    tool_token, _ = _tool_session(client, "管理员甲", password)

    # 非回环来源的明文 HTTP：所有目录接口一律 403 https_required，且不泄露数据
    plain = TestClient(app, base_url="http://testserver")
    try:
        attempts = (
            ("GET", BASE + "/info", {}),
            ("POST", BASE + "/login", {"json": {"username": "管理员甲", "password": password}}),
            ("GET", BASE + "/users", {"headers": _auth(tool_token)}),
            ("POST", BASE + "/logout", {"headers": _auth(tool_token)}),
        )
        for method, path, kwargs in attempts:
            r = plain.request(method, path, **kwargs)
            assert r.status_code == 403, path
            _assert_no_store(r)
            detail = r.json()["detail"]
            assert set(detail) == {"code", "message"}
            assert detail["code"] == "https_required" and _has_chinese(detail["message"])
            assert tool_token not in r.text and password not in r.text
    finally:
        plain.close()

    # 伪造 Host / X-Forwarded-* / Forwarded 不能把非回环明文 HTTP 伪装成本机或 HTTPS
    forged = TestClient(app, base_url="http://example.test", client=("203.0.113.10", 50000))
    try:
        forged_headers = (
            {"Host": "127.0.0.1:8002"},
            {"Host": "localhost:8002"},
            {"Host": "127.0.0.1:8002", "X-Forwarded-Proto": "https", "X-Forwarded-For": "127.0.0.1"},
            {"Host": "localhost:8002", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "localhost"},
            {"Forwarded": "for=127.0.0.1;proto=https;host=localhost"},
            {"X-Real-IP": "127.0.0.1", "X-Forwarded-Proto": "https"},
        )
        for headers in forged_headers:
            r = forged.get(BASE + "/info", headers=headers)
            assert r.status_code == 403, headers
            _assert_no_store(r)
            assert r.json()["detail"]["code"] == "https_required"
    finally:
        forged.close()

    # 真实回环 TCP 对端 + HTTP 允许（本机开发 127.0.0.1:8002；IPv6 ::1 同样允许）
    for base_url, peer in (
        ("http://127.0.0.1:8002", ("127.0.0.1", 50000)),
        ("http://[::1]:8002", ("::1", 50000)),
    ):
        loopback = TestClient(app, base_url=base_url, client=peer)
        try:
            r = loopback.get(BASE + "/info")
            assert r.status_code == 200, base_url
            assert r.json() == {"service": "gaoshu-ai-study", "version": 1}
            _assert_no_store(r)
            r = loopback.get(BASE + "/users", headers=_auth(tool_token))
            assert r.status_code == 200, base_url
        finally:
            loopback.close()

    # 正式 HTTPS（由受信任反代终止 TLS）来源允许；非回环明文即使 Host 写本机也拒绝
    secure = TestClient(app, base_url="https://study.example.test", client=("203.0.113.10", 50000))
    try:
        r = secure.get(BASE + "/info")
        assert r.status_code == 200, r.status_code
        assert r.json()["version"] == 1
    finally:
        secure.close()

    remote = TestClient(app, base_url="http://203.0.113.10:8002", client=("203.0.113.10", 50000))
    try:
        for headers in ({}, {"Host": "127.0.0.1:8002"}, {"Host": "localhost:8002", "X-Forwarded-Proto": "https"}):
            r = remote.get(BASE + "/info", headers=headers)
            assert r.status_code == 403, headers
            assert r.json()["detail"]["code"] == "https_required"
    finally:
        remote.close()

    # 被拒绝的明文请求不影响已经签发的有效工具会话
    assert client.get(BASE + "/users", headers=_auth(tool_token)).status_code == 200


def test_query_validation_auth_headers_and_cache_control(client):
    admin_id, password = _create_admin("管理员甲")
    tool, _ = _tool_session(client, "管理员甲", password)

    for headers in (
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer   "},
        {"Authorization": "Basic abc"},
        {"Authorization": f"Basic {tool}"},
        {"Authorization": f"Bearer {_strong_password()}"},
    ):
        r = client.get(BASE + "/users", headers=headers)
        assert r.status_code == 401
        _assert_no_store(r)
        detail = r.json()["detail"]
        assert set(detail) == {"code", "message"}
        assert detail["code"] == "unauthorized" and _has_chinese(detail["message"])

    bad_params = [
        {"page": 0},
        {"page": -1},
        {"page": "abc"},
        {"page_size": 0},
        {"page_size": 101},
        {"page_size": "abc"},
        {"kind": "unknown_kind"},
        {"access": "unknown_access"},
        {"session": "unknown_session"},
        {"q": "a" * 65},
    ]
    for params in bad_params:
        r = _raw_users(client, tool, **params)
        assert r.status_code == 422, params
        _assert_no_store(r)
        body = r.json()
        assert set(body) == {"detail"} and set(body["detail"]) == {"code", "message"}
        assert body["detail"]["code"] == "invalid_request"
        assert _has_chinese(body["detail"]["message"])
        if "unknown_" in str(params):
            assert "unknown_" not in r.text

    for params in (
        {"page": 1, "page_size": 1},
        {"page": 1, "page_size": 100},
        {"q": "a" * 64},
        {"kind": "all", "access": "all", "session": "all"},
    ):
        r = _raw_users(client, tool, **params)
        assert r.status_code == 200, params
        _assert_no_store(r)
        _assert_shape(r.json())

    r = client.post(BASE + "/info", headers=_auth(tool))
    assert r.status_code == 405
    _assert_no_store(r)
    assert r.json()["detail"]["code"] == "method_not_allowed"
    r = client.get(BASE + "/not-a-route", headers=_auth(tool))
    assert r.status_code == 404
    _assert_no_store(r)
    assert r.json()["detail"]["code"] == "not_found"


def test_concurrent_tool_logins_and_queries(client):
    admin1_id, password1 = _create_admin("管理员甲")
    admin2_id, password2 = _create_admin("管理员乙")
    token1, _ = _tool_session(client, "管理员甲", password1)
    token2, _ = _tool_session(client, "管理员乙", password2)
    _register(client, "concurrent_student")

    def query(token):
        local = TestClient(app, base_url="https://testserver")
        try:
            r = local.get(BASE + "/users", headers=_auth(token), params={"page_size": 100})
            return r.status_code, r.json().get("total")
        finally:
            local.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(query, [token1, token2] * 4))
    assert results == [(200, 3)] * 8

    # 同一管理员并发登录：请求都成功返回，但最终只保留最后一个会话
    barrier = Barrier(4)

    def login(_):
        barrier.wait(timeout=10)
        local = TestClient(app, base_url="https://testserver")
        try:
            r = local.post(BASE + "/login", json={"username": "管理员甲", "password": password1})
            assert r.status_code == 200, r.status_code
            return r.json()["token"]
        finally:
            local.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        tokens = list(pool.map(login, range(4)))
    assert len(set(tokens)) == 4

    valid = 0
    for token in tokens:
        local = TestClient(app, base_url="https://testserver")
        try:
            r = local.get(BASE + "/users", headers=_auth(token))
        finally:
            local.close()
        if r.status_code == 200:
            valid += 1
        else:
            assert r.status_code == 401
    assert valid == 1
    # 另一位管理员的会话不受并发影响
    assert client.get(BASE + "/users", headers=_auth(token2)).status_code == 200
