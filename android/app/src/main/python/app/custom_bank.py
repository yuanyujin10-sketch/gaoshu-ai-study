"""用户自定义题库：上传 PDF/图片 -> OCR/文字定位 -> 智能切题截图 -> 分类打标签。"""
from __future__ import annotations

import base64
import datetime as _dt
import io
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from . import config, extract, kb, scan as scan_utils, tagging
from .db import connect
from .utils import now_iso

CUSTOM_DIR = config.DATA_DIR / "custom_cards"
ORIGINAL_DIR = config.DATA_DIR / "custom_uploads"
SCAN_DIR = config.DATA_DIR / "scan_sessions"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
SUPPORTED_EXTS = {".pdf"} | IMAGE_EXTS
MAX_CUSTOM_PAGES = max(1, int(getattr(config, "MAX_OCR_PAGES", 30) or 30))
MAX_CUSTOM_ITEMS = 120

# 题号行：1. / 1、 / 1． / 第1题 / 例1
_QSTART_RE = re.compile(r"^\s*(?:第\s*\d{1,3}\s*题|例\s*\d{1,3}|\d{1,3}\s*[.、．])\s*")
# 有些试卷把上一行的小节尾巴和下一题题号 OCR 到同一行，例如“分)1.当x→0时…”。
_INLINE_QSTART_RE = re.compile(r"^\s*([^\d]{1,12})[)）]\s*(\d{1,3}\s*[.、．].+)$")
_TABLE_NOISE_TEXT = {
    "题号", "得分", "评卷人", "总分", "学号", "姓名", "班级",
    "分", "分)", "分）", "考试", "闭卷", "开卷",
    "注意事项", "考生须知", "答题卡",
}
_ANSWER_HEAD_RE = re.compile(r"^\s*(参考答案(?:与解析)?|答案(?:与解析)?|解析)\s*[:：]?\s*$")

# PDF 里某些字体把 . , ; ( ) 等存成私用区字符；不先归一化，题号会识别不到
_PUA_TRANSLATION = str.maketrans(
    {
        "\uf02e": ".",
        "\uf02c": ",",
        "\uf03b": ";",
        "\uf028": "(",
        "\uf029": ")",
        "\uf05b": "[",
        "\uf05d": "]",
        "\uf02d": "-",
        "\uf03d": "=",
        "\uf03c": "<",
        "\uf03e": ">",
        "\uf02f": "/",
        "\uf02b": "+",
        "\uf0b7": "·",
        "\uf0b4": "×",
        "\uf0a3": "≤",
        "\uf0b3": "≥",
        "\uf0b9": "≠",
        "\uf0bb": "≈",
        "\uf0a5": "∞",
        "\uf0ae": "→",
        "\uf0a7": "§",
    }
)


def _clean_text(text: str) -> str:
    t = (text or "").translate(_PUA_TRANSLATION)
    # JSON 里 \frac / \beta 等被当成控制字符转义时，尽量恢复成 LaTeX 文本
    t = (t.replace("\x0c", "\\f").replace("\x08", "\\b")
         .replace("\x0b", "\\v").replace("\x07", "\\a"))
    return re.sub(r"[\ue000-\uf8ff]", "", t)


class CustomBankError(RuntimeError):
    pass


# ---------------------------------------------------------------- 数据库与文件
def _image_dir(user_id: int) -> Path:
    d = CUSTOM_DIR / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def image_path(user_id: int, image_filename: str) -> Path:
    return _image_dir(user_id) / image_filename


def original_path(user_id: int, source_id: int, ext: str = ".pdf") -> Path:
    d = ORIGINAL_DIR / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{source_id}{ext.lower()}"


def save_original(user_id: int, source_id: int, filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower() or ".bin"
    p = original_path(user_id, source_id, ext)
    p.write_bytes(data)
    rel = f"{user_id}/{p.name}"
    with connect() as conn:
        conn.execute("UPDATE custom_sources SET original_path = ? WHERE id = ? AND user_id = ?", (rel, source_id, user_id))
        conn.commit()
    return rel


def source_page_image(user_id: int, source_id: int, page_no: int) -> tuple[bytes | None, str]:
    """原始上传文件第 page_no 页的图片（PDF 渲染 / 图片直接返回）。"""
    with connect() as conn:
        src = conn.execute(
            "SELECT * FROM custom_sources WHERE id = ? AND user_id = ?", (source_id, user_id)
        ).fetchone()
    if not src or not src["original_path"]:
        return None, ""
    p = ORIGINAL_DIR / src["original_path"]
    if not p.exists():
        return None, ""
    ext = p.suffix.lower()
    if ext in IMAGE_EXTS:
        if page_no != 1:
            return None, ""
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".bmp": "image/bmp"}.get(ext, "image/png")
        return p.read_bytes(), mime
    if ext != ".pdf":
        return None, ""
    try:
        from . import mobile_native

        if mobile_native.native_available():
            rendered = mobile_native.render_pdf_page(p, page_no, 1.7)
            if rendered:
                return rendered, "image/jpeg"
    except Exception:  # noqa: BLE001
        pass
    try:
        import pymupdf
    except Exception:  # noqa: BLE001
        return None, ""
    try:
        doc = pymupdf.open(str(p))
        if page_no < 1 or page_no > len(doc):
            doc.close()
            return None, ""
        page = doc[page_no - 1]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.7, 1.7), alpha=False)
        data = pix.tobytes("png")
        doc.close()
        return data, "image/png"
    except Exception:  # noqa: BLE001
        return None, ""


def create_source(user_id: int, filename: str, page_count: int = 0) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO custom_sources (user_id, filename, status, card_count, page_count, created_at) "
            "VALUES (?, ?, 'processing', 0, ?, ?)",
            (user_id, filename[:200], page_count, now_iso()),
        )
        conn.commit()
        return int(cur.lastrowid)


def _source_dict(row) -> dict:
    d = dict(row)
    return {
        "id": d["id"],
        "filename": d["filename"],
        "status": d["status"],
        "error": d.get("error"),
        "card_count": d.get("card_count", 0),
        "page_count": d.get("page_count", 0),
        "has_original": bool(d.get("original_path")),
        "created_at": d["created_at"],
    }


def list_sources(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM custom_sources WHERE user_id = ? ORDER BY id DESC LIMIT 100",
            (user_id,),
        ).fetchall()
    return [_source_dict(r) for r in rows]


def _parse_tags(raw: str | None) -> list[dict]:
    try:
        tags = json.loads(raw or "[]")
    except ValueError:
        tags = []
    out = []
    for t in tags if isinstance(tags, list) else []:
        if isinstance(t, dict) and t.get("id") and t.get("name"):
            out.append({"id": str(t["id"]), "name": str(t["name"])})
        elif isinstance(t, str):
            out.append({"id": t, "name": t})
    return out


