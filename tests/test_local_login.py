"""Windows 本地版自动登录接口。"""
from app.db import connect


def test_local_login_is_disabled_online(client):
    r = client.post("/api/auth/local", json={})
    assert r.status_code == 404


def test_local_login_reuses_single_local_user(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_LOCAL_MODE", "1")
    r1 = client.post("/api/auth/local", json={})
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["user"]["username"] == "local"
    assert d1["user"]["is_admin"] is True
    assert d1["token"]
    h = {"Authorization": "Bearer " + d1["token"]}
    me = client.get("/api/auth/me", headers=h)
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "local"
    r2 = client.post("/api/auth/local", json={})
    assert r2.status_code == 200
    assert r2.json()["user"]["id"] == d1["user"]["id"]
    with connect() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM users WHERE username = 'local'").fetchone()["n"]
    assert n == 1
