"""学习端/管理端联动实例码与服务端核验回归（全部使用隔离临时库与合成数据）。"""
import hashlib
import logging
import re
import sqlite3
import uuid
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import db, registration, study_link
from app import main as main_module
from app.admin_accounts import create_admin
from app.main import app
from app.routers import directory
from app.security import hash_password
from app.utils import now_iso

BASE = "/api/admin-directory"
CHECK = "/api/study-link/v1/check"
IDENTITY = "/api/study-link/v1/identity"
FP = "X-Gaoshu-Instance-Fingerprint"
HEADER = "X-Gaoshu-Instance"
MARKER = "study-instance.txt"
CODE_RE = re.compile(r"^[0-9a-f]{16}$")
USER_KEYS = {"token", "expires_at", "username", "version"}
RESPONSE_KEYS = {"page", "page_size", "total", "as_of", "summary", "items"}


@pytest.fixture(autouse=True)
def reset_directory_rate_limits():
    directory.reset_login_rate_limits()
    yield
    directory.reset_login_rate_limits()


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _strong_password():
    return "Aa1!" + uuid.uuid4().hex + uuid.uuid4().hex[:8]


def _chinese(text):
    return isinstance(text, str) and any(0x4E00 <= ord(ch) <= 0x9FFF for ch in text)


def _assert_no_store(response):
    assert "no-store" in (response.headers.get("cache-control") or "").lower()


def _assert_detail(response, code):
    assert set(response.json()) == {"detail"}
    detail = response.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == code and _chinese(detail["message"])
    return detail


def _create_admin(username):
    password = _strong_password()
    user_id = create_admin(username, password)
    return user_id, password


def _db_code(path):
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT instance_id FROM study_instance WHERE id = 1").fetchone()
    assert row is not None
    return row[0]


def _register_web(client, username):
    password = "Aa1!" + uuid.uuid4().hex
    r = client.post("/api/auth/register", json={
        "username": username, "password": password, "device_id": str(uuid.uuid4()),
    })
    assert r.status_code == 200, r.text
    return password, r.json()["token"], r.json()["user"]


def _tool_login(client, username, password, instance=None):
    headers = {}
    if instance is not None:
        headers[HEADER] = instance
    return client.post(BASE + "/login", json={"username": username, "password": password}, headers=headers)


def _tool_users(client, token, instance=None):
    headers = _auth(token)
    if instance is not None:
        headers[HEADER] = instance
    return client.get(BASE + "/users", headers=headers)


def test_instance_marker_initialization_is_stable_and_isolated(tmp_path, monkeypatch):
    db.init_db()
    code = _db_code(db.DB_PATH)
    assert CODE_RE.fullmatch(code)
    marker = tmp_path / MARKER
    assert marker.is_file() and marker.read_text(encoding="utf-8").strip() == code
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.ADMIN_VERSION
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM study_instance").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO study_instance (id, instance_id) VALUES (2, ?)", ("0123456789abcdef",))
    assert not (tmp_path / "secret.key").exists()
    # 重启/重复 init 不改变实例码，也不重复写文件。
    for _ in range(2):
        db.init_db()
    assert _db_code(db.DB_PATH) == code
    assert marker.read_text(encoding="utf-8").strip() == code
    # 另一套全新数据目录生成不同的随机实例码。
    other = tmp_path / "second"
    other.mkdir()
    monkeypatch.setattr(db, "DB_PATH", other / "app.db")
    db.init_db()
    other_code = _db_code(db.DB_PATH)
    assert CODE_RE.fullmatch(other_code) and other_code != code
    assert (other / MARKER).read_text(encoding="utf-8").strip() == other_code


