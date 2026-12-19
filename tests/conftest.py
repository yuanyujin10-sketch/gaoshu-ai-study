import tempfile
import uuid
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

# app.config 在导入时确定路径。只共享本轮临时题库缓存，不加载开发机的 .env。
_assets = tempfile.TemporaryDirectory(prefix="gaoshu_test_")
with pytest.MonkeyPatch.context() as _startup:
    _startup.setenv("GAOSHU_DATA_DIR", _assets.name)
    _exists = Path.exists
    _startup.setattr(Path, "exists", lambda path: path.name != ".env" and _exists(path))
    from app import config

from app import db, security  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import support  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    # 每例从空库启动，首注册、管理员名额和工单编号不受执行顺序影响。
    monkeypatch.setenv("GAOSHU_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAOSHU_SECRET_KEY", "")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(config, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(config, "LOCAL_SETUP_PATH", tmp_path / "apikey_setup.json")
    monkeypatch.setattr(config, "SECRET_PATH", tmp_path / "secret.key")
    monkeypatch.setattr(db, "DB_PATH", config.DB_PATH)
    monkeypatch.setattr(security, "SECRET_PATH", config.SECRET_PATH)
    monkeypatch.setattr(support, "DATA_DIR", tmp_path)

    def no_network(*args, **kwargs):
        pytest.fail("测试禁止联网，请模拟外部模型调用")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)
    with TestClient(app) as c:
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
