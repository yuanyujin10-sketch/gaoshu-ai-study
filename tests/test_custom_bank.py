"""自定义题库与知识点标签的 API 冒烟测试。"""
import uuid

import pymupdf


def _register(client, username):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "测试设备",
        "recovery_question": "你小学叫什么？",
        "recovery_answer": "小明",
    }
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _sample_pdf() -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)
    lines = [
        "高等数学练习题",
        "1. 求极限 lim x->0 sin x / x",
        "2. 设 f(x)=x^2+1，求 f'(x)",
        "3. 计算不定积分 ∫ x^2 dx",
        "参考答案",
        "1. 1",
        "2. 2x",
        "3. x^3/3 + C",
    ]
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontname="china-s", fontsize=14)
        y += 35
    data = pdf.tobytes()
    pdf.close()
    return data


def test_tag_catalog_covers_all_sections():
    from app import kb, tagging

    valid = {s["id"] for ch in kb.load_kb()["chapters"] for s in ch["sections"]}
    covered = {sid for t in tagging.list_tags() for sid in t.get("section_ids") or []}
    assert covered == valid
    assert len(tagging.list_tags()) >= 60


def test_private_use_punctuation_normalization():
    from app import custom_bank

    cleaned = custom_bank._clean_text("1\uf02e 当x→0时")
    assert cleaned == "1. 当x→0时"
    assert custom_bank._question_start(cleaned)


def test_formula_overhang_is_included_in_question_top():
    from app import custom_bank

    assert custom_bank._math_continuation_line("sin 2")
    assert custom_bank._math_continuation_line("n^2+√n")
    lines = [
        {"text": "1. 设函数", "x0": 0, "y0": 100, "y1": 120},
        {"text": "(A) 0  (B) 1", "x0": 0, "y0": 130, "y1": 150},
        {"text": "n^2+√n", "x0": 0, "y0": 160, "y1": 180},
        {"text": "2. 设函数", "x0": 0, "y0": 200, "y1": 220},
    ]
    assert custom_bank._effective_question_top(lines, 3, 0) <= 160


def test_non_question_instructions_are_filtered():
    from app import custom_bank

    assert custom_bank._looks_non_question("1.本试卷适用于24级文科统招班各专业学生使用。", "试卷适用范围说明")
    assert custom_bank._looks_non_question("考试采用闭卷形式。", "考试形式与题型说明")
    assert not custom_bank._looks_non_question("当 x→0 时，下列各项中正确的是（ ）。", "等价无穷小判断")


def test_custom_upload_and_tags(client):
    token = _register(client, "custombank" + str(int(uuid.uuid4().int))[:8])
    headers = _auth(token)
    r = client.post(
        "/api/custom-bank/upload",
        headers=headers,
        files={"file": ("my-questions.pdf", _sample_pdf(), "application/pdf")},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["cards"] == 3
    source_id = data["source"]["id"]

    listed = client.get("/api/bank/cards", headers=headers, params={"source": "自定义"}).json()
    assert listed["total"] == 3
    card = listed["items"][0]
    assert card["custom"] is True
    assert card["tags"]
    assert card["section_id"]

    detail = client.get("/api/bank/cards/" + card["id"], headers=headers)
    assert detail.status_code == 200
    assert detail.json()["custom"] is True

    crop = client.get("/api/bank/crop", headers=headers, params={"card_id": card["id"]})
    assert crop.status_code == 200
    assert crop.headers["content-type"].startswith("image/")

    pool = client.get("/api/bank/pool", headers=headers, params={"source": "自定义"}).json()
    assert pool["total"] == 3

    quiz = client.get("/api/bank/quiz/" + card["id"], headers=headers)
    assert quiz.status_code == 200
    assert quiz.json()["mode"] == "image_full"

    sources = client.get("/api/custom-bank/sources", headers=headers).json()
    assert any(s["id"] == source_id and s["status"] == "done" and s["has_original"] for s in sources["items"])
    assert card["page_y0"] is not None and card["page_y1"] is not None
    page = client.get(f"/api/custom-bank/sources/{source_id}/page/1", headers=headers)
    assert page.status_code == 200, page.text
    assert page.headers["content-type"].startswith("image/")

    deleted = client.delete(f"/api/custom-bank/sources/{source_id}", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/bank/cards", headers=headers, params={"source": "自定义"}).json()["total"] == 0


def test_tag_filter_on_global_cards(client):
    token = _register(client, "tagfilter" + str(int(uuid.uuid4().int))[:8])
    headers = _auth(token)
    tags = client.get("/api/bank/tags", headers=headers).json()["items"]
    assert any(t["id"] == "equivalent-infinitesimal" for t in tags)
    r = client.get(
        "/api/bank/cards",
        headers=headers,
        params={"tag": "equivalent-infinitesimal", "limit": 5},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["items"]
    assert all("equivalent-infinitesimal" in {t["id"] for t in c["tags"]} for c in data["items"])
