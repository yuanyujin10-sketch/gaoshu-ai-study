"""题库：从 AI炼化/ 的教材与习题全解抽取题卡，按知识点（小节）归类，并提供检索。

- 教材例题：教材 md 里 `**例 N**` 开头；原书讲解大多和题目写在同一段，合并展示
- 课后习题：习题全解 md 里 `**N.**` 开头，带 `**解**`/`**证**` 等解答标记的拆成题干+解答
- 扫描质量：正文含省略号（… / ...）、检索线索词或引用插图（图 X-X/如图）的题卡一律标记为扫描不成功（incomplete），
  展示时改用单题截图；其余 37 张 `text_ok` 才参与 AI 卡检索
- 页与坐标：每个题卡用 md 中最近一个“原书第 X 页 · PDF 第 Y 页”页标记反推起始页，
  用 `##` / `###` 大小标题路径 + 题号生成 `coord_long`，并按“章-节-例序号/题序号”生成唯一 `coord`（1-1-例3 / 5-1-第5题 / 5-总习题-第5题；重复题号加（1）（2）），并记录 `md_line`
- 知识点映射：题卡 → 章节/小节；速成课每个知识点 → 教材小节（自动 BM25 映射）
"""
from __future__ import annotations

import io
import json
import re
import threading
from collections import Counter, defaultdict
from pathlib import Path

from . import config, kb

BANK_PATH = config.CONTENT_DATA_DIR / "question_bank.json"
# PDFium 的页面渲染不是线程安全的；两个页请求并发时可能偶发失败。
_PDF_RENDER_LOCK = threading.Lock()
PAGE_CACHE_DIR = config.CONTENT_DATA_DIR / "page_cache"


def _read_cached_image(prefix: str) -> bytes | None:
    for ext in (".jpg", ".jpeg", ".png"):
        path = PAGE_CACHE_DIR / f"{prefix}{ext}"
        if path.exists():
            try:
                return path.read_bytes()
            except OSError:
                pass
    return None

EXAMPLE_RE = re.compile(r"^\*\*例\s*(\d+)\*\*[\s　]*(.*)$")
SOLUTION_RE = re.compile(r"^\*\*(解|证|证明|解答|答案|答|分析|注|评注)\*\*")
HEADING_RE = re.compile(r"^#{2,5}\s+")
PAGE_RE = re.compile(r"PDF\s*第\s*(\d+)\s*页")
PAGE_LINK_RE = re.compile(r"原书第\s*(\d+)\s*页\s*·\s*PDF\s*第\s*(\d+)\s*页")
TEXT_BAD_MARKERS = ("文字检索稿", "原页图", "小题线索", "符号线索", "题号线索", "检索稿")


def _page_number(lines: list[str]) -> int | None:
    for line in lines:
        m = PAGE_RE.search(line)
        if m:
            return int(m.group(1))
    return None


def _scan_failed(raw_text: str) -> bool:
    """扫描不成功：正文含省略号、检索线索词、或引用了书里的插图，就按不完整处理。

    用户定的规则是“有省略号的一律视为扫描不成功，改成截图”；线索词卡片同样没有完整文字；
    “图 1-1 / 如图”这类引用在纯文本里没有图片可看，也只有截图能还原。
    """
    if "…" in raw_text or "..." in raw_text:
        return True
    if re.search(r"图\s*\d", raw_text) or "如图" in raw_text:
        return True
    return any(marker in raw_text for marker in TEXT_BAD_MARKERS)


def _line_context(lines: list[str]) -> tuple[list[int | None], list[int | None], list[list[str]]]:
    """逐行维护 md 的上下文：最近的原书页 / PDF 页，最近的一二级标题（大小标题）。

    页链接（`原书第 X 页 · PDF 第 Y 页`）是页面级标记；题目起始行前面最近的页链接才是题目起始页。
    标题路径用 `##` / `###` 两级，正好对应 md 素材里的“大小标题”，作为题卡坐标。
    """
    n = len(lines)
    pages: list[int | None] = [None] * n
    books: list[int | None] = [None] * n
    paths: list[list[str]] = [[] for _ in range(n)]
    pdf = book = None
    h2 = h3 = None
    heading_re = re.compile(r"^(#{2,3})\s+(.+?)\s*$")
    for i, line in enumerate(lines):
        m = PAGE_LINK_RE.search(line)
        if m:
            book = int(m.group(1))
            pdf = int(m.group(2))
        hm = heading_re.match(line)
        if hm:
            if hm.group(1) == "##":
                h2 = hm.group(2).strip()
                h3 = None
            else:
                h3 = hm.group(2).strip()
        pages[i] = pdf
        books[i] = book
        paths[i] = [x for x in (h2, h3) if x]
    return pages, books, paths