def card_from_row(row) -> dict:
    d = dict(row)
    tags = _parse_tags(d.get("tags_json"))
    sid = d.get("section_id") or ""
    found = kb.find_section(sid) if sid else None
    chapter_id = found["chapter"]["id"] if found else ""
    chapter_title = found["chapter"]["title"] if found else ""
    section_title = found["section"]["title"] if found else ""
    page_no = d.get("page_no")
    first_line = ((d.get("text") or "").strip().splitlines() or [""])[0][:40]
    title = d.get("title") or first_line
    coord = f"{d.get('filename', '自定义题库')} · 第 {page_no} 页 · {title or ('第 ' + str(d.get('seq', '')) + ' 题')}"
    return {
        "id": d["id"],
        "source": "自定义",
        "source_name": d.get("filename") or "自定义题库",
        "custom": True,
        "type": "custom",
        "number": f"第{d.get('seq', 0)}题",
        "coord": coord,
        "coord_long": coord,
        "chapter_id": chapter_id,
        "section_id": sid,
        "chapter_title": chapter_title,
        "section_title": section_title,
        "book_page": None,
        "pdf_page": page_no,
        "incomplete": True,
        "text_ok": False,
        "stem": d.get("text") or "",
        "solution": d.get("solution") or "",
        "combined": False,
        "source_id": d.get("source_id"),
        "page_y0": d.get("page_y0"),
        "page_y1": d.get("page_y1"),
        "source_pages": d.get("source_pages") or 0,
        "has_original": bool(d.get("original_path")),
        "tags": tags,
        "created_at": d.get("created_at"),
    }


def get_card(user_id: int, card_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT cc.*, cs.filename, cs.original_path, cs.page_count AS source_pages FROM custom_cards cc "
            "JOIN custom_sources cs ON cs.id = cc.source_id "
            "WHERE cc.id = ? AND cc.user_id = ?",
            (card_id, user_id),
        ).fetchone()
    return card_from_row(row) if row else None


def list_cards(
    user_id: int,
    *,
    q: str = "",
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    tag_id: str = "",
    source_ids: list[int] | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict], int]:
    if source and source != "自定义":
        return [], 0
    with connect() as conn:
        rows = conn.execute(
            "SELECT cc.*, cs.filename, cs.original_path, cs.page_count AS source_pages FROM custom_cards cc "
            "JOIN custom_sources cs ON cs.id = cc.source_id "
            "WHERE cc.user_id = ? ORDER BY cc.source_id DESC, cc.seq ASC",
            (user_id,),
        ).fetchall()
    cards = [card_from_row(r) for r in rows]
    if source_ids is not None:
        wanted_sources = {int(s) for s in source_ids}
        cards = [c for c in cards if int(c.get("source_id") or 0) in wanted_sources]
    if chapter_id:
        cards = [c for c in cards if c.get("chapter_id") == chapter_id]
    if section_id:
        cards = [c for c in cards if c.get("section_id") == section_id]
    if tag_id:
        cards = [c for c in cards if tag_id in {t["id"] for t in c.get("tags") or []}]
    if q:
        needle = q.strip().lower()
        if needle:
            def score(c: dict) -> int:
                text = (c.get("stem") or "").lower()
                tags = " ".join(t["name"] for t in c.get("tags") or []).lower()
                n = text.count(needle) * 3 + tags.count(needle) * 2
                if needle in (c.get("coord") or "").lower():
                    n += 1
                return n
            scored = [(score(c), c) for c in cards]
            cards = [c for s, c in scored if s > 0]
    total = len(cards)
    return cards[offset : offset + limit], total


def delete_source(user_id: int, source_id: int) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, original_path FROM custom_sources WHERE id = ? AND user_id = ?", (source_id, user_id)
        ).fetchone()
        if not row:
            return False
        original = row["original_path"]
        images = [
            r["image_filename"]
            for r in conn.execute(
                "SELECT image_filename FROM custom_cards WHERE source_id = ? AND user_id = ?",
                (source_id, user_id),
            ).fetchall()
        ]
        conn.execute("DELETE FROM custom_sources WHERE id = ? AND user_id = ?", (source_id, user_id))
        conn.commit()
    for name in images:
        try:
            image_path(user_id, name).unlink(missing_ok=True)
        except OSError:
            pass
    if original:
        try:
            (ORIGINAL_DIR / original).unlink(missing_ok=True)
        except OSError:
            pass
    return True


def count_cards(user_id: int) -> int:
    with connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM custom_cards WHERE user_id = ?", (user_id,)).fetchone()
    return int(row["n"] if row else 0)


# ---------------------------------------------------------------- 页面识别
def _answer_heading(text: str) -> bool:
    return bool(_ANSWER_HEAD_RE.match((text or "").strip()))


def _question_start(text: str) -> bool:
    return bool(_QSTART_RE.match((text or "").strip()))


def _clean_question_lines(lines: list[dict]) -> list[dict]:
    """清理试卷说明、表头、页眉和题号前缀，减少误切成“题”的噪声行。"""
    out: list[dict] = []
    for raw in lines or []:
        text = _clean_text(str(raw.get("text") or "")).strip()
        if not text:
            continue
        line = dict(raw)
        if not _question_start(text):
            match = _INLINE_QSTART_RE.match(text)
            if match:
                prefix = match.group(1) or ""
                rest = match.group(2).strip()
                if rest and len(rest) >= 3:
                    line["text"] = rest
                    # 题号前的“分)”等前缀属于上一段；估算题号在行内的位置，
                    # 供斜框/裁剪尽量从题号开始。
                    try:
                        ratio = max(0.0, min(0.9, len(prefix) / max(1, len(text))))
                        x0 = float(line.get("x0") or 0)
                        x1 = float(line.get("x1") or 0)
                        if x1 > x0:
                            line["x0"] = x0 + (x1 - x0) * ratio
                    except (TypeError, ValueError):
                        pass
                    text = rest
        compact = re.sub(r"\s+", "", text)
        if _header_like(text) or _NON_QUESTION_RE.search(text):
            continue
        if compact in _TABLE_NOISE_TEXT:
            continue
        if re.fullmatch(r"[一二三四五六七八九十]+", compact):
            continue
        if compact and len(compact) <= 2 and not _question_start(text) and not any(ch.isalpha() for ch in compact):
            # 只过滤“- 1 -”“(2)”这类不含文字的表头/页码碎片；数学公式续行保留。
            if re.fullmatch(r"[\d,，.．、;；:：\-—()（）]+", compact):
                continue
        line["text"] = text
        out.append(line)
    return out


def _header_like(text: str) -> bool:
    t = re.sub(r"\s+", "", (text or "").strip())
    if not t:
        return True
    if len(t) <= 6 and re.fullmatch(r"第?\d+页?", t):
        return True
    if re.match(r"^[一二三四五六七八九十]+[、.．]", t):
        return True
    if re.match(r"^(一|二|三|四|五|六|七|八|九|十)?[、.．]?\s*(选择题|填空题|判断题|解答题|计算题|证明题|综合题)", t):
        return True
    return bool(re.match(r"^(第[一二三四五六七八九十]+章|高等数学|高数|练习题|习题)", t))


