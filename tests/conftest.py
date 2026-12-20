import os
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

# app.config 在导入时确定路径，并会读取项目根目录 .env。测试启动前切到独立临时数据目录，
# 强制关闭使用门槛，且不加载真实 .env；所有运行时数据与缓存均在每例自己的 tmp_path。
_assets = tempfile.TemporaryDirectory(prefix="gaoshu_test_")
with pytest.MonkeyPatch.context() as _startup:
    for _key in tuple(os.environ):
        if _key.startswith(("GAOSHU_", "DSH_", "DEEPSEEK_", "OPENAI_")):
            _startup.delenv(_key)
    _startup.setenv("GAOSHU_DATA_DIR", _assets.name)
    _startup.setenv("GAOSHU_ACCESS_GATE", "0")
    _startup.setenv("GAOSHU_SECRET_KEY", "")
    _startup.setenv("TEMP", _assets.name)
    _startup.setenv("TMP", _assets.name)
    _exists = Path.exists
    _startup.setattr(Path, "exists", lambda path: path.name != ".env" and _exists(path))
    from app import config

from app import bank, crops, custom_bank, db, kb, mock_exam, security  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import support, voice  # noqa: E402


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """只放行进程内 TestClient；外部 HTTP 一律失败。"""
    def no_network(*args, **kwargs):
        pytest.fail("测试禁止联网，请模拟外部模型调用")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", no_network)


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    # 每例从空库启动：首注册、管理员名额、工单编号和门槛进度互不影响。
    # 普通回归默认关闭旧使用门槛开关，用来验证它不能绕过新注册门槛；检验门槛的用例显式断言。
    private_tmp = tmp_path / "tmp"
    private_tmp.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TEMP", str(private_tmp))
    monkeypatch.setenv("TMP", str(private_tmp))
    monkeypatch.setenv("GAOSHU_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "0")
    monkeypatch.setenv("GAOSHU_SECRET_KEY", "")
    monkeypatch.setenv("GAOSHU_VOSK_MODEL", str(tmp_path / "voice-model"))
    monkeypatch.setattr(voice, "_MODEL", None)
    monkeypatch.setattr(voice, "_MODEL_ERROR", "")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "KB_PATH", tmp_path / "kb.json")
    monkeypatch.setattr(config, "CHUNKS_PATH", tmp_path / "kb_chunks.json")
    monkeypatch.setattr(bank, "BANK_PATH", tmp_path / "question_bank.json")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(config, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(config, "LOCAL_SETUP_PATH", tmp_path / "apikey_setup.json")
    monkeypatch.setattr(config, "SECRET_PATH", tmp_path / "secret.key")
    monkeypatch.setattr(db, "DB_PATH", config.DB_PATH)
    monkeypatch.setattr(security, "SECRET_PATH", config.SECRET_PATH)
    monkeypatch.setattr(security, "DATA_DIR", tmp_path)
    monkeypatch.setattr(support, "DATA_DIR", tmp_path)
    monkeypatch.setattr(crops, "CROP_DIR", tmp_path / "question_crops")
    monkeypatch.setattr(custom_bank, "CUSTOM_DIR", tmp_path / "custom_cards")
    monkeypatch.setattr(custom_bank, "ORIGINAL_DIR", tmp_path / "custom_uploads")
    monkeypatch.setattr(mock_exam, "PDF_DIR", tmp_path / "mock_exams")
    kb.reset_cache()
    bank.reset_cache()
    yield
    kb.reset_cache()
    bank.reset_cache()


_SURVEY_ANSWERS = {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习"}


def _link_path(share_link):
    parsed = urlsplit(share_link)
    path = parsed.path
    if "/join/" in path:
        # public_base_url 可能带路径前缀；本地访问仍使用实际路由 /join/<code>。
        path = "/join/" + path.split("/join/", 1)[1]
    if parsed.query:
        path += "?" + parsed.query
    return path


class AutoGateTestClient(TestClient):
    """真实 HTTP TestClient：仅对 POST /api/auth/register 在测试层补齐新用户前置。

    注册成功后自动提交一次合法问卷，便于大量与门槛无关的老回归继续使用；
    需要观察注册前置或问卷前后状态的测试改用 raw_client。生产代码不感知这些逻辑。
    """

    def request(self, method, url, *args, **kwargs):
        if method.upper() == "POST" and _link_path(str(url)) == "/api/auth/register":
            return self._register_with_gate(method, url, *args, **kwargs)
        return super().request(method, url, *args, **kwargs)

    def _register_with_gate(self, method, url, *args, **kwargs):
        started = super().request("POST", "/api/auth/registration/start")
        assert started.status_code == 200, started.text
        share_link = started.json()["share_link"]
        assert "/join/" in share_link, started.text
        join_path = _link_path(share_link)
        for _ in range(3):
            visitor = TestClient(app, base_url="https://testserver")
            try:
                visited = visitor.get(join_path, follow_redirects=False)
                assert visited.status_code == 302, visited.text
            finally:
                visitor.close()
        ready = super().request("GET", "/api/auth/registration/status")
        assert ready.status_code == 200 and ready.json()["share_done"] is True, ready.text
        response = super().request(method, url, *args, **kwargs)
        if response.status_code == 200:
            token = response.json()["token"]
            headers = {"Authorization": f"Bearer {token}"}
            status = super().request("GET", "/api/access/status", headers=headers)
            if status.status_code == 200 and status.json().get("gate_required"):
                done = super().request(
                    "POST", "/api/access/survey", headers=headers, json={"answers": dict(_SURVEY_ANSWERS)}
                )
                assert done.status_code == 200, done.text
        return response


@pytest.fixture
def client(isolated_paths):
    # 独立管理目录接口在服务端强制 HTTPS；测试入口统一用受信任的 https ASGI scheme。
    with AutoGateTestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def raw_client(isolated_paths):
    """不做任何注册前置或问卷提交的真实 HTTP TestClient，供手动门槛测试使用。"""
    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def admin_login(client):
    """只走本地管理员创建逻辑，再通过真实登录接口获取令牌。"""
    from app.admin_accounts import create_admin

    def provision(username, password=None):
        password = password or f"Test1!{uuid.uuid4().hex}"
        user_id = create_admin(username, password)
        r = client.post(
            "/api/auth/login",
            json={"username": username, "password": password, "device_id": str(uuid.uuid4())},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["user"]["id"] == user_id
        assert data["user"]["is_admin"] is True
        return data["token"], data["user"]

    return provision