def test_check_contract_and_v1_compatibility(client, tmp_path):
    code = _db_code(db.DB_PATH)
    assert (tmp_path / MARKER).read_text(encoding="utf-8").strip() == code
    info = client.get(BASE + "/info")
    assert info.status_code == 200 and info.json() == {"service": "gaoshu-ai-study", "version": 1}
    assert "instance_id" not in info.text
    _assert_no_store(info)

    r = client.get(CHECK, headers={HEADER: code})
    assert r.status_code == 200, r.text
    _assert_no_store(r)
    assert r.headers.get("content-type", "").startswith("application/json")
    data = r.json()
    assert set(data) == {"service", "version", "instance_id"}
    assert data == {"service": "gaoshu-ai-study", "version": 1, "instance_id": code}
    assert isinstance(data["version"], int) and not isinstance(data["version"], bool)

    bad_values = ["0" * 16, code.upper(), "", "abc", "g" * 16, code + "0", code[:-1]]
    for bad in bad_values:
        r = client.get(CHECK, headers={HEADER: bad})
        assert r.status_code == 409, bad
        _assert_no_store(r)
        _assert_detail(r, "instance_mismatch")
        assert code not in r.text
        if bad and bad != code and bad not in code:
            assert bad not in r.text
    r = client.get(CHECK)
    assert r.status_code == 409
    _assert_detail(r, "instance_mismatch")
    r = client.get(CHECK, headers=[(HEADER, code), (HEADER, code)])
    assert r.status_code == 409
    _assert_detail(r, "instance_mismatch")

    r = client.post(CHECK, headers={HEADER: code})
    assert r.status_code == 405
    _assert_no_store(r)
    _assert_detail(r, "method_not_allowed")
    r = client.get("/api/study-link/v1/missing")
    assert r.status_code == 404
    _assert_no_store(r)
    _assert_detail(r, "not_found")
    r = client.get("/api/study-link")
    assert r.status_code == 404
    _assert_no_store(r)
    assert {(m, route.path) for route in study_link.router.routes for m in route.methods} == {
        ("GET", CHECK), ("GET", IDENTITY),
    }
    assert {(m, route.path) for route in directory.router.routes for m in route.methods} == {
        ("GET", BASE + "/info"),
        ("POST", BASE + "/login"),
        ("GET", BASE + "/users"),
        ("POST", BASE + "/logout"),
    }

    # 老版网页与旧工具（不带头）保持兼容：响应 JSON 不变且不附加头。
    _password, _web_token, _user = _register_web(client, "老版学生")
    _admin_id, admin_password = _create_admin("兼容管理员")
    r = _tool_login(client, "兼容管理员", admin_password)
    assert r.status_code == 200
    _assert_no_store(r)
    assert HEADER not in r.headers
    assert set(r.json()) == USER_KEYS and r.json()["version"] == 1
    old_token = r.json()["token"]
    r = _tool_users(client, old_token)
    assert r.status_code == 200 and HEADER not in r.headers
    _assert_no_store(r)
    assert set(r.json()) == RESPONSE_KEYS
    assert {item["username"] for item in r.json()["items"]} == {"老版学生", "兼容管理员"}


def _identity(client):
    response = client.get(IDENTITY)
    assert response.status_code == 200
    _assert_no_store(response)
    code = _db_code(db.DB_PATH)
    expected = hashlib.sha256(("gaoshu-admin-v1:" + code).encode("utf-8")).hexdigest()
    assert response.json() == {"service": "gaoshu-ai-study", "version": 1, "fingerprint": expected}
    assert type(response.json()["version"]) is int
    assert HEADER not in response.headers and FP not in response.headers
    assert code not in response.text
    return expected


def test_fingerprint_identity_and_two_independent_admins(client):
    fingerprint = _identity(client)
    headers = {FP: fingerprint}
    student_pw, web_token, _ = _register_web(client, "指纹学生")
    admins = {name: _create_admin(name)[1] for name in ("指纹甲", "指纹乙")}
    assert _identity(client) == fingerprint
    for name, password in (("指纹学生", student_pw), ("指纹甲", _strong_password())):
        r = client.post(BASE + "/login", headers=headers, json={"username": name, "password": password})
        assert r.status_code == 401 and FP not in r.headers and HEADER not in r.headers
        assert password not in r.text and fingerprint not in r.text
    assert client.get(BASE + "/users", headers={**headers, **_auth(web_token)}).status_code == 401
    tokens = []
    for name, password in admins.items():
        r = client.post(BASE + "/login", headers=headers, json={"username": name, "password": password})
        assert r.status_code == 200 and set(r.json()) == USER_KEYS
        assert r.headers.get_list(FP) == [fingerprint] and HEADER not in r.headers
        _assert_no_store(r)
        tokens.append(r.json()["token"])
    for token in tokens:
        r = client.get(BASE + "/users", headers={**headers, **_auth(token)})
        assert r.status_code == 200 and set(r.json()) == RESPONSE_KEYS
        assert r.headers.get_list(FP) == [fingerprint] and HEADER not in r.headers
        assert r.json()["summary"]["admins"] == 2
        _assert_no_store(r)
        assert client.post(BASE + "/logout", headers=_auth(token)).status_code == 200
        assert client.get(BASE + "/users", headers={**headers, **_auth(token)}).status_code == 401


