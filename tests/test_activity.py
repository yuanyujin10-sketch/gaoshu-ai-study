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
    assert d["user"]["is_admin"] is False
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


def test_web_audit_lists_only_students_but_own_activity_stays_private(client, admin_login):
    from app import activity

    student = _register(client, "activity_student")
    profile = client.get("/api/auth/me", headers=_auth(student)).json()["user"]
    owner, first = admin_login("activity_owner")
    peer, second = admin_login("activity_peer")
    # 同一会话标识故意跨账号复用；管理员记录最后写入，以检验先过滤、后 LIMIT。
    people = [(student, profile, "student"), (owner, first, "owner"), (peer, second, "peer")]
    for token, user, label in people:
        result = client.post(
            "/api/activity/event", headers=_auth(token),
            json={"kind": "page", "action": "read", "detail": f"event-{label}"},
        )
        assert result.status_code == 200
        activity.log_ai_turn(user["id"], "shared", "teacher", f"ask-{label}", f"reply-{label}")

    for token, user, label in people:
        headers = _auth(token)
        events = client.get("/api/activity/events", headers=headers, params={"kind": "page"}).json()
        assert [event["detail"] for event in events["items"]] == [f"event-{label}"]
        history = client.get("/api/activity/ai/history", headers=headers, params={"session_id": "shared"})
        assert [m["content"] for m in history.json()["items"]] == [f"ask-{label}", f"reply-{label}"]
        latest = client.get("/api/activity/ai/latest", headers=headers).json()
        assert [m["content"] for m in latest["messages"]] == [f"ask-{label}", f"reply-{label}"]
        sessions = client.get("/api/activity/ai/sessions", headers=headers).json()["items"]
        assert [s["preview"] for s in sessions] == [f"ask-{label}"]
        report = client.post("/api/activity/report", headers=headers, json={"days": 7}).json()
        assert report["ai_messages"] == 2 and report["ai_used"] is False
        assert f"ask-{label}" in report["markdown"]
        for _, _, other in people:
            if other != label:
                assert f"ask-{other}" not in report["markdown"] and f"event-{other}" not in report["markdown"]

    for path, filters, key, visible in (
        ("/api/admin/activity", {"kind": "page", "days": 7}, "detail", ["event-student"]),
        ("/api/admin/ai-history", {"mode": "teacher"}, "content", ["reply-student", "ask-student"]),
    ):
        assert client.get(path, headers=_auth(student)).status_code == 403
        for token in (owner, peer):
            headers = _auth(token)
            all_rows = client.get(path, headers=headers).json()["items"]
            assert all_rows and all(row["user_id"] == profile["id"] for row in all_rows)
            assert all(row["username"] == profile["username"] for row in all_rows)
            for uid in (first["id"], second["id"], 0, -1, 2**63):
                r = client.get(path, headers=headers, params={"user_id": uid})
                assert r.status_code == 200 and r.json() == {"items": []}
            r = client.get(path, headers=headers, params={**filters, "user_id": profile["id"]})
            assert [row[key] for row in r.json()["items"]] == visible
            r = client.get(path, headers=headers, params={**filters, "limit": 1})
            assert [row[key] for row in r.json()["items"]] == visible[:1]