def _line_entries_from_pdf(page, scale: float) -> list[dict]:
    """PyMuPDF 文字层：按行取文字和 bbox（换算成渲染后的像素坐标）。"""
    out = []
    try:
        data = page.get_text("dict")
    except Exception:  # noqa: BLE001
        data = {}
    for block in data.get("blocks") or []:
        if block.get("type") != 0:
            continue
        for line in block.get("lines") or []:
            text = _clean_text("".join(str(s.get("text") or "") for s in (line.get("spans") or []))).strip()
            if not text:
                continue
            bbox = line.get("bbox") or (0, 0, 0, 0)
            out.append(
                {
                    "text": text,
                    "x0": float(bbox[0]) * scale,
                    "y0": float(bbox[1]) * scale,
                    "x1": float(bbox[2]) * scale,
                    "y1": float(bbox[3]) * scale,
                }
            )
    return out


def _line_entries_from_ocr(img) -> list[dict]:
    try:
        from . import mobile_native

        native = mobile_native.ocr_entries(img)
        if native:
            native_out = []
            for item in native:
                text = _clean_text(str(item.get("text") or "")).strip()
                if not text:
                    continue
                try:
                    entry = {
                        "text": text,
                        "x0": float(item["x0"]),
                        "y0": float(item["y0"]),
                        "x1": float(item["x1"]),
                        "y1": float(item["y1"]),
                    }
                    raw_points = item.get("points")
                    if isinstance(raw_points, list):
                        points = []
                        for p in raw_points[:4]:
                            if isinstance(p, dict) and "x" in p and "y" in p:
                                points.append({"x": float(p["x"]), "y": float(p["y"])})
                        if len(points) == 4:
                            entry["points"] = points
                    native_out.append(entry)
                except (KeyError, TypeError, ValueError):
                    continue
            if native_out:
                return native_out
    except Exception:  # noqa: BLE001
        pass
    try:
        import numpy as np
        from .extract import _OCR_LOCK, _get_ocr

        with _OCR_LOCK:
            result, _ = _get_ocr()(np.array(img.convert("RGB")))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for item in result or []:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        box, text = item[0], _clean_text(str(item[1] or "")).strip()
        if not text:
            continue
        try:
            ys = [float(p[1]) for p in box]
            xs = [float(p[0]) for p in box]
            entry = {
                "text": text,
                "x0": min(xs),
                "y0": min(ys),
                "x1": max(xs),
                "y1": max(ys),
            }
            if len(box) >= 4:
                entry["points"] = [{"x": float(p[0]), "y": float(p[1])} for p in box[:4]]
            out.append(entry)
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _crop_region(img: Image.Image, y0: float, y1: float) -> Image.Image | None:
    w, h = img.size
    top = max(0, int(y0))
    bottom = min(h, int(y1))
    if bottom - top < 24:
        return None
    # 保留整行宽度，避免把题号/图切掉
    return img.crop((0, top, w, bottom))


def _append_region(item: dict, img: Image.Image, y0: float, y1: float, lines: list[dict]) -> None:
    crop = _crop_region(img, y0, y1)
    if crop is None:
        return
    old = item.get("image")
    if old is None:
        item["image"] = crop
    else:
        merged = Image.new("RGB", (max(old.width, crop.width), old.height + crop.height), "white")
        merged.paste(old, (0, 0))
        merged.paste(crop, (0, old.height))
        item["image"] = merged
    extra = _region_text(lines, y0, y1)
    if extra:
        item["text"] = ((item.get("text") or "") + "\n" + extra).strip()


def _region_text(lines: list[dict], y0: float, y1: float) -> str:
    return "\n".join(l["text"] for l in lines if y0 <= l["y0"] < y1)


def _option_line(text: str) -> bool:
    return bool(re.match(r"^\s*[（(]\s*[A-DＡ-Ｄ]\s*[）)]", text or ""))


def _math_continuation_line(text: str) -> bool:
    t = (text or "").strip()
    if not t or _option_line(t) or _question_start(t) or _answer_heading(t) or _header_like(t):
        return False
    if re.search(r"[=+\-×÷^√∫∑∏≤≥≈∞→·<>]|\^{|_\{|\\[a-zA-Z]+", t):
        return True
    if re.search(r"\b(sin|cos|tan|cot|sec|csc|ln|log|lim|arcsin|arccos|arctan|max|min)\b", t):
        return True
    # 公式碎片（如 "f x"、"x"、"sin 2"）常常被 PDF 拆成单独文本行
    return bool(re.fullmatch(r"[A-Za-z0-9α-ωΑ-Ω\s,(){}'′\[\]|]+", t) and any(ch.isalpha() for ch in t))


def _effective_question_top(lines: list[dict], start_idx: int, prev_start_idx: int) -> float:
    """题目上方如果有分段函数/公式的续行，把上边界扩到公式顶部；但跳过上一题的选项行。"""
    start_line = lines[start_idx]
    top = max(0.0, start_line["y0"] - 8)
    for j in range(start_idx - 1, max(prev_start_idx, -1), -1):
        line = lines[j]
        if line["y0"] < start_line["y0"] - 65:
            break
        if _math_continuation_line(line["text"]):
            top = min(top, max(0.0, line["y0"] - 2))
    return top


def _items_from_page(img: Image.Image, lines: list[dict], page_no: int, last: dict | None, skip_answers: bool) -> tuple[list[dict], dict | None, bool]:
    if not lines:
        return [], last, skip_answers
    if skip_answers:
        return [], last, True
    # 遇「参考答案/解析」标题后，后面的题号段落都不要再切题
    answer_at = next((i for i, l in enumerate(lines) if _answer_heading(l["text"])), None)
    if answer_at is not None:
        lines = lines[:answer_at]
        skip_answers = True
    lines = _clean_question_lines(lines)
    if not lines:
        return [], last, skip_answers
    lines.sort(key=lambda l: (l["y0"], l["x0"]))
    starts = [i for i, l in enumerate(lines) if _question_start(l["text"])]
    new_items: list[dict] = []
    if not starts:
        whole_text = _region_text(lines, 0, img.height)
        if last is not None:
            _append_region(last, img, 0, img.height, lines)
        elif len(whole_text.strip()) >= 20:
            item = {"page_no": page_no, "page_y0": 0.0, "page_y1": 1.0, "image": None, "text": ""}
            _append_region(item, img, 0, img.height, lines)
            if item["image"] is not None:
                new_items.append(item)
                last = item
        return new_items, last, skip_answers

    tops: list[float] = []
    for pos, li in enumerate(starts):
        prev = starts[pos - 1] if pos > 0 else -1
        tops.append(_effective_question_top(lines, li, prev))
    first_top = tops[0]
    top_text = _region_text(lines, 0, first_top)
    if last is not None and top_text and not _header_like(top_text) and len(top_text.strip()) >= 10:
        _append_region(last, img, 0, first_top, lines)

    for pos, li in enumerate(starts):
        y0 = tops[pos]
        # 下边界只取下一题题号行上方，不再用下一题的“公式上沿”，避免把本项公式/选项切掉
        y1 = max(y0, lines[starts[pos + 1]]["y0"] - 8) if pos + 1 < len(starts) else img.height
        if y1 - y0 < 24:
            continue
        item = {"page_no": page_no, "page_y0": y0 / max(1, img.height), "page_y1": y1 / max(1, img.height), "image": None, "text": ""}
        _append_region(item, img, y0, y1, lines)
        if item["image"] is not None:
            new_items.append(item)
            last = item
        if len(new_items) >= MAX_CUSTOM_ITEMS:
            break
    return new_items, last, skip_answers