def _problem_starts(lines: list[str], start: int, end: int) -> list[int]:
    return [i for i in range(start - 1, end) if kb.PROBLEM_RE.match(lines[i])]


def _coord(prefix: str, path: list[str], suffix: str) -> str:
    parts = [prefix] + [p for p in path if p] + [suffix]
    return " / ".join(parts)


def _compact_coord(card: dict) -> str:
    """题目坐标按“章-节-例序号/题序号”展开：教材 1-1-例3；习题 5-1-第5题；总习题 5-总习题-第5题。"""
    chap = re.search(r"ch(\d+)", card.get("chapter_id") or "")
    sec = re.search(r"-s(\d+)", card.get("section_id") or "")
    if card.get("type") == "textbook_example":
        m = re.search(r"例\s*(\d+)", card.get("number") or "")
        if m and chap and sec:
            return f"{int(chap.group(1))}-{int(sec.group(1))}-例{int(m.group(1))}"
        return card.get("coord") or ""
    m = re.match(r"习题\s*(\d+)\s*-\s*(\d+)\s*第\s*(\d+)\s*题", card.get("number") or "")
    if m:
        return f"{int(m.group(1))}-{int(m.group(2))}-第{int(m.group(3))}题"
    m = re.match(r"总习题\s*([一二三四五六七])\s*第\s*(\d+)\s*题", card.get("number") or "")
    if m:
        cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}
        ch = int(chap.group(1)) if chap else cn.get(m.group(1), 0)
        return f"{ch}-总习题-第{int(m.group(2))}题"
    return card.get("coord") or ""


