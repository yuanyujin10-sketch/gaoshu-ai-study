"""学习活动日志、AI 对话历史和学习报告。"""
import uuid


def _register(client, username):
    r = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "日志测试设备",
            "recovery_question": "问题",
            "recovery_answer": "答案",
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    return d["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_activity_log_ai_history_and_report(client):
    token = _register(client, "activity_" + uuid.uuid4().hex[:8])
    h = _auth(token)
    r = client.post(
        "/api/activity/event",
        headers=h,
        json={"kind": "page", "action": "analysis", "detail": "考情分析", "page": "analysis"},
    )
    assert r.status_code == 200, r.text
    events = client.get("/api/activity/events", headers=h).json()["items"]
    assert any(e["action"] == "analysis" for e in events)

    session = "test-session-" + uuid.uuid4().hex[:6]
    r = client.post(
        "/api/ai/ask",
        headers=h,
        json={"question": "API Key 怎么配置？", "mode": "support", "session_id": session},
    )
    assert r.status_code == 200, r.text
    latest = client.get("/api/activity/ai/latest", headers=h, params={"mode": "support"}).json()
    assert latest["session_id"] == session
    assert len(latest["messages"]) >= 2
    assert any(m["role"] == "user" and "API Key" in m["content"] for m in latest["messages"])
    sessions = client.get("/api/activity/ai/sessions", headers=h, params={"mode": "support"}).json()["items"]
    assert any(s["session_id"] == session for s in sessions)

    r = client.post("/api/activity/report", headers=h, json={"days": 7})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["markdown"].startswith("#")
    assert data["events"] >= 1 and data["ai_messages"] >= 2