def test_fingerprint_does_not_bypass_admin_review_or_limit(client):
    headers = {FP: _identity(client)}
    _, password = _create_admin("审核甲")
    _create_admin("审核乙")
    _, _, student = _register_web(client, "审核学生")
    body = {"username": "审核甲", "password": password}
    token = client.post(BASE + "/login", headers=headers, json=body).json()["token"]
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        # 模拟未审核版本、未知版本以及库中超额的管理员。
        for version in (0, db.ADMIN_VERSION + 1, db.ADMIN_VERSION):
            conn.execute(f"PRAGMA user_version = {version}")
            if version == db.ADMIN_VERSION:
                conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (student["id"],))
            conn.commit()
            for r in (
                client.post(BASE + "/login", headers=headers, json=body),
                client.get(BASE + "/users", headers={**headers, **_auth(token)}),
            ):
                assert r.status_code == 401 and FP not in r.headers
                assert "items" not in r.text and token not in r.text


def test_fingerprint_rejects_invalid_duplicate_mixed_and_swapped_database(client, tmp_path, monkeypatch):
    fp = _identity(client)
    code = _db_code(db.DB_PATH)
    _, password = _create_admin("换库管理员")
    body = {"username": "换库管理员", "password": password}
    token = client.post(BASE + "/login", headers={FP: fp}, json=body).json()["token"]

    def reject(headers):
        for r in (
            client.post(BASE + "/login", headers=headers, json=body),
            client.get(BASE + "/users", headers=[*headers, *_auth(token).items()]),
        ):
            assert r.status_code == 409
            _assert_no_store(r)
            _assert_detail(r, "instance_mismatch")
            assert HEADER not in r.headers and FP not in r.headers
            assert all(secret not in r.text for secret in (fp, code, token, password, "换库管理员"))

    for bad in ("", fp[:-1], "A" + fp[1:], code, " " + fp, fp + "," + fp):
        reject([(FP, bad)])
    reject([(FP, fp), (FP.lower(), fp)])
    reject([(HEADER, code), (FP, fp)])
    reject([(FP, fp), (HEADER, "")])
    assert _tool_users(client, token).status_code == 200
    other = tmp_path / "swapped"
    other.mkdir()
    monkeypatch.setattr(db, "DB_PATH", other / "app.db")
    db.init_db()
    assert _identity(client) != fp
    reject([(FP, fp)])


def test_fingerprint_recheck_inside_transactions(client, monkeypatch, tmp_path):
    fp = _identity(client)
    _, password = _create_admin("事务指纹")
    body = {"username": "事务指纹", "password": password}
    token = client.post(BASE + "/login", headers={FP: fp}, json=body).json()["token"]
    original = study_link._fingerprint
    seen = []

    def switch_marker(conn):
        seen.append(conn.in_transaction)
        if conn.in_transaction:
            (tmp_path / MARKER).write_text("invalid", encoding="ascii")
        return original(conn)

    monkeypatch.setattr(study_link, "_fingerprint", switch_marker)
    r = client.post(BASE + "/login", headers={FP: fp}, json=body)
    assert seen == [False, True] and r.status_code == 503 and FP not in r.headers
    assert _tool_users(client, token).status_code == 200  # 原会话未被替换
    (tmp_path / MARKER).write_text(_db_code(db.DB_PATH), encoding="ascii")
    seen.clear()
    r = client.get(BASE + "/users", headers={FP: fp, **_auth(token)})
    assert seen == [True] and r.status_code == 503 and FP not in r.headers
    assert "items" not in r.text and token not in r.text
    r = client.get(IDENTITY)
    assert r.status_code == 503 and fp not in r.text
    _assert_no_store(r)
    _assert_detail(r, "instance_unavailable")


