"""公开介绍文章后台编辑与 /intro 渲染。"""
import uuid
from contextlib import closing

from app.db import connect


def _register(client, username):
    r = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "intro-test",
            "recovery_question": "问题",
            "recovery_answer": "答案",
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    return d["token"], d["user"]


def _stored_intro():
    with closing(connect()) as conn:
        row = conn.execute("SELECT value, updated_at FROM site_settings WHERE key = 'intro'").fetchone()
        return tuple(row) if row else None


def test_intro_page_is_editable(client, admin_login):
    r = client.get("/intro", follow_redirects=False)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "高数 AI 学习包" in r.text
    assert "为什么做它" in r.text
    assert "软件界面预览" in r.text
    for image in ("02-plan.png", "03-bank.png", "04-ai.png"):
        assert f'src="/static/intro/{image}"' in r.text
    assert 'href="/download/windows"' in r.text
    assert "admin-console" not in r.text
    assert _stored_intro() is None

    student_token, student = _register(client, "intro_" + uuid.uuid4().hex[:6])
    assert student["is_admin"] is False
    password = "Test1!" + uuid.uuid4().hex
    web_token, editor = admin_login("intro_editor", password)
    headers = {"Authorization": f"Bearer {web_token}"}
    path = "/api/admin/intro"
    r = client.get(path, headers=headers)
    assert r.status_code == 200
    assert r.json()["title"] == "高数 AI 学习包" and "为什么做它" in r.json()["body"]
    assert _stored_intro() is None

    article = {
        "title": "测试文章标题",
        "subtitle": "测试副标题",
        "cover": "",
        "body": "## 测试小节\n\n- 第一项\n- 第二项",
        "cta_text": "进入软件",
        "cta_url": "/",
        "download_text": "下载桌面版",
        "download_url": "/download/windows",
        "contact": "请通过软件内反馈联系课程助教",
        "share_desc": "测试分享描述",
    }
    r = client.put(path, headers=headers, json=article)
    assert r.status_code == 200 and r.json() == article
    saved = _stored_intro()
    assert saved is not None

    # 同一专用管理员的目录会话只读，不能替代网页会话。
    login = client.post(
        "/api/admin-directory/login",
        json={"username": editor["username"], "password": password},
    )
    assert login.status_code == 200
    tool_headers = {"Authorization": f"Bearer {login.json()['token']}"}
    assert client.get("/api/admin-directory/users", headers=tool_headers).status_code == 200
    assert _stored_intro() == saved
    student_headers = {"Authorization": f"Bearer {student_token}"}
    for auth, expected in (({}, 401), (student_headers, 403), (tool_headers, 401)):
        assert client.get(path, headers=auth).status_code == expected
        r = client.put(path, headers=auth, json={**article, "title": "不应保存"})
        assert r.status_code == expected
        assert _stored_intro() == saved

    assert client.get(path, headers=headers).json() == article
    r = client.get("/intro", follow_redirects=False)
    assert r.status_code == 200 and "测试文章标题" in r.text
    assert "<h2>测试小节</h2>" in r.text
    assert "<li>第一项</li>" in r.text and "<li>第二项</li>" in r.text
    assert 'href="/download/windows">下载桌面版</a>' in r.text
    assert "联系方式：请通过软件内反馈联系课程助教" in r.text
    assert "测试副标题" in r.text and "测试分享描述" in r.text and "进入软件" in r.text
    assert _stored_intro() == saved


def test_windows_download_without_student_package(client, tmp_path, monkeypatch):
    from app.routers import share

    # 只检查空目录中的学生端下载入口，不访问本机安装包，也不调用构建工具。
    monkeypatch.setattr(share, "BASE_DIR", tmp_path / "project")
    monkeypatch.setattr(share, "DATA_DIR", tmp_path / "storage")
    r = client.get("/download/windows", follow_redirects=False)
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/html")
    assert "Windows 桌面版安装包正在准备" in r.text and "返回网页版" in r.text
    assert "content-disposition" not in r.headers and "admin-console" not in r.text
    assert _stored_intro() is None
