"""本体免费后的使用前门槛：新注册账号须填写问卷；历史账号与管理员豁免。"""
import uuid
from contextlib import closing
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app import config
from app.db import connect
from app.main import app
from app.security import hash_password


def _payload(username, **extra):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "门槛测试设备",
        "recovery_question": "问题",
        "recovery_answer": "答案",
    }
    payload.update(extra)
    return payload


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _survey_answers(status):
    return {q["id"]: (q.get("options") or ["很好"])[0] for q in status["survey_questions"]}


def _finish_share(raw_client):
    started = raw_client.post("/api/auth/registration/start")
    assert started.status_code == 200, started.text
    share_link = started.json()["share_link"]
    assert "/join/" in share_link
    join_path = "/join/" + urlsplit(share_link).path.split("/join/", 1)[1]
    for _ in range(3):
        visitor = TestClient(app, base_url="https://testserver")
        try:
            r = visitor.get(join_path, follow_redirects=False)
            assert r.status_code == 302, r.text
        finally:
            visitor.close()
    return started.json()


def _manual_register(raw_client, username, **extra):
    """真实 HTTP 完成注册前 3 位访客，但不自动提交问卷。"""
    _finish_share(raw_client)
    r = raw_client.post("/api/auth/register", json=_payload(username, **extra))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


def test_new_user_after_registration_must_submit_survey(raw_client, admin_login):
    token, user = _manual_register(raw_client, "gateuser_" + uuid.uuid4().hex[:8])
    assert user["plan"] == "forever" and user["plan_expires_at"] is None
    assert user["discount_percent"] == 0
    headers = _auth(token)

    # 注册前已完成 3 位访客分享，注册后只需填写问卷；未填前内容入口被锁。
    r = raw_client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "access_gate"
    status = raw_client.get("/api/access/status", headers=headers).json()
    assert status["gate_required"] is True and status["gate_done"] is False
    assert status["gate_enabled"] is True
    assert status["share_required"] == 3
    assert status["share_visits"] == 3 and status["share_done"] is True
    assert status["survey_done"] is False
    assert "share_code" not in status
    assert status["survey_questions"]
    assert any(
        q["id"] == "usage_mode" and "期末临时抱佛脚" in (q.get("options") or [])
        for q in status["survey_questions"]
    )
    assert raw_client.get("/api/bank/pool", headers=headers).status_code == 403

    # 提交合法问卷后解锁全部功能；gate_required 仍标记其为注册门槛账号。
    answers = _survey_answers(status)
    answers["improve"] = "日常复习-只供门槛校验"
    r = raw_client.post("/api/access/survey", headers=headers, json={"answers": answers})
    assert r.status_code == 200, r.text
    assert r.json()["survey_done"] is True and r.json()["gate_done"] is True
    assert r.json()["gate_required"] is True
    status = raw_client.get("/api/access/status", headers=headers).json()
    assert status["survey_done"] is True and status["gate_done"] is True
    r = raw_client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 200, r.text
    r = raw_client.get("/api/bank/pool", headers=headers)
    assert r.status_code == 200, r.text

    # 另建独立专用管理员（真实建号 + 真实登录）查看问卷回复；普通账号不能查看
    admin_token, admin = admin_login("gate_admin")
    assert admin["id"] != user["id"]
    assert admin["is_admin"] is True and admin["plan"] == "admin"
    r = raw_client.get("/api/admin/surveys", headers=_auth(admin_token))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    mine = [item for item in items if item["user_id"] == user["id"]]
    assert len(mine) == 1
    assert mine[0]["username"] == user["username"]
    assert mine[0]["answers"]["usage_mode"] == answers["usage_mode"]
    assert mine[0]["answers"]["improve"] == "日常复习-只供门槛校验"
    assert raw_client.get("/api/admin/surveys", headers=headers).status_code == 403


