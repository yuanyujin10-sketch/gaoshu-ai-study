"""模拟卷生成：按考点/考试时长/题型从原题库拼装试卷，输出含参考答案的 PDF。"""
from __future__ import annotations

import io
import json
import random
import re
import uuid
from collections import Counter, defaultdict
from pathlib import Path

from . import bank, config, crops, custom_bank, kb, mistakes, tagging
from .db import connect
from .utils import now_iso

PDF_DIR = config.DATA_DIR / "mock_exams"

TYPE_ORDER = ["choice", "fill", "judge", "big"]
TYPE_LABELS = {"choice": "选择题", "fill": "填空题", "judge": "判断题", "big": "大题"}
# 预估每题用时（分钟）；用于让题量尽量贴近考试时长
TYPE_MINUTES = {"choice": 3, "fill": 4, "judge": 2, "big": 10}
TYPE_NUMERALS = ["一", "二", "三", "四", "五"]
PRIORITY_WEIGHTS = {"P0": 5, "P1": 3, "P2": 2, "P3": 1}
WEIGHT_LEVELS = {5: "P0", 3: "P1", 2: "P2", 1: "P3"}
LEVEL_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
# 用户定义的“每道题覆盖等级”评分权重：P0 50 分、P1 30 分、P2 10 分，P3 5 分
LEVEL_SCORES = {"P0": 50, "P1": 30, "P2": 10, "P3": 5}


class MockExamError(RuntimeError):
    pass


def parse_plan_priorities(content: str) -> dict[str, int]:
    """从 AI 复习计划里解析 P0/P1/P2/P3 与章节考点，返回 section_id -> 权重。"""
    weights: dict[str, int] = {}
    for line in (content or "").splitlines():
        m = re.search(r"\bP([0-3])\b", line, flags=re.IGNORECASE)
        if not m:
            continue
        weight = PRIORITY_WEIGHTS.get("P" + m.group(1), 1)
        # 表格行：优先取“考点”所在单元格里的 section_id，避免把理由里提到的其他考点也算进来
        sids: list[str] = []
        if "|" in line:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            for cell in cells:
                if re.search(r"\bP[0-3]\b", cell, flags=re.IGNORECASE):
                    continue
                found = re.findall(r"ch\d+-s\d+", cell, flags=re.IGNORECASE)
                if found:
                    sids = found
                    break
        if not sids:
            sids = re.findall(r"ch\d+-s\d+", line, flags=re.IGNORECASE)
        for sid in sids:
            sid = sid.lower()
            if kb.find_section(sid):
                weights[sid] = max(weights.get(sid, 0), weight)
    return weights


def _lecture_priority() -> dict:
    """没有 AI 复习计划时，用速成课里每个考点覆盖的要点数量作为权重。"""
    try:
        topics = bank.load_bank().get("topics_by_section") or {}
    except Exception:  # noqa: BLE001
        topics = {}
    weights: dict[str, int] = {}
    for sid, items in topics.items():
        if not items or not kb.find_section(sid):
            continue
        weights[sid] = max(1, min(5, len(items)))
    if not weights:
        data = kb.load_kb()
        for ch in data["chapters"]:
            for sec in ch["sections"]:
                weights[sec["id"]] = 1
        return {
            "source": "all",
            "label": "全部考点",
            "plan_id": None,
            "weights": weights,
            "sections": list(weights.keys()),
            "levels": {},
        }
    sections = sorted(weights, key=lambda sid: (-weights[sid], sid))
    return {
        "source": "lecture",
        "label": "速成课考点",
        "plan_id": None,
        "weights": weights,
        "sections": sections,
        "levels": {},
    }


def load_priority(user_id: int) -> dict:
    """优先用最近一份 AI 生成的复习计划（P0/P1 等级）；没有就回退速成课考点。"""
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT id, content, section_ids FROM study_plans "
                "WHERE user_id = ? AND ai_used = 1 ORDER BY id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
    except Exception:  # noqa: BLE001
        row = None
    if row:
        weights = parse_plan_priorities(row["content"] or "")
        if weights:
            sections: list[str] = []
            try:
                stored = json.loads(row["section_ids"] or "[]")
            except (TypeError, ValueError):
                stored = []
            if isinstance(stored, list):
                for sid in stored:
                    if isinstance(sid, str) and kb.find_section(sid) and sid not in sections:
                        sections.append(sid)
            for sid in weights:
                if sid not in sections:
                    sections.append(sid)
            levels: dict[str, int] = {}
            for weight in weights.values():
                level = WEIGHT_LEVELS.get(weight)
                if level:
                    levels[level] = levels.get(level, 0) + 1
            return {
                "source": "plan",
                "label": "最近 AI 复习计划",
                "plan_id": row["id"],
                "weights": weights,
                "sections": sections,
                "levels": levels,
            }
    return _lecture_priority()


