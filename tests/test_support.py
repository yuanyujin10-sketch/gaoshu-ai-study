"""AI 客服：离线帮助、AI 帮助、反馈/申诉整理与提交、管理端处理。"""
import json
import uuid

from app.config import DATA_DIR
from app.db import connect


def _register(client, username):
    r = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "测试设备",
            "recovery_question": "问题",
            "recovery_answer": "答案",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _save_key(client, token):
    r = client.put(
        "/api/account/key",
        headers=_auth(token),
        json={
            "provider": "custom",
            "base_url": "https://example.com/v1",
            "model": "mock-model",
            "differs": "x",
            "api_key": "sk-mock-key-1234567890",
        },
    )
    assert r.status_code == 200, r.text


def test_support_offline_help_and_ticket(client):
    token, _ = _register(client, "supportoffline")
    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={"question": "怎么配置 API Key？", "mode": "support"},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_used"] is False
    assert "我的 API Key" in d["answer"]

    r = client.post("/api/support/organize", headers=_auth(token), json={"text": "上传资料失败，点了没反应"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_used"] is False and d["markdown"].startswith("# ")
    assert d["error"]

    r = client.post(
        "/api/support/tickets",
        headers=_auth(token),
        json={"raw_text": "上传资料失败，点了没反应", "markdown": "# 上传资料失败\n\n描述：……"},
    )
    assert r.status_code == 200, r.text
    ticket = r.json()["ticket"]
    assert ticket["status"] == "pending"
    assert (DATA_DIR / "support" / f"ticket_{ticket['id']}.md").exists()

    r = client.get("/api/support/tickets", headers=_auth(token))
    assert any(t["id"] == ticket["id"] for t in r.json()["items"])


def test_support_ai_help_organize_and_admin(client, monkeypatch):
    token, _ = _register(client, "supportai")
    _save_key(client, token)
    captured = {}

    def fake_chat(cfg, messages, **kwargs):
        captured["messages"] = messages
        content = str(messages[-1].get("content") or "")
        if "【用户的原话】" in content:
            return json.dumps(
                {
                    "title": "上传资料失败",
                    "category": "故障报错",
                    "severity": "高",
                    "markdown": "# 上传资料失败\n\n- 分类：故障报错\n- 严重程度：高\n\n## 问题描述\n点上传没反应。",
                },
                ensure_ascii=False,
            )
        return "在左侧「我的 API Key」里配置。"

    monkeypatch.setattr("app.llm.call_chat", fake_chat)

    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={
            "question": "怎么配置 Key？",
            "mode": "support",
            "page_context": "我的 API Key",
            "history": [{"role": "user", "content": "你好"}],
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["ai_used"] is True
    system_text = str(captured["messages"][0].get("content") or "")
    assert "我的 API Key" in system_text and "帮助文档" in system_text
    assert any(m.get("role") == "user" and "怎么配置 Key" in str(m.get("content", "")) for m in captured["messages"])

    r = client.post("/api/support/organize", headers=_auth(token), json={"text": "资料传不上去，点了没反应"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_used"] is True and d["category"] == "故障报错" and d["severity"] == "高"

    r = client.post("/api/support/tickets", headers=_auth(token), json={"raw_text": "资料传不上去，点了没反应"})
    assert r.status_code == 200, r.text
    ticket = r.json()["ticket"]
    tid = ticket["id"]
    assert ticket["title"] == "上传资料失败" and ticket["category"] == "故障报错"

    token_admin, _ = _register(client, "supportadmin")
    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE username = 'supportadmin'")
        conn.commit()
    r = client.post(
        "/api/auth/login",
        json={"username": "supportadmin", "password": "pass1234", "device_id": str(uuid.uuid4()), "force": True},
    )
    admin = r.json()["token"]

    r = client.get("/api/admin/support/tickets", headers=_auth(admin))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert any(t["id"] == tid for t in items)
    r = client.post(
        f"/api/admin/support/tickets/{tid}/status", headers=_auth(admin), json={"status": "resolved"}
    )
    assert r.status_code == 200 and r.json()["ticket"]["status"] == "resolved"
    assert r.json()["ticket"]["status_label"] == "已解决"

    assert client.get("/api/admin/support/tickets", headers=_auth(token)).status_code == 403