def _vision_question_ranges(img: Image.Image, cfg: dict | None) -> list[dict]:
    """多模态兜底：让视觉模型返回每题的纵向范围（0-1 归一化坐标）。"""
    if not cfg or not (cfg.get("vision_model") or cfg.get("model")):
        return []
    try:
        from . import llm

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        prompt = (
            "请识别这张高数试卷页面，按题号给出每道题在页面中的纵向范围。"
            "y0/y1 用 0-1 归一化坐标（页面顶部为 0，底部为 1），必须包含题目和选项。"
            "每题输出：number、first（题目开头前20字）、text（题干/选项前200字）、y0、y1。"
            '输出 JSON：{"questions":[{"number":"1","first":"...","text":"...","y0":0.0,"y1":0.0}]}。'
            "只输出 JSON，不要解释；没有题目就返回空数组。"
        )
        answer = llm.call_vision(
            cfg,
            data_url,
            prompt,
            system="你是严谨的试卷版面识别助手，只输出合法 JSON。",
            model=cfg.get("vision_model"),
            timeout=100.0,
        )
        obj = llm.parse_json_block(answer)
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(obj, dict):
        return []
    out = []
    for q in obj.get("questions") or []:
        if not isinstance(q, dict):
            continue
        try:
            y0 = float(q.get("y0"))
            y1 = float(q.get("y1"))
        except (TypeError, ValueError):
            continue
        if not (0 <= y0 < y1 <= 1.01):
            continue
        out.append(
            {
                "number": str(q.get("number") or ""),
                "first": _clean_text(str(q.get("first") or "")),
                "text": _clean_text(str(q.get("text") or "")),
                "y0": max(0.0, min(1.0, y0)),
                "y1": max(0.0, min(1.0, y1)),
            }
        )
    out.sort(key=lambda x: x["y0"])
    return out


def _items_from_vision(img: Image.Image, ranges: list[dict], lines: list[dict], page_no: int) -> list[dict]:
    h = img.height
    items: list[dict] = []
    for q in ranges:
        y0 = max(0, int(q["y0"] * h) - 6)
        y1 = min(h, int(q["y1"] * h) + 6)
        if y1 - y0 < 24:
            continue
        item = {"page_no": page_no, "page_y0": y0 / max(1, h), "page_y1": y1 / max(1, h), "image": None, "text": ""}
        _append_region(item, img, y0, y1, lines)
        if item["image"] is None:
            continue
        if not (item.get("text") or "").strip():
            item["text"] = (q.get("text") or q.get("first") or "").strip()
        items.append(item)
    return items


def _slice_pdf(data: bytes, cfg: dict | None = None) -> list[dict]:
    try:
        import pymupdf
    except Exception as e:  # noqa: BLE001
        from . import mobile_native

        if mobile_native.native_available():
            return _slice_pdf_native(data, cfg)
        raise CustomBankError("缺少 PyMuPDF，无法读取 PDF 页面") from e
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # noqa: BLE001
        raise CustomBankError(f"PDF 无法打开：{e}") from e
    scale = 1.7
    items: list[dict] = []
    last: dict | None = None
    skip_answers = False
    try:
        for page_no, page in enumerate(doc, 1):
            if page_no > MAX_CUSTOM_PAGES or len(items) >= MAX_CUSTOM_ITEMS:
                break
            try:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            text_lines = _line_entries_from_pdf(page, scale)
            page_text = "".join(l["text"] for l in text_lines)
            # 无论有没有文字层都跑一遍 OCR：数字版可拿文字层兜底，扫描版/乱码页用 OCR
            ocr_lines = _line_entries_from_ocr(img)
            text_starts = sum(1 for l in text_lines if _question_start(l["text"]))
            ocr_starts = sum(1 for l in ocr_lines if _question_start(l["text"]))
            if ocr_lines and (len(page_text.strip()) < 12 or ocr_starts > text_starts):
                lines = ocr_lines
            else:
                lines = text_lines
            starts = sum(1 for l in lines if _question_start(l["text"]))
            if cfg and starts < 2 and len(lines) >= 6:
                ranges = _vision_question_ranges(img, cfg)
                if len(ranges) >= 2:
                    new_items = _items_from_vision(img, ranges, lines, page_no)
                    if new_items:
                        items.extend(new_items)
                        last = new_items[-1]
                        continue
            new_items, last, skip_answers = _items_from_page(img, lines, page_no, last, skip_answers)
            items.extend(new_items)
    finally:
        doc.close()
    return items


def _slice_pdf_native(data: bytes, cfg: dict | None = None) -> list[dict]:
    """Android fallback: PdfRenderer images + ML Kit OCR (no PyMuPDF)."""
    from . import mobile_native

    path = None
    items: list[dict] = []
    last: dict | None = None
    skip_answers = False
    try:
        path = mobile_native.write_temp_pdf(data)
        page_count = mobile_native.pdf_page_count(path)
        if page_count <= 0:
            raise CustomBankError("PDF 无法打开或已加密")
        for page_no in range(1, min(page_count, MAX_CUSTOM_PAGES) + 1):
            if len(items) >= MAX_CUSTOM_ITEMS:
                break
            img = mobile_native.render_pdf_page_pil(path, page_no, 1.7)
            if img is None:
                continue
            lines = _line_entries_from_ocr(img)
            starts = sum(1 for line in lines if _question_start(line["text"]))
            if cfg and starts < 2 and len(lines) >= 6:
                ranges = _vision_question_ranges(img, cfg)
                if len(ranges) >= 2:
                    new_items = _items_from_vision(img, ranges, lines, page_no)
                    if new_items:
                        items.extend(new_items)
                        last = new_items[-1]
                        continue
            new_items, last, skip_answers = _items_from_page(
                img, lines, page_no, last, skip_answers
            )
            items.extend(new_items)
        return items
    finally:
        if path:
            try:
                Path(path).unlink()
            except OSError:
                pass


def _slice_image(data: bytes, cfg: dict | None = None) -> list[dict]:
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise CustomBankError(f"图片无法打开：{e}") from e
    lines = _line_entries_from_ocr(img)
    return _items_from_image_ocr(img, lines, cfg)


def _items_from_image_ocr(img: Image.Image, lines: list[dict], cfg: dict | None = None) -> list[dict]:
    starts = sum(1 for l in lines if _question_start(l["text"]))
    if cfg and starts < 2 and len(lines) >= 6:
        ranges = _vision_question_ranges(img, cfg)
        if len(ranges) >= 2:
            items = _items_from_vision(img, ranges, lines, 1)
            if items:
                return items
    items, _last, _skip = _items_from_page(img, lines, 1, None, False)
    return items