def _clean_block(lines: list[str]) -> str:
    kept = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[原书第") or stripped.startswith("原书第"):
            continue
        if "原页图" in line:
            continue
        if stripped.startswith(">") and "文字检索稿" in line:
            continue
        kept.append(line)
    return kb.clean_md("\n".join(kept)).strip()


def _split_solution(lines: list[str]) -> tuple[str, str, bool]:
    """返回 (题干, 解答, 是否合并文本)。找不到解答标记时整块作为题干，combined=True。"""
    for i, line in enumerate(lines):
        if SOLUTION_RE.match(line):
            stem = _clean_block(lines[:i])
            sol = _clean_block(lines[i:])
            return stem, sol, False
    return _clean_block(lines), "", True


def _textbook_titles() -> tuple[dict, dict]:
    data = kb.load_kb()
    ch_titles = {c["id"]: c["title"] for c in data["chapters"]}
    sec_info = {}
    for c in data["chapters"]:
        for s in c["sections"]:
            sec_info[s["id"]] = {
                "chapter_id": c["id"],
                "chapter_title": c["title"],
                "section_title": s["title"],
            }
    return ch_titles, sec_info


def build_bank() -> dict:
    chapters = kb.load_kb()["chapters"]
    ch_titles, sec_info = _textbook_titles()
    tb_lines = kb._read_lines(kb.TEXTBOOK_FILE)
    ex_lines = kb._read_lines(kb.EXERCISE_FILE)
    tb_pages, tb_books, tb_paths = _line_context(tb_lines)
    ex_pages, ex_books, ex_paths = _line_context(ex_lines)

    cards: list[dict] = []

    # ---------------- 教材例题（按小节范围抽取）
    tb_seq = 0
    for ch in chapters:
        for sec in ch["sections"]:
            start = sec["line_start"] - 1
            end = sec["line_end"]
            i = start
            while i < end:
                m = EXAMPLE_RE.match(tb_lines[i])
                if not m:
                    i += 1
                    continue
                # 例题块：到下一个例题 / 下一个 2~5 级标题 / 小节结束
                j = i + 1
                while j < end:
                    if EXAMPLE_RE.match(tb_lines[j]):
                        break
                    if HEADING_RE.match(tb_lines[j]):
                        break
                    j += 1
                block = list(tb_lines[i:j])
                raw_block = "\n".join(block)
                page = tb_pages[i] or _page_number(block)
                book_page = tb_books[i]
                path = tb_paths[i] or [ch["title"], sec["title"]]
                coord = _coord("教材", path, f"例 {m.group(1)}")
                md_line = i + 1
                # 去掉 **例 N** 前缀，避免题干重复显示题号
                block[0] = EXAMPLE_RE.sub(lambda mm: mm.group(2), block[0], count=1)
                stem, sol, combined = _split_solution(block)
                incomplete = _scan_failed(raw_block) or not (stem or sol).strip()
                tb_seq += 1
                cards.append(
                    {
                        "id": f"tb-{tb_seq:04d}",
                        "type": "textbook_example",
                        "source": "教材例题",
                        "number": f"例 {m.group(1)}",
                        "chapter_id": ch["id"],
                        "chapter_title": ch["title"],
                        "section_id": sec["id"],
                        "section_title": sec["title"],
                        "stem": stem,
                        "solution": sol,
                        "combined": combined,
                        "pdf_page": page,
                        "book_page": book_page,
                        "heading_path": path,
                        "md_file": kb.TEXTBOOK_FILE,
                        "md_line": md_line,
                        "coord": coord,
                        "incomplete": incomplete,
                        "text_ok": not incomplete,
                    }
                )
                i = j

    # ---------------- 课后习题（从习题全解抽取）
    ex_sets = kb._parse_exercises(ex_lines, chapters)
    ex_seq = 0
    for s in ex_sets:
        blocks = kb._problem_blocks(ex_lines, s["line_start"], s["line_end"])
        starts = _problem_starts(ex_lines, s["line_start"], s["line_end"])
        ch_id = s.get("chapter_id")
        sec_id = s.get("section_id")
        info = sec_info.get(sec_id) if sec_id else None
        chapter_title = info["chapter_title"] if info else ch_titles.get(ch_id, "")
        section_title = info["section_title"] if info else ""
        for k, (label, md) in enumerate(blocks):
            lines = md.splitlines()
            start_idx = starts[k] if k < len(starts) else None
            page = (ex_pages[start_idx] if start_idx is not None else None) or _page_number(lines)
            book_page = ex_books[start_idx] if start_idx is not None else None
            path = ex_paths[start_idx] if start_idx is not None else []
            if not path:
                path = [chapter_title, s["label"]]
            md_line = (start_idx + 1) if start_idx is not None else None
            raw_block = md
            # 去掉题号前缀 **N.**，题号单独存
            if lines:
                lines[0] = re.sub(r"^\*\*\d+\.\*\*[\s　]*", "", lines[0], count=1)
            stem, sol, combined = _split_solution(lines)
            if not stem and not sol:
                continue
            ex_seq += 1
            set_label = s["label"]
            incomplete = _scan_failed(raw_block) or not (stem or sol).strip()
            cards.append(
                {
                    "id": f"ex-{ex_seq:04d}",
                    "type": "exercise",
                    "source": "课后习题",
                    "number": f"{set_label} 第{label}题",
                    "chapter_id": ch_id,
                    "chapter_title": chapter_title,
                    "section_id": sec_id,
                    "section_title": section_title,
                    "stem": stem,
                    "solution": sol,
                    "combined": combined,
                    "pdf_page": page,
                    "book_page": book_page,
                    "heading_path": path,
                    "md_file": kb.EXERCISE_FILE,
                    "md_line": md_line,
                    "coord": _coord("习题全解", path, f"第{label}题"),
                    "incomplete": incomplete,
                    "text_ok": not incomplete,
                }
            )

    # ---------------- 坐标：按“章-节-例序号/题序号”展开；保留 md 大小标题全路径在 coord_long
    for c in cards:
        long_coord = c["coord"]
        c["coord_long"] = long_coord
        compact = _compact_coord(c)
        if compact:
            c["coord"] = compact

    # ---------------- 坐标去重：md 里同一标题下存在重复题号（OCR/原书重号）时按出现顺序加（1）（2）
    coord_counts = Counter(c["coord"] for c in cards)
    coord_seen: dict[str, int] = defaultdict(int)
    for c in cards:
        base = c["coord"]
        c["coord_base"] = base
        if coord_counts[base] > 1:
            coord_seen[base] += 1
            c["coord"] = f"{base}（{coord_seen[base]}）"

    # ---------------- 速成课知识点 -> 教材小节 映射（BM25）
    section_docs = []
    section_ids = []
    for ch in chapters:
        for sec in ch["sections"]:
            body = kb.clean_md("\n".join(tb_lines[sec["line_start"] - 1 : sec["line_end"]]))
            text = f"{ch['title']} {sec['title']}\n{body[:1600]}"
            section_docs.append({"text": text})
            section_ids.append(sec["id"])
    sec_index = kb._BM25(section_docs)

    kb_data = kb.load_kb()
    topic_sections: dict[str, list[str]] = {}
    topics_by_section: dict[str, list[dict]] = defaultdict(list)
    for lec in kb_data["lectures"]:
        detail = kb.lecture_detail(lec["id"])
        if not detail:
            continue
        chap_ids = set(lec.get("chapter_ids") or [])
        for idx, topic in enumerate(detail["sections"]):
            q = (topic["title"] + " " + topic["content"][:800]).strip()
            ranked = sec_index.search(q, 8)
            picks: list[str] = []
            for doc_i, _score in ranked:
                sid = section_ids[doc_i]
                if chap_ids and sid.split("-")[0] not in chap_ids:
                    continue
                if sid not in picks:
                    picks.append(sid)
                if len(picks) >= 2:
                    break
            # 限定在本讲章节内；抽不到就用本讲章节下猜一个
            key = f"{lec['id']}|{idx}"
            topic_sections[key] = picks
            for sid in picks:
                topics_by_section[sid].append(
                    {
                        "lecture_id": lec["id"],
                        "lecture_title": lec["title"],
                        "topic_index": idx,
                        "title": topic["title"],
                    }
                )

    bank = {
        "cards": cards,
        "topic_sections": topic_sections,
        "topics_by_section": {k: v for k, v in topics_by_section.items()},
        "stats": {
            "total_cards": len(cards),
            "textbook_examples": sum(1 for c in cards if c["type"] == "textbook_example"),
            "exercises": sum(1 for c in cards if c["type"] == "exercise"),
            "cards_with_separate_solution": sum(1 for c in cards if c["solution"]),
            "cards_incomplete_text": sum(1 for c in cards if c.get("incomplete")),
            "cards_text_ok": sum(1 for c in cards if c.get("text_ok")),
            "cards_with_page": sum(1 for c in cards if c.get("pdf_page")),
            "cards_with_book_page": sum(1 for c in cards if c.get("book_page")),
            "cards_with_coord": sum(1 for c in cards if c.get("coord")),
            "unique_coords": len({c.get("coord") for c in cards if c.get("coord")}),
            "topics_mapped": sum(1 for v in topic_sections.values() if v),
            "topics_total": len(topic_sections),
        },
    }
    BANK_PATH.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    return bank


_bank: dict | None = None
_bank_index: kb._BM25 | None = None


def reset_cache() -> None:
    global _bank, _bank_index
    _bank = None
    _bank_index = None


def _bank_file_fresh() -> bool:
    if not BANK_PATH.exists():
        return False
    try:
        bank_m = BANK_PATH.stat().st_mtime
        for name in (kb.TEXTBOOK_FILE, kb.EXERCISE_FILE, kb.LECTURE_FILE):
            if (config.MD_DIR / name).stat().st_mtime > bank_m:
                return False
    except OSError:
        return False
    return True


def ensure_bank() -> None:
    if _bank is None and not _bank_file_fresh():
        build_bank()


def load_bank() -> dict:
    global _bank
    if _bank is None:
        if not _bank_file_fresh():
            build_bank()
        _bank = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    return _bank


def stats() -> dict:
    return load_bank()["stats"]


def _index() -> kb._BM25:
    global _bank_index
    if _bank_index is None:
        cards = load_bank()["cards"]
        docs = []
        for c in cards:
            text = " ".join(
                str(x)
                for x in (
                    c.get("number"),
                    c.get("source"),
                    c.get("chapter_title"),
                    c.get("section_title"),
                    c.get("stem"),
                    c.get("solution"),
                )
                if x
            )
            docs.append({"text": text[:4000]})
        _bank_index = kb._BM25(docs)
    return _bank_index


def search(query: str, k: int = 6, include_incomplete: bool = False) -> list[dict]:
    """在题卡（题干+解答）里做 BM25 检索；默认排除文字不完整的题卡。"""
    cards = load_bank()["cards"]
    hits = _index().search(query, k * 2 if not include_incomplete else k)
    out = []
    for i, _score in hits:
        card = cards[i]
        if not include_incomplete and card.get("incomplete"):
            continue
        out.append(card)
        if len(out) >= k:
            break
    return out


def _matches(card: dict, chapter_id: str = "", section_id: str = "", source: str = "") -> bool:
    if chapter_id and card.get("chapter_id") != chapter_id:
        return False
    if section_id and card.get("section_id") != section_id:
        return False
    if source and card.get("source") != source:
        return False
    return True


def list_cards(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict], int]:
    cards = load_bank()["cards"]
    if q:
        ranked = search(q, len(cards), include_incomplete=True)
        # 输入完整题号（如“习题5-1 第5题”）时，把精确匹配的题卡排到最前面
        m = re.search(
            r"((?:习题\s*\d+\s*-\s*\d+)|(?:总习题\s*[一二三四五六七]))\s*第\s*(\d+)\s*题",
            q,
        )
        if m:
            label = re.sub(r"\s+", "", m.group(1))
            target = f"{label}第{m.group(2)}题"
            exact = [c for c in cards if re.sub(r"\s+", "", c.get("number") or "") == target]
            if exact:
                ids = {c["id"] for c in exact}
                ranked = exact + [c for c in ranked if c["id"] not in ids]
        cand = [c for c in ranked if _matches(c, chapter_id, section_id, source)]
    else:
        cand = [c for c in cards if _matches(c, chapter_id, section_id, source)]
    total = len(cand)
    return cand[offset : offset + limit], total


