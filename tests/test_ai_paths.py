"""校验 AI 调用路径（用 monkeypatch 模拟模型返回，不联网）。"""
import io
import json
import uuid

from app.config import LOCAL_SETUP_PATH
from app.main import app


def _register(client, username):
    r = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "测试设备",
            "recovery_question": "问题",
            "recovery_answer": "答案",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _save_key(client, token):
    r = client.put(
        "/api/account/key",
        headers=_auth(token),
        json={
            "provider": "custom",
            "base_url": "https://example.com/v1",
            "model": "mock-model",
            "vision_model": "mock-vision",
            "api_key": "sk-mock-key-1234567890",
        },
    )
    assert r.status_code == 200, r.text


def test_ai_paths_material_solve_ask_plan_script(client, monkeypatch):
    token, _ = _register(client, "aipath")
    _save_key(client, token)

    calls = []

    def fake_chat(cfg, messages, **kwargs):
        calls.append(messages)
        content = str(messages[-1].get("content") or "")
        if "只输出一个 JSON 对象" in content and '"cram_plan"' in content:
            return json.dumps(
                {
                    "summary": "主要考洛必达法则和极限",
                    "exam_points": [
                        {
                            "section_id": "ch3-s2",
                            "title": "第二节 洛必达法则",
                            "importance": 5,
                            "why": "资料里出现了洛必达法则",
                            "keywords": ["洛必达"],
                        }
                    ],
                    "cram_plan": [
                        {
                            "priority": 1,
                            "title": "突击洛必达法则",
                            "section_ids": ["ch3-s2"],
                            "minutes": 25,
                            "actions": ["看知识点", "做3道题"],
                        }
                    ],
                    "tips": ["注意0/0型条件"],
                },
                ensure_ascii=False,
            )
        if "请解答下面这道高数题" in content:
            return json.dumps(
                {
                    "recognized_text": "求极限",
                    "exam_points": [{"section_id": "ch1-s6", "title": "两个重要极限"}],
                    "approach": ["先判断题型", "用重要极限"],
                    "answer": "答案为 1",
                    "key_points": ["sinx/x → 1"],
                },
                ensure_ascii=False,
            )
        if "请为下面这些高数考点生成" in content:
            return "# 复习计划\n\n1. 先看极限\n2. 再看导数"
        if "视频" in content or "分镜" in content:
            return "## 视频分镜\n\n| 时间段 | 口播 |\n|---|---|\n| 0:00 | 开场 |"
        return "这是 AI 的回答：**考点定位**与做题思路。\n\n知识点 $\\lim_{x\\to 0}\\frac{\\sin x}{x}=1$。"

    monkeypatch.setattr("app.llm.call_chat", fake_chat)

    # 1) 资料分析（AI 路径）
    content = "# 模拟卷\n\n1. 用洛必达法则求极限。\n"
    r = client.post(
        "/api/materials",
        headers=_auth(token),
        files={"file": ("mock.md", content.encode("utf-8"), "text/markdown")},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["result"]["ai_used"] is True
    assert data["result"]["analysis"]["exam_points"][0]["section_id"] == "ch3-s2"
    assert data["result"]["analysis"]["cram_plan"][0]["minutes"] == 25

    # 2) 搜题（AI 路径）
    r = client.post("/api/solve/text", headers=_auth(token), json={"text": "求 lim sinx/x"})
    assert r.status_code == 200
    d = r.json()
    assert d["ai_used"] is True and d["answer"] == "答案为 1"
    assert d["exam_points"][0]["section_id"] == "ch1-s6"

    # 3) 问答（AI 路径）
    r = client.post("/api/ai/ask", headers=_auth(token), json={"question": "等价无穷小怎么用"})
    assert r.status_code == 200
    assert r.json()["ai_used"] is True and "AI 的回答" in r.json()["answer"]

    # 4) 复习计划
    r = client.post("/api/plans", headers=_auth(token), json={"focus": "极限", "section_ids": ["ch1-s6"]})
    assert r.status_code == 200
    assert r.json()["ai_used"] is True and "复习计划" in r.json()["content"]

    # 5) 速成课视频脚本（仅创作者/管理员可用）
    from app.db import connect

    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 1 WHERE username = 'aipath'")
        conn.commit()
    r = client.post("/api/lectures/g01/script", headers=_auth(token), json={"mode": "video"})
    assert r.status_code == 200
    assert r.json()["ai_used"] is True and "视频分镜" in r.json()["content"]


def test_ask_with_selection_context_and_history(client, monkeypatch):
    token, _ = _register(client, "askcontext")
    _save_key(client, token)
    captured = {}

    def fake_chat(cfg, messages, **kwargs):
        captured["messages"] = messages
        return "针对选中内容的回答"

    monkeypatch.setattr("app.llm.call_chat", fake_chat)
    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={
            "question": "为什么这里可以用等价无穷小？",
            "selected_text": "当 x→0 时，sin x ~ x",
            "page_context": "讲义 · 第一讲：极限与连续（一）",
            "history": [
                {"role": "user", "content": "上一问"},
                {"role": "assistant", "content": "上一答"},
            ],
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_used"] is True and d["answer"] == "针对选中内容的回答"
    msgs = captured["messages"]
    assert msgs[0]["role"] == "system"
    assert any("选中的内容" in str(m.get("content", "")) for m in msgs)
    assert "为什么这里可以用等价无穷小" in msgs[-1]["content"]
    assert "讲义 · 第一讲" in msgs[-1]["content"]
    assert any(m.get("role") == "user" and m.get("content") == "上一问" for m in msgs)


def test_video_script_creator_only(client):
    token, _ = _register(client, "regular_video_user")
    from app.db import connect

    with connect() as conn:
        conn.execute("UPDATE users SET is_admin = 0 WHERE username = 'regular_video_user'")
        conn.commit()
    # 普通用户：AI 讲解本讲可用
    r = client.post("/api/lectures/g01/script", headers=_auth(token), json={"mode": "explain"})
    assert r.status_code == 200
    # 视频分镜脚本只给创作者（管理员）
    r = client.post("/api/lectures/g01/script", headers=_auth(token), json={"mode": "video"})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "creator_only"


def test_solve_image_with_vision_model(client, monkeypatch):
    token, _ = _register(client, "visionuser")
    _save_key(client, token)

    def fake_vision(cfg, data_url, prompt, **kwargs):
        assert data_url.startswith("data:image/")
        return "求 $\\lim_{x\\to 0}\\frac{\\sin x}{x}$"

    def fake_chat(cfg, messages, **kwargs):
        return json.dumps(
            {
                "recognized_text": "求极限",
                "exam_points": [{"section_id": "ch1-s6"}],
                "approach": ["用两个重要极限"],
                "answer": "1",
                "key_points": [],
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr("app.llm.call_vision", fake_vision)
    monkeypatch.setattr("app.llm.call_chat", fake_chat)

    r = client.post(
        "/api/solve/image",
        headers=_auth(token),
        files={"file": ("q.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_used"] is True
    assert "sin x" in d["recognized_text"] or "sin" in d["recognized_text"]
    assert d["answer"] == "1"


def test_local_setup_import(client):
    token, _ = _register(client, "localuser")
    LOCAL_SETUP_PATH.write_text(
        json.dumps(
            {
                "provider": "dsh",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "vision_model": "",
                "api_key": "sk-local-setup-key",
            }
        ),
        encoding="utf-8",
    )
    r = client.get("/api/account/local-setup", headers=_auth(token))
    assert r.status_code == 200 and r.json()["found"] is True
    r = client.post("/api/account/key/import-local", headers=_auth(token))
    assert r.status_code == 200 and r.json()["ok"] is True
    assert not LOCAL_SETUP_PATH.exists()
