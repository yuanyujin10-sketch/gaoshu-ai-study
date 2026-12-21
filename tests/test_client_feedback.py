"""本地客户端反馈进入平台支持工单。"""
from app.db import connect


def test_client_feedback_creates_platform_ticket(client):
    r = client.post(
        "/api/client/feedback",
        json={
            "raw_text": "本地版上传资料时报错",
            "title": "上传问题",
            "category": "Bug / 报错",
            "severity": "高",
            "markdown": "## 上传问题\n\n本地版上传资料时报错。",
            "app_version": "1.0.0",
            "client_id": "local-user-1",
        },
    )
    assert r.status_code == 200, r.text
    ticket_id = r.json()["ticket_id"]
    with connect() as conn:
        row = conn.execute(
            "SELECT t.id, t.title, t.category, t.severity, t.raw_text, u.username "
            "FROM support_tickets t JOIN users u ON u.id = t.user_id WHERE t.id = ?",
            (ticket_id,),
        ).fetchone()
    assert row is not None
    assert row["username"] == "本地客户端"
    assert row["title"].startswith("[本地版]")
    assert row["category"] == "Bug / 报错"
    assert row["severity"] == "高"
    assert "本地版上传资料时报错" in row["raw_text"]
    assert "客户端=local-user-1" in row["raw_text"]


def test_client_feedback_rate_limit(client):
    headers = {"cf-connecting-ip": "198.51.100.77"}
    payload = {
        "raw_text": "限流测试",
        "title": "限流",
        "category": "其他",
        "severity": "低",
        "markdown": "限流测试",
    }
    for _ in range(5):
        r = client.post("/api/client/feedback", json=payload, headers=headers)
        assert r.status_code == 200, r.text
    r = client.post("/api/client/feedback", json=payload, headers=headers)
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "rate_limited"