def classify_card(card: dict) -> str:
    """题库没有独立题型字段，这里按题干文字做保守的启发式分类；其余归为大题。"""
    text = ((card.get("stem") or "") + "\n" + (card.get("solution") or "")).strip()
    # 选择题：出现 (A)/(B) 或行首 A. / A、 等选项标记
    if (
        re.search(r"[（(]\s*[A-D]\s*[）)]", text)
        or re.search(r"(?m)^\s*[A-D][\.、．]\s*", text)
        or re.search(r"(?m)^\s*[A-D]\s+\S", text)
    ):
        return "choice"
    if "判断" in text or re.search(r"[（(]\s*[√×对错]\s*[）)]", text):
        return "judge"
    if "填空" in text or "____" in text or "______" in text or "＿＿" in text:
        return "fill"
    return "big"


def _material_sections(user_id: int) -> list[str]:
    """最近资料报告里识别出的考点，按重要度/出现次数排序。"""
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT analysis_json FROM materials WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                (user_id,),
            ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    scores: dict[str, float] = {}
    for row in rows:
        try:
            result = json.loads(row["analysis_json"] or "{}")
        except ValueError:
            continue
        if not isinstance(result, dict):
            continue
        analysis = result.get("analysis")
        if not isinstance(analysis, dict):
            analysis = result if isinstance(result.get("exam_points"), list) else {}
        for ep in (analysis.get("exam_points") or []):
            if not isinstance(ep, dict):
                continue
            sid = str(ep.get("section_id") or "").strip()
            if not sid or not kb.find_section(sid):
                continue
            try:
                imp = int(ep.get("importance") or 3)
            except (TypeError, ValueError):
                imp = 3
            scores[sid] = scores.get(sid, 0) + max(1, min(5, imp))
    return sorted(scores, key=lambda sid: (-scores[sid], sid))


def resolve_scope(
    user_id: int,
    section_ids: list[str],
    include_materials: bool,
    priority: dict | None = None,
) -> list[str]:
    """确定抽题范围：用户勾选 > 计划范围 > 资料报告 > 速成课覆盖范围 > 全部。"""
    priority = priority or load_priority(user_id)
    scope: list[str] = []
    for sid in section_ids or []:
        if kb.find_section(sid) and sid not in scope:
            scope.append(sid)
    materials = _material_sections(user_id) if include_materials else []
    if scope:
        # 用户明确勾选了考点：只在勾选范围内加资料报告，不自动扩张到计划其他章节
        for sid in materials:
            if sid not in scope:
                scope.append(sid)
        return scope
    if priority.get("source") in ("plan", "lecture"):
        scope = list(priority.get("sections") or [])
    elif materials:
        scope = list(materials)
    else:
        scope = list(priority.get("sections") or [])
    if include_materials:
        for sid in materials:
            if sid not in scope:
                scope.append(sid)
    if not scope:
        data = kb.load_kb()
        scope = [s["id"] for ch in data["chapters"] for s in ch["sections"]]
    return scope


def _candidate_cards(
    scope: list[str],
    source: str,
    user_id: int | None = None,
    custom_source_ids: list[int] | None = None,
    mistake_folder_ids: list[int] | None = None,
) -> list[dict]:
    cards = bank.load_bank()["cards"]
    scope_set = set(scope)
    out = []
    for c in cards:
        if c.get("section_id") not in scope_set:
            continue
        if source and c.get("source") != source:
            continue
        cid = c["id"]
        # 模拟卷只用扫描题卡（有明确题目/解析拆分）；题图缺失时在选取阶段按需生成
        if not c.get("incomplete") or not c.get("pdf_page"):
            continue
        c = dict(c)
        c["qtype"] = classify_card(c)
        out.append(c)
    if user_id and (not source or source == "自定义"):
        part_filter_active = bool(custom_source_ids or mistake_folder_ids)
        if not part_filter_active or custom_source_ids:
            custom_cards, _ = custom_bank.list_cards(
                user_id, limit=5000, offset=0,
                source_ids=custom_source_ids if custom_source_ids else None,
            )
            for c in custom_cards:
                if c.get("section_id") not in scope_set:
                    continue
                if not str(c.get("solution") or "").strip():
                    continue
                image = custom_bank.image_path(user_id, str(c["id"]) + ".png")
                if not image.exists():
                    continue
                c = dict(c)
                c["qtype"] = classify_card(c)
                c["_mock_question_image"] = str(image)
                out.append(c)
        if not part_filter_active or mistake_folder_ids:
            selected_ids = {str(c.get("id") or "") for c in out}
            for c in mistakes.list_cards_for_pool(user_id, mistake_folder_ids if mistake_folder_ids else None):
                if c.get("section_id") not in scope_set:
                    continue
                if not str(c.get("solution") or "").strip():
                    continue
                if str(c.get("reference_id") or "") in selected_ids:
                    continue
                path = mistakes.item_image_path(user_id, int(str(c["id"])[3:]))
                if not path or not path.exists():
                    continue
                c = dict(c)
                c["qtype"] = classify_card(c)
                c["_mock_question_image"] = str(path)
                out.append(c)
    return out