def test_new_tool_instance_header_on_login_and_users(client, tmp_path):
    code = _db_code(db.DB_PATH)
    _student_pw, student_token, _student = _register_web(client, "普通学生")
    admin_id, admin_pw = _create_admin("新工具管理员")
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM admin_directory_sessions").fetchone()[0] == 0

    for bad in ("0" * 16, code.upper(), "bad", ""):
        r = _tool_login(client, "新工具管理员", admin_pw, bad)
        assert r.status_code == 409, bad
        _assert_no_store(r)
        _assert_detail(r, "instance_mismatch")
        assert HEADER not in r.headers
        assert code not in r.text and admin_pw not in r.text
    # 错误实例码不创建工具会话。
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM admin_directory_sessions").fetchone()[0] == 0

    # 普通网页账号即便密码正确也不能登录工具（带头也一样）。
    r = _tool_login(client, "普通学生", _student_pw, code)
    assert r.status_code == 401
    _assert_detail(r, "login_failed")
    assert HEADER not in r.headers
    # 管理员密码错误：401，不签发会话、不回显。
    r = _tool_login(client, "新工具管理员", _strong_password(), code)
    assert r.status_code == 401
    _assert_detail(r, "login_failed")
    assert HEADER not in r.headers
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM admin_directory_sessions").fetchone()[0] == 0

    r = _tool_login(client, "新工具管理员", admin_pw, code)
    assert r.status_code == 200
    _assert_no_store(r)
    assert r.headers[HEADER] == code
    assert set(r.json()) == USER_KEYS and r.json()["version"] == 1
    tool_token = r.json()["token"]

    r = _tool_users(client, tool_token, code)
    assert r.status_code == 200
    _assert_no_store(r)
    assert r.headers[HEADER] == code
    assert set(r.json()) == RESPONSE_KEYS and r.json()["total"] == 2
    r = _tool_users(client, tool_token)
    assert r.status_code == 200 and HEADER not in r.headers

    r = _tool_users(client, tool_token, "f" * 16)
    assert r.status_code == 409
    _assert_no_store(r)
    _assert_detail(r, "instance_mismatch")
    assert "items" not in r.text and "新工具管理员" not in r.text
    assert tool_token not in r.text and code not in r.text
    # 查询仍需鉴权：无令牌/假令牌/网页令牌均 401。
    r = client.get(BASE + "/users", headers={HEADER: "f" * 16})
    assert r.status_code == 401
    _assert_detail(r, "unauthorized")
    r = client.get(BASE + "/users", headers={**_auth("not-a-token"), HEADER: code})
    assert r.status_code == 401
    _assert_detail(r, "unauthorized")
    r = client.get(BASE + "/users", headers={**_auth(student_token), HEADER: code})
    assert r.status_code == 401
    _assert_detail(r, "unauthorized")

    # logout 不需要/不回显实例头，仍注销工具会话。
    r = client.post(BASE + "/logout", headers=_auth(tool_token))
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert HEADER not in r.headers
    r = _tool_users(client, tool_token, code)
    assert r.status_code == 401


def test_instance_verification_happens_inside_login_and_query_transactions(client, monkeypatch):
    code = _db_code(db.DB_PATH)
    _admin_id, password = _create_admin("事务管理员")
    original = study_link.verify_instance
    seen = []

    def spy(conn, supplied):
        result = original(conn, supplied)
        seen.append(bool(conn.in_transaction))
        return result

    monkeypatch.setattr(study_link, "verify_instance", spy)
    r = _tool_login(client, "事务管理员", password, code)
    assert r.status_code == 200 and r.headers[HEADER] == code
    assert seen and True in seen
    token = r.json()["token"]
    seen.clear()
    r = _tool_users(client, token, code)
    assert r.status_code == 200 and r.headers[HEADER] == code
    assert seen == [True]

    # 事务内复核失败必须回滚，不创建登录会话；查询也不返回名单。
    rollback_id, rollback_password = _create_admin("回滚管理员")

    def fail_in_transaction(conn, supplied):
        if conn.in_transaction:
            raise study_link.instance_mismatch_error()
        return original(conn, supplied)

    monkeypatch.setattr(study_link, "verify_instance", fail_in_transaction)
    r = _tool_login(client, "回滚管理员", rollback_password, code)
    assert r.status_code == 409
    assert HEADER not in r.headers
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM admin_directory_sessions WHERE user_id = ?", (rollback_id,)
        ).fetchone()[0] == 0
    r = _tool_users(client, token, code)
    assert r.status_code == 409
    assert "items" not in r.text and "事务管理员" not in r.text


