"""题库：题卡列表/详情/检索/知识点映射、原书页图、AI 题库上下文。"""
import json
import uuid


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
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_bank_stats_cards_search_topic(client):
    token, _ = _register(client, "bankuser1")
    r = client.get("/api/bank/stats", headers=_auth(token))
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["total_cards"] == 624
    assert s["textbook_examples"] == 308 and s["exercises"] == 316
    assert s["cards_incomplete_text"] == 587 and s["cards_text_ok"] == 37
    assert s["cards_with_page"] == 624 and s["cards_with_coord"] == 624
    assert s["unique_coords"] == 624
    assert s["topics_mapped"] >= 130

    r = client.get("/api/bank/cards", headers=_auth(token), params={"section_id": "ch1-s1", "limit": 50})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] > 0 and all(c["section_id"] == "ch1-s1" for c in data["items"])
    card_id = data["items"][0]["id"]
    r = client.get(f"/api/bank/cards/{card_id}", headers=_auth(token))
    assert r.status_code == 200 and r.json()["id"] == card_id
    r = client.get("/api/bank/cards/tb-0001", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["coord"] == "1-1-例1"
    r = client.get("/api/bank/cards/ex-0206", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["coord"] == "5-1-第5题"
    # 引用插图的题卡（text_ok 的漏网之鱼）也按扫描失败处理，展示截图
    r = client.get("/api/bank/cards/tb-0005", headers=_auth(token))
    assert r.status_code == 200 and r.json()["incomplete"] is True

    r = client.get("/api/bank/cards", headers=_auth(token), params={"q": "洛必达法则 求极限", "limit": 5})
    assert r.status_code == 200, r.text
    assert r.json()["total"] > 0
    # 完整题号搜索：精确题卡排最前
    r = client.get("/api/bank/cards", headers=_auth(token), params={"q": "习题5-1 第5题", "limit": 5})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["number"] == "习题5-1 第5题"

    r = client.get("/api/bank/topic", headers=_auth(token), params={"lecture_id": "g01", "topic_index": 0})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cards"] and d["total"] > 0

    assert client.get("/api/bank/stats").status_code == 401


def test_bank_filters_support_multi_select(client):
    token, _ = _register(client, "bankmulti1")
    headers = _auth(token)
    ch1 = client.get("/api/bank/cards", headers=headers, params={"chapter_id": "ch1", "limit": 50}).json()
    ch2 = client.get("/api/bank/cards", headers=headers, params={"chapter_id": "ch2", "limit": 50}).json()
    both = client.get(
        "/api/bank/cards", headers=headers, params={"chapter_id": "ch1,ch2", "limit": 50}
    ).json()
    assert both["total"] == ch1["total"] + ch2["total"]
    assert {c["chapter_id"] for c in both["items"]} <= {"ch1", "ch2"}
    sources = client.get(
        "/api/bank/cards",
        headers=headers,
        params={"source": "教材例题,课后习题", "limit": 50},
    ).json()
    assert sources["total"] == 624
    assert {c["source"] for c in sources["items"]} <= {"教材例题", "课后习题"}


def test_quiz_pool_and_question_split(client):
    token, _ = _register(client, "quizuser1")
    r = client.get("/api/bank/pool", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 624
    r = client.get(
        "/api/bank/pool", headers=_auth(token), params={"chapter_id": "ch1", "source": "教材例题"}
    )
    assert r.status_code == 200 and r.json()["total"] > 0
    r = client.get(
        "/api/bank/pool", headers=_auth(token), params={"source": "教材例题,课后习题"}
    )
    assert r.status_code == 200 and r.json()["total"] == 624
    # 多章节 / 多小节合并范围：跨章选取也能一起抽
    r = client.get(
        "/api/bank/pool",
        headers=_auth(token),
        params=[("section_ids", "ch1-s1"), ("section_ids", "ch2-s1")],
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items and {x["section_id"] for x in items} <= {"ch1-s1", "ch2-s1"}
    assert {"ch1-s1", "ch2-s1"} <= {x["section_id"] for x in items}
    # 干净文字题卡：文本模式
    r = client.get("/api/bank/quiz/tb-0001", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "text"
    # 截图题卡：能拆分就拆分，拆分不了回退完整题卡
    r = client.get("/api/bank/quiz/ex-0206", headers=_auth(token))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] in ("image_split", "image_full")
    if data["mode"] == "image_split":
        r = client.get(
            "/api/bank/quiz-image", headers=_auth(token), params={"card_id": "ex-0206", "part": "question"}
        )
        assert r.status_code == 200, r.text
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    r = client.get(
        "/api/bank/quiz-image", headers=_auth(token), params={"card_id": "ex-0206", "part": "answer"}
    )
    assert r.status_code == 200, r.text
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_bank_single_question_crop(client):
    token, _ = _register(client, "bankcrop1")
    r = client.get("/api/bank/crop", headers=_auth(token), params={"card_id": "tb-0012"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("image/png")
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert r.headers.get("x-crop-pages")
    # 教材例题 tb-0001 是文字完整题卡，没有单题截图
    r = client.get("/api/bank/crop", headers=_auth(token), params={"card_id": "tb-0001"})
    assert r.status_code == 404


def test_bank_page_image_and_ai_context(client, monkeypatch):
    token, _ = _register(client, "bankuser2")
    r = client.put(
        "/api/account/key",
        headers=_auth(token),
        json={
            "provider": "custom",
            "base_url": "https://example.com/v1",
            "model": "mock-model",
            "api_key": "sk-mock-key-1234567890",
        },
    )
    assert r.status_code == 200, r.text

    r = client.get("/api/bank/cards", headers=_auth(token), params={"limit": 50})
    items = r.json()["items"]
    incomplete = next(c for c in items if c.get("incomplete") and c.get("pdf_page"))
    r = client.get("/api/bank/page", headers=_auth(token), params={"card_id": incomplete["id"]})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("image/png")
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"

    captured = {}

    def fake_chat(cfg, messages, **kwargs):
        captured["messages"] = messages
        return "讲解如下（参考题库）。"

    monkeypatch.setattr("app.llm.call_chat", fake_chat)
    r = client.post(
        "/api/ai/ask",
        headers=_auth(token),
        json={"question": "映射与函数里关于函数定义的例题怎么理解？"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ai_used"] is True
    prompt = "".join(str(m.get("content", "")) for m in captured["messages"])
    assert "题库" in prompt and "教材例题" in prompt
    srcs = r.json()["sources"]
    assert any(s["source"] == "题库" for s in srcs)