_MOCK_FONT_PATHS = [
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/system/fonts/NotoSansCJKsc-Regular.otf",
    "/system/fonts/NotoSansSC-Regular.otf",
    "/system/fonts/DroidSansFallbackFull.ttf",
    "/system/fonts/DroidSansFallback.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def _mock_font(size: int):
    from PIL import ImageFont

    for path in _MOCK_FONT_PATHS:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:  # noqa: BLE001
                pass
    return ImageFont.load_default()


def _render_answer_text_image(text: str, path: Path) -> bool:
    from PIL import Image, ImageDraw

    text = (text or "").strip()
    if not text:
        return False
    font = _mock_font(26)
    width = 1200
    margin = 34
    line_height = 40
    max_chars = max(10, (width - margin * 2) // 26)
    lines: list[str] = []
    for paragraph in text.splitlines() or [text]:
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue
        while len(paragraph) > max_chars:
            lines.append(paragraph[:max_chars])
            paragraph = paragraph[max_chars:]
        lines.append(paragraph)
    height = max(120, margin * 2 + line_height * len(lines))
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    y = margin
    for line in lines:
        if line:
            try:
                draw.text((margin, y), line, font=font, fill=(20, 20, 20))
            except Exception:  # noqa: BLE001
                pass
        y += line_height
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", optimize=True)
    return path.exists() and path.stat().st_size > 500


def _prepare_custom_mock_images(card: dict) -> bool:
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001
        return False
    cid = str(card.get("id") or "")
    if not cid:
        return False
    solution = str(card.get("solution") or "").strip()
    if not solution:
        return False
    qpath = crops.question_image_path(cid)
    apath = crops.answer_image_path(cid)
    try:
        qpath.parent.mkdir(parents=True, exist_ok=True)
        apath.parent.mkdir(parents=True, exist_ok=True)
        if not qpath.exists() or qpath.stat().st_size <= 1000:
            source = str(card.get("_mock_question_image") or "")
            if not source or not Path(source).is_file():
                return False
            with Image.open(source) as src:
                src.convert("RGB").save(qpath, format="PNG", optimize=True)
        if not apath.exists() or apath.stat().st_size <= 1000:
            if not _render_answer_text_image(solution, apath):
                return False
        with Image.open(qpath) as q:
            if q.size[1] < 20:
                return False
        with Image.open(apath) as a:
            if a.size[1] < 20:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _prepared(card: dict) -> bool:
    try:
        from PIL import Image

        if card.get("custom"):
            return _prepare_custom_mock_images(card)
        cid = card["id"]
        if not crops.has_crop(cid) and not crops.ensure_crop(card):
            return False
        if not crops.question_image(cid):
            return False
        qpath = crops.question_image_path(cid)
        with Image.open(qpath) as im:
            if im.size[1] < 60:
                return False
        if not crops.answer_image(cid):
            return False
        with Image.open(crops.answer_image_path(cid)) as im:
            ah = im.size[1]
            if ah < 20 or ah > 1500:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _level_for_weight(weight) -> str:
    try:
        w = float(weight or 0)
    except (TypeError, ValueError):
        return ""
    if w >= 5:
        return "P0"
    if w >= 3:
        return "P1"
    if w >= 2:
        return "P2"
    if w >= 1:
        return "P3"
    return ""


def _tag_priority_levels(priority: dict) -> dict[str, str]:
    """知识点标签 -> 该标签覆盖小节中的最高优先级等级。"""
    weights = priority.get("weights") or {}
    out: dict[str, str] = {}
    for tag in tagging.list_tags():
        vals = [weights[s] for s in (tag.get("section_ids") or []) if s in weights]
        if vals:
            level = _level_for_weight(max(vals))
            if level:
                out[str(tag["id"])] = level
    return out


def _attach_priority_scores(candidates: list[dict], priority: dict, tag_levels: dict[str, str]) -> None:
    """每道题按它包含的知识点卡（标签）的等级权重求和；没有标签时才退回小节等级。"""
    weights = priority.get("weights") or {}
    for c in candidates:
        tag_scores: dict[str, int] = {}
        levels: set[str] = set()
        for tid in tagging.tag_ids_for_card(c):
            level = tag_levels.get(tid)
            if level:
                tag_scores[tid] = LEVEL_SCORES.get(level, 0)
                levels.add(level)
        if not tag_scores:
            own = _level_for_weight(weights.get(c.get("section_id")))
            if own:
                levels.add(own)
                tag_scores["__section__"] = LEVEL_SCORES.get(own, 0)
        ordered = sorted(levels, key=lambda x: LEVEL_ORDER.get(x, 9))
        c["_tag_scores"] = tag_scores
        c["_priority_levels"] = ordered
        c["_priority_level_counts"] = {level: 1 for level in ordered}
        c["_priority_score"] = sum(LEVEL_SCORES.get(level, 0) for level in ordered)


def _ensure_chapter_coverage(selected: list[dict], candidates: list[dict], scope: list[str]) -> list[dict]:
    """在不破坏题型数量的前提下，尽量让每个有候选的章节至少有一题。"""
    if not selected:
        return selected
    selected_ids = {c["id"] for c in selected}
    chapter_counts = Counter(c["section_id"].split("-", 1)[0] for c in selected)
    scope_chapters: list[str] = []
    for sid in scope:
        ch = sid.split("-", 1)[0]
        if ch not in scope_chapters:
            scope_chapters.append(ch)
    for ch in scope_chapters:
        if chapter_counts.get(ch, 0):
            continue
        options = [
            c for c in candidates
            if c["section_id"].split("-", 1)[0] == ch and c["id"] not in selected_ids
        ]
        options.sort(key=lambda c: -float(c.get("_priority_score") or 0))
        for opt in options:
            if not _prepared(opt):
                continue
            # 只替换“同题型、且原章节还有多余题”的题，保证题型数量不变、题型时长不变
            repls = [
                i for i, c in enumerate(selected)
                if c["qtype"] == opt["qtype"]
                and chapter_counts.get(c["section_id"].split("-", 1)[0], 0) > 1
            ]
            if not repls:
                continue
            idx = min(
                repls,
                key=lambda i: (
                    float(selected[i].get("_priority_score") or 0),
                    selected[i]["section_id"],
                ),
            )
            old = selected[idx]
            old_ch = old["section_id"].split("-", 1)[0]
            selected[idx] = opt
            selected_ids.discard(old["id"])
            selected_ids.add(opt["id"])
            chapter_counts[old_ch] -= 1
            chapter_counts[ch] += 1
            break
    return selected


def _pick(
    candidates: list[dict],
    want: int,
    exclude: set[str],
    scope: list[str],
    qtype: str | None = None,
    weights: dict[str, int] | None = None,
    covered: set[str] | None = None,
    covered_chapters: set[str] | None = None,
    covered_tags: set[str] | None = None,
):
    """按“知识点卡”的加权分数做加权随机抽查；不是把最高分题固定全选。"""
    if want <= 0:
        return []
    bad: set[str] = set()
    picked: list[dict] = []
    while len(picked) < want:
        eligible = [
            c for c in candidates
            if c["id"] not in exclude and c["id"] not in bad
            and (not qtype or c["qtype"] == qtype)
        ]
        if not eligible:
            break
        weights = [max(1, int(c.get("_priority_score") or 0)) for c in eligible]
        selected = random.choices(eligible, weights=weights, k=1)[0]
        if not _prepared(selected):
            bad.add(selected["id"])
            continue
        picked.append(selected)
        exclude.add(selected["id"])
    return picked


def _normalize_counts(type_counts: dict | None) -> dict[str, int]:
    out = {k: 0 for k in TYPE_ORDER}
    for k, v in (type_counts or {}).items():
        if k not in out:
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            n = 0
        out[k] = max(0, min(80, n))
    return out


def _estimate(cards: list[dict]) -> int:
    return sum(TYPE_MINUTES.get(c["qtype"], 10) for c in cards)


def select_questions(
    user_id: int,
    minutes: int,
    section_ids: list[str],
    include_materials: bool,
    source: str,
    type_counts: dict,
    custom_source_ids: list[int] | None = None,
    mistake_folder_ids: list[int] | None = None,
) -> tuple[list[dict], list[str], list[str], dict]:
    priority = dict(load_priority(user_id))
    priority["level_scores"] = dict(LEVEL_SCORES)
    weights = priority.get("weights") or {}
    scope = resolve_scope(user_id, section_ids, include_materials, priority=priority)
    candidates = _candidate_cards(
        scope, source, user_id,
        custom_source_ids=custom_source_ids,
        mistake_folder_ids=mistake_folder_ids,
    )
    if not candidates:
        raise MockExamError("这个范围内没有可用的原题截图（需要题目和解析都完整的题卡），请换更大范围或来源。")
    _attach_priority_scores(candidates, priority, _tag_priority_levels(priority))

    warnings: list[str] = []
    counts = _normalize_counts(type_counts)
    requested_total = sum(counts.values())
    covered: set[str] = set()
    covered_chapters: set[str] = set()
    covered_tags: set[str] = set()
    if requested_total > 0:
        selected: list[dict] = []
        exclude: set[str] = set()
        for typ in TYPE_ORDER:
            want = counts[typ]
            if want <= 0:
                continue
            got = _pick(candidates, want, exclude, scope, typ, weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
            selected.extend(got)
            if len(got) < want:
                warnings.append(
                    f"题库里「{TYPE_LABELS[typ]}」原题不足：需要 {want} 道，实际找到 {len(got)} 道"
                )
        need = requested_total - len(selected)
        if need > 0:
            # 优先用大题补足题量；如果还不够再用任意可用题型
            fill = _pick(candidates, need, exclude, scope, "big", weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
            selected.extend(fill)
            need -= len(fill)
            if need > 0:
                selected.extend(
                    _pick(candidates, need, exclude, scope, None, weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
                )
            if fill:
                warnings.append(f"不足的 {len(fill)} 道题已用大题补足")
        if not selected:
            raise MockExamError("没有选出可用题目，请检查考点范围和题型数量。")
        minutes_est = _estimate(selected)
        # 题型数量是“指定题型”的约束，但考试时长也要贴近真实：题量不够时按优先级补题
        added_for_time = 0
        if minutes_est < minutes - max(8, minutes * 0.12):
            while minutes_est < minutes - 5:
                extra = _pick(candidates, 1, exclude, scope, "big", weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
                if not extra:
                    extra = _pick(candidates, 1, exclude, scope, None, weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
                if not extra:
                    break
                selected.extend(extra)
                minutes_est += TYPE_MINUTES.get(extra[0]["qtype"], 10)
                added_for_time += 1
            if added_for_time:
                warnings.append(
                    f"为贴近 {minutes} 分钟，额外补充了 {added_for_time} 道高等级考点原题（优先大题）"
                )
        if abs(minutes_est - minutes) > max(10, minutes * 0.25):
            warnings.append(f"按你指定的题型数量，预计用时约 {minutes_est} 分钟（目标 {minutes} 分钟）")
    else:
        # 自动：按考试时长和目标题量加权取题，再按预估总时长微调
        target_n = max(2, int(round(minutes / 9.0)))
        exclude = set()
        selected = _pick(candidates, target_n, exclude, scope, None, weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
        minutes_est = _estimate(selected)
        while selected and minutes_est > minutes + 5:
            # 超时优先删“还有同章备选”的低优先级题，尽量保留每章至少一题
            chapter_counts = Counter(x["section_id"].split("-", 1)[0] for x in selected)
            removable = [
                i for i, x in enumerate(selected)
                if chapter_counts[x["section_id"].split("-", 1)[0]] > 1
            ] or list(range(len(selected)))
            idx = min(
                removable,
                key=lambda i: (
                    float(selected[i].get("_priority_score") or 0),
                    -TYPE_MINUTES.get(selected[i]["qtype"], 10),
                ),
            )
            c = selected.pop(idx)
            exclude.discard(c["id"])
            minutes_est -= TYPE_MINUTES.get(c["qtype"], 10)
            covered = {x["section_id"] for x in selected}
            covered_chapters = {x["section_id"].split("-", 1)[0] for x in selected}
            covered_tags = {
                tid for x in selected for tid in (x.get("_tag_scores") or {}).keys()
            }
        while minutes_est < minutes - 5:
            extra = _pick(candidates, 1, exclude, scope, None, weights=weights, covered=covered, covered_chapters=covered_chapters, covered_tags=covered_tags)
            if not extra:
                break
            selected.extend(extra)
            minutes_est += TYPE_MINUTES.get(extra[0]["qtype"], 10)
        if not selected:
            raise MockExamError("没有选出可用题目，请换更大的考点范围。")
        if abs(minutes_est - minutes) > max(12, minutes * 0.3):
            warnings.append(f"题库原题的预计用时约 {minutes_est} 分钟，与目标 {minutes} 分钟有一定差距。")

    # 按分数选完后，尽量补齐还没出现的章节；只替换同题型，不改变题量和时长
    selected = _ensure_chapter_coverage(selected, candidates, scope)

    # 覆盖报告：章节是否铺开、P0/P1 高等级考点覆盖多少、哪些是当前来源没有原题
    selected_sections = {c["section_id"] for c in selected}
    candidate_sections = {c["section_id"] for c in candidates}
    scope_chapters = []
    for sid in scope:
        ch = sid.split("-", 1)[0]
        if ch not in scope_chapters:
            scope_chapters.append(ch)
    covered_chapters = {sid.split("-", 1)[0] for sid in selected_sections}
    high_priority = {
        sid for sid, w in weights.items()
        if priority.get("source") == "plan" and w >= 3 and sid in set(scope)
    }
    missing_high = sorted(high_priority - selected_sections)
    unavailable_high = sorted(sid for sid in high_priority if sid not in candidate_sections)

    def _prio_item(sid: str) -> dict:
        found = kb.find_section(sid)
        return {
            "section_id": sid,
            "title": found["section"]["title"] if found else sid,
            "level": WEIGHT_LEVELS.get(weights.get(sid, 1), ""),
        }

    if unavailable_high:
        names = "、".join(_prio_item(sid)["section_id"] for sid in unavailable_high[:6])
        warnings.append(
            f"当前原题来源缺少 {len(unavailable_high)} 个 P0/P1 考点的可用原题（{names}）；可把来源改为「全部」试试"
        )
    coverage = {
        "chapters_total": len(scope_chapters),
        "chapters_covered": len(covered_chapters & set(scope_chapters)),
        "sections_total": len(scope),
        "sections_covered": len(selected_sections & set(scope)),
        "high_priority_total": len(high_priority),
        "high_priority_covered": len(high_priority & selected_sections),
        "high_priority_missing": [_prio_item(sid) for sid in missing_high],
        "high_priority_unavailable": [_prio_item(sid) for sid in unavailable_high],
    }

    order = {t: i for i, t in enumerate(TYPE_ORDER)}
    scope_idx = {sid: i for i, sid in enumerate(scope)}
    # 同题型内综合加权分高的排前面（模态/PDF 里一眼能看出评分依据）
    selected.sort(
        key=lambda c: (
            order.get(c["qtype"], 9),
            -float(c.get("_priority_score") or 0),
            scope_idx.get(c["section_id"], 999),
            c["id"],
        )
    )
    return selected, warnings, scope, {
        "type_counts": counts,
        "requested_total": requested_total,
        "priority": priority,
        "coverage": coverage,
    }


def _image_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as im:
        return im.size


def _jpegs_to_pdf(pages: list[tuple[bytes, int, int]]) -> bytes:
    """A tiny image-only PDF writer (JPEG pages), used when PyMuPDF is unavailable."""
    page_w, page_h = 595, 842
    n = len(pages)
    objs: list[bytes] = [b""] * (3 * n + 3)
    kids: list[int] = []
    for i, (jpeg, w, h) in enumerate(pages):
        page_id = 3 + 3 * i
        content_id = page_id + 1
        image_id = page_id + 2
        kids.append(page_id)
        objs[image_id] = (
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg)} >>\nstream\n"
        ).encode("ascii") + jpeg + b"\nendstream"
        stream = f"q {page_w} 0 0 {page_h} 0 0 cm /Im0 Do Q\n".encode("ascii")
        objs[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
        )
        objs[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /XObject << /Im0 {image_id} 0 R >> "
            f"/ProcSet [/PDF /ImageC] >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = (
        "<< /Type /Pages /Kids ["
        + " ".join(f"{kid} 0 R" for kid in kids)
        + f"] /Count {n} >>"
    ).encode("ascii")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for i in range(1, len(objs)):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode("ascii") + objs[i] + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs)}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {len(objs)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")
    return bytes(out)


def _build_pdf_pillow(
    selected: list[dict],
    title: str,
    minutes: int,
    est: int,
    warnings: list[str],
    scope: list[str],
) -> bytes:
    """Android fallback: render each exam page with Pillow, then embed JPEG pages."""
    from PIL import Image, ImageDraw, ImageFont

    dpi = 110
    page_w = int(round(595 * dpi / 72))
    page_h = int(round(842 * dpi / 72))
    margin = int(round(36 * dpi / 72))
    content_w = page_w - 2 * margin
    bottom = page_h - margin
    font_paths = [
        "/system/fonts/NotoSansCJK-Regular.ttc",
        "/system/fonts/NotoSansCJKsc-Regular.otf",
        "/system/fonts/NotoSansSC-Regular.otf",
        "/system/fonts/DroidSansFallbackFull.ttf",
        "/system/fonts/DroidSansFallback.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]

    def font(size: int):
        for path in font_paths:
            if Path(path).exists():
                try:
                    return ImageFont.truetype(path, size)
                except Exception:  # noqa: BLE001
                    pass
        return ImageFont.load_default()

    title_font = font(30)
    heading_font = font(20)
    body_font = font(15)
    small_font = font(13)
    page = None
    draw = None
    y = 0
    pages: list[tuple[bytes, int, int]] = []

    def finish_page() -> None:
        nonlocal page, draw
        if page is None:
            return
        buf = io.BytesIO()
        page.save(buf, format="JPEG", quality=88, optimize=True)
        pages.append((buf.getvalue(), page_w, page_h))
        page = None
        draw = None

    def new_page() -> None:
        nonlocal page, draw, y
        finish_page()
        page = Image.new("RGB", (page_w, page_h), "white")
        draw = ImageDraw.Draw(page)
        y = margin

    def ensure_space(need: int) -> None:
        nonlocal y
        if page is None or y + need > bottom:
            new_page()

    def card_image(card_id: str, answer: bool) -> Path | None:
        if answer:
            path = crops.answer_image_path(card_id)
            if not path.exists():
                try:
                    crops.answer_image(card_id)
                except Exception:  # noqa: BLE001
                    pass
            if path.exists():
                return path
        else:
            path = crops.question_image_path(card_id)
            if path.exists():
                return path
        full = crops.crop_url_path(card_id)
        return full if full.exists() else None

    def place_image(card_id: str, label: str, answer: bool) -> None:
        nonlocal y
        path = card_image(card_id, answer)
        if path is None:
            return
        try:
            with Image.open(path) as src:
                img = src.convert("RGB")
        except Exception:  # noqa: BLE001
            return
        if page is None:
            new_page()
        label_h = 22 if label else 0
        max_h = max(40, bottom - margin - 30)
        scale = min(content_w / max(1, img.width), max_h / max(1, img.height))
        iw, ih = img.width * scale, img.height * scale
        if y + label_h + ih > bottom and y > margin + 30:
            new_page()
        avail = max(20, bottom - y - label_h)
        if ih > avail:
            s = avail / ih
            iw *= s
            ih *= s
        if iw > content_w:
            s = content_w / iw
            iw *= s
            ih *= s
        if label:
            draw.text((margin, y), label, font=body_font, fill="black")
            y += label_h
        if iw > 0 and ih > 0:
            resized = img.resize((max(1, int(iw)), max(1, int(ih))), Image.Resampling.LANCZOS)
            page.paste(resized, (margin, y))
            y += int(ih) + 10

    new_page()
    draw.text((margin, y), title, font=title_font, fill="black")
    y += 48
    draw.text(
        (margin, y),
        f"考试时间：{minutes} 分钟（预计约 {est} 分钟）    共 {len(selected)} 题",
        font=small_font,
        fill="black",
    )
    y += 24
    draw.text((margin, y), "说明：本卷由题库原题拼装，闭卷作答；参考答案与解析附在后面。", font=small_font, fill="black")
    y += 24
    if scope:
        scope_titles = []
        for sid in scope:
            found = kb.find_section(sid)
            if found:
                scope_titles.append(found["section"]["title"])
        scope_text = "、".join(scope_titles[:2]) + (
            f" 等 {len(scope_titles)} 个考点" if len(scope_titles) > 2 else ""
        )
        scope_line = "覆盖考点：" + scope_text
        if len(scope_line) > 58:
            scope_line = scope_line[:57] + "…"
        draw.text((margin, y), scope_line, font=small_font, fill="black")
        y += 22
    if warnings:
        warning_line = "生成提示：" + "；".join(warnings)
        if len(warning_line) > 62:
            warning_line = warning_line[:61] + "…"
        draw.text((margin, y), warning_line, font=small_font, fill="black")
        y += 22
    y += 8

    current_type = None
    type_pos = 0
    for idx, c in enumerate(selected, 1):
        typ = c["qtype"]
        if typ != current_type:
            current_type = typ
            ensure_space(60)
            heading = TYPE_NUMERALS[min(type_pos, len(TYPE_NUMERALS) - 1)] + "、" + TYPE_LABELS.get(typ, "题目")
            draw.text((margin, y), heading, font=heading_font, fill="black")
            y += 30
            type_pos += 1
        place_image(c["id"], f"第 {idx} 题", False)

    new_page()
    draw.text((margin, y), "参考答案与解析", font=title_font, fill="black")
    y += 48
    for idx, c in enumerate(selected, 1):
        place_image(c["id"], f"第 {idx} 题", True)
    finish_page()

    total = len(pages)
    final_pages: list[tuple[bytes, int, int]] = []
    for i, (jpeg, w, h) in enumerate(pages, 1):
        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
        d = ImageDraw.Draw(img)
        d.text((w - margin - 60, h - margin - 8), f"{i} / {total}", font=small_font, fill="black")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88, optimize=True)
        final_pages.append((buf.getvalue(), w, h))
    return _jpegs_to_pdf(final_pages)


def _build_pdf(
    selected: list[dict],
    title: str,
    minutes: int,
    est: int,
    warnings: list[str],
    scope: list[str],
) -> bytes:
    try:
        import pymupdf
    except ImportError:
        return _build_pdf_pillow(selected, title, minutes, est, warnings, scope)

    PAGE_W, PAGE_H = 595, 842
    M = 36
    CONTENT_W = PAGE_W - 2 * M
    doc = pymupdf.open()
    page = None
    y = 0
    bottom = PAGE_H - 34

    def new_page():
        nonlocal page, y
        page = doc.new_page(width=PAGE_W, height=PAGE_H)
        y = M
        return page

    def fit_image(path: Path, max_w: float, max_h: float) -> tuple[float, float]:
        w, h = _image_size(path)
        if w <= 0 or h <= 0:
            return 0, 0
        scale = min(max_w / w, max_h / h)
        return w * scale, h * scale

    def place_image(path: Path, label: str):
        nonlocal page, y
        iw, ih = fit_image(path, CONTENT_W, bottom - M - 24)
        if iw <= 0 or ih <= 0:
            return
        # 标签 + 图片放不下就换页；超高图缩到整页可容纳
        if y + 18 + ih > bottom and y > M + 20:
            new_page()
        if page is None:
            new_page()
        if label:
            page.insert_text((M, y + 11), label, fontname="china-s", fontsize=10)
            y += 16
        ih = min(ih, bottom - y)
        iw = iw * (ih / max(1e-6, fit_image(path, CONTENT_W, bottom - M - 24)[1])) if ih else iw
        rect = pymupdf.Rect(M, y, M + iw, y + ih)
        page.insert_image(rect, filename=str(path))
        y += ih + 10

    def ensure_space(need: float):
        nonlocal page
        if page is None or y + need > bottom:
            new_page()

    new_page()
    page.insert_text((M, y + 24), title, fontname="china-s", fontsize=20)
    y += 42
    page.insert_text(
        (M, y),
        f"考试时间：{minutes} 分钟（预计约 {est} 分钟）    共 {len(selected)} 题",
        fontname="china-s",
        fontsize=10,
    )
    y += 18
    page.insert_text((M, y), "说明：本卷由题库原题拼装，闭卷作答；参考答案与解析附在后面。", fontname="china-s", fontsize=9)
    y += 18
    if scope:
        scope_titles = []
        for sid in scope:
            found = kb.find_section(sid)
            if found:
                scope_titles.append(found["section"]["title"])
        scope_text = "、".join(scope_titles[:2]) + (f" 等 {len(scope_titles)} 个考点" if len(scope_titles) > 2 else "")
        scope_line = "覆盖考点：" + scope_text
        if len(scope_line) > 58:
            scope_line = scope_line[:57] + "…"
        page.insert_text((M, y), scope_line, fontname="china-s", fontsize=8.5)
        y += 18
    if warnings:
        warning_line = "生成提示：" + "；".join(warnings)
        if len(warning_line) > 62:
            warning_line = warning_line[:61] + "…"
        page.insert_text((M, y), warning_line, fontname="china-s", fontsize=8.5)
        y += 18
    y += 6

    current_type = None
    type_pos = 0
    for idx, c in enumerate(selected, 1):
        typ = c["qtype"]
        if typ != current_type:
            current_type = typ
            ensure_space(30)
            heading = TYPE_NUMERALS[min(type_pos, len(TYPE_NUMERALS) - 1)] + "、" + TYPE_LABELS.get(typ, "题目")
            page.insert_text((M, y + 14), heading, fontname="china-s", fontsize=13)
            y += 22
            type_pos += 1
        label = f"第 {idx} 题"
        place_image(crops.question_image_path(c["id"]), label)

    new_page()
    page.insert_text((M, y + 24), "参考答案与解析", fontname="china-s", fontsize=20)
    y += 42
    for idx, c in enumerate(selected, 1):
        place_image(crops.answer_image_path(c["id"]), f"第 {idx} 题")

    for i, p in enumerate(doc, 1):
        p.insert_text((PAGE_W - M - 34, PAGE_H - 18), f"{i} / {len(doc)}", fontname="helv", fontsize=8)

    doc.set_metadata({"title": title, "author": "高数 AI 学习包"})
    data = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return data


def generate_exam(
    user_id: int,
    minutes: int,
    section_ids: list[str],
    include_materials: bool = True,
    source: str = "",
    type_counts: dict | None = None,
    title: str = "",
    custom_source_ids: list[int] | None = None,
    mistake_folder_ids: list[int] | None = None,
) -> dict:
    minutes = max(10, min(300, int(minutes or 90)))
    source = source if source in ("", "教材例题", "课后习题", "自定义") else ""
    selected, warnings, scope, config_meta = select_questions(
        user_id, minutes, section_ids or [], include_materials, source, type_counts or {},
        custom_source_ids=custom_source_ids or [],
        mistake_folder_ids=mistake_folder_ids or [],
    )
    est = _estimate(selected)
    priority = config_meta.get("priority") or {}
    priority_weights = priority.get("weights") or {}
    coverage = config_meta.get("coverage") or {}
    priority_summary = {
        "source": priority.get("source") or "all",
        "label": priority.get("label") or "全部考点",
        "plan_id": priority.get("plan_id"),
        "levels": priority.get("levels") or {},
        "sections": len(priority.get("sections") or []),
        "score_weights": priority.get("level_scores") or dict(LEVEL_SCORES),
    }
    title = (title or "").strip()[:80] or f"高等数学模拟卷（{minutes} 分钟）"
    pdf = _build_pdf(selected, title, minutes, est, warnings, scope)

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"mock_{user_id}_{uuid.uuid4().hex[:12]}.pdf"
    path = PDF_DIR / filename
    path.write_bytes(pdf)

    questions = []
    for idx, c in enumerate(selected, 1):
        pw = priority_weights.get(c.get("section_id"), 1)
        levels = c.get("_priority_levels") or []
        questions.append(
            {
                "index": idx,
                "card_id": c["id"],
                "qtype": c["qtype"],
                "type_label": TYPE_LABELS.get(c["qtype"], "题目"),
                "number": c.get("number"),
                "section_id": c.get("section_id"),
                "section_title": c.get("section_title"),
                "chapter_title": c.get("chapter_title"),
                "source": c.get("source"),
                "estimated_minutes": TYPE_MINUTES.get(c["qtype"], 10),
                "priority_weight": pw,
                "priority_level": levels[0] if levels else (WEIGHT_LEVELS.get(pw, "") if priority.get("source") == "plan" else ""),
                "priority_levels": levels,
                "priority_level_counts": c.get("_priority_level_counts") or {},
                "priority_score": int(c.get("_priority_score") or 0),
                "knowledge_tags": tagging.tags_for_card(c),
            }
        )
    config_full = {
        "scope": scope,
        "source": source,
        "minutes": minutes,
        "include_materials": bool(include_materials),
        "type_counts": config_meta.get("type_counts"),
        "warnings": warnings,
        "priority": priority_summary,
        "coverage": coverage,
    }
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO mock_exams "
            "(user_id, title, config_json, questions_json, question_count, target_minutes, estimated_minutes, pdf_filename, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                title,
                json.dumps(config_full, ensure_ascii=False),
                json.dumps(questions, ensure_ascii=False),
                len(questions),
                minutes,
                est,
                filename,
                now_iso(),
            ),
        )
        exam_id = cur.lastrowid
        conn.commit()
    return {
        "id": exam_id,
        "title": title,
        "question_count": len(questions),
        "target_minutes": minutes,
        "estimated_minutes": est,
        "questions": questions,
        "warnings": warnings,
        "scope": scope,
        "priority": priority_summary,
        "coverage": coverage,
        "pdf_url": f"/api/mock-exams/{exam_id}/pdf",
        "created_at": now_iso(),
    }


def list_exams(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, title, question_count, target_minutes, estimated_minutes, created_at "
            "FROM mock_exams WHERE user_id = ? ORDER BY id DESC LIMIT 30",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_exam(user_id: int, exam_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM mock_exams WHERE id = ? AND user_id = ?", (exam_id, user_id)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["questions"] = json.loads(d.pop("questions_json") or "[]")
    except ValueError:
        d["questions"] = []
    try:
        d["config"] = json.loads(d.pop("config_json") or "{}")
    except ValueError:
        d["config"] = {}
    d["pdf_url"] = f"/api/mock-exams/{exam_id}/pdf"
    return d


def pdf_path(user_id: int, exam_id: int) -> Path | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT pdf_filename FROM mock_exams WHERE id = ? AND user_id = ?", (exam_id, user_id)
        ).fetchone()
    if not row:
        return None
    p = PDF_DIR / row["pdf_filename"]
    return p if p.exists() else None
