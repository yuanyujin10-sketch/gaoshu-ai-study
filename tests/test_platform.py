"""主机账号服务握手、DPAPI 存储和旧本地数据归属。"""
import json

import httpx
import pytest

from app import platform
from app.db import connect
from app.security import hash_password, new_referral_code
from app.utils import now_iso


class FakeAccount:
    def __init__(self):
        self.token = "server-test-token"
        self.cookie = "registration-test-cookie"
        self.visits = 0
        self.registered = False
        self.client_register_headers = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.replace("/account-api", "", 1)
        if path == "/health":
            return httpx.Response(200, json={"ok": True, "name": "gaoshu-ai-study"})
        if path == "/api/auth/login":
            body = json.loads(request.content or b"{}")
            if body.get("username") != "alice" or body.get("password") != "pass1234":
                return httpx.Response(401, json={"detail": {"code": "bad_credentials", "message": "用户名或密码错误"}})
            return httpx.Response(200, json={"token": self.token, "user": {"id": 101, "username": "alice", "is_admin": False}})
        if path == "/api/auth/me":
            auth = request.headers.get("authorization", "")
            if auth != "Bearer " + self.token:
                return httpx.Response(401, json={"detail": {"code": "session_expired", "message": "登录失效"}})
            return httpx.Response(200, json={"user": {"id": 101, "username": "alice", "is_admin": False}})
        if path == "/api/auth/registration/start":
            return httpx.Response(
                200,
                json={"share_link": "https://viberteach.com/account-api/join/code1", "share_visits": 0, "share_required": 3, "share_done": False, "expires_at": "2099-01-01T00:00:00+00:00"},
                headers={"set-cookie": f"gs_registration={self.cookie}; Path=/; HttpOnly"},
            )
        if path == "/api/auth/registration/status":
            if f"gs_registration={self.cookie}" not in request.headers.get("cookie", ""):
                return httpx.Response(410, json={"detail": {"code": "registration_expired", "message": "注册分享凭证已失效"}})
            return httpx.Response(
                200,
                json={"share_link": "https://viberteach.com/account-api/join/code1", "share_visits": self.visits, "share_required": 3, "share_done": self.visits >= 3, "expires_at": "2099-01-01T00:00:00+00:00"},
            )
        if path == "/api/auth/register/client":
            assert request.headers.get("x-gaoshu-client") == "macos-local"
            assert request.headers.get("user-agent", "").startswith("GaoshuAI-Local/")
            self.client_register_headers = dict(request.headers)
            self.registered = True
            return httpx.Response(200, json={"token": self.token, "user": {"id": 101, "username": "alice", "is_admin": False}})
        if path == "/api/auth/register":
            if f"gs_registration={self.cookie}" not in request.headers.get("cookie", ""):
                return httpx.Response(403, json={"detail": {"code": "share_required", "message": "请先让 3 位独立访客打开分享链接"}})
            self.registered = True
            return httpx.Response(200, json={"token": self.token, "user": {"id": 101, "username": "alice", "is_admin": False}})
        if path == "/api/access/status":
            return httpx.Response(200, json={"gate_required": True, "gate_done": False, "survey_done": False, "share_done": True, "share_visits": 3, "share_required": 3, "survey_questions": []})
        if path == "/api/access/survey":
            return httpx.Response(200, json={"gate_required": True, "gate_done": True, "survey_done": True, "share_done": True, "share_visits": 3, "share_required": 3, "survey_questions": []})
        if path == "/api/client/report":
            return httpx.Response(200, json={"ok": True, "reported_at": now_iso()})
        if path == "/api/feedback":
            return httpx.Response(200, json={"ok": True})
        if path == "/api/auth/logout":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, json={"detail": {"code": "not_found", "message": "接口不存在"}})