def test_directory_access_uses_registration_gates_only(client):
    assert directory.SHARE_REQUIRED == registration.SHARE_REQUIRED == 3
    # 自动注册的新人已完成 3 位访客与问卷，应显示 gate_required/ready。
    _password, _token, new_user = _register_web(client, "新注册用户")
    admin_id, admin_pw = _create_admin("目录管理员")
    created = now_iso()
    with closing(db.connect()) as conn, conn:
        pending_id = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, 0, ?, 'forever', NULL, ?)",
            ("待问卷新人", hash_password("Demo_Pass123"), "NEWPEND1", created),
        ).lastrowid
        conn.execute("INSERT INTO registration_gates (user_id) VALUES (?)", (pending_id,))
        history_id = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, 0, ?, 'trial', ?, ?)",
            ("历史到期账号", hash_password("Demo_Pass123"), "HIST01", "2000-01-01T00:00:00+00:00", created),
        ).lastrowid
        conn.execute("INSERT INTO registration_gates (user_id) VALUES (?)", (admin_id,))
    login = _tool_login(client, "目录管理员", admin_pw)
    assert login.status_code == 200
    token = login.json()["token"]
    r = _tool_users(client, token)
    assert r.status_code == 200
    data = r.json()
    assert data["summary"] == {
        "total": 4, "admins": 1, "ready": 3, "pending": 1,
        "expired": 0, "inactive": 0, "valid_sessions": data["summary"]["valid_sessions"],
    }
    items = {item["username"]: item for item in data["items"]}
    assert set(items) == {"新注册用户", "待问卷新人", "历史到期账号", "目录管理员"}
    assert items["新注册用户"]["gate_required"] is True
    assert items["新注册用户"]["access"] == "ready"
    assert items["新注册用户"]["survey_done"] is True
    assert items["新注册用户"]["share_visits"] == 3
    assert items["新注册用户"]["share_required"] == 3
    assert items["待问卷新人"]["gate_required"] is True
    assert items["待问卷新人"]["access"] == "pending"
    assert items["待问卷新人"]["survey_done"] is False
    assert items["待问卷新人"]["share_required"] == 3
    history = items["历史到期账号"]
    assert history["gate_required"] is False and history["access"] == "ready"
    assert history["kind"] == "trial"
    assert history["plan_expires_at"].startswith("2000-01-01T00:00:00")
    admin = items["目录管理员"]
    assert admin["kind"] == "admin" and admin["gate_required"] is False and admin["access"] == "ready"
    # 旧枚举仍可传：expired/inactive 不再命中任何实际阻挡状态。
    for old_filter in ("expired", "inactive"):
        old = client.get(BASE + "/users", headers=_auth(token), params={"access": old_filter})
        assert old.status_code == 200 and old.json()["items"] == [] and old.json()["total"] == 0
    pending = client.get(BASE + "/users", headers=_auth(token), params={"access": "pending"}).json()
    assert [item["id"] for item in pending["items"]] == [pending_id]
    trial = client.get(BASE + "/users", headers=_auth(token), params={"kind": "trial"}).json()
    assert [item["id"] for item in trial["items"]] == [history_id]


def test_auth_validation_errors_do_not_echo_sensitive_body(raw_client):
    secret = "S3cretPass!xyz987"
    cases = [
        ("/api/auth/login", {"username": "someone", "password": secret}),
        ("/api/auth/login", {"username": "someone", "password": secret, "device_id": 123}),
        ("/api/auth/register", {"username": "someone", "password": secret}),
        ("/api/auth/register", {"username": "someone", "password": secret, "device_id": 999}),
    ]
    for path, payload in cases:
        r = raw_client.post(path, json=payload)
        assert r.status_code == 422, (path, r.text)
        _assert_no_store(r)
        assert r.json() == {"detail": {"code": "invalid_request", "message": "请求参数无效"}}
        assert secret not in r.text
    raw = raw_client.post(
        "/api/auth/login",
        content='{"username":"u","password":"' + secret + '","device_id":',
        headers={"Content-Type": "application/json"},
    )
    assert raw.status_code == 422
    _assert_no_store(raw)
    assert raw.json() == {"detail": {"code": "invalid_request", "message": "请求参数无效"}}
    assert secret not in raw.text


def test_auth_and_join_no_store_without_loopback_restriction(client):
    remote = TestClient(app, base_url="http://example.test", client=("203.0.113.10", 50000))
    try:
        r = remote.get("/api/auth/registration/status")
        assert r.status_code == 410 and r.json()["detail"]["code"] == "registration_expired"
        _assert_no_store(r)
        r = remote.post(
            "/api/auth/login",
            json={"username": "nobody", "password": "wrong-password", "device_id": "dev"},
        )
        assert r.status_code == 401
        _assert_no_store(r)
        r = remote.post("/api/auth/registration/start")
        assert r.status_code == 200
        _assert_no_store(r)
        body = r.json()
        assert set(body) == {"share_link", "share_visits", "share_required", "share_done", "expires_at"}
        assert body["share_link"].startswith("/join/")
        cookie = r.headers.get("set-cookie", "")
        assert "gs_registration=" in cookie and "HttpOnly" in cookie
        r = remote.get(body["share_link"], follow_redirects=False)
        assert r.status_code == 302
        _assert_no_store(r)
        r = remote.get("/join/does-not-exist-code")
        assert r.status_code == 404 and r.json()["detail"]["code"] == "no_share"
        _assert_no_store(r)
    finally:
        remote.close()


