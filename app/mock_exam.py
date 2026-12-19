"""模拟卷生成：按考点/考试时长/题型从原题库拼装试卷，输出含参考答案的 PDF。"""
from __future__ import annotations

import json
import random
import re
import uuid
from collections import defaultdict
from pathlib import Path

from . import bank, config, crops, kb
from .db import connect
from .utils import now_iso

PDF_DIR = config.DATA_DIR / "mock_exams"

TYPE_ORDER = ["choice", "fill", "judge", "big"]
TYPE_LABELS = {"choice": "选择题", "fill": "填空题", "judge": "判断题", "big": "大题"}
# 预估每题用时（分钟）；用于让题量尽量贴近考试时长
TYPE_MINUTES = {"choice": 3, "fill": 4, "judge": 2, "big": 10}
TYPE_NUMERALS = ["一", "二", "三", "四", "五"]


class MockExamError(RuntimeError):
    pass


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


def resolve_scope(user_id: int, section_ids: list[str], include_materials: bool) -> list[str]:
    scope: list[str] = []
    for sid in section_ids or []:
        if kb.find_section(sid) and sid not in scope:
            scope.append(sid)
    if include_materials:
        for sid in _material_sections(user_id):
            if sid not in scope:
                scope.append(sid)
    if not scope:
        data = kb.load_kb()
        scope = [s["id"] for ch in data["chapters"] for s in ch["sections"]]
    return scope


def _candidate_cards(scope: list[str], source: str) -> list[dict]:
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
    return out


def _prepared(card: dict) -> bool:
    try:
        from PIL import Image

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


def _pick(candidates: list[dict], want: int, exclude: set[str], scope: list[str], qtype: str | None = None):
    """按考点轮转取题，避免题目全挤在某一节。"""
    if want <= 0:
        return []
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in candidates:
        if c["id"] in exclude:
            continue
        if qtype and c["qtype"] != qtype:
            continue
        groups[c["section_id"]].append(c)
    for arr in groups.values():
        random.shuffle(arr)
    keys = [sid for sid in scope if sid in groups]
    keys += [sid for sid in groups if sid not in keys]
    picked: list[dict] = []
    while len(picked) < want and groups:
        progressed = False
        for sid in keys:
            if len(picked) >= want:
                break
            arr = groups.get(sid)
            if not arr:
                continue
            while arr:
                c = arr.pop(0)
                if c["id"] in exclude:
                    continue
                if not _prepared(c):
                    continue
                picked.append(c)
                exclude.add(c["id"])
                progressed = True
                break
            if not arr:
                groups.pop(sid, None)
        if not progressed:
            break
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
) -> tuple[list[dict], list[str], list[str], dict]:
    scope = resolve_scope(user_id, section_ids, include_materials)
    candidates = _candidate_cards(scope, source)
    if not candidates:
        raise MockExamError("这个范围内没有可用的原题截图（需要题目和解析都完整的题卡），请换更大范围或来源。")

    warnings: list[str] = []
    counts = _normalize_counts(type_counts)
    requested_total = sum(counts.values())
    if requested_total > 0:
        selected: list[dict] = []
        exclude: set[str] = set()
        for typ in TYPE_ORDER:
            want = counts[typ]
            if want <= 0:
                continue
            got = _pick(candidates, want, exclude, scope, typ)
            selected.extend(got)
            if len(got) < want:
                warnings.append(
                    f"题库里「{TYPE_LABELS[typ]}」原题不足：需要 {want} 道，实际找到 {len(got)} 道"
                )
        need = requested_total - len(selected)
        if need > 0:
            # 优先用大题补足题量；如果还不够再用任意可用题型
            fill = _pick(candidates, need, exclude, scope, "big")
            selected.extend(fill)
            need -= len(fill)
            if need > 0:
                selected.extend(_pick(candidates, need, exclude, scope, None))
            if fill:
                warnings.append(f"不足的 {len(fill)} 道题已用大题补足")
        if not selected:
            raise MockExamError("没有选出可用题目，请检查考点范围和题型数量。")
        minutes_est = _estimate(selected)
        if abs(minutes_est - minutes) > max(10, minutes * 0.25):
            warnings.append(f"按你指定的题型数量，预计用时约 {minutes_est} 分钟（目标 {minutes} 分钟）")
    else:
        # 自动：先按平均用时取题，再按预估总时长微调
        target_n = max(2, int(round(minutes / 9.0)))
        exclude = set()
        selected = _pick(candidates, target_n, exclude, scope, None)
        minutes_est = _estimate(selected)
        while selected and minutes_est > minutes + 5:
            idx = max(range(len(selected)), key=lambda i: TYPE_MINUTES.get(selected[i]["qtype"], 10))
            c = selected.pop(idx)
            exclude.discard(c["id"])
            minutes_est -= TYPE_MINUTES.get(c["qtype"], 10)
        while minutes_est < minutes - 5:
            extra = _pick(candidates, 1, exclude, scope, None)
            if not extra:
                break
            selected.extend(extra)
            minutes_est += TYPE_MINUTES.get(extra[0]["qtype"], 10)
        if not selected:
            raise MockExamError("没有选出可用题目，请换更大的考点范围。")
        if abs(minutes_est - minutes) > max(12, minutes * 0.3):
            warnings.append(f"题库原题的预计用时约 {minutes_est} 分钟，与目标 {minutes} 分钟有一定差距。")

    order = {t: i for i, t in enumerate(TYPE_ORDER)}
    scope_idx = {sid: i for i, sid in enumerate(scope)}
    selected.sort(key=lambda c: (order.get(c["qtype"], 9), scope_idx.get(c["section_id"], 999), c["id"]))
    return selected, warnings, scope, {"type_counts": counts, "requested_total": requested_total}


def _image_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as im:
        return im.size


def _build_pdf(
    selected: list[dict],
    title: str,
    minutes: int,
    est: int,
    warnings: list[str],
    scope: list[str],
) -> bytes:
    import pymupdf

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
) -> dict:
    minutes = max(10, min(300, int(minutes or 90)))
    source = source if source in ("", "教材例题", "课后习题") else ""
    selected, warnings, scope, config_meta = select_questions(
        user_id, minutes, section_ids or [], include_materials, source, type_counts or {}
    )
    est = _estimate(selected)
    title = (title or "").strip()[:80] or f"高等数学模拟卷（{minutes} 分钟）"
    pdf = _build_pdf(selected, title, minutes, est, warnings, scope)

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"mock_{user_id}_{uuid.uuid4().hex[:12]}.pdf"
    path = PDF_DIR / filename
    path.write_bytes(pdf)

    questions = []
    for idx, c in enumerate(selected, 1):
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
            }
        )
    config_full = {
        "scope": scope,
        "source": source,
        "minutes": minutes,
        "include_materials": bool(include_materials),
        "type_counts": config_meta.get("type_counts"),
        "warnings": warnings,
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
