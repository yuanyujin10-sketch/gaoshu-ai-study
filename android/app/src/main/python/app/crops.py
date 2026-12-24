"""题卡题目截图：从教材/习题全解的扫描 PDF 页里按题号自动定位并裁出单题图片。

三份 md 是「图文检索版」，约一半题卡只有文字线索；完整内容在 `教材/` 的 PDF 扫描页里。
本模块用本地模板匹配 + 轻量文字识别找题号：

- 课后习题：题号左侧有一个小图标，用图标模板匹配定位，再识别图标右侧那一行拿到题号；
- 教材例题：加粗的「例」字做模板匹配（限制在页面左侧一带），再识别右侧文字拿到「例 N」。

找到题目起点后，裁到本页下一个题号（跨页时继续到下一页的第一个题号前）为止，并把
多页片段纵向拼成一张图，缓存到 `data/question_crops/{card_id}.png`。
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import numpy as np

from . import bank, config

CROP_DIR = config.CONTENT_DATA_DIR / "question_crops"
ASSETS_DIR = Path(__file__).with_name("bank_assets")

SCAN_SCALE = 1.4
OUT_SCALE = 2.0
ASSET_FILES = {"exercise": "ex_icon.png", "textbook_example": "tex_li.png"}
# 模板匹配的 x 范围（相对页宽）与分数阈值
X_RANGE = {"exercise": (0.0, 0.18), "textbook_example": (0.12, 0.20)}
SCORE_THRESHOLD = {"exercise": 0.60, "textbook_example": 0.78}


def _parse_marker_number(kind: str, text: str) -> int | None:
    clean = re.sub(r"\s+", "", text or "")
    if kind == "textbook_example":
        m = re.match(r"^[^例]{0,4}例(\d+)", clean)
        return int(m.group(1)) if m else None
    m = re.match(r"^[^\d]{0,4}(\d+)[.．、]", clean)
    return int(m.group(1)) if m else None


def target_number(card: dict) -> int | None:
    if card.get("type") == "textbook_example":
        m = re.search(r"例\s*(\d+)", card.get("number") or "")
    else:
        m = re.search(r"第\s*(\d+)\s*题", card.get("number") or "")
    return int(m.group(1)) if m else None


class MarkerFinder:
    """在扫描页里找题号（模板匹配 + 只识别候选行，整页不用 OCR）。"""

    def __init__(self) -> None:
        import cv2
        from rapidocr_onnxruntime import RapidOCR

        self.cv2 = cv2
        self.ocr = RapidOCR()
        self.templates: dict[str, np.ndarray] = {}
        from PIL import Image

        for kind, name in ASSET_FILES.items():
            path = ASSETS_DIR / name
            try:
                img = np.array(Image.open(path).convert("RGB"))
            except OSError as e:
                raise RuntimeError(f"缺少模板图片：{path}（{e}）") from e
            self.templates[kind] = img
        self.cache: dict[tuple[str, int], list[dict]] = {}
        self.full_cache: dict[tuple[str, int], list[dict]] = {}
        self._page_counts: dict[str, int] = {}

    def page_count(self, kind: str) -> int:
        if kind not in self._page_counts:
            try:
                import pypdfium2 as pdfium

                pdf = bank._find_pdf(kind)
                if pdf:
                    doc = pdfium.PdfDocument(str(pdf))
                    self._page_counts[kind] = len(doc)
                    doc.close()
                else:
                    self._page_counts[kind] = 0
            except Exception:  # noqa: BLE001
                self._page_counts[kind] = 0
        return self._page_counts[kind]

    def render(self, kind: str, page_no: int, scale: float) -> np.ndarray | None:
        try:
            import pypdfium2 as pdfium

            pdf = bank._find_pdf(kind)
            if not pdf:
                return None
            doc = pdfium.PdfDocument(str(pdf))
            try:
                if page_no < 1 or page_no > len(doc):
                    return None
                return np.array(doc[page_no - 1].render(scale=scale).to_pil().convert("RGB"))
            finally:
                doc.close()
        except Exception:  # noqa: BLE001
            return None

    def _recognize_marker(self, img: np.ndarray, kind: str, x: int, y: int) -> str:
        """识别标记行的文字；宽行识别失败时改用更紧的裁剪并放大（数字“9”常被读丢）。"""
        h, w = img.shape[:2]
        last_text = ""
        variants = [(-6, 36, 330, 1), (-6, 32, 100, 2), (-4, 30, 60, 3)]
        for dy0, dy1, width, upscale in variants:
            crop = img[max(0, y + dy0) : min(h, y + dy1), max(0, x - 10) : min(w, x + width)]
            if crop.size == 0:
                continue
            if upscale > 1:
                from PIL import Image

                crop = np.array(
                    Image.fromarray(crop).resize(
                        (crop.shape[1] * upscale, crop.shape[0] * upscale), Image.LANCZOS
                    )
                )
            text = ""
            try:
                rec, _ = self.ocr.text_recognizer([crop])
                if rec:
                    first = rec[0]
                    text = str(first[0]) if isinstance(first, (list, tuple)) and first else str(first)
            except Exception:  # noqa: BLE001
                text = ""
            text = (text or "").strip()
            if text:
                last_text = text
            if _parse_marker_number(kind, text) is not None:
                return text
        return last_text

    def markers(self, kind: str, page_no: int) -> list[dict]:
        key = (kind, page_no)
        if key in self.cache:
            return self.cache[key]
        img = self.render(kind, page_no, SCAN_SCALE)
        if img is None:
            self.cache[key] = []
            return []
        cv2 = self.cv2
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        tpl = self.templates[kind]
        tgray = cv2.cvtColor(tpl, cv2.COLOR_RGB2GRAY)
        res = cv2.matchTemplate(gray, tgray, cv2.TM_CCOEFF_NORMED)
        thr = SCORE_THRESHOLD[kind]
        ys, xs = np.where(res >= thr)
        cands = sorted(
            ((float(res[y, x]), int(x), int(y)) for y, x in zip(ys, xs)), reverse=True
        )
        xmin, xmax = X_RANGE[kind]
        groups: list[dict] = []
        for score, x, y in cands:
            if not (xmin * w <= x <= xmax * w):
                continue
            grp = next(
                (g for g in groups if abs(x - g["x"]) <= 24 and abs(y - g["y"]) <= 20), None
            )
            if grp is None:
                grp = {"x": x, "y": y, "cands": []}
                groups.append(grp)
            if len(grp["cands"]) < 5:
                grp["cands"].append((score, x, y))
            if len(groups) >= 25:
                break
        markers: list[dict] = []
        for grp in sorted(groups, key=lambda g: (g["y"], g["x"])):
            grp["cands"].sort(reverse=True)
            for _score, x, y in grp["cands"]:
                text = self._recognize_marker(img, kind, x, y)
                num = _parse_marker_number(kind, text)
                if num is not None:
                    markers.append({"x": grp["x"], "y": grp["y"], "number": num, "text": text[:60]})
                    break
        markers.sort(key=lambda m: m["y"])
        self.cache[key] = markers
        return markers

    def full_markers(self, kind: str, page_no: int) -> list[dict]:
        """整页 OCR 兜底：有些页面题号旁没有小图标（模板匹配不到），用整页文字定位题号行。"""
        key = (kind, page_no)
        if key in self.full_cache:
            return self.full_cache[key]
        img = self.render(kind, page_no, SCAN_SCALE)
        if img is None:
            self.full_cache[key] = []
            return []
        h, w = img.shape[:2]
        markers: list[dict] = []
        try:
            result, _ = self.ocr(img)
        except Exception:  # noqa: BLE001
            result = None
        for box, text, _score in result or []:
            try:
                x0 = min(float(pt[0]) for pt in box)
                y0 = min(float(pt[1]) for pt in box)
            except (TypeError, ValueError, IndexError):
                continue
            text = str(text or "").strip()
            if kind == "exercise":
                if x0 > w * 0.17:
                    continue
            else:
                if x0 > w * 0.25:
                    continue
            num = _parse_marker_number(kind, text)
            if num is not None:
                markers.append(
                    {"x": int(x0), "y": int(y0), "number": num, "text": text[:60], "full": True}
                )
        markers.sort(key=lambda m: (m["y"], m["x"]))
        self.full_cache[key] = markers
        return markers

    def find_start(self, card: dict) -> tuple[int, dict] | None:
        """题目起点：md 页上下文通常已是题目起始页，优先看该页，再向前后找；无图标页用整页 OCR 兜底。"""
        p = int(card.get("pdf_page") or 0)
        kind = card.get("type")
        target = target_number(card)
        if not p or target is None or kind not in ASSET_FILES:
            return None
        n = self.page_count(kind)
        order: list[int] = []
        for delta in (0, -1, -2, -3, -4, 1, -5):
            q = p + delta
            if 1 <= q <= n and q not in order:
                order.append(q)
        for q in order:
            icon_markers = self.markers(kind, q)
            for m in icon_markers:
                if m["number"] == target:
                    return q, m
            # 整页 OCR 兜底：图标模板可能读错题号（如 5 读成 25、例 3 读成 31），或页面本就没有图标
            for m in self.full_markers(kind, q):
                if m["number"] == target:
                    return q, m
        return None


def _dark_rows(gray: np.ndarray, min_pixels: int = 3) -> np.ndarray:
    return (gray < 180).sum(axis=1) >= min_pixels


def _segments(finder: MarkerFinder, card: dict, start_page: int, start_marker: dict) -> list[dict]:
    """返回从题目起点到下一个题号（或链接页末）之间的页片段。"""
    kind = card["type"]
    p = int(card.get("pdf_page") or start_page)
    n = finder.page_count(kind)
    # 题目的 md 页链接有时指向题目结尾/中段，甚至早于题目开始页；多留一页，避免解答在下一页时被截断
    last_page = min(n, max(p, start_page) + 1)
    segs: list[dict] = []
    for q in range(start_page, last_page + 1):
        marks = finder.markers(kind, q)
        if q == start_page:
            y0 = start_marker["y"] - 6
            below = [m for m in marks if m["y"] > start_marker["y"] + 8]
            if below:
                y1 = below[0]["y"] - 6
                end_here = True
            else:
                y1 = None
                end_here = q == last_page
        else:
            y0 = None
            if marks:
                y1 = marks[0]["y"] - 6
                end_here = True
            else:
                y1 = None
                end_here = q == last_page
        segs.append({"page": q, "y0": y0, "y1": y1, "end_here": end_here})
        if end_here:
            break
    return segs


def _trim_x(seg: np.ndarray) -> np.ndarray:
    gray = seg.mean(axis=2)
    cols = (gray < 200).sum(axis=0) >= 2
    if not cols.any():
        return seg
    idx = np.where(cols)[0]
    x0 = max(0, int(idx[0]) - 10)
    x1 = min(seg.shape[1], int(idx[-1]) + 11)
    return seg[:, x0:x1]


def _render_segment(finder: MarkerFinder, kind: str, page_no: int, y0_scan, y1_scan) -> np.ndarray | None:
    scan = finder.render(kind, page_no, SCAN_SCALE)
    out = finder.render(kind, page_no, OUT_SCALE)
    if scan is None or out is None:
        return None
    hs, ws = scan.shape[:2]
    ho, wo = out.shape[:2]
    gray = scan.mean(axis=2)
    rows = _dark_rows(gray)
    if y0_scan is None:
        # 续页：跳过页眉（章节标题 + 横线），从第一行有内容的地方开始
        start = max(0, int(hs * 0.085))
        candidates = np.where(rows[start:])[0]
        y0_scan = start + int(candidates[0]) - 6 if len(candidates) else start
    if y1_scan is None:
        # 到本页末尾：教材页底部有页码页脚，要裁掉；习题全解的页脚在页眉，底部基本是正文
        bottom_cut = 0.07 if kind == "textbook_example" else 0.015
        y1_scan = hs - int(hs * bottom_cut)
    y0_scan = max(0, int(y0_scan))
    y1_scan = min(hs, int(y1_scan))
    if y1_scan <= y0_scan + 12:
        return None
    sy = ho / hs
    y0o = max(0, int(y0_scan * sy))
    y1o = min(ho, int(y1_scan * sy))
    if y1o <= y0o + 8:
        return None
    seg = out[y0o:y1o, :, :]
    return _trim_x(seg)


def build_card_crop(finder: MarkerFinder, card: dict) -> dict:
    """为一张题卡生成裁剪图；成功返回 {ok: True, ...}。"""
    found = finder.find_start(card)
    if not found:
        return {"id": card["id"], "ok": False, "reason": "未定位到题号"}
    start_page, start_marker = found
    segs = _segments(finder, card, start_page, start_marker)
    parts: list[np.ndarray] = []
    for s in segs:
        if s["page"] == start_page:
            y0, y1 = s["y0"], s["y1"]
        else:
            y0, y1 = None, s["y1"]
        seg = _render_segment(finder, card["type"], s["page"], y0, y1)
        if seg is not None:
            parts.append(seg)
    if not parts:
        return {"id": card["id"], "ok": False, "reason": "裁剪为空"}
    width = max(p.shape[1] for p in parts)
    gap = 16
    height = sum(p.shape[0] for p in parts) + gap * (len(parts) - 1)
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    y = 0
    for p in parts:
        canvas[y : y + p.shape[0], : p.shape[1]] = p
        y += p.shape[0] + gap
    CROP_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CROP_DIR / f"{card['id']}.png"
    pages = [s["page"] for s in segs]
    book_pages = None
    if card.get("book_page") and card.get("pdf_page"):
        offset = int(card["book_page"]) - int(card["pdf_page"])
        book_pages = [q + offset for q in pages]
    try:
        from PIL import Image

        # 题卡图重建后，旧的“题目拆分”缓存失效
        for suffix in ("_q.png", "_q.json"):
            try:
                (CROP_DIR / f"{card['id']}{suffix}").unlink()
            except OSError:
                pass
        Image.fromarray(canvas).save(out_path, format="PNG", optimize=True)
        meta = {
            "card_id": card["id"],
            "pages": pages,
            "book_pages": book_pages,
            "size": [width, height],
            "coord": card.get("coord"),
            "coord_long": card.get("coord_long"),
            "heading_path": card.get("heading_path"),
            "md_file": card.get("md_file"),
            "md_line": card.get("md_line"),
            "start_page": start_page,
        }
        (CROP_DIR / f"{card['id']}.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )
    except Exception as e:  # noqa: BLE001
        return {"id": card["id"], "ok": False, "reason": f"保存失败：{e}"}
    return {
        "id": card["id"],
        "ok": True,
        "pages": pages,
        "book_pages": book_pages,
        "size": [width, height],
    }


def crop_url_path(card_id: str) -> Path:
    return CROP_DIR / f"{card_id}.png"


def crop_meta(card_id: str) -> dict:
    p = CROP_DIR / f"{card_id}.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def delete_crop(card_id: str) -> None:
    for suffix in (".png", ".json", "_q.png", "_q.json"):
        p = CROP_DIR / f"{card_id}{suffix}"
        try:
            p.unlink()
        except OSError:
            pass


QUESTION_SPLIT_RE = re.compile(r"^(解|证)(?!明)")
_question_lock = threading.Lock()

# “解 / 证”作答标签的模板。先做便宜的模板匹配；匹配不到再退回整图 OCR。
# 样例来自不同字号/版面的题卡；抽题时不能每张都等 OCR。
SOLUTION_TEMPLATE_FILES = {
    "jie_a": "solution_jie_a.png",
    "jie_b": "solution_jie_b.png",
    "jie_c": "solution_jie_c.png",
    "zheng_a": "solution_zheng_a.png",
}
SOLUTION_TEMPLATE_SCALES = (0.85, 0.95, 1.05, 1.15)
SOLUTION_TEMPLATE_THRESHOLD = 0.86
_solution_templates: list[tuple[str, np.ndarray]] | None = None
_solution_templates_lock = threading.Lock()


def _native_solution_marker(img: np.ndarray) -> float | None:
    """Fallback for Android: use ML Kit lines when OpenCV/RapidOCR are unavailable."""
    try:
        from PIL import Image
        from . import mobile_native

        entries = mobile_native.ocr_entries(Image.fromarray(img))
    except Exception:  # noqa: BLE001
        return None
    if not entries:
        return None
    h, w = img.shape[:2]
    candidates: list[float] = []
    for item in entries:
        text = re.sub(r"\s+", "", str(item.get("text") or ""))
        if not QUESTION_SPLIT_RE.match(text):
            continue
        try:
            x0 = float(item.get("x0"))
            y0 = float(item.get("y0"))
        except (TypeError, ValueError):
            continue
        if y0 < max(18.0, h * 0.025):
            continue
        if x0 > w * 0.36:
            continue
        candidates.append(y0)
    return min(candidates) if candidates else None


def _get_solution_templates() -> list[tuple[str, np.ndarray]]:
    global _solution_templates
    if _solution_templates is None:
        with _solution_templates_lock:
            if _solution_templates is None:
                from PIL import Image

                items: list[tuple[str, np.ndarray]] = []
                for name, filename in SOLUTION_TEMPLATE_FILES.items():
                    path = ASSETS_DIR / filename
                    try:
                        gray = np.array(Image.open(path).convert("L"))
                    except OSError as e:
                        raise RuntimeError(f"缺少作答标签模板：{path}（{e}）") from e
                    items.append((name, gray))
                _solution_templates = items
    return _solution_templates


def _fast_solution_marker(img: np.ndarray) -> tuple[float, int, int, str] | None:
    """用模板在题卡截图左侧找“解 / 证”标签，返回 (score, y, x, 模板名)。"""
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    h, w = gray.shape[:2]
    min_y = max(18, int(h * 0.025))
    max_x = max(1, int(w * 0.28))
    best: tuple[float, int, int, str] | None = None
    for name, tmpl in _get_solution_templates():
        for scale in SOLUTION_TEMPLATE_SCALES:
            t = cv2.resize(tmpl, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
            if t.shape[0] >= h or t.shape[1] >= w:
                continue
            res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
            res[:, max_x:] = -1
            if min_y > 0:
                res[:min_y, :] = -1
            _, score, _, loc = cv2.minMaxLoc(res)
            if best is None or score > best[0]:
                best = (float(score), int(loc[1]), int(loc[0]), name)
    if best is not None and best[0] >= SOLUTION_TEMPLATE_THRESHOLD:
        return best
    return None


def _save_question_image(card_id: str, img: np.ndarray, top: int, method: str) -> bool:
    try:
        from PIL import Image as PILImage

        PILImage.fromarray(img[:top, :, :]).save(
            CROP_DIR / f"{card_id}_q.png", format="PNG", optimize=True
        )
        (CROP_DIR / f"{card_id}_q.json").write_text(
            json.dumps(
                {"ok": True, "split_y": top, "height": top, "method": method},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except Exception:  # noqa: BLE001
        return False
    return True


def question_image_path(card_id: str) -> Path:
    return CROP_DIR / f"{card_id}_q.png"


def answer_image_path(card_id: str) -> Path:
    return CROP_DIR / f"{card_id}_a.png"


def answer_image(card_id: str) -> bool:
    """从单题截图里切出解析部分（题目/解析拆分之后），供模拟卷参考答案使用。"""
    path = answer_image_path(card_id)
    if path.exists() and path.stat().st_size > 1000:
        return True
    if not question_image(card_id):
        return False
    full = crop_url_path(card_id)
    qjson = CROP_DIR / f"{card_id}_q.json"
    if not full.exists() or not qjson.exists():
        return False
    try:
        meta = json.loads(qjson.read_text(encoding="utf-8"))
        split_y = int(meta.get("split_y") or 0)
        from PIL import Image

        img = Image.open(full).convert("RGB")
        w, h = img.size
        if split_y <= 0 or split_y >= h - 8:
            return False
        answer = img.crop((0, split_y, w, h))
        CROP_DIR.mkdir(parents=True, exist_ok=True)
        answer.save(path, format="PNG", optimize=True)
        return path.stat().st_size > 1000
    except Exception:  # noqa: BLE001
        return False


def question_image(card_id: str) -> bool:
    """从单题截图中分离出“题目”部分（解析起始行之前），供抽题模式遮挡答案。

    先用“解 / 证”字形模板做毫秒级匹配，置信度不够才退回整图 OCR；结果缓存为
    `{id}_q.png`，找不到则缓存失败标记，抽题页会回退显示完整题卡。
    """
    crop_path = crop_url_path(card_id)
    if not crop_path.exists():
        return False
    qpath = question_image_path(card_id)
    qjson = CROP_DIR / f"{card_id}_q.json"
    if qpath.exists():
        return True
    if qjson.exists():
        return False
    try:
        from PIL import Image

        img = np.array(Image.open(crop_path).convert("RGB"))
    except Exception:  # noqa: BLE001
        return False
    h, w = img.shape[:2]
    # 绝大多数题卡用模板就能定位“解/证”，不用等整图 OCR。
    fast = None
    try:
        fast = _fast_solution_marker(img)
    except Exception:  # noqa: BLE001
        fast = None
    if fast is not None:
        top = max(1, int(fast[1]) - 8)
        if top >= 20 and _save_question_image(card_id, img, top, f"template:{fast[3]}"):
            return True
    native_y = _native_solution_marker(img)
    if native_y is not None:
        top = max(1, int(native_y) - 8)
        if top >= 20 and _save_question_image(card_id, img, top, "mlkit"):
            return True
    result = None
    try:
        with _question_lock:
            result, _ = get_finder().ocr(img, text_score=0.05)
    except Exception:  # noqa: BLE001
        result = None
    candidates: list[tuple[float, str]] = []
    for box, text, _score in result or []:
        t = str(text or "").strip()
        if not QUESTION_SPLIT_RE.match(t):
            continue
        try:
            y0 = min(float(pt[1]) for pt in box)
            x0 = min(float(pt[0]) for pt in box)
        except (TypeError, ValueError, IndexError):
            continue
        # 题目第一行可能恰好以“证明/解方程”开头；解析标签通常在下一行
        if y0 < max(18.0, h * 0.025):
            continue
        if x0 > w * 0.36:
            continue
        candidates.append((y0, t))
    if not candidates:
        try:
            qjson.write_text(json.dumps({"ok": False, "reason": "no solution marker"}), encoding="utf-8")
        except OSError:
            pass
        return False
    y0 = min(c[0] for c in candidates)
    top = max(1, int(y0) - 8)
    if top < 20:
        return False
    return _save_question_image(card_id, img, top, "ocr")


def has_crop(card_id: str) -> bool:
    p = crop_url_path(card_id)
    return p.exists() and p.stat().st_size > 1000


_finder: MarkerFinder | None = None
_finder_lock = threading.Lock()
_build_lock = threading.Lock()


def get_finder() -> MarkerFinder:
    global _finder
    if _finder is None:
        with _finder_lock:
            if _finder is None:
                _finder = MarkerFinder()
    return _finder


def ensure_crop(card: dict) -> bool:
    """按需生成单张题卡截图（供接口兜底）；已存在则直接返回。"""
    if not card or not card.get("incomplete") or not card.get("pdf_page"):
        return False
    if has_crop(card["id"]):
        return True
    with _build_lock:
        if has_crop(card["id"]):
            return True
        result = build_card_crop(get_finder(), card)
        return bool(result.get("ok"))


def card_ids_for_batch() -> list[str]:
    data = bank.load_bank()
    return [
        c["id"]
        for c in data["cards"]
        if c.get("incomplete") and c.get("pdf_page") and c["type"] in ASSET_FILES
    ]