def test_missing_or_conflicting_marker_is_503_without_repair_or_legacy_break(client, tmp_path):
    code = _db_code(db.DB_PATH)
    _admin_id, admin_pw = _create_admin("标记管理员")
    marker = tmp_path / MARKER
    r = _tool_login(client, "标记管理员", admin_pw)
    assert r.status_code == 200
    old_token = r.json()["token"]

    # 模拟数据库被复制到空目录后标记文件缺失：init/重启不静默补写。
    marker.unlink()
    db.init_db()
    db.init_db()
    assert not marker.exists()
    assert client.get(IDENTITY).status_code == 503 and not marker.exists()
    r = client.get(CHECK, headers={HEADER: code})
    assert r.status_code == 503
    _assert_no_store(r)
    _assert_detail(r, "instance_unavailable")
    assert code not in r.text
    r = _tool_login(client, "标记管理员", admin_pw, code)
    assert r.status_code == 503 and HEADER not in r.headers
    _assert_detail(r, "instance_unavailable")
    assert admin_pw not in r.text
    r = _tool_users(client, old_token, code)
    assert r.status_code == 503 and "items" not in r.text
    _assert_detail(r, "instance_unavailable")
    # 旧工具不带头、旧版服务不受影响。
    r = _tool_login(client, "标记管理员", admin_pw)
    assert r.status_code == 200
    old_token = r.json()["token"]
    assert _tool_users(client, old_token).status_code == 200
    assert client.get(BASE + "/info").status_code == 200

    marker.write_text(code, encoding="utf-8")
    assert client.get(CHECK, headers={HEADER: code}).status_code == 200

    # 文件冲突：初始化/重启不覆盖文件，新工具 503，旧工具仍可用。
    conflict = "0123456789abcdef" if code != "0123456789abcdef" else "fedcba9876543210"
    marker.write_text(conflict, encoding="utf-8")
    db.init_db()
    assert marker.read_text(encoding="utf-8").strip() == conflict
    assert client.get(IDENTITY).status_code == 503
    assert client.get(CHECK, headers={HEADER: code}).status_code == 503
    assert _tool_users(client, old_token, code).status_code == 503
    assert _tool_users(client, old_token).status_code == 200
    assert _tool_login(client, "标记管理员", admin_pw).status_code == 200

    # 标记不可用（目录/格式错误）同样 503，且不破坏旧版。
    marker.unlink()
    marker.mkdir()
    db.init_db()
    assert marker.is_dir()
    assert client.get(CHECK, headers={HEADER: code}).status_code == 503
    assert client.get(BASE + "/info").status_code == 200
    marker.rmdir()
    marker.write_text("not-a-code", encoding="utf-8")
    assert client.get(CHECK, headers={HEADER: code}).status_code == 503
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        conn.execute("UPDATE study_instance SET instance_id = ? WHERE id = 1", ("UPPERCASE-CODE!!",))
        conn.commit()
    marker.write_text("not-a-code", encoding="utf-8")
    assert client.get(CHECK, headers={HEADER: code}).status_code == 503


def test_copied_database_into_empty_dir_not_backfilled(client, tmp_path, monkeypatch):
    original_code = _db_code(db.DB_PATH)
    _admin_id, admin_pw = _create_admin("复制管理员")
    copy_dir = tmp_path / "empty_copy"
    copy_dir.mkdir()
    with closing(sqlite3.connect(db.DB_PATH)) as source, closing(sqlite3.connect(copy_dir / "app.db")) as target:
        source.backup(target)
    monkeypatch.setattr(db, "DB_PATH", copy_dir / "app.db")
    assert _db_code(db.DB_PATH) == original_code
    db.init_db()
    assert not (copy_dir / MARKER).exists()
    assert client.get(CHECK, headers={HEADER: original_code}).status_code == 503
    assert not (copy_dir / MARKER).exists()
    assert client.get(BASE + "/info").status_code == 200
    r = _tool_login(client, "复制管理员", admin_pw)
    assert r.status_code == 200
    token = r.json()["token"]
    assert _tool_users(client, token).status_code == 200
    assert not (copy_dir / MARKER).exists()
    assert client.get("/api/health").status_code == 200
    assert not (copy_dir / MARKER).exists()


