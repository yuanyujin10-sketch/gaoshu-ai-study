"""本体永久免费、旧反馈/分享不再奖励，以及增长配置只保留可配的分享地址。"""
import uuid
from contextlib import closing

from fastapi.testclient import TestClient

from app import config
from app.db import connect
from app.main import app


def _register(client, username, **extra):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "测试设备",
        "recovery_question": "你小学叫什么？",
        "recovery_answer": "小明",
    }
    payload.update(extra)
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_new_user_is_forever_free_without_discount_or_expiry(client):
    token, user = _register(client, "growth_free_" + uuid.uuid4().hex[:6])
    assert user["plan"] == "forever" and user["plan_expires_at"] is None
    assert user["discount_percent"] == 0 and user["is_active"] is True
    headers = _auth(token)
    me = client.get("/api/auth/me", headers=headers).json()["user"]
    assert me["plan"] == "forever" and me["plan_expires_at"] is None
    assert me["discount_percent"] == 0 and me["is_active"] is True
    assert client.get("/api/taxonomy", headers=headers).status_code == 200

    # 兼容的收费状态接口不再提供任何可购买套餐；新用户门槛已完成，直接可用。
    plans = client.get("/api/billing/plans", headers=headers)
    assert plans.status_code == 200, plans.text
    data = plans.json()
    assert data["plans"] == []
    assert data["user"]["plan"] == "forever" and data["user"]["plan_expires_at"] is None
    assert data["user"]["discount_percent"] == 0 and data["user"]["is_active"] is True
    growth = data["growth"]
    assert growth["is_active"] is True and growth["share_required"] == 3
    assert growth["gate_required"] is True and growth["gate_done"] is True
    assert growth["gate_enabled"] is True
    assert growth["share_visits"] == 3
    access = client.get("/api/access/status", headers=headers).json()
    assert access["survey_done"] is True and access["gate_done"] is True

    # 历史套餐值与已过期时间只保留展示，不再阻挡实际使用。
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2000-01-01T00:00:00+00:00', discount_percent = 15 WHERE id = ?",
            (user["id"],),
        )
    assert client.get("/api/taxonomy", headers=headers).status_code == 200
    assert client.get("/api/bank/pool", headers=headers).status_code == 200
    me = client.get("/api/auth/me", headers=headers).json()["user"]
    assert me["plan"] == "trial" and me["plan_expires_at"] == "2000-01-01T00:00:00+00:00"
    assert me["discount_percent"] == 15 and me["is_active"] is True
    data = client.get("/api/billing/plans", headers=headers).json()
    assert data["plans"] == []
    assert data["user"]["is_active"] is True and data["growth"]["is_active"] is True


def test_accepted_feedback_no_longer_rewards_discount_or_plan(client, admin_login):
    admin_token, _ = admin_login("growth_admin")
    fb_token, fb_user = _register(client, "growth_fb_" + uuid.uuid4().hex[:6])
    assert fb_user["plan"] == "forever" and fb_user["discount_percent"] == 0
    for i in range(3):
        r = client.post("/api/feedback", headers=_auth(fb_token), json={"content": f"测试反馈 {i}"})
        assert r.status_code == 200, r.text
    items = client.get("/api/admin/feedback", headers=_auth(admin_token)).json()["items"]
    mine = [x for x in items if x["user_id"] == fb_user["id"]]
    assert len(mine) == 3
    for item in mine:
        r = client.post(
            f"/api/admin/feedback/{item['id']}/decision",
            headers=_auth(admin_token),
            json={"accept": True},
        )
        assert r.status_code == 200, r.text
    me = client.get("/api/auth/me", headers=_auth(fb_token)).json()["user"]
    assert me["plan"] == "forever" and me["plan_expires_at"] is None
    assert me["discount_percent"] == 0
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT status, reward_percent FROM feedback WHERE user_id = ?", (fb_user["id"],)
        ).fetchall()
        assert len(rows) == 3
        assert all(row["status"] == "accepted" and row["reward_percent"] == 0 for row in rows)
        row = conn.execute(
            "SELECT plan, plan_expires_at, discount_percent FROM users WHERE id = ?", (fb_user["id"],)
        ).fetchone()
        assert row["plan"] == "forever" and row["plan_expires_at"] is None
        assert row["discount_percent"] == 0


def test_old_share_link_records_visits_without_upgrading_plan_or_discount(client):
    token, user = _register(client, "growth_share_" + uuid.uuid4().hex[:6])
    # 制造旧套餐状态并清空访客，验证新访客不再触发“分享解锁永久免费”或折扣。
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = NULL, discount_percent = 0 WHERE id = ?",
            (user["id"],),
        )
        conn.execute("DELETE FROM share_visits WHERE user_id = ?", (user["id"],))
    code = user["referral_code"]
    for _ in range(3):
        visitor = TestClient(app, base_url="https://testserver")
        try:
            r = visitor.get(f"/s/{code}", follow_redirects=False)
            assert r.status_code == 302, r.text
            assert r.headers["location"] == "/intro"
        finally:
            visitor.close()
    with closing(connect()) as conn:
        row = conn.execute(
            "SELECT plan, plan_expires_at, discount_percent FROM users WHERE id = ?", (user["id"],)
        ).fetchone()
        assert row["plan"] == "trial" and row["plan_expires_at"] is None
        assert row["discount_percent"] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (user["id"],)
        ).fetchone()[0] == 3
    me = client.get("/api/auth/me", headers=_auth(token)).json()["user"]
    assert me["plan"] == "trial" and me["plan_expires_at"] is None
    assert me["discount_percent"] == 0 and me["is_active"] is True
    data = client.get("/api/billing/plans", headers=_auth(token)).json()
    assert data["plans"] == [] and data["user"]["is_active"] is True
    assert data["growth"]["is_active"] is True and data["growth"]["share_visits"] == 3


