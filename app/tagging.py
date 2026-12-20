"""知识点标签体系：给任意高数题目打标签、按标签过滤，并可调用 AI 批量分类。"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import kb, llm

CATALOG_PATH = Path(__file__).with_name("tag_catalog.json")
UNCATEGORIZED = {"id": "uncategorized", "name": "未分类", "section_ids": [], "keywords": [], "desc": "暂未分出考点"}


def _load_catalog() -> tuple[list[dict], dict[str, dict], dict[str, list[dict]]]:
    try:
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        tags = [t for t in (raw.get("tags") or []) if isinstance(t, dict) and t.get("id") and t.get("name")]
    except (OSError, ValueError):
        tags = []
    by_id = {str(t["id"]): t for t in tags}
    by_section: dict[str, list[dict]] = {}
    for t in tags:
        for sid in t.get("section_ids") or []:
            by_section.setdefault(str(sid), []).append(t)
    return tags, by_id, by_section


TAGS, TAG_BY_ID, TAGS_BY_SECTION = _load_catalog()


def list_tags() -> list[dict]:
    return [dict(t) for t in TAGS]


def _tag_brief(tag: dict) -> dict:
    return {"id": tag["id"], "name": tag["name"]}


def section_fallback_tag(section_id: str) -> dict | None:
    found = kb.find_section(section_id)
    if not found:
        return None
    name = re.sub(r"^第[一二三四五六七八九十]+节\s*", "", found["section"]["title"]).strip()
    return {"id": f"sec-{section_id}", "name": name or section_id, "section_ids": [section_id], "keywords": [], "desc": ""}


@lru_cache(maxsize=4096)
def _classify_cached(text: str, section_id: str) -> tuple[str, ...]:
    raw = (text or "").lower()
    text_l = raw
    text_ns = re.sub(r"\s+", "", raw)
    scored: list[tuple[float, int, dict]] = []
    for idx, tag in enumerate(TAGS):
        score = 0.0
        in_section = section_id and section_id in (tag.get("section_ids") or [])
        if in_section:
            score += 1.0
        name = re.sub(r"\s+", "", str(tag.get("name") or "").lower())
        if name and name in text_ns:
            score += 2.0
        for kw in (tag.get("keywords") or []):
            kw = re.sub(r"\s+", "", str(kw or "").strip().lower())
            if not kw:
                continue
            if "定积分" in kw:
                # “不定积分”里也包含“定积分”，这里避开这种误命中
                if not re.search(r"(?<!不)" + re.escape(kw), text_ns):
                    continue
            elif kw not in text_l and kw not in text_ns:
                continue
            score += 3.0
        if score > 0:
            scored.append((score, -idx, tag))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    ids: list[str] = []
    for _score, _neg_idx, tag in scored[:3]:
        if tag["id"] not in ids:
            ids.append(tag["id"])
    if not ids:
        if section_id:
            for tag in TAGS_BY_SECTION.get(section_id, [])[:2]:
                if tag["id"] not in ids:
                    ids.append(tag["id"])
        if not ids:
            fallback = section_fallback_tag(section_id) if section_id else None
            ids.append((fallback or UNCATEGORIZED)["id"])
    return tuple(ids)


def tag_ids_for_card(card: dict) -> list[str]:
    """题卡已存 tags 时直接返回；否则按题干+解析本地匹配标签。"""
    existing = card.get("tags")
    if isinstance(existing, list) and existing:
        out = []
        for t in existing:
            if isinstance(t, dict) and t.get("id"):
                out.append(str(t["id"]))
            elif isinstance(t, str):
                out.append(t)
        if out:
            return out[:4]
    text = ((card.get("stem") or "") + "\n" + (card.get("solution") or ""))[:5000]
    return list(_classify_cached(text, str(card.get("section_id") or "")))[:4]


def tags_for_card(card: dict) -> list[dict]:
    out = []
    for tid in tag_ids_for_card(card):
        tag = TAG_BY_ID.get(tid)
        if tag:
            out.append(_tag_brief(tag))
        elif tid == UNCATEGORIZED["id"]:
            out.append({"id": tid, "name": UNCATEGORIZED["name"]})
        elif tid.startswith("sec-"):
            sid = tid[4:]
            fallback = section_fallback_tag(sid)
            if fallback:
                out.append({"id": fallback["id"], "name": fallback["name"]})
    if not out:
        out.append({"id": UNCATEGORIZED["id"], "name": UNCATEGORIZED["name"]})
    return out


def tag_matches(card: dict, tag_id: str) -> bool:
    return str(tag_id) in set(tag_ids_for_card(card))


def is_known_tag(tag_id: str) -> bool:
    return tag_id in TAG_BY_ID


def normalize_ai_tags(tag_ids: list[str], section_id: str) -> list[dict]:
    """校验 AI 返回的标签；无效时回退本地分类。"""
    ids = []
    name_to_id = {str(tag.get("name")): tag["id"] for tag in TAGS}
    for tid in tag_ids or []:
        tid = str(tid or "").strip()
        tid = name_to_id.get(tid, tid)
        if tid in TAG_BY_ID and tid not in ids:
            ids.append(tid)
    if ids:
        return [{"id": tid, "name": TAG_BY_ID[tid]["name"]} for tid in ids[:4]]
    fallback = _classify_cached("", section_id) if section_id else ()
    return [{"id": tid, "name": TAG_BY_ID[tid]["name"]} for tid in fallback if tid in TAG_BY_ID] or [
        {"id": UNCATEGORIZED["id"], "name": UNCATEGORIZED["name"]}
    ]


def local_section(text: str) -> str:
    t = (text or "").lower()
    # 公式/符号题先按强特征走；这些规则只用于没有 Key 或 AI 失败时的兜底
    if re.search(r"微分方程|通解|特解|y\s*['′]", t):
        return "ch7-s1"
    if re.search(r"反常积分", t):
        return "ch5-s4"
    if re.search(r"(?<!不)定积分|变上限|积分上限", t):
        return "ch5-s2"
    if re.search(r"∫|不定积分|原函数", t):
        return "ch4-s1"
    if re.search(r"等价无穷小", t):
        return "ch1-s7"
    if re.search(r"洛必达", t):
        return "ch3-s2"
    if re.search(r"sin\s*x\s*/\s*x|sinx\s*/\s*x", t):
        return "ch1-s6"
    if re.search(r"间断|连续", t):
        return "ch1-s8"
    if re.search(r"隐函数|参数方程", t):
        return "ch2-s4"
    if re.search(r"导数|求导|f\s*['′]|dy\s*/\s*dx", t):
        return "ch2-s2"
    if re.search(r"lim\b|极限|趋于|x\s*→|x\s*->", t):
        return "ch1-s3"
    if re.search(r"无穷小|无穷大", t):
        return "ch1-s4"
    try:
        top = kb.top_sections(text[:5000], 1)
    except Exception:  # noqa: BLE001
        top = []
    return str(top[0]["section_id"]) if top else ""


def compact_catalog() -> str:
    return _compact_catalog()


def _compact_catalog() -> str:
    lines = []
    for t in TAGS:
        lines.append(
            f"{t['id']} | {t['name']} | {'、'.join(t.get('section_ids') or [])} | "
            f"{'、'.join(str(x) for x in (t.get('keywords') or [])[:6])}"
        )
    return "\n".join(lines)


def ai_classify(cfg: dict, items: list[dict]) -> dict[int, dict]:
    """批量让 AI 从目录里选考点和标签；返回 {index: {section_id, tags}}。失败返回空。"""
    if not cfg or not items:
        return {}
    data = kb.load_kb()
    sections = [f"{s['id']} {s['title']}" for ch in data["chapters"] for s in ch["sections"]]
    card_lines = []
    for it in items:
        card_lines.append(f'[{it["index"]}] {(it.get("text") or "")[:700]}')
    prompt = (
        "下面是我们题库的考点小节和知识点标签目录。请给每道题判断最合适的 section_id（必须来自小节清单）"
        "和 2-4 个标签（必须来自标签目录），并给出一个不超过 20 字的题目主题。\n\n"
        "输出 JSON：{\"items\":[{\"index\":1,\"section_id\":\"ch1-s7\",\"tag_ids\":[\"equivalent-infinitesimal\"],\"title\":\"...\"}]}\n"
        "不要输出 JSON 以外的内容。\n\n"
        "【小节】\n" + "\n".join(sections) + "\n\n"
        "【标签目录】\n" + _compact_catalog() + "\n\n"
        "【题目】\n" + "\n".join(card_lines)
    )
    messages = [
        {"role": "system", "content": "你是高数教研员，负责题库知识点分类，只输出合法 JSON。"},
        {"role": "user", "content": prompt},
    ]
    try:
        answer = llm.call_chat(
            cfg,
            messages,
            temperature=0.1,
            timeout=150.0,
            response_format={"type": "json_object"},
        )
        obj = llm.parse_json_block(answer)
    except llm.LLMError:
        return {}
    if not isinstance(obj, dict):
        return {}
    out: dict[int, dict] = {}
    for row in obj.get("items") or []:
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row.get("index"))
        except (TypeError, ValueError):
            continue
        sid = str(row.get("section_id") or "").strip()
        if not kb.find_section(sid):
            continue
        tag_ids = row.get("tag_ids") or row.get("tags") or []
        if not isinstance(tag_ids, list):
            tag_ids = []
        out[idx] = {
            "section_id": sid,
            "tags": normalize_ai_tags([str(x) for x in tag_ids], sid),
            "title": str(row.get("title") or "").strip()[:40],
        }
    return out