def test_missing_or_empty_database_with_header_does_not_create_or_modify(tmp_path, monkeypatch):
    data_dir = tmp_path / "no_db"
    data_dir.mkdir()
    monkeypatch.setattr(db, "DB_PATH", data_dir / "app.db")
    guest = TestClient(app, base_url="https://testserver")
    try:
        for request in (
            lambda: guest.get(IDENTITY),
            lambda: guest.post(BASE + "/login", json={"username": "nobody", "password": "x"}, headers={FP: "0" * 64}),
            lambda: guest.get(BASE + "/users", headers={**_auth("fake-token"), FP: "0" * 64}),
            lambda: guest.get(CHECK, headers={HEADER: "0" * 16}),
            lambda: guest.post(
                BASE + "/login",
                json={"username": "nobody", "password": "Aa1!" + "x" * 12},
                headers={HEADER: "0" * 16},
            ),
            lambda: guest.get(BASE + "/users", headers={**_auth("fake-token"), HEADER: "0" * 16}),
        ):
            r = request()
            assert r.status_code == 503
            _assert_no_store(r)
            _assert_detail(r, "instance_unavailable")
        assert guest.get(BASE + "/info").status_code == 200
        assert not (data_dir / "app.db").exists()
        assert not (data_dir / MARKER).exists()
        # 空文件 app.db（无任何表）同样 503，不修改文件、不补标记。
        (data_dir / "app.db").write_bytes(b"")
        for request in (
            lambda: guest.get(IDENTITY),
            lambda: guest.post(BASE + "/login", json={"username": "nobody", "password": "x"}, headers={FP: "0" * 64}),
            lambda: guest.get(BASE + "/users", headers={**_auth("fake-token"), FP: "0" * 64}),
            lambda: guest.get(CHECK, headers={HEADER: "0" * 16}),
            lambda: guest.post(
                BASE + "/login",
                json={"username": "nobody", "password": "Aa1!" + "x" * 12},
                headers={HEADER: "0" * 16},
            ),
            lambda: guest.get(BASE + "/users", headers={**_auth("fake-token"), HEADER: "0" * 16}),
        ):
            r = request()
            assert r.status_code == 503
            _assert_detail(r, "instance_unavailable")
        assert (data_dir / "app.db").read_bytes() == b""
        assert not (data_dir / MARKER).exists()
    finally:
        guest.close()


def test_existing_marker_without_db_record_is_not_overwritten(tmp_path, monkeypatch):
    data_dir = tmp_path / "preexisting"
    data_dir.mkdir()
    marker = data_dir / MARKER
    seed = "0123456789abcdef"
    marker.write_text(seed, encoding="utf-8")
    monkeypatch.setattr(db, "DB_PATH", data_dir / "app.db")
    db.init_db()
    assert marker.read_text(encoding="utf-8").strip() == seed
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM study_instance").fetchone()[0] == 0
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.ADMIN_VERSION
    local = TestClient(app, base_url="https://testserver")
    try:
        r = local.get(CHECK, headers={HEADER: seed})
        assert r.status_code == 503
        assert marker.read_text(encoding="utf-8").strip() == seed
        assert local.get(BASE + "/info").status_code == 200
        assert local.get("/api/health").status_code == 200
    finally:
        local.close()