def source_file_page_count(filename: str, data: bytes) -> int:
    ext = Path(filename).suffix.lower()
    if ext in IMAGE_EXTS:
        return 1
    if ext == ".pdf":
        try:
            import pymupdf

            doc = pymupdf.open(stream=data, filetype="pdf")
            n = len(doc)
            doc.close()
            return n
        except Exception:  # noqa: BLE001
            pass
        path = None
        try:
            from . import mobile_native

            if mobile_native.native_available():
                path = mobile_native.write_temp_pdf(data)
                return mobile_native.pdf_page_count(path)
        except Exception:  # noqa: BLE001
            pass
        finally:
            if path:
                try:
                    Path(path).unlink()
                except OSError:
                    pass
        return 0
    return 0


def slice_source(filename: str, data: bytes, cfg: dict | None = None) -> list[dict]:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return _slice_pdf(data, cfg)
    if ext in IMAGE_EXTS:
        return _slice_image(data, cfg)
    raise CustomBankError("自定义题库目前支持 PDF、PNG、JPG、JPEG、WEBP、BMP；Word/PPT 请先另存为 PDF 再上传")


# ---------------------------------------------------------------- 拍照扫描：OCR 与人工/自动裁题
def _scan_dir(user_id: int) -> Path:
    d = SCAN_DIR / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _scan_image_path(user_id: int, token: str) -> Path:
    return _scan_dir(user_id) / f"{token}.jpg"


def _scan_original_path(user_id: int, token: str) -> Path:
    return _scan_dir(user_id) / f"{token}-original.jpg"


def _scan_norm_corners(corners: list[tuple[float, float]] | None, width: int, height: int) -> list[dict] | None:
    if not corners or len(corners) != 4:
        return None
    return [
        {
            "x": max(0.0, min(1.0, float(x) / max(1, width))),
            "y": max(0.0, min(1.0, float(y) / max(1, height))),
        }
        for x, y in corners
    ]


def _scan_pixel_corners(corners: list | None, width: int, height: int) -> list[tuple[float, float]]:
    if not isinstance(corners, list) or len(corners) != 4:
        raise CustomBankError("请先调整纸张四角")
    out: list[tuple[float, float]] = []
    for item in corners:
        try:
            x = float(item.get("x"))
            y = float(item.get("y"))
        except (AttributeError, TypeError, ValueError) as exc:
            raise CustomBankError("纸张四角坐标不正确") from exc
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise CustomBankError("纸张四角超出图片范围")
        out.append((x * width, y * height))
    return out


def _scan_line_points(line: dict) -> list[tuple[float, float]]:
    raw = line.get("points")
    points: list[tuple[float, float]] = []
    if isinstance(raw, list):
        for item in raw[:4]:
            if isinstance(item, dict):
                try:
                    points.append((float(item["x"]), float(item["y"])))
                except (KeyError, TypeError, ValueError):
                    points = []
                    break
    if len(points) == 4:
        return points
    try:
        x0, y0 = float(line.get("x0") or 0), float(line.get("y0") or 0)
        x1, y1 = float(line.get("x1") or 0), float(line.get("y1") or 0)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    except (TypeError, ValueError):
        return []


def _scan_quad_from_lines(lines: list[dict], y0: float, y1: float, width: int, height: int) -> list[dict] | None:
    """Fit a slanted quadrilateral around the OCR lines of one question."""
    selected = []
    top_px, bottom_px = y0 * height, y1 * height
    for line in lines:
        try:
            cy = (float(line.get("y0") or 0) + float(line.get("y1") or 1)) / 2
        except (TypeError, ValueError):
            continue
        if top_px <= cy <= bottom_px:
            selected.append(line)
    if not selected:
        return None
    points: list[tuple[float, float]] = []
    for line in selected:
        points.extend(_scan_line_points(line))
    if len(points) < 4:
        return None
    tl = min(points, key=lambda p: p[0] + p[1])
    tr = max(points, key=lambda p: p[0] - p[1])
    br = max(points, key=lambda p: p[0] + p[1])
    bl = min(points, key=lambda p: p[0] - p[1])
    corners = [tl, tr, br, bl]
    cx = sum(p[0] for p in corners) / 4.0
    cy = sum(p[1] for p in corners) / 4.0
    out = []
    for x, y in corners:
        # 给 OCR 紧框留一点余量，避免斜边切到笔画。
        nx = cx + (x - cx) * 1.03
        ny = cy + (y - cy) * 1.03
        out.append({
            "x": max(0.0, min(1.0, nx / max(1, width))),
            "y": max(0.0, min(1.0, ny / max(1, height))),
        })
    return out


def _scan_candidates(img: Image.Image, lines: list[dict], cfg: dict | None) -> list[dict]:
    lines = _clean_question_lines(lines)
    items = _items_from_image_ocr(img, lines, cfg)
    candidates: list[dict] = []
    for idx, item in enumerate(items, 1):
        y0 = max(0.0, min(1.0, float(item.get("page_y0") or 0.0)))
        y1 = max(0.0, min(1.0, float(item.get("page_y1") or 1.0)))
        if y1 - y0 < 0.01:
            continue
        text = (item.get("text") or "").strip()
        first = (text.splitlines() or [""])[0][:80] if text else ""
        if _looks_non_question(text, first):
            continue
        quad = _scan_quad_from_lines(lines, y0, y1, img.width, img.height)
        if quad:
            xs = [p["x"] for p in quad]
            ys = [p["y"] for p in quad]
            box = {"x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)}
        else:
            box = {"x0": 0.0, "y0": y0, "x1": 1.0, "y1": y1}
            quad = [
                {"x": box["x0"], "y": box["y0"]},
                {"x": box["x1"], "y": box["y0"]},
                {"x": box["x1"], "y": box["y1"]},
                {"x": box["x0"], "y": box["y1"]},
            ]
        candidates.append({
            "id": f"c{idx}",
            "box": box,
            "quad": quad,
            "text": text[:6000],
            "title": first or f"题目 {idx}",
        })
    if not candidates and lines:
        text = "\n".join(l["text"] for l in lines).strip()
        if text:
            quad = _scan_quad_from_lines(lines, 0.0, 1.0, img.width, img.height)
            if not quad:
                quad = [
                    {"x": 0.0, "y": 0.0}, {"x": 1.0, "y": 0.0},
                    {"x": 1.0, "y": 1.0}, {"x": 0.0, "y": 1.0},
                ]
            xs = [p["x"] for p in quad]
            ys = [p["y"] for p in quad]
            candidates.append({
                "id": "c1",
                "box": {"x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)},
                "quad": quad,
                "text": text[:6000],
                "title": "整页题目",
            })
    return candidates


def _cleanup_scan_sessions(user_id: int) -> None:
    cutoff = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=7)).isoformat(timespec="seconds")
    with connect() as conn:
        rows = conn.execute(
            "SELECT token, image_path FROM scan_sessions WHERE user_id = ? AND created_at < ?",
            (user_id, cutoff),
        ).fetchall()
        for row in rows:
            for file_path in (
                SCAN_DIR / row["image_path"],
                _scan_original_path(user_id, row["token"]),
            ):
                try:
                    file_path.unlink()
                except OSError:
                    pass
        conn.execute("DELETE FROM scan_sessions WHERE user_id = ? AND created_at < ?", (user_id, cutoff))
        conn.commit()


