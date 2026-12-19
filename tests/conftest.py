import os
import tempfile

# 测试用独立数据目录，必须在导入 app 之前设置
os.environ.setdefault("GAOSHU_DATA_DIR", tempfile.mkdtemp(prefix="gaoshu_test_"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
