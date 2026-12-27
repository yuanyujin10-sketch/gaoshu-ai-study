"""公开介绍文章后台编辑与 /intro 渲染。"""
import uuid

from app.db import connect
from app.site import md_to_html, render_intro_page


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


def test_intro_markdown_table_is_safe():
    html = md_to_html("| 常规复习 | 这里的复习 |\n|---|---|\n| A | B |\n| <script>x</script> | **重点** |")
    assert '<table class="md-table">' in html
    assert "<th>常规复习</th>" in html
    assert "<th>这里的复习</th>" in html
    assert "<td><strong>重点</strong></td>" in html
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def test_intro_hero_platform_buttons_are_uniform():
    html = render_intro_page({
        "title": "测试",
        "subtitle": "副标题",
        "cta_text": "下载 Windows 本地版",
        "cta_url": "/download/windows",
        "download_text": "下载 Android 版",
        "download_url": "/static/intro/android.html",
        "contact": "",
        "body": "## 正文",
        "cover": "",
        "share_desc": "",
    })
    assert '<div class="actions platforms">' in html
    assert html.count('class="btn primary"') == 3
    assert 'href="/static/intro/mac.html">下载 macOS 版</a>' in html
    assert '<div class="actions actions-sub"><a class="btn ghost" href="/demo">查看模块演示</a></div>' in html


def test_intro_preview_anchor_button():
    html = md_to_html("## 软件界面预览\n\n整个软件按复习顺序分成几块。 [查看软件界面预览](#ui-preview)")
    assert '<h2 id="ui-preview">软件界面预览</h2>' in html
    assert '<a class="md-button" href="#ui-preview">查看软件界面预览</a>' in html


def test_intro_page_is_editable(client):
    r = client.get("/intro")
    assert r.status_code == 200
    assert "高数 AI 学习包" in r.text
    assert "为什么做它" in r.text
    assert "这套软件怎么用：功能分区" in r.text
    assert "软件内置 AI 客服" in r.text

    token, user = _register(client, "intro_" + uuid.uuid4().hex[:6])
    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user["id"],))
        conn.commit()
    headers = {"Authorization": f"Bearer {token}"}
    data = client.get("/api/admin/intro", headers=headers).json()
    assert "title" in data and "body" in data
    r = client.put(
        "/api/admin/intro",
        headers=headers,
        json={
            "title": "测试文章标题",
            "subtitle": "测试副标题",
            "body": "## 测试小节\n\n- 第一项\n- 第二项",
            "cta_text": "进入软件",
            "cta_url": "/",
            "download_text": "下载桌面版",
            "download_url": "/download/windows",
            "contact": "QQ 群：123456",
            "share_desc": "测试分享描述",
        },
    )
    assert r.status_code == 200, r.text
    r = client.get("/intro")
    assert "测试文章标题" in r.text
    assert "测试小节" in r.text
    assert "下载桌面版" in r.text
    assert "QQ 群：123456" in r.text
    assert "<strong>" not in r.text or "第一项" in r.text
    # 非管理员不能读/写
    token2, _ = _register(client, "intro_user_" + uuid.uuid4().hex[:6])
    h2 = {"Authorization": f"Bearer {token2}"}
    assert client.get("/api/admin/intro", headers=h2).status_code == 403