def card_detail(card_id: str) -> dict | None:
    for c in load_bank()["cards"]:
        if c["id"] == card_id:
            return c
    return None


def pool(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    chapter_ids: list[str] | None = None,
    section_ids: list[str] | None = None,
) -> list[dict]:
    """抽题模式的候选池（只带题卡元信息，抽到后再取整张题卡）。

    `chapter_ids` / `section_ids` 可传多个，合并范围（支持跨章、多个小节一起抽）；
    旧的单数参数保留兼容。
    """
    chapters = {x for x in [chapter_id, *(chapter_ids or [])] if x}
    sections = {x for x in [section_id, *(section_ids or [])] if x}
    fields = (
        "id",
        "type",
        "source",
        "number",
        "coord",
        "coord_long",
        "chapter_id",
        "section_id",
        "chapter_title",
        "section_title",
        "book_page",
        "pdf_page",
        "incomplete",
        "text_ok",
    )
    out = []
    for c in load_bank()["cards"]:
        if chapters and c.get("chapter_id") not in chapters:
            continue
        if sections and c.get("section_id") not in sections:
            continue
        if source and c.get("source") != source:
            continue
        out.append({k: c.get(k) for k in fields})
    return out


def topic_related(lecture_id: str, topic_index: int, limit: int = 12) -> dict:
    data = load_bank()
    key = f"{lecture_id}|{topic_index}"
    section_ids = data["topic_sections"].get(key, [])
    cards = load_bank()["cards"]
    picks = [c for c in cards if c.get("section_id") in section_ids]
    picks.sort(key=lambda c: (0 if c["source"] == "教材例题" else 1, c["id"]))
    return {"section_ids": section_ids, "cards": picks[:limit], "total": len(picks)}


