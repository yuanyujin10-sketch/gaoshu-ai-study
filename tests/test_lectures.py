"""速成课：只按整讲标题过滤，并兼容尚未重建的旧缓存。"""
import json
from copy import deepcopy

import pytest

from app import bank, config, kb


def test_only_exact_non_teaching_titles_are_skipped():
    lectures = kb._parse_lectures([
        "## g03 · 结课前的综合复习", "### 极限", "正文",
        "## g20 · 课程通知", "### 课程通知", "通知正文",
        "## g12 · 定积分结课练习", "### 定积分", "正文",
        "## g21 · 结课", "### 结课", "结束语",
    ])
    assert [lec["id"] for lec in lectures] == ["g03", "g12"]
    assert [lec["sections"][-1]["line_end"] for lec in lectures] == [3, 9]


@pytest.fixture
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "KB_PATH", tmp_path / "kb.json")
    monkeypatch.setattr(config, "CHUNKS_PATH", tmp_path / "kb_chunks.json")
    monkeypatch.setattr(bank, "BANK_PATH", tmp_path / "question_bank.json")
    kb.reset_cache()
    bank.reset_cache()
    yield
    kb.reset_cache()
    bank.reset_cache()


@pytest.mark.parametrize("stale", ["both", "kb", "chunks"])
def test_legacy_lecture_caches(isolated_cache, stale):
    catalog, chunks, questions = kb.load_kb(), kb.load_chunks(), bank.load_bank()
    assert len(catalog["lectures"]) == 10
    assert sum(c["source"] == "速成课" for c in chunks) == 137
    assert questions["stats"]["topics_total"] == 137 and questions["stats"]["topics_mapped"] == 135
    questions["cards"][0].update(coord="人工校正坐标", custom_note="人工备注")

    # 在真实资料生成的副本中恢复旧版两条记录，模拟仅部分缓存已更新的启动。
    old_kb, old_chunks, old_bank = deepcopy((catalog, chunks, questions))
    for index, lid, title in ((2, "g03", "课程通知"), (11, "g12", "结课")):
        old_kb["lectures"].insert(index, {
            "id": lid, "title": title, "chapter_ids": [], "section_count": 1,
            "sections": [{"title": title, "time": ""}],
        })
        old_chunks.append({
            "source": "速成课", "file": kb.LECTURE_FILE, "lecture_id": lid,
            "heading": f"{title} / {title}", "text": title,
        })
        old_bank["topic_sections"][f"{lid}|0"] = ["ch2-s4"]
        old_bank["topics_by_section"]["ch2-s4"].append({
            "lecture_id": lid, "lecture_title": title, "topic_index": 0, "title": title,
        })
    old_kb["stats"].update(lectures=12, lecture_topics=139)
    old_bank["stats"].update(topics_total=139, topics_mapped=137)
    if stale != "chunks":
        config.KB_PATH.write_text(json.dumps(old_kb, ensure_ascii=False), encoding="utf-8")
    if stale != "kb":
        config.CHUNKS_PATH.write_text(json.dumps(old_chunks, ensure_ascii=False), encoding="utf-8")
    bank.BANK_PATH.write_text(json.dumps(old_bank, ensure_ascii=False), encoding="utf-8")

    # 即使先走检索，也不能拿到旧讲；正反向引用和统计应恢复，人工坐标不能丢。
    kb.reset_cache()
    bank.reset_cache()
    assert kb.load_chunks() == chunks
    assert kb.load_kb() == catalog
    assert bank.load_bank() == questions
