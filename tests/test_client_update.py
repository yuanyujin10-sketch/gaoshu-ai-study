"""远端公告和版本信息。"""
import uuid

from app.db import connect


def _admin_token(client):
    name = "update_admin_" + uuid.uuid4().hex[:6]
    r = client.post(
        "/api/auth/register",
        json={
            "username": name,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "测试设备",
            "recovery_question": "我的小学",
            "recovery_answer": "第一小学",
        },
    )
    assert r.status_code == 200, r.text
    user_id = r.json()["user"]["id"]
    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user_id,))
        conn.commit()
    return r.json()["token"]


def test_client_update_public_default(client):
    r = client.get("/api/client/update")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["update"]["version"] == "1.1.8.1"
    assert data["announcement"]["active"] is False
    update = data["update"]
    assert update["sha256"] == "931babef036187133d3db45de0c638c08d392b00700a185d620445ae83f298f3"
    assert update["size"] == 456710585
    assert [m["name"] for m in update["mirrors"]] == ["github", "viberteach"]
    assert update["mirrors"][0]["url"].startswith("https://github.com/")
    # 旧客户端继续读 download_url，字段不能消失
    assert update["download_url"] == "https://viberteach.com/download/windows"


def test_admin_can_set_announcement_and_version(client):
    token = _admin_token(client)
    headers = {"Authorization": "Bearer " + token}
    r = client.put(
        "/api/admin/client-messages",
        headers=headers,
        json={
            "announcement": {
                "id": "release-1",
                "title": "更新通知",
                "body": "后续更新会在 QQ 群通知。",
                "active": True,
            },
            "update": {
                "version": "1.0.2",
                "download_url": "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases",
                "notes": "修复问题",
                "mandatory": False,
            },
        },
    )
    assert r.status_code == 200, r.text
    data = client.get("/api/client/update").json()
    assert data["announcement"]["id"] == "release-1"
    assert data["announcement"]["active"] is True
    assert data["update"]["version"] == "1.0.2"
    assert data["update"]["notes"] == "修复问题"


def test_admin_update_mirrors_survive_legacy_console_save(client):
    token = _admin_token(client)
    headers = {"Authorization": "Bearer " + token}
    full = {
        "announcement": {"id": "mirror", "title": "", "body": "", "active": False},
        "update": {
            "version": "1.1.8.1",
            "download_url": "https://viberteach.com/download/windows",
            "notes": "镜像测试",
            "mandatory": False,
            "sha256": "AA" * 32,
            "size": 123,
            "mirrors": [
                {"name": "github", "url": "https://github.com/example/releases/a.exe"},
                {"name": "viberteach", "url": "/downloads/a.exe"},
                {"name": "bad", "url": "javascript:alert(1)"},
            ],
        },
    }
    r = client.put("/api/admin/client-messages", headers=headers, json=full)
    assert r.status_code == 200, r.text
    update = client.get("/api/client/update").json()["update"]
    assert update["sha256"] == "aa" * 32
    assert update["size"] == 123
    assert update["mirrors"] == [
        {"name": "github", "url": "https://github.com/example/releases/a.exe"},
        {"name": "viberteach", "url": "/downloads/a.exe"},
    ]

    # 旧更新控制台不提交镜像字段，保存时不能把已有的 mirrors/sha256/size 清掉
    legacy = {
        "announcement": {"id": "mirror", "title": "", "body": "", "active": False},
        "update": {
            "version": "1.1.8.1",
            "download_url": "https://viberteach.com/download/windows",
            "notes": "旧控制台保存",
            "mandatory": False,
        },
    }
    r = client.put("/api/admin/client-messages", headers=headers, json=legacy)
    assert r.status_code == 200, r.text
    update = client.get("/api/client/update").json()["update"]
    assert update["notes"] == "旧控制台保存"
    assert update["sha256"] == "aa" * 32
    assert update["size"] == 123
    assert len(update["mirrors"]) == 2

