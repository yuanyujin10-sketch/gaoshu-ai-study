"""AI 老师面板：直接上传图片提问（多模态）。"""
import base64
import uuid

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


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


def test_ai_ask_with_image_uses_vision_model(client, monkeypatch):
    token, _ = _register(client, "imguser1")
    r = client.put(
        "/api/account/key",
        headers=_auth(token),
        json={"provider": "deepseek", "api_key": "sk-test-image-key-123456"},
    )
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["api_key"]["model"] == "deepseek-flash"
    assert info["api_key"]["vision_model"] == "deepseek-flash"

    captured = {}

    def fake_chat(cfg, messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return "这是图片里题目的讲解。"

    monkeypatch.setattr("app.llm.call_chat", fake_chat)
    data_url = "data:image/png;base64," + base64.b64encode(PNG_1PX).decode()
    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={"question": "请讲解图片里的题目", "image": data_url},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ai_used"] is True
    last = captured["messages"][-1]
    assert isinstance(last["content"], list)
    assert last["content"][0]["type"] == "text"
    assert last["content"][1] == {"type": "image_url", "image_url": {"url": data_url}}
    assert captured["kwargs"].get("model") == "deepseek-flash"
    assert r.json()["answer"] == "这是图片里题目的讲解。"


def test_ai_ask_rejects_bad_image(client):
    token, _ = _register(client, "imguser2")
    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={"question": "请讲解图片里的题目", "image": "not-an-image"},
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "bad_image"
