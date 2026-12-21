"""Windows 本地版不再允许绕过主机账号服务。"""
import uuid


def test_local_login_is_disabled(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_LOCAL_MODE", "1")
    r = client.post("/api/auth/local", json={})
    assert r.status_code == 404


def test_local_register_login_are_disabled(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_LOCAL_MODE", "1")
    payload = {
        "username": "local_" + uuid.uuid4().hex[:6],
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "测试设备",
    }
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "platform_only"
    r = client.post("/api/auth/login", json={"username": payload["username"], "password": "pass1234", "device_id": payload["device_id"]})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "platform_only"