# ---------------------------------------------------------------- PDF 原书页图（文字检索稿的完整内容）
def _find_pdf(kind: str) -> Path | None:
    folder = config.BASE_DIR / "教材"
    if not folder.exists():
        return None
    for p in sorted(folder.glob("*.pdf")):
        if kind == "exercise" and "习题全解" in p.name:
            return p
        if kind == "textbook_example" and "高等数学" in p.name and "习题" not in p.name:
            return p
    return None


def render_page(card_id: str) -> bytes | None:
    """把题卡对应的原书 PDF 页渲染成 PNG（缓存到 data/page_cache）。"""
    card = card_detail(card_id)
    if not card or not card.get("pdf_page"):
        return None
    page_no = int(card["pdf_page"])
    cached = _read_cached_image(f"{card['type']}_{page_no}") or _read_cached_image(
        f"source_{card['type']}_{page_no}"
    )
    if cached is not None:
        return cached
    pdf = _find_pdf(card["type"])
    if not pdf:
        return None
    cache = PAGE_CACHE_DIR / f"{card['type']}_{page_no}.png"
    if cache.exists():
        return cache.read_bytes()
    try:
        import pypdfium2 as pdfium

        with _PDF_RENDER_LOCK:
            doc = pdfium.PdfDocument(str(pdf))
            try:
                if page_no < 1 or page_no > len(doc):
                    return None
                page = doc[page_no - 1]
                pil_image = page.render(scale=1.7).to_pil()
                buf = io.BytesIO()
                pil_image.save(buf, format="PNG")
            finally:
                doc.close()
    except Exception:  # noqa: BLE001
        return None
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(buf.getvalue())
    return buf.getvalue()