def test_marker_write_failure_does_not_block_legacy_startup(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(study_link, "open", boom, raising=False)
    db.init_db()
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM study_instance").fetchone()[0] == 0
    assert not (tmp_path / MARKER).exists()
    local = TestClient(app, base_url="https://testserver")
    try:
        r = local.get(CHECK, headers={HEADER: "0" * 16})
        assert r.status_code == 503
        assert local.get(BASE + "/info").status_code == 200
        assert local.get("/api/health").status_code == 200
    finally:
        local.close()
    monkeypatch.delattr(study_link, "open")
    db.init_db()
    code = _db_code(db.DB_PATH)
    assert CODE_RE.fullmatch(code)
    assert (tmp_path / MARKER).read_text(encoding="utf-8").strip() == code


def test_legacy_database_upgrade_preserves_data_and_adds_marker(tmp_path, monkeypatch):
    data_dir = tmp_path / "legacy_upgrade"
    data_dir.mkdir()
    legacy_path = data_dir / "app.db"
    with closing(sqlite3.connect(legacy_path)) as conn, conn:
        conn.executescript(db.SCHEMA)
        conn.execute("DROP TABLE study_instance")
        conn.execute("PRAGMA user_version = 1")
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, 0, ?, 'test', ?)",
            ("旧学生", hash_password("Demo_Pass123"), "LEGACY1", "2025-01-01T00:00:00+00:00"),
        )
    monkeypatch.setattr(db, "DB_PATH", legacy_path)
    db.init_db()
    code = _db_code(legacy_path)
    assert CODE_RE.fullmatch(code)
    assert (data_dir / MARKER).read_text(encoding="utf-8").strip() == code
    with closing(sqlite3.connect(legacy_path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.ADMIN_VERSION
        assert conn.execute("SELECT username FROM users").fetchall() == [("旧学生",)]
        assert conn.execute("SELECT COUNT(*) FROM study_instance").fetchone()[0] == 1


def test_unreviewed_legacy_failure_does_not_create_marker(tmp_path, monkeypatch):
    data_dir = tmp_path / "legacy_unreviewed"
    data_dir.mkdir()
    legacy_path = data_dir / "app.db"
    with closing(sqlite3.connect(legacy_path)) as conn, conn:
        conn.executescript(db.SCHEMA)
        conn.execute("DROP TABLE study_instance")
        conn.execute("PRAGMA user_version = 0")
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, 1, ?, 'admin', ?)",
            ("旧管理员", hash_password("Demo_Pass123"), "LEGACYOLD", "2025-01-01T00:00:00+00:00"),
        )
    monkeypatch.setattr(db, "DB_PATH", legacy_path)
    with pytest.raises(RuntimeError, match="admin-migrate"):
        db.init_db()
    assert not (data_dir / MARKER).exists()
    with closing(sqlite3.connect(legacy_path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert conn.execute("SELECT is_admin FROM users WHERE username = '旧管理员'").fetchone()[0] == 1


def test_study_link_transport_guard_and_log_redaction(client, tmp_path):
    code = _db_code(db.DB_PATH)
    _admin_id, password = _create_admin("传输管理员")

    plain = TestClient(app, base_url="http://testserver")
    try:
        r = plain.get(IDENTITY)
        assert r.status_code == 403
        _assert_no_store(r)
        for headers in ({}, {HEADER: code}):
            r = plain.get(CHECK, headers=headers)
            assert r.status_code == 403
            _assert_no_store(r)
            _assert_detail(r, "https_required")
            assert code not in r.text
        r = plain.post(BASE + "/login", json={"username": "传输管理员", "password": password}, headers={HEADER: code})
        assert r.status_code == 403
        _assert_detail(r, "https_required")
        assert code not in r.text and password not in r.text
        r = plain.get(BASE + "/users", headers={HEADER: code})
        assert r.status_code == 403
        _assert_detail(r, "https_required")
    finally:
        plain.close()

    forged = TestClient(app, base_url="http://example.test", client=("203.0.113.10", 50000))
    try:
        for forged_headers in (
            {"Host": "127.0.0.1:8002"},
            {"Host": "localhost:8002", "X-Forwarded-Proto": "https", "X-Forwarded-For": "127.0.0.1"},
            {"Forwarded": "for=127.0.0.1;proto=https;host=localhost"},
        ):
            r = forged.get(CHECK, headers={**forged_headers, HEADER: code})
            assert r.status_code == 403
            _assert_detail(r, "https_required")
            assert code not in r.text
    finally:
        forged.close()

    for base_url, peer in (
        ("http://127.0.0.1:8002", ("127.0.0.1", 50000)),
        ("http://[::1]:8002", ("::1", 50000)),
    ):
        local = TestClient(app, base_url=base_url, client=peer)
        try:
            _identity(local)
            r = local.get(CHECK, headers={HEADER: code})
            assert r.status_code == 200, base_url
            _assert_no_store(r)
            assert r.json()["instance_id"] == code
            r = local.post(BASE + "/login", json={"username": "传输管理员", "password": password}, headers={HEADER: code})
            assert r.status_code == 200, base_url
            assert r.headers[HEADER] == code
            token = r.json()["token"]
            r = local.get(BASE + "/users", headers={**_auth(token), HEADER: code})
            assert r.status_code == 200, base_url
            assert r.headers[HEADER] == code
        finally:
            local.close()

    secret_query = f"{CHECK}?X-Gaoshu-Instance={code}&q=secret"
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", secret_query, "HTTP/1.1", 200), None,
    )
    assert main_module._AdminDirectoryLogFilter().filter(record) is True
    assert record.args[2] == CHECK and code not in str(record.args) and "secret" not in str(record.args)
    record2 = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", BASE + "/users?q=hidden&x=1", "HTTP/1.1", 200), None,
    )
    assert main_module._AdminDirectoryLogFilter().filter(record2) is True
    assert record2.args[2] == BASE + "/users"
    record3 = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/api/other?x=1", "HTTP/1.1", 200), None,
    )
    assert main_module._AdminDirectoryLogFilter().filter(record3) is True
    assert record3.args[2] == "/api/other?x=1"
    for target, expected in (
        (f"{IDENTITY}?{FP}={code}", IDENTITY),
        (f"/api/auth/login?username=u&password={code}", "/api/auth/login"),
        (f"/api/auth/registration/status?token={code}", "/api/auth/registration/status"),
        (f"/join/{code}?visitor=1", "/join/***"),
        (f"/s/{code}", "/s/***"),
        ("/s/OLDCODE?x=1", "/s/***"),
    ):
        rec = logging.LogRecord(
            "uvicorn.access", logging.INFO, __file__, 1,
            '%s - "%s %s HTTP/%s" %d',
            ("127.0.0.1:1", "GET", target, "HTTP/1.1", 200), None,
        )
        assert main_module._AdminDirectoryLogFilter().filter(rec) is True
        assert rec.args[2] == expected
        assert code not in str(rec.args) and "OLDCODE" not in str(rec.args) and "password" not in str(rec.args)