def prepare_scan(user_id: int, filename: str, data: bytes, cfg: dict | None = None) -> dict:
    """保存原图和自动矫正图，返回四角调整和 OCR 自动切题所需信息。"""
    try:
        original = scan_utils.open_image(data)
    except Exception as exc:  # noqa: BLE001
        raise CustomBankError(f"扫描图片无法打开：{exc}") from exc
    if original.width < 80 or original.height < 80:
        raise CustomBankError("扫描图片太小，请重新拍摄")
    corners_px = scan_utils.detect_corners(original)
    if corners_px:
        img, _ = scan_utils.warp_document(original, corners_px, 0, True)
    else:
        img = original.copy()
    token = uuid.uuid4().hex
    path = _scan_image_path(user_id, token)
    original_path = _scan_original_path(user_id, token)
    original.save(original_path, format="JPEG", quality=92)
    img.save(path, format="JPEG", quality=92)
    norm_corners = _scan_norm_corners(corners_px, original.width, original.height)
    if not norm_corners:
        norm_corners = [
            {"x": 0.0, "y": 0.0}, {"x": 1.0, "y": 0.0},
            {"x": 1.0, "y": 1.0}, {"x": 0.0, "y": 1.0},
        ]
    lines = _clean_question_lines(_line_entries_from_ocr(img))
    candidates = _scan_candidates(img, lines, cfg)
    meta = {
        "filename": filename,
        "width": img.width,
        "height": img.height,
        "original_width": original.width,
        "original_height": original.height,
        "corners": norm_corners,
        "rotation": 0,
        "lines": lines,
        "scan": {"corrected": bool(corners_px), "corners": norm_corners, "rotation": 0},
        "created_at": now_iso(),
    }
    now = now_iso()
    with connect() as conn:
        conn.execute(
            "INSERT INTO scan_sessions (token, user_id, image_path, meta_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (token, user_id, f"{user_id}/{token}.jpg", json.dumps(meta, ensure_ascii=False), now),
        )
        conn.commit()
    _cleanup_scan_sessions(user_id)
    return {
        "ok": True,
        "token": token,
        "page_url": f"/api/custom-bank/scan/{token}/page",
        "original_url": f"/api/custom-bank/scan/{token}/original",
        "width": img.width,
        "height": img.height,
        "original_width": original.width,
        "original_height": original.height,
        "corners": norm_corners,
        "rotation": 0,
        "candidates": candidates,
        "corrected": bool(corners_px),
        "ocr_text": "\n".join(l["text"] for l in lines),
    }


def scan_page_image(user_id: int, token: str) -> tuple[bytes | None, str]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM scan_sessions WHERE token = ? AND user_id = ?", (token, user_id)
        ).fetchone()
    if not row:
        return None, ""
    path = SCAN_DIR / row["image_path"]
    if not path.is_file():
        return None, ""
    return path.read_bytes(), "image/jpeg"


def scan_original_image(user_id: int, token: str) -> tuple[bytes | None, str]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM scan_sessions WHERE token = ? AND user_id = ?", (token, user_id)
        ).fetchone()
    if not row:
        return None, ""
    path = _scan_original_path(user_id, token)
    if not path.is_file():
        return None, ""
    return path.read_bytes(), "image/jpeg"


def rewarp_scan(
    user_id: int,
    token: str,
    corners: list,
    rotation: int = 0,
    cfg: dict | None = None,
) -> dict:
    """按人工调整后的四角和旋转，从原图重新拉平、OCR、自动切题。"""
    with connect() as conn:
        session = conn.execute(
            "SELECT * FROM scan_sessions WHERE token = ? AND user_id = ?", (token, user_id)
        ).fetchone()
    if not session:
        raise CustomBankError("扫描会话不存在，可能已经保存或已过期")
    try:
        meta = json.loads(session["meta_json"] or "{}")
    except (TypeError, ValueError):
        meta = {}
    original_path = _scan_original_path(user_id, token)
    if not original_path.is_file():
        raise CustomBankError("原始扫描照片已不存在，请重新扫描")
    try:
        original = Image.open(original_path).convert("RGB")
    except Exception as exc:  # noqa: BLE001
        raise CustomBankError(f"原始扫描照片无法打开：{exc}") from exc
    corners_px = _scan_pixel_corners(corners, original.width, original.height)
    try:
        img, _ = scan_utils.warp_document(original, corners_px, rotation, True)
    except Exception as exc:  # noqa: BLE001
        raise CustomBankError(f"按当前四角拉平失败：{exc}") from exc
    path = _scan_image_path(user_id, token)
    img.save(path, format="JPEG", quality=92)
    norm_corners = _scan_norm_corners(corners_px, original.width, original.height) or corners
    lines = _clean_question_lines(_line_entries_from_ocr(img))
    candidates = _scan_candidates(img, lines, cfg)
    meta.update({
        "width": img.width,
        "height": img.height,
        "original_width": original.width,
        "original_height": original.height,
        "corners": norm_corners,
        "rotation": int(rotation or 0) % 360,
        "lines": lines,
        "scan": {"corrected": True, "corners": norm_corners, "rotation": int(rotation or 0) % 360},
    })
    with connect() as conn:
        conn.execute(
            "UPDATE scan_sessions SET meta_json = ? WHERE token = ? AND user_id = ?",
            (json.dumps(meta, ensure_ascii=False), token, user_id),
        )
        conn.commit()
    return {
        "ok": True,
        "token": token,
        "page_url": f"/api/custom-bank/scan/{token}/page",
        "original_url": f"/api/custom-bank/scan/{token}/original",
        "width": img.width,
        "height": img.height,
        "original_width": original.width,
        "original_height": original.height,
        "corners": norm_corners,
        "rotation": int(rotation or 0) % 360,
        "candidates": candidates,
        "corrected": True,
        "ocr_text": "\n".join(l["text"] for l in lines),
    }


def _scan_box_text(lines: list[dict], left: float, top: float, right: float, bottom: float) -> str:
    picked = []
    for line in lines:
        cx = (float(line.get("x0") or 0) + float(line.get("x1") or 0)) / 2
        cy = (float(line.get("y0") or 0) + float(line.get("y1") or 0)) / 2
        if left <= cx <= right and top <= cy <= bottom:
            picked.append(line)
    picked.sort(key=lambda l: (float(l.get("y0") or 0), float(l.get("x0") or 0)))
    return "\n".join(str(l.get("text") or "").strip() for l in picked if str(l.get("text") or "").strip())