def test_survey_requires_valid_choices_and_accepts_no_suggestion(raw_client):
    token, _ = _manual_register(raw_client, "survey_choice")
    headers = _auth(token)
    status = raw_client.get("/api/access/status", headers=headers).json()
    questions = status["survey_questions"]
    assert [q["id"] for q in questions if q["required"]] == ["source", "purpose", "usage_mode"]
    assert questions[-1]["id"] == "improve" and questions[-1]["required"] is False
    assert questions[-1]["label"] == "希望它会有什么功能"
    valid = {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习"}
    for key in valid:
        missing = {k: v for k, v in valid.items() if k != key}
        for answers in (missing, {**valid, key: "  "}, {**valid, key: "无此选项"}):
            r = raw_client.post("/api/access/survey", headers=headers, json={"answers": answers})
            assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_survey"
            assert raw_client.get("/api/access/status", headers=headers).json()["survey_done"] is False
            assert raw_client.get("/api/taxonomy", headers=headers).status_code == 403
    r = raw_client.post("/api/access/survey", headers=headers, json={"answers": valid})
    assert r.status_code == 200 and r.json()["survey_done"] is True
    assert r.json()["gate_done"] is True
    assert raw_client.get("/api/taxonomy", headers=headers).status_code == 200


def test_marked_new_user_needs_both_three_visits_and_survey(raw_client):
    token, user = _manual_register(raw_client, "half_gate_user")
    headers = _auth(token)
    # 模拟只有 2 份访客记录的在途门槛账号（例如历史/异常数据）：仅填问卷仍不能解锁
    with closing(connect()) as conn, conn:
        conn.execute(
            "DELETE FROM share_visits WHERE user_id = ? AND id = (SELECT MAX(id) FROM share_visits WHERE user_id = ?)",
            (user["id"], user["id"]),
        )
    assert raw_client.get("/api/access/status", headers=headers).json()["share_visits"] == 2
    r = raw_client.post(
        "/api/access/survey",
        headers=headers,
        json={"answers": {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习"}},
    )
    assert r.status_code == 200, r.text
    status = raw_client.get("/api/access/status", headers=headers).json()
    assert status["gate_required"] is True and status["survey_done"] is True
    assert status["share_visits"] == 2 and status["share_done"] is False
    assert status["gate_done"] is False
    assert raw_client.get("/api/taxonomy", headers=headers).status_code == 403
    # 第三位独立访客通过旧 /s/{邀请码} 补足记录后解锁；不会改变套餐或发奖励
    visitor = TestClient(app, base_url="https://testserver")
    try:
        r = visitor.get(f"/s/{user['referral_code']}", follow_redirects=False)
        assert r.status_code == 302, r.text
    finally:
        visitor.close()
    status = raw_client.get("/api/access/status", headers=headers).json()
    assert status["share_visits"] == 3 and status["share_done"] is True
    assert status["gate_done"] is True
    assert raw_client.get("/api/taxonomy", headers=headers).status_code == 200


def test_admin_exempt_from_gate_and_historical_rows_hidden(client, monkeypatch, admin_login):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    admin_token, admin = admin_login("gate_owner")
    headers = _auth(admin_token)

    # 管理员免做门槛、免分享，且不暴露分享链接
    status = client.get("/api/access/status", headers=headers).json()
    assert status["is_admin"] is True
    assert status["gate_required"] is False and status["gate_done"] is True
    assert status["gate_enabled"] is True
    assert status["share_required"] == 3
    assert status["share_link"] == "" and "share_code" not in status
    assert status["share_visits"] == 0 and status["share_done"] is False
    assert status["survey_done"] is False
    assert client.get("/api/taxonomy", headers=headers).status_code == 200

    # 禁止管理员提交问卷，不产生问卷记录
    r = client.post(
        "/api/access/survey",
        headers=headers,
        json={"answers": {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习", "improve": "不应写入"}},
    )
    assert r.status_code == 403, r.text
    assert r.json()["detail"] == {
        "code": "admin_not_allowed",
        "message": "管理员账号无需填写使用前问卷",
    }
    assert client.get("/api/admin/surveys", headers=headers).json()["items"] == []

    # 在临时副本制造历史遗留状态：旧联系人字段、旧套餐与旧分享码、历史问卷和访问记录
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET email = ?, recovery_question = ?, recovery_answer_hash = ?, "
            "referral_code = ?, plan = ?, plan_expires_at = ? WHERE id = ?",
            (
                "owner@example.invalid",
                "旧问题",
                hash_password("旧答案"),
                "LEGACYADMIN",
                "trial",
                "2000-01-01T00:00:00+00:00",
                admin["id"],
            ),
        )
        conn.execute(
            "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (
                admin["id"],
                '{"source": "其他", "purpose": "期末", "improve": "历史只读"}',
                "2025-01-01T00:00:00+00:00",
                "2025-01-01T00:00:00+00:00",
            ),
        )
        conn.execute(
            "INSERT INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
            (admin["id"], "legacy-visitor", "2025-01-01T00:00:00+00:00"),
        )

    # 历史管理员仍免做、进度清零、无分享链接；历史问卷记录被过滤而不是显示身份或匿名占位
    status = client.get("/api/access/status", headers=headers).json()
    assert status["is_admin"] is True and status["gate_required"] is False
    assert status["share_visits"] == 0 and status["survey_done"] is False
    assert status["share_link"] == "" and "share_code" not in status
    # 历史到期值仅保留展示，不阻挡实际使用
    assert client.get("/api/taxonomy", headers=headers).status_code == 200
    items = client.get("/api/admin/surveys", headers=headers).json()["items"]
    assert items == []
    overview = client.get("/api/admin/overview", headers=headers).json()
    assert overview["users"] == overview["questionnaire_responses"] == 0

    # 管理员旧分享码固定 404，不发 cookie、不新增访问
    client.cookies.clear()
    r = client.get("/s/LEGACYADMIN", follow_redirects=False)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "no_share"
    assert "gs_share_visitor" not in r.cookies
    with closing(connect()) as conn:
        extra = conn.execute(
            "SELECT COUNT(*) FROM share_visits WHERE user_id = ? AND visitor_token <> 'legacy-visitor'",
            (admin["id"],),
        ).fetchone()[0]
        assert extra == 0

    # 历史管理员的密保字段也不能用于公开找回或重置
    query = client.get("/api/auth/recovery", params={"username": admin["username"]})
    assert query.status_code == 404 and query.json()["detail"]["code"] == "no_recovery"
    reset = client.post(
        "/api/auth/reset_password",
        json={"username": admin["username"], "answer": "旧答案", "new_password": "Newpass1"},
    )
    assert reset.status_code == 404 and reset.json()["detail"]["code"] == "no_recovery"

    # 收费/成长状态同样不暴露管理员分享码和历史进度；兼容接口 plans 为空
    billing = client.get("/api/billing/plans", headers=headers)
    assert billing.status_code == 200, billing.text
    data = billing.json()
    assert data["plans"] == []
    assert data["user"]["is_admin"] is True and data["user"]["referral_code"] is None
    assert data["growth"]["is_admin"] is True and data["growth"]["is_active"] is True
    assert data["growth"]["share_code"] is None and data["growth"]["share_link"] is None
    assert data["growth"]["share_visits"] == 0
    assert data["growth"]["gate_required"] is False and data["growth"]["gate_done"] is True


def test_public_preview_is_not_a_survey_submission_or_share(raw_client):
    token, user = _manual_register(raw_client, "survey_preview")
    r = raw_client.get("/share-form-preview", follow_redirects=False)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "gs_share_visitor" not in r.cookies
    assert all(f'name="{field}"' in r.text for field in ("source", "purpose", "usage_mode", "improve"))
    assert "期末临时抱佛脚" in r.text and "长期高数学习" in r.text
    assert "希望它会有什么功能" in r.text
    assert raw_client.post("/share-form-preview", json={}).status_code == 405
    status = raw_client.get("/api/access/status", headers=_auth(token)).json()
    assert status["share_visits"] == 3 and status["survey_done"] is False
    assert status["gate_done"] is False
    assert raw_client.get("/api/taxonomy", headers=_auth(token)).status_code == 403


def test_historical_accounts_and_expired_plans_remain_usable(raw_client, admin_login):
    # 直接构造无 registration_gates 记录的历史普通账号：旧套餐、已过期、无新分享/问卷
    legacy_old = "2025-01-01T00:00:00+00:00"
    with closing(connect()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, referral_code, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, ?, 'trial', '2000-01-01T00:00:00+00:00', ?)",
            ("old_expired", hash_password("pass1234"), "OLDEXPIRED1", legacy_old),
        )
        old_id = cur.lastrowid
        conn.execute(
            "INSERT INTO users (username, password_hash, referral_code, plan, created_at) "
            "VALUES (?, ?, ?, 'test', ?)",
            ("old_test", hash_password("pass1234"), "OLDTEST1", legacy_old),
        )
        test_id = conn.execute("SELECT id FROM users WHERE username = 'old_test'").fetchone()[0]
        # 历史问卷缺少 usage_mode 也原样保留，不影响豁免与使用
        conn.execute(
            "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (old_id, '{"source":"其他","purpose":"期末","improve":"旧回答"}', legacy_old, legacy_old),
        )
    for username, uid in (("old_expired", old_id), ("old_test", test_id)):
        login = raw_client.post(
            "/api/auth/login",
            json={"username": username, "password": "pass1234", "device_id": str(uuid.uuid4())},
        )
        assert login.status_code == 200, login.text
        token = login.json()["token"]
        headers = _auth(token)
        status = raw_client.get("/api/access/status", headers=headers).json()
        assert status["gate_required"] is False and status["gate_done"] is True
        assert status["gate_enabled"] is True and status["share_required"] == 3
        assert status["is_admin"] is False
        # 已过期老生与无记录老生都直接可用，不需要问卷或分享
        assert raw_client.get("/api/taxonomy", headers=headers).status_code == 200
        assert raw_client.get("/api/bank/pool", headers=headers).status_code == 200
        me = raw_client.get("/api/auth/me", headers=headers).json()["user"]
        assert me["is_active"] is True
    # 历史问卷仍可在管理端只读查看；历史到期值与套餐值原样保留
    admin_token, _ = admin_login("history_reader")
    rows = raw_client.get("/api/admin/surveys", headers=_auth(admin_token)).json()["items"]
    assert len(rows) == 1 and rows[0]["user_id"] == old_id
    assert rows[0]["answers"] == {"source": "其他", "purpose": "期末", "improve": "旧回答"}
    with closing(connect()) as conn:
        row = conn.execute("SELECT plan, plan_expires_at, discount_percent FROM users WHERE id = ?", (old_id,)).fetchone()
        assert row["plan"] == "trial" and row["plan_expires_at"] == "2000-01-01T00:00:00+00:00"
        assert row["discount_percent"] == 0
    # 旧 /s 链接仍可记录访客，但不改历史套餐、折扣或门槛状态
    visitor = TestClient(app, base_url="https://testserver")
    try:
        r = visitor.get("/s/OLDEXPIRED1", follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "/intro"
    finally:
        visitor.close()
    with closing(connect()) as conn:
        row = conn.execute("SELECT plan, plan_expires_at, discount_percent FROM users WHERE id = ?", (old_id,)).fetchone()
        assert row["plan"] == "trial" and row["plan_expires_at"] == "2000-01-01T00:00:00+00:00"
        assert row["discount_percent"] == 0
        assert conn.execute("SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (old_id,)).fetchone()[0] == 1


def test_config_and_environment_cannot_bypass_registration_or_survey_gate(raw_client, admin_login, monkeypatch):
    admin_token, _ = admin_login("gate_config_admin")
    admin_headers = _auth(admin_token)
    # 旧开关/配置全部设置为最宽松值，外加管理员尝试写入旧字段
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "0")
    pricing = config.load_pricing()
    pricing["growth"].update({
        "access_gate_enabled": False,
        "share_required": 0,
        "new_user_plan": "test",
        "trial_days": 0,
        "feedback_required": 0,
    })
    config.save_pricing(pricing)
    r = raw_client.put(
        "/api/admin/growth",
        headers=admin_headers,
        json={
            "share_url": "https://example.invalid/landing",
            "public_base_url": "https://example.invalid/",
            "access_gate_enabled": False,
            "share_required": 0,
            "new_user_plan": "test",
            "trial_days": 0,
            "feedback_required": 0,
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["growth"]["access_gate_enabled"] is True
    assert data["growth"]["share_required"] == 3
    assert data["effective"]["access_gate_enabled"] is True
    fetched = raw_client.get("/api/admin/growth", headers=admin_headers).json()
    assert fetched["growth"]["access_gate_enabled"] is True
    assert fetched["growth"]["share_required"] == 3
    assert fetched["effective"]["access_gate_enabled"] is True

    # 注册前仍必须满 3 位独立访客，start/status 恒定 share_required=3
    r = raw_client.post("/api/auth/register", json=_payload("bypass_attempt"))
    assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
    started = raw_client.post("/api/auth/registration/start")
    assert started.status_code == 200
    payload = started.json()
    assert payload["share_required"] == 3 and payload["share_done"] is False
    share_link = payload["share_link"]
    # public_base_url 配置后分享链接为完整地址，但仍使用同一分享码
    assert share_link.startswith("https://example.invalid/join/")
    code = share_link.split("/join/", 1)[1]
    for count in (1, 2):
        visitor = TestClient(app, base_url="https://testserver")
        try:
            assert visitor.get(f"/join/{code}", follow_redirects=False).status_code == 302
        finally:
            visitor.close()
        status = raw_client.get("/api/auth/registration/status").json()
        assert status["share_visits"] == count and status["share_required"] == 3
        assert status["share_done"] is False
        r = raw_client.post("/api/auth/register", json=_payload("bypass_attempt"))
        assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
    visitor = TestClient(app, base_url="https://testserver")
    try:
        assert visitor.get(f"/join/{code}", follow_redirects=False).status_code == 302
    finally:
        visitor.close()
    r = raw_client.post("/api/auth/register", json=_payload("bypass_attempt"))
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["plan"] == "forever" and user["plan_expires_at"] is None
    token = r.json()["token"]
    headers = _auth(token)
    status = raw_client.get("/api/access/status", headers=headers).json()
    assert status["gate_required"] is True and status["gate_enabled"] is True
    assert status["share_required"] == 3 and status["share_visits"] == 3
    assert status["share_done"] is True and status["survey_done"] is False
    assert status["gate_done"] is False
    assert raw_client.get("/api/taxonomy", headers=headers).status_code == 403
    r = raw_client.post(
        "/api/access/survey",
        headers=headers,
        json={"answers": {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习"}},
    )
    assert r.status_code == 200, r.text
    assert raw_client.get("/api/taxonomy", headers=headers).status_code == 200
