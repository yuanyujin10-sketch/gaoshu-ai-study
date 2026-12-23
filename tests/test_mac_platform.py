"""macOS 平台分支的单元测试（不依赖真实 Mac / Keychain）。"""
from __future__ import annotations

import httpx

from app import keychain, platform


def test_client_platform_override(monkeypatch):
    monkeypatch.setenv("GAOSHU_CLIENT_PLATFORM", "macos-local")
    assert platform.client_platform() == "macos-local"
    assert platform.client_platform_name() == "macOS 本地版"
    monkeypatch.setenv("GAOSHU_CLIENT_PLATFORM", "windows-local")
    assert platform.client_platform() == "windows-local"


def test_secure_store_uses_keychain_when_available(monkeypatch):
    store_data: dict[str, str] = {}
    monkeypatch.setattr(keychain, "enabled", lambda: True)
    monkeypatch.setattr(keychain, "available", lambda: True)
    monkeypatch.setattr(keychain, "get_password", lambda account: store_data.get(account, ""))
    monkeypatch.setattr(keychain, "set_password", lambda account, value: store_data.__setitem__(account, value))
    monkeypatch.setattr(keychain, "delete_password", lambda account: store_data.pop(account, None))

    store = platform.SecureStore()
    assert store.token() == ""
    store.set_token("token-abc")
    store.set_registration_cookie("cookie-xyz")
    assert store.token() == "token-abc"
    assert store.registration_cookie() == "cookie-xyz"
    assert store_data == {"service_token": "token-abc", "registration_cookie": "cookie-xyz"}
    store.clear_token()
    assert store.token() == ""
    assert "service_token" not in store_data


def test_api_key_fernet_master_key_uses_keychain(monkeypatch):
    from app import security

    store: dict[str, str] = {}
    monkeypatch.setattr(keychain, "enabled", lambda: True)
    monkeypatch.setattr(keychain, "available", lambda: True)
    monkeypatch.setattr(keychain, "get_password", lambda account: store.get(account, ""))
    monkeypatch.setattr(keychain, "set_password", lambda account, value: store.__setitem__(account, value))
    monkeypatch.delenv("GAOSHU_SECRET_KEY", raising=False)

    first = security._fernet()
    assert "fernet_key" in store
    encrypted = first.encrypt(b"api-key-material")
    second = security._fernet()
    assert second.decrypt(encrypted) == b"api-key-material"


def test_mac_update_never_points_at_windows_installer(monkeypatch):
    monkeypatch.setenv("GAOSHU_LOCAL_MODE", "1")
    monkeypatch.setenv("GAOSHU_CLIENT_PLATFORM", "macos-local")

    def fake_get(url, **kwargs):
        return httpx.Response(
            200,
            json={
                "ok": True,
                "announcement": {"id": "a1", "title": "公告", "body": "内容", "active": True},
                "update": {
                    "version": "1.1.5",
                    "download_url": "https://viberteach.com/downloads/GaoshuAI-Setup-Offline-1.1.5.exe",
                    "notes": "Windows",
                },
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    from app.routers.client_update import check_update

    data = check_update()
    assert data["announcement"]["id"] == "a1"
    assert data["update"]["version"] == platform.APP_VERSION
    assert data["update"]["download_url"] == ""