def _scan_point_in_quad(px: float, py: float, quad: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(quad)
    for i in range(n):
        x1, y1 = quad[i]
        x2, y2 = quad[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_cross = (x2 - x1) * (py - y1) / (y2 - y1) + x1
            if px < x_cross:
                inside = not inside
    return inside


def _scan_quad_text(lines: list[dict], quad: list[tuple[float, float]]) -> str:
    picked = []
    for line in lines:
        cx = (float(line.get("x0") or 0) + float(line.get("x1") or 0)) / 2
        cy = (float(line.get("y0") or 0) + float(line.get("y1") or 0)) / 2
        if _scan_point_in_quad(cx, cy, quad):
            picked.append(line)
    picked.sort(key=lambda l: (float(l.get("y0") or 0), float(l.get("x0") or 0)))
    return "\n".join(str(l.get("text") or "").strip() for l in picked if str(l.get("text") or "").strip())


def commit_scan(
    user_id: int,
    token: str,
    boxes: list[dict],
    cfg: dict | None = None,
    add_to_mistakes: bool = False,
    folder_id: int | None = None,
) -> dict:
    """按自动候选或人工框选矩形裁题，保存为自定义题卡（即进入题库）。"""
    with connect() as conn:
        session = conn.execute(
            "SELECT * FROM scan_sessions WHERE token = ? AND user_id = ?", (token, user_id)
        ).fetchone()
    if not session:
        raise CustomBankError("扫描会话不存在，可能已经保存或已过期")
    try:
        meta = json.loads(session["meta_json"] or "{}")
    except (TypeError, ValueError):
        meta = {}
    path = SCAN_DIR / session["image_path"]
    if not path.is_file():
        raise CustomBankError("扫描档文件已不存在，请重新扫描")
    if not boxes:
        raise CustomBankError("请至少选择或框选一道题")
    if len(boxes) > 60:
        raise CustomBankError("一次最多保存 60 道题")
    if add_to_mistakes:
        from . import mistakes

        if folder_id is not None and not mistakes.folder_exists(user_id, folder_id):
            raise CustomBankError("错题集文件夹不存在")
    try:
        img = Image.open(path).convert("RGB")
    except Exception as exc:  # noqa: BLE001
        raise CustomBankError(f"扫描档无法打开：{exc}") from exc
    lines = meta.get("lines") if isinstance(meta.get("lines"), list) else []
    page_w, page_h = img.size
    items: list[dict] = []
    for box in boxes:
        quad_in = box.get("quad")
        quad_px: list[tuple[float, float]] | None = None
        if isinstance(quad_in, list) and len(quad_in) == 4:
            try:
                quad_px = [
                    (
                        max(0.0, min(1.0, float(p.get("x")))) * page_w,
                        max(0.0, min(1.0, float(p.get("y")))) * page_h,
                    )
                    for p in quad_in
                ]
            except (AttributeError, TypeError, ValueError):
                quad_px = None
        if quad_px:
            xs = [p[0] for p in quad_px]
            ys = [p[1] for p in quad_px]
            x0, x1 = min(xs) / page_w, max(xs) / page_w
            y0, y1 = min(ys) / page_h, max(ys) / page_h
            if x1 <= x0 or y1 <= y0:
                continue
            try:
                crop = scan_utils.warp_quad(img, quad_px)
            except Exception:  # noqa: BLE001
                continue
            text = _scan_quad_text(lines, quad_px)
        else:
            try:
                x0 = max(0.0, min(1.0, float(box.get("x0"))))
                y0 = max(0.0, min(1.0, float(box.get("y0"))))
                x1 = max(0.0, min(1.0, float(box.get("x1"))))
                y1 = max(0.0, min(1.0, float(box.get("y1"))))
            except (TypeError, ValueError):
                continue
            if x1 <= x0 or y1 <= y0:
                continue
            left, right = int(x0 * page_w), int(x1 * page_w)
            top, bottom = int(y0 * page_h), int(y1 * page_h)
            if right - left < 24 or bottom - top < 24:
                continue
            crop = img.crop((left, top, right, bottom))
            text = _scan_box_text(lines, left, top, right, bottom)
        if crop.width < 24 or crop.height < 24:
            continue
        if not text:
            text = "\n".join(l["text"] for l in _line_entries_from_ocr(crop) if l.get("text"))
        items.append({
            "page_no": 1,
            "page_y0": y0,
            "page_y1": y1,
            "image": crop,
            "text": text,
        })
    if not items:
        raise CustomBankError("框选区域太小，至少需要框住一道题")
    page_bytes = path.read_bytes()
    filename = "扫描档 " + _dt.datetime.now().strftime("%Y-%m-%d %H:%M") + ".jpg"
    source_id = create_source(user_id, filename, page_count=1)
    try:
        save_original(user_id, source_id, filename, page_bytes)
        try:
            items = _annotate_items(items, cfg)
        except Exception:
            # AI 补充分类失败不应阻止本地保存；保留 OCR 文本即可。
            pass
        cards: list[str] = []
        with connect() as conn:
            for idx, item in enumerate(items, 1):
                image = item.get("image")
                if image is None:
                    continue
                card_id = "uc-" + uuid.uuid4().hex[:12]
                image_filename = card_id + ".png"
                image.save(image_path(user_id, image_filename), format="PNG", optimize=True)
                cls = item.get("classification") or {}
                tags = cls.get("tags") or [{"id": "uncategorized", "name": "未分类"}]
                sid = cls.get("section_id") or ""
                title = cls.get("title") or ((item.get("text") or "").strip().splitlines()[0][:40] if item.get("text") else "")
                conn.execute(
                    "INSERT INTO custom_cards "
                    "(id, source_id, user_id, seq, page_no, page_y0, page_y1, image_filename, title, text, solution, section_id, tags_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        card_id,
                        source_id,
                        user_id,
                        idx,
                        1,
                        item.get("page_y0"),
                        item.get("page_y1"),
                        image_filename,
                        title,
                        (item.get("text") or "")[:8000],
                        (item.get("solution") or "")[:8000],
                        sid,
                        json.dumps(tags, ensure_ascii=False),
                        now_iso(),
                    ),
                )
                cards.append(card_id)
            if not cards:
                raise CustomBankError("没有生成题卡，请重新框选")
            conn.execute(
                "UPDATE custom_sources SET status = 'done', error = NULL, card_count = ?, page_count = 1 WHERE id = ?",
                (len(cards), source_id),
            )
            conn.commit()
        added_to_mistakes = 0
        if add_to_mistakes:
            from . import mistakes

            for card_id in cards:
                try:
                    mistakes.add_item(user_id, "custom", card_id, folder_id)
                    added_to_mistakes += 1
                except Exception:  # noqa: BLE001
                    continue
        with connect() as conn:
            conn.execute("DELETE FROM scan_sessions WHERE token = ? AND user_id = ?", (token, user_id))
            conn.commit()
        for file_path in (path, _scan_original_path(user_id, token)):
            try:
                file_path.unlink()
            except OSError:
                pass
        return {
            "ok": True,
            "source_id": source_id,
            "cards": cards,
            "card_count": len(cards),
            "mistakes_added": added_to_mistakes,
        }
    except Exception as exc:
        with connect() as conn:
            conn.execute(
                "UPDATE custom_sources SET status = 'error', error = ? WHERE id = ?",
                (str(exc)[:500], source_id),
            )
            conn.commit()
        if isinstance(exc, CustomBankError):
            raise
        raise CustomBankError(f"保存扫描题卡失败：{exc}") from exc


# ---------------------------------------------------------------- AI 识题、解题、打标签与落库
_NON_QUESTION_RE = re.compile(
    r"(试卷适用范围|试卷基本信息|考试形式与题型|考试说明|答题时间|满分\s*\d|评卷人|答题卡|"
    r"课程通知|结课|本试卷|试卷共|注意事项|评分标准|考试采用|闭卷|开卷|考试时间|"
    r"答题说明|考试纪律|考生须知|题号.{0,30}(总分|得分))"
)


def _looks_non_question(text: str, title: str = "") -> bool:
    t = f"{title}\n{text or ''}"
    if len((text or "").strip()) < 5:
        return True
    return bool(_NON_QUESTION_RE.search(t))


def _vision_annotate(cfg: dict, image: Image.Image, sections: str, catalog: str) -> dict | None:
    from . import llm

    if image is None:
        return None
    try:
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=88)
        data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        prompt = (
            "你是高数教研员。请看这张从用户题库切出来的题目截图，并完成：\n"
            "1. 判断它是否是一整道高数题；若它是试卷标题、考试说明、评分表、答题卡、目录、答案页、空白页，"
            "输出 is_question=false。\n"
            "2. 如果是一道题，识别完整题干和选项（question_text），并解出这道题，给出简洁但正确的答案和关键步骤（solution）。\n"
            "3. 从下面知识点卡中选 2-4 个最准确的 tag_ids；从下面小节中选一个 section_id。\n"
            "4. 给题目一个 8-20 字主题 title。\n"
            '只输出 JSON：{"is_question":true,"title":"...","question_text":"...","solution":"...",'
            '"section_id":"ch1-s7","tag_ids":["equivalent-infinitesimal"]}\n\n'
            "【小节】\n" + sections + "\n\n【知识点卡】\n" + catalog
        )
        answer = llm.call_vision(
            cfg,
            data_url,
            prompt,
            system="你是严谨的高数教研员，只输出合法 JSON。",
            model=cfg.get("vision_model"),
            timeout=100.0,
        )
        obj = llm.parse_json_block(answer)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(obj, dict):
        return None
    return {
        "is_question": bool(obj.get("is_question")),
        "title": str(obj.get("title") or "").strip()[:40],
        "question_text": _clean_text(str(obj.get("question_text") or "")).strip(),
        "solution": _clean_text(str(obj.get("solution") or "")).strip(),
        "section_id": str(obj.get("section_id") or "").strip(),
        "raw_tags": obj.get("tag_ids") if isinstance(obj.get("tag_ids"), list) else [],
    }