def test_admin_growth_only_updates_share_urls_and_gate_is_fixed(client, admin_login, monkeypatch):
    admin_token, _ = admin_login("growth_config_admin")
    admin_headers = _auth(admin_token)
    normal_token, _ = _register(client, "growth_regular_" + uuid.uuid4().hex[:6])

    initial = client.get("/api/admin/growth", headers=admin_headers)
    assert initial.status_code == 200, initial.text
    initial_data = initial.json()
    assert initial_data["effective"]["access_gate_enabled"] is True
    assert initial_data["effective"]["access_gate_source"] == "fixed"
    assert initial_data["growth"]["access_gate_enabled"] is True
    assert initial_data["growth"]["share_required"] == 3

    # 普通账号无权修改增长配置（保留原鉴权）
    r = client.put(
        "/api/admin/growth",
        headers=_auth(normal_token),
        json={"share_url": "https://example.test/survey"},
    )
    assert r.status_code == 403, r.text

    # 仅 share_url / public_base_url 生效；旧客户端多传的开关、人数、套餐等被忽略。
    r = client.put(
        "/api/admin/growth",
        headers=admin_headers,
        json={
            "share_url": "https://example.test/survey",
            "public_base_url": "https://example.test/",
            "access_gate_enabled": False,
            "share_required": 0,
            "new_user_plan": "admin",
            "trial_days": 0,
            "feedback_required": 0,
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["growth"]["share_url"] == "https://example.test/survey"
    assert data["growth"]["public_base_url"] == "https://example.test"
    assert data["growth"]["access_gate_enabled"] is True
    assert data["growth"]["share_required"] == 3
    assert data["growth"]["trial_days"] == initial_data["growth"]["trial_days"] != 0
    assert data["growth"]["feedback_required"] == initial_data["growth"]["feedback_required"] != 0
    assert data["growth"]["new_user_plan"] == initial_data["growth"]["new_user_plan"] != "admin"
    assert data["effective"] == {"access_gate_enabled": True, "access_gate_source": "fixed"}

    fetched = client.get("/api/admin/growth", headers=admin_headers).json()
    assert fetched["growth"]["share_url"] == "https://example.test/survey"
    assert fetched["growth"]["public_base_url"] == "https://example.test"
    assert fetched["growth"]["access_gate_enabled"] is True
    assert fetched["growth"]["share_required"] == 3
    assert fetched["effective"] == {"access_gate_enabled": True, "access_gate_source": "fixed"}

    # 非法 URL 仍校验并拒绝，不写坏配置
    for bad in (
        {"share_url": "ftp://example.test/x"},
        {"public_base_url": "example.test"},
        {"public_base_url": "https://example.test/with-path"},
    ):
        r = client.put("/api/admin/growth", headers=admin_headers, json=bad)
        assert r.status_code == 400, r.text
        assert r.json()["detail"]["code"] == "bad_url"
    assert client.get("/api/admin/growth", headers=admin_headers).json()["growth"]["share_url"] == "https://example.test/survey"

    # 环境变量与底层配置文件都无法关闭有效门槛或把分享人数降到 3 以下。
    pricing = config.load_pricing()
    pricing["growth"].update({
        "access_gate_enabled": False,
        "share_required": 0,
        "new_user_plan": "trial",
        "trial_days": 30,
        "feedback_required": 20,
    })
    config.save_pricing(pricing)
    for env_value in ("0", "1"):
        monkeypatch.setenv("GAOSHU_ACCESS_GATE", env_value)
        fetched = client.get("/api/admin/growth", headers=admin_headers).json()
        assert fetched["growth"]["access_gate_enabled"] is True
        assert fetched["growth"]["share_required"] == 3
        assert fetched["effective"] == {"access_gate_enabled": True, "access_gate_source": "fixed"}
        status = client.get("/api/access/status", headers=_auth(normal_token)).json()
        assert status["gate_enabled"] is True and status["share_required"] == 3
        new_token, new_user = _register(client, "growth_cfg_" + uuid.uuid4().hex[:6])
        assert new_user["plan"] == "forever" and new_user["plan_expires_at"] is None
        assert new_user["discount_percent"] == 0
        status = client.get("/api/access/status", headers=_auth(new_token)).json()
        assert status["gate_required"] is True and status["gate_done"] is True
        assert status["gate_enabled"] is True and status["share_required"] == 3
        assert client.get("/api/taxonomy", headers=_auth(new_token)).status_code == 200
