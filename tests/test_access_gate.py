"""使用前门槛：必须分享给 3 位访客并填写简单问卷。"""
import uuid

from app.db import connect


def _register(client, username):
    r = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "门槛测试设备",
            "recovery_question": "问题",
            "recovery_answer": "答案",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_access_gate_requires_share_and_survey(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    token, user = _register(client, "gateuser_" + uuid.uuid4().hex[:8])
    with connect() as conn:
        # 该测试可能第一个注册；不能让“第一个用户自动成为管理员”绕开门槛
        conn.execute(
            "UPDATE users SET is_admin = 0, plan = 'test', plan_expires_at = NULL WHERE id = ?",
            (user["id"],),
        )
        conn.commit()
    headers = _auth(token)

    # 未完成门槛：正常内容入口被锁，但门槛状态页可用
    r = client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "access_gate"
    status = client.get("/api/access/status", headers=headers).json()
    assert status["gate_required"] is True and status["gate_done"] is False
    assert status["share_required"] == 3
    assert status["survey_done"] is False
    assert status["survey_questions"]
    assert any(
        q["id"] == "usage_mode" and "期末临时抱佛脚" in (q.get("options") or [])
        for q in status["survey_questions"]
    )

    # 只填问卷还不能解锁
    answers = {q["id"]: (q.get("options") or ["很好"])[0] for q in status["survey_questions"]}
    r = client.post("/api/access/survey", headers=headers, json={"answers": answers})
    assert r.status_code == 200, r.text
    status = client.get("/api/access/status", headers=headers).json()
    assert status["survey_done"] is True and status["gate_done"] is False
    assert client.get("/api/taxonomy", headers=headers).status_code == 403

    # 3 个不同访客打开专属链接后才完成转发任务
    code = user["referral_code"]
    for _ in range(3):
        client.cookies.clear()
        r = client.get(f"/s/{code}", follow_redirects=False)
        assert r.status_code == 302, r.text
    status = client.get("/api/access/status", headers=headers).json()
    assert status["share_visits"] >= 3 and status["share_done"] is True
    assert status["gate_done"] is True
    r = client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 200, r.text

    # 管理员可以查看问卷回复
    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user["id"],))
        conn.commit()
    survey_items = client.get("/api/admin/surveys", headers=headers).json()["items"]
    assert any(item["user_id"] == user["id"] for item in survey_items)