@pytest.fixture
def fake_account(monkeypatch, tmp_path):
    fake = FakeAccount()
    real_client = httpx.Client

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(fake.handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(platform.httpx, "Client", client_factory)
    return fake


def test_local_build_identity(client):
    r = client.get("/api/platform/build")
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "gaoshu-ai-study"
    assert data["version"] == "1.1.8.1"


def test_platform_url_rejects_insecure_or_internal_port(monkeypatch, tmp_path):
    svc = platform.PlatformService(platform.SecureStore(tmp_path / "url.bin"))
    for url in ("http://viberteach.com/account-api", "http://100.84.198.61:8100", "https://viberteach.com:8100"):
        monkeypatch.setenv("GAOSHU_PLATFORM_URL", url)
        with pytest.raises(platform.PlatformError):
            _ = svc.base_url
    monkeypatch.setenv("GAOSHU_PLATFORM_URL", "http://127.0.0.1:8050")
    assert svc.base_url == "http://127.0.0.1:8050"


def test_service_login_registration_and_dpapi(tmp_path, fake_account, monkeypatch):
    monkeypatch.setenv("GAOSHU_CLIENT_PLATFORM", "macos-local")
    store = platform.SecureStore(tmp_path / "credentials.bin")
    svc = platform.PlatformService(store)
    assert svc.health()["name"] == "gaoshu-ai-study"
    user = svc.login({"username": "alice", "password": "pass1234", "device_id": "device-1"})
    assert user["username"] == "alice"
    assert store.token() == "server-test-token"
    assert b"server-test-token" not in (tmp_path / "credentials.bin").read_bytes()
    assert svc.me()["username"] == "alice"
    svc.logout()
    assert store.token() == ""

    # Mac 客户端注册不再要求分享：直接走 8100 的桌面客户端 no-share 入口。
    start = svc.registration_start()
    assert start["share_required"] == 0
    assert start["share_done"] is True
    assert start["share_link"] == ""
    assert svc.registration_status() == start
    user = svc.register({"username": "alice", "password": "pass1234", "device_id": "device-1"})
    assert user["username"] == "alice"
    assert fake_account.registered is True
    assert fake_account.client_register_headers["x-gaoshu-client"] == "macos-local"
    assert fake_account.client_register_headers["user-agent"].startswith("GaoshuAI-Local/")
    assert "cookie" not in fake_account.client_register_headers


def test_legacy_local_profile_is_reused_and_inherited_api_key_is_removed(client, tmp_path):
    code = new_referral_code()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES ('local', ?, 0, ?, 'forever', ?)",
            (hash_password("unused-local-password"), code, now_iso()),
        )
        local_id = int(cur.lastrowid)
        conn.commit()
    with connect() as conn:
        conn.execute(
            "INSERT INTO api_keys (user_id, provider, base_url, model, key_cipher, updated_at) "
            "VALUES (?, 'deepseek', 'https://api.deepseek.com', 'deepseek-flash', 'old-encrypted-key', ?)",
            # 固定成明显早于映射创建时间，避免 now_iso() 只有秒级精度时与映射时间相同导致偶发失败。
            (local_id, "2000-01-01T00:00:00+00:00"),
        )
        conn.commit()
    svc = platform.PlatformService(platform.SecureStore(tmp_path / "first.bin"))
    token, user = svc.start_local_session({"id": 101, "username": "alice", "is_admin": False})
    assert token
    assert user["username"] == "alice"
    assert user["is_admin"] is False
    with connect() as conn:
        row = conn.execute("SELECT username, is_admin FROM users WHERE id = ?", (local_id,)).fetchone()
        mapping = conn.execute(
            "SELECT local_user_id FROM platform_accounts WHERE platform_user_id = '101'"
        ).fetchone()
    assert row["username"] == "alice"
    assert row["is_admin"] == 0
    assert mapping["local_user_id"] == local_id
    with connect() as conn:
        api_key = conn.execute("SELECT user_id, key_cipher FROM api_keys WHERE user_id = ?", (local_id,)).fetchone()
    assert api_key is None

    # 映射建立后重新保存的 API Key 保留，避免每次登录误删用户后来配置的 Key。
    with connect() as conn:
        conn.execute(
            "INSERT INTO api_keys (user_id, provider, base_url, model, key_cipher, updated_at) "
            "VALUES (?, 'deepseek', 'https://api.deepseek.com', 'deepseek-flash', 'new-encrypted-key', ?)",
            (local_id, "2999-01-01T00:00:00+00:00"),
        )
        conn.commit()
    svc.start_local_session({"id": 101, "username": "alice", "is_admin": False})
    with connect() as conn:
        api_key = conn.execute("SELECT user_id, key_cipher FROM api_keys WHERE user_id = ?", (local_id,)).fetchone()
    assert api_key["user_id"] == local_id
    assert api_key["key_cipher"] == "new-encrypted-key"

    # 第二个平台账号获得独立本地数据归属，不覆盖 Alice 的 profile。
    svc2 = platform.PlatformService(platform.SecureStore(tmp_path / "second.bin"))
    _, bob = svc2.start_local_session({"id": 202, "username": "bob", "is_admin": False})
    assert bob["username"] == "bob"
    with connect() as conn:
        bob_map = conn.execute(
            "SELECT local_user_id FROM platform_accounts WHERE platform_user_id = '202'"
        ).fetchone()
    assert bob_map["local_user_id"] != local_id
