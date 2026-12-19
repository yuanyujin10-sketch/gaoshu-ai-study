"""试用/测试服/永久免费（反馈、分享）规则。"""
import uuid

from app.db import connect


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
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _admin(client):
    token, user = _register(client, "growth_admin_" + uuid.uuid4().hex[:6])
    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user["id"],))
        conn.commit()
    return token, user


def test_trial_test_accounts_and_lock(client):
    admin_token, _ = _admin(client)
    tester_token, tester = _register(client, "growth_tester_" + uuid.uuid4().hex[:6])
    assert tester["plan"] == "test" and tester["is_active"] is True

    # 测试服 → 普通用户，开始 3 天试用
    r = client.post(f"/api/admin/users/{tester['id']}/to-normal", headers=_auth(admin_token))
    assert r.status_code == 200, r.text
    assert r.json()["user"]["plan"] == "trial"

    # 手动让试用过期：内容接口锁定，但收费/付款页仍可进入
    with connect() as conn:
        conn.execute(
            "UPDATE users SET plan_expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (tester["id"],),
        )
        conn.commit()
    r = client.get("/api/bank/pool", headers=_auth(tester_token))
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "trial_expired"
    r = client.get("/api/billing/plans", headers=_auth(tester_token))
    assert r.status_code == 200, r.text
    assert r.json()["growth"]["is_active"] is False


def test_feedback_and_share_can_unlock_forever(client):
    admin_token, _ = _admin(client)
    original = client.get("/api/admin/growth", headers=_auth(admin_token)).json()["growth"]

    # 3 条反馈被管理员采纳 → 永久免费
    fb_token, fb_user = _register(client, "growth_fb_" + uuid.uuid4().hex[:6])
    for i in range(3):
        r = client.post("/api/feedback", headers=_auth(fb_token), json={"content": f"测试反馈 {i}"})
        assert r.status_code == 200, r.text
    items = client.get("/api/admin/feedback", headers=_auth(admin_token)).json()["items"]
    mine = [x for x in items if x["user_id"] == fb_user["id"]]
    assert len(mine) >= 3
    for item in mine[:3]:
        r = client.post(
            f"/api/admin/feedback/{item['id']}/decision",
            headers=_auth(admin_token),
            json={"accept": True},
        )
        assert r.status_code == 200, r.text
    me = client.get("/api/auth/me", headers=_auth(fb_token)).json()["user"]
    assert me["plan"] == "forever" and me["is_active"] is True

    # 3 个不同访客打开专属分享链接 → 永久免费
    try:
        r = client.put(
            "/api/admin/growth",
            headers=_auth(admin_token),
            json={
                "trial_days": 3,
                "new_user_plan": "test",
                "feedback_required": 3,
                "share_required": 3,
                "share_url": "https://example.com/survey",
                "public_base_url": "",
            },
        )
        assert r.status_code == 200, r.text
        share_token, share_user = _register(client, "growth_share_" + uuid.uuid4().hex[:6])
        code = share_user["referral_code"]
        for i in range(3):
            client.cookies.clear()
            r = client.get(f"/s/{code}", follow_redirects=False)
            assert r.status_code == 302, r.text
            assert r.headers["location"] == "https://example.com/survey"
        me = client.get("/api/auth/me", headers=_auth(share_token)).json()["user"]
        assert me["plan"] == "forever" and me["is_active"] is True
    finally:
        # 恢复测试前的配置，避免影响后续用例
        client.put(
            "/api/admin/growth",
            headers=_auth(admin_token),
            json={
                "trial_days": original["trial_days"],
                "new_user_plan": original["new_user_plan"],
                "feedback_required": original["feedback_required"],
                "share_required": original["share_required"],
                "share_url": original["share_url"],
                "public_base_url": original["public_base_url"],
            },
        )