def source_page_count(kind: str) -> int:
    """教材/习题全解 PDF 的总页数；Android 优先使用预渲染计数。"""
    counts_path = PAGE_CACHE_DIR / "source_page_counts.json"
    if counts_path.exists():
        try:
            counts = json.loads(counts_path.read_text(encoding="utf-8"))
            if isinstance(counts, dict) and counts.get(kind) is not None:
                return int(counts[kind])
        except (OSError, ValueError, TypeError):
            pass
    pdf = _find_pdf(kind)
    if not pdf:
        return 0
    try:
        import pypdfium2 as pdfium

        with _PDF_RENDER_LOCK:
            doc = pdfium.PdfDocument(str(pdf))
            count = len(doc)
            doc.close()
        return count
    except Exception:  # noqa: BLE001
        return 0


def render_source_page(kind: str, page_no: int, scale: float = 1.5) -> bytes | None:
    """渲染原书 PDF 的单页（课本逐页阅读/拖到 AI 用），按页缓存。"""
    if page_no < 1:
        return None
    cached = _read_cached_image(f"source_{kind}_{page_no}")
    if cached is not None:
        return cached
    pdf = _find_pdf(kind)
    if not pdf:
        return None
    cache = PAGE_CACHE_DIR / f"source_{kind}_{page_no}.png"
    if cache.exists():
        try:
            return cache.read_bytes()
        except OSError:
            pass
    try:
        import pypdfium2 as pdfium

        with _PDF_RENDER_LOCK:
            doc = pdfium.PdfDocument(str(pdf))
            try:
                if page_no > len(doc):
                    return None
                page = doc[page_no - 1]
                pil_image = page.render(scale=scale).to_pil().convert("RGB")
            finally:
                doc.close()
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG", optimize=True)
    except Exception:  # noqa: BLE001
        return None
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        cache.write_bytes(buf.getvalue())
    except OSError:
        pass
    return buf.getvalue()


def render_source_pages(kind: str, pages: list[int], cache_key: str, scale: float = 1.4) -> bytes | None:
    """把原书若干页（教材或习题全解）竖直接成一张图片，供课本直接阅读。

    文字检索稿有大量省略号/缺符号；扫描页作为阅读主视图。Android 默认使用
    `data/page_cache/source_*.jpg` 预渲染页，桌面环境仍可回退到 PDF 渲染。
    """
    if not pages:
        return None
    for ext in (".jpg", ".jpeg", ".png"):
        cache = PAGE_CACHE_DIR / f"{cache_key}{ext}"
        if cache.exists():
            try:
                return cache.read_bytes()
            except OSError:
                pass
    pdf = _find_pdf(kind)
    try:
        from PIL import Image

        imgs = []
        if pdf:
            import pypdfium2 as pdfium

            with _PDF_RENDER_LOCK:
                doc = pdfium.PdfDocument(str(pdf))
                try:
                    for page_no in pages:
                        if page_no < 1 or page_no > len(doc):
                            continue
                        imgs.append(doc[page_no - 1].render(scale=scale).to_pil().convert("RGB"))
                finally:
                    doc.close()
        else:
            for page_no in pages:
                data = _read_cached_image(f"source_{kind}_{page_no}")
                if not data:
                    return None
                imgs.append(Image.open(io.BytesIO(data)).convert("RGB"))
        if not imgs:
            return None
        width = max(im.width for im in imgs)
        gap = 8
        height = sum(im.height for im in imgs) + gap * (len(imgs) - 1)
        canvas = Image.new("RGB", (width, height), "white")
        y = 0
        for im in imgs:
            canvas.paste(im, (0, y))
            y += im.height + gap
        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=90, optimize=True)
    except Exception:  # noqa: BLE001
        return None
    cache = PAGE_CACHE_DIR / f"{cache_key}.jpg"
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        cache.write_bytes(buf.getvalue())
    except OSError:
        pass
    return buf.getvalue()