def _local_classification(items: list[dict]) -> list[dict]:
    for item in items:
        sid = tagging.local_section(item.get("text") or "")
        tags = tagging.tags_for_card({"stem": item.get("text") or "", "section_id": sid})
        title = (item.get("text") or "").strip().splitlines()[0][:40] if (item.get("text") or "").strip() else ""
        item["classification"] = {"section_id": sid, "tags": tags, "title": title}
    return items


def _annotate_items(items: list[dict], cfg: dict | None) -> list[dict]:
    """逐题：先用 OCR/视觉文字做本地兜底，再让 AI 看题图识题、解题、选知识点卡。"""
    _local_classification(items)
    if not cfg:
        for item in items:
            if _looks_non_question(item.get("text") or "", (item.get("classification") or {}).get("title") or ""):
                item["_skip"] = True
        return items
    sections = "\n".join(
        f"{s['id']} {s['title']}" for ch in kb.load_kb()["chapters"] for s in ch["sections"]
    )
    catalog = tagging.compact_catalog()

    def work(item: dict) -> dict:
        local = item.get("classification") or {}
        if _looks_non_question(item.get("text") or "", local.get("title") or ""):
            return {"_skip": True}
        res = _vision_annotate(cfg, item.get("image"), sections, catalog)
        if not res:
            return {}
        if not res.get("is_question"):
            # 视觉模型偶尔会把完整题也判成说明页；只有规则/标题也确认不是题才丢弃
            title = res.get("title") or local.get("title") or ""
            qtext = res.get("question_text") or item.get("text") or ""
            if _looks_non_question(qtext, title):
                return {"_skip": True}
            return {}
        sid = res.get("section_id") or ""
        if not kb.find_section(sid):
            sid = local.get("section_id") or tagging.local_section(res.get("question_text") or item.get("text") or "")
        tags = tagging.normalize_ai_tags(res.get("raw_tags") or [], sid) if sid else local.get("tags") or []
        title = res.get("title") or local.get("title") or ""
        item["text"] = (res.get("question_text") or item.get("text") or "").strip()
        item["solution"] = res.get("solution") or ""
        item["classification"] = {"section_id": sid, "tags": tags, "title": title}
        return {}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(work, items))
    for item, result in zip(items, results):
        if result.get("_skip"):
            item["_skip"] = True
    return items


def finish_upload(user_id: int, source_id: int, filename: str, data: bytes, cfg: dict | None) -> dict:
    try:
        save_original(user_id, source_id, filename, data)
        total_pages = source_file_page_count(filename, data)
        items = slice_source(filename, data, cfg)
        if not items:
            raise CustomBankError("没有识别出题目，请确认上传的是题目 PDF/图片，或图片清晰度足够")
        items = _annotate_items(items, cfg)
        items = [x for x in items if not x.get("_skip")]
        if not items:
            raise CustomBankError("没有识别出有效题目（试卷标题/说明/评分表已过滤）；请确认上传的是题目 PDF/图片")
        cards = []
        with connect() as conn:
            for idx, item in enumerate(items, 1):
                card_id = "uc-" + uuid.uuid4().hex[:12]
                image_filename = card_id + ".png"
                image = item.get("image")
                if image is None:
                    continue
                image.save(image_path(user_id, image_filename), format="PNG", optimize=True)
                cls = item.get("classification") or {}
                tags = cls.get("tags") or [{"id": "uncategorized", "name": "未分类"}]
                sid = cls.get("section_id") or ""
                title = cls.get("title") or ((item.get("text") or "").strip().splitlines()[0][:40] if item.get("text") else "")
                conn.execute(
                    "INSERT INTO custom_cards "
                    "(id, source_id, user_id, seq, page_no, page_y0, page_y1, image_filename, title, text, solution, section_id, tags_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        card_id,
                        source_id,
                        user_id,
                        idx,
                        int(item.get("page_no") or 0),
                        item.get("page_y0"),
                        item.get("page_y1"),
                        image_filename,
                        title,
                        (item.get("text") or "")[:8000],
                        (item.get("solution") or "")[:8000],
                        sid,
                        json.dumps(tags, ensure_ascii=False),
                        now_iso(),
                    ),
                )
                cards.append(card_id)
            page_count = total_pages or max([int(x.get("page_no") or 0) for x in items] or [0])
            conn.execute(
                "UPDATE custom_sources SET status = 'done', error = NULL, card_count = ?, page_count = ? WHERE id = ?",
                (len(cards), page_count, source_id),
            )
            conn.commit()
        return {"cards": len(cards), "page_count": page_count}
    except Exception as e:
        with connect() as conn:
            conn.execute(
                "UPDATE custom_sources SET status = 'error', error = ? WHERE id = ?",
                (str(e)[:500], source_id),
            )
            conn.commit()
        raise
