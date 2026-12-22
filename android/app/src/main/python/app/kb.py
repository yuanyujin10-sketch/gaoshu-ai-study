"""知识库：解析 AI炼化/ 下三份 Markdown，构建课本、速成课结构和检索索引。

- 课本：教材的「章 → 节」层层结构，每节关联习题全解与速成课要点；
- 知识点整理：教材对应小节正文（按需截取）；
- 常考题型：习题全解对应小节的题目与解答（按需截取）；
- 速成课：按讲、按时间段拆分的书面化全稿；
- 检索：纯 Python 字符二元组 BM25，无第三方依赖。
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict

from . import config

TEXTBOOK_FILE = "高等数学（同济第七版·上册）.md"
EXERCISE_FILE = "高等数学习题全解指南（同济第七版·上册）.md"
LECTURE_FILE = "高等数学(上)速成课 · 书面化全稿.md"

CHAPTER_RE = re.compile(r"^##\s+第([一二三四五六七八九十百]+)章\s*(.*?)\s*$")
SECTION_RE = re.compile(r"^###\s+([＊*]?第[一二三四五六七八九十百]+节)\s+(.+?)\s*$")
EX_TITLE_RE = re.compile(
    r"^###\s+([＊*]?)(习题|总习题)\s*([0-9]+[-–][0-9]+|[一二三四五六七八九十]+)\s*(.*?)\s*$"
)
LECTURE_RE = re.compile(r"^##\s+(g\d+)\s*[·•]\s*(.+?)\s*$")
TOPIC_RE = re.compile(
    r"^###\s+(?:(\d{1,2}:\d{2}\s*[–\-—~]\s*\d{1,2}:\d{2})[\s　]*)?(.+?)\s*$"
)
PROBLEM_RE = re.compile(r"^\*\*(\d+)\.\*\*\s*(.*)$")
IMAGE_OR_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
ANCHOR_RE = re.compile(r"<a\s+id=\"[^\"]+\"></a>", re.IGNORECASE)
PAGE_MARKER_RE = re.compile(r"PDF\s*第\s*(\d+)\s*页")


# ---------------------------------------------------------------- 读取与清洗
def _read_lines(filename: str) -> list[str]:
    path = config.MD_DIR / filename
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def clean_md(text: str) -> str:
    """去掉纯展示用的锚点、链接和图片标记，保留正文与公式。"""
    text = ANCHOR_RE.sub("", text)
    text = IMAGE_OR_LINK_RE.sub(r"\1", text)
    return text.strip()


def _norm_title(title: str) -> str:
    t = re.sub(r"\$[^$]*\$", "", title or "")
    t = re.sub(r"[＊*]", "", t)
    t = re.sub(r"^第[一二三四五六七八九十百]+节\s*", "", t)
    t = re.sub(r"^(习题|总习题)\s*[0-9\-–]*", "", t)
    t = re.sub(r"^(习题|总习题)\s*[一二三四五六七八九十]+", "", t)
    t = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", t)
    return t


# ---------------------------------------------------------------- 解析
def _parse_textbook(lines: list[str]) -> list[dict]:
    chapters: list[dict] = []
    cur_ch: dict | None = None
    cur_sec: dict | None = None

    def close_sec(end_line: int):
        nonlocal cur_sec
        if cur_sec is not None:
            cur_sec["line_end"] = end_line
            cur_sec = None

    for i, line in enumerate(lines, 1):
        m = CHAPTER_RE.match(line)
        if m:
            close_sec(i - 1)
            cur_ch = {"title": line[3:].strip(), "num": m.group(1), "sections": []}
            chapters.append(cur_ch)
            continue
        if cur_ch is None:
            continue
        if line.startswith("## "):
            close_sec(i - 1)
            cur_ch = None
            continue
        m = SECTION_RE.match(line)
        if m:
            close_sec(i - 1)
            cur_sec = {
                "title": line[4:].strip(),
                "line_start": i,
                "line_end": len(lines),
            }
            cur_ch["sections"].append(cur_sec)
            continue
        if line.startswith("### "):
            close_sec(i - 1)
    close_sec(len(lines))

    for ci, ch in enumerate(chapters, 1):
        ch["id"] = f"ch{ci}"
        for si, sec in enumerate(ch["sections"], 1):
            sec["id"] = f"{ch['id']}-s{si}"
    return chapters


def _parse_exercises(lines: list[str], chapters: list[dict]) -> list[dict]:
    """解析习题全解：返回习题集列表，含章节、题号、标题、行区间。"""
    sets: list[dict] = []
    cur_num: str | None = None
    cur_set: dict | None = None

    def close(end_line: int):
        nonlocal cur_set
        if cur_set is not None:
            cur_set["line_end"] = end_line
            cur_set = None

    for i, line in enumerate(lines, 1):
        if line.startswith("## "):
            close(i - 1)
            m = CHAPTER_RE.match(line)
            cur_num = m.group(1) if m else None
            continue
        m = EX_TITLE_RE.match(line)
        if m:
            close(i - 1)
            kind, num, title = m.group(2), m.group(3), m.group(4)
            label = f"{kind}{num}"
            cur_set = {
                "label": label,
                "kind": kind,
                "number": num,
                "title": title,
                "chapter_num": cur_num,
                "line_start": i,
                "line_end": len(lines),
                "chapter_id": None,
                "section_id": None,
            }
            sets.append(cur_set)
    close(len(lines))

    ch_by_num = {ch["num"]: ch for ch in chapters}
    for s in sets:
        ch = ch_by_num.get(s["chapter_num"] or "")
        s["chapter_id"] = ch["id"] if ch else None
        s["section_id"] = _match_exercise_section(s, ch) if ch else None
    return sets


def _match_exercise_section(ex: dict, chapter: dict) -> str | None:
    if not chapter or ex["kind"] != "习题":
        return None
    target = _norm_title(ex["title"])
    if not target:
        return None
    for sec in chapter["sections"]:
        cand = _norm_title(sec["title"])
        if not cand:
            continue
        if cand == target or cand.startswith(target) or target.startswith(cand):
            return sec["id"]
    return None


def _map_lecture_chapters(title: str) -> list[str]:
    """按讲标题里的关键词映射到教材章。"""
    t = title or ""
    ids: list[str] = []
    if "极限与连续" in t:
        ids.append("ch1")
    if "导数与微分" in t:
        ids.append("ch2")
    if "微分中值定理" in t:
        ids.append("ch3")
    if "不定积分" in t:
        ids.append("ch4")
    elif "定积分" in t:
        ids.extend(["ch5", "ch6"])
    if "微分方程" in t:
        ids.append("ch7")
    return ids


def _parse_lectures(lines: list[str]) -> list[dict]:
    lectures: list[dict] = []
    cur: dict | None = None
    cur_topic: dict | None = None

    def close_topic(end_line: int):
        nonlocal cur_topic
        if cur is not None and cur_topic is not None:
            cur_topic["line_end"] = end_line
            cur["sections"].append(cur_topic)
            cur_topic = None

    for i, line in enumerate(lines, 1):
        m = LECTURE_RE.match(line)
        if m:
            close_topic(i - 1)
            cur = {
                "id": m.group(1),
                "title": m.group(2),
                "line_start": i,
                "line_end": len(lines),
                "sections": [],
            }
            lectures.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("## "):
            close_topic(i - 1)
            cur = None
            continue
        m = TOPIC_RE.match(line)
        if m:
            close_topic(i - 1)
            cur_topic = {
                "time": (m.group(1) or "").strip(),
                "title": m.group(2),
                "line_start": i,
                "line_end": len(lines),
            }
            continue
    close_topic(len(lines))
    for lec in lectures:
        lec["chapter_ids"] = _map_lecture_chapters(lec["title"])
        lec["line_end"] = _lecture_end(lines, lec)
    return lectures


def _lecture_end(lines: list[str], lec: dict) -> int:
    """上一讲结束行 = 下一个一级/二级标题（下一讲或附录）行 - 1。"""
    for i in range(lec["line_start"], len(lines)):
        if lines[i].startswith("# ") or lines[i].startswith("## "):
            return i  # i 是从 0 开始的下标，等于上一行号
    return len(lines)


# ---------------------------------------------------------------- 构建
def build_kb() -> dict:
    tb_lines = _read_lines(TEXTBOOK_FILE)
    ex_lines = _read_lines(EXERCISE_FILE)
    lec_lines = _read_lines(LECTURE_FILE)

    chapters = _parse_textbook(tb_lines)
    ex_sets = _parse_exercises(ex_lines, chapters)
    lectures = _parse_lectures(lec_lines)

    # 习题集索引：section_id -> set，chapter_id -> 总习题集合
    ex_by_section: dict[str, dict] = {}
    for s in ex_sets:
        if s["section_id"] and s["section_id"] not in ex_by_section:
            ex_by_section[s["section_id"]] = s
    for ch in chapters:
        for sec in ch["sections"]:
            ex = ex_by_section.get(sec["id"])
            if ex:
                sec["exercise_title"] = f"{ex['label']} {ex['title']}".strip()
                sec["exercise_line"] = [ex["line_start"], ex["line_end"]]
            else:
                sec["exercise_title"] = None
                sec["exercise_line"] = None
        ch["line_start"] = min((s["line_start"] for s in ch["sections"]), default=1)
        ch["line_end"] = max((s["line_end"] for s in ch["sections"]), default=1)

    topics_by_chapter: dict[str, list[dict]] = {ch["id"]: [] for ch in chapters}
    for lec in lectures:
        for topic in lec["sections"]:
            for cid in lec["chapter_ids"]:
                if cid in topics_by_chapter:
                    topics_by_chapter[cid].append(
                        {
                            "lecture_id": lec["id"],
                            "lecture_title": lec["title"],
                            "time": topic["time"],
                            "title": topic["title"],
                        }
                    )

    kb = {
        "sources": {
            "textbook": TEXTBOOK_FILE,
            "exercise": EXERCISE_FILE,
            "lecture": LECTURE_FILE,
        },
        "chapters": chapters,
        "lectures": [
            {
                "id": lec["id"],
                "title": lec["title"],
                "chapter_ids": lec["chapter_ids"],
                "section_count": len(lec["sections"]),
                "sections": [
                    {"time": t["time"], "title": t["title"]} for t in lec["sections"]
                ],
            }
            for lec in lectures
        ],
        "lecture_topics_by_chapter": topics_by_chapter,
        "stats": {
            "chapters": len(chapters),
            "sections": sum(len(c["sections"]) for c in chapters),
            "exercise_sets": len(ex_sets),
            "lectures": len(lectures),
            "lecture_topics": sum(len(l["sections"]) for l in lectures),
        },
    }
    config.KB_PATH.write_text(
        json.dumps(kb, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    chunks = _build_chunks(tb_lines, ex_lines, lec_lines, chapters, ex_sets, lectures)
    config.CHUNKS_PATH.write_text(
        json.dumps(chunks, ensure_ascii=False), encoding="utf-8"
    )
    return kb


def _truncate(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def _split_blocks(text: str, size: int = 1600) -> list[str]:
    """按空行/段落把长文本切成不超过 size 的块。"""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out: list[str] = []
    buf = ""
    for p in paras:
        if not buf:
            buf = p
        elif len(buf) + 2 + len(p) <= size:
            buf += "\n\n" + p
        else:
            out.append(buf)
            buf = p
    if buf:
        out.append(buf)
    # 单段过长再硬切
    final: list[str] = []
    for block in out:
        if len(block) <= size * 2:
            final.append(block)
        else:
            for i in range(0, len(block), size):
                final.append(block[i : i + size])
    return [b for b in final if len(b) >= 20]


def _build_chunks(
    tb_lines: list[str],
    ex_lines: list[str],
    lec_lines: list[str],
    chapters: list[dict],
    ex_sets: list[dict],
    lectures: list[dict],
) -> list[dict]:
    chunks: list[dict] = []

    # 教材：按小节，再按 ####/##### 小标题切块
    for ch in chapters:
        for sec in ch["sections"]:
            start, end = sec["line_start"], sec["line_end"]
            segments: list[tuple[str, list[str]]] = []
            sub = ""
            buf: list[str] = []
            for line in tb_lines[start - 1 : end]:
                if line.startswith("#### ") or line.startswith("##### "):
                    if any(x.strip() for x in buf):
                        segments.append((sub, buf))
                    sub = line.lstrip("#").strip()
                    buf = [line]
                else:
                    buf.append(line)
            if any(x.strip() for x in buf):
                segments.append((sub, buf))
            for sub_title, lines in segments:
                text = clean_md("\n".join(lines))
                for piece in _split_blocks(text):
                    heading = f"{ch['title']} / {sec['title']}"
                    if sub_title:
                        heading += f" / {sub_title}"
                    chunks.append(
                        {
                            "source": "教材",
                            "file": TEXTBOOK_FILE,
                            "heading": heading,
                            "text": piece,
                            "chapter_id": ch["id"],
                            "section_id": sec["id"],
                        }
                    )

    # 习题全解：按题目切块
    sec_to_ex: dict[str, dict] = {}
    for s in ex_sets:
        if s["section_id"] and s["section_id"] not in sec_to_ex:
            sec_to_ex[s["section_id"]] = s
    for sec_id, ex in sec_to_ex.items():
        blocks = _problem_blocks(ex_lines, ex["line_start"], ex["line_end"])
        chapter_id = ex["chapter_id"]
        for label, md in blocks:
            text = _truncate(clean_md(md), 2400)
            if len(text) < 15:
                continue
            chunks.append(
                {
                    "source": "习题全解",
                    "file": EXERCISE_FILE,
                    "heading": f"{ex['label']} {ex['title']} / 第{label}题",
                    "text": text,
                    "chapter_id": chapter_id,
                    "section_id": sec_id,
                }
            )

    # 速成课：按小主题切块
    for lec in lectures:
        for topic in lec["sections"]:
            start, end = topic["line_start"], topic["line_end"]
            text = _truncate(clean_md("\n".join(lec_lines[start - 1 : end])), 2400)
            if len(text) < 20:
                continue
            chunks.append(
                {
                    "source": "速成课",
                    "file": LECTURE_FILE,
                    "heading": f"{lec['title']} / {topic['title']}",
                    "text": text,
                    "lecture_id": lec["id"],
                }
            )
    return chunks


def _problem_blocks(lines: list[str], start: int, end: int) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    cur_label: str | None = None
    cur_lines: list[str] = []
    for line in lines[start - 1 : end]:
        m = PROBLEM_RE.match(line)
        if m:
            if cur_label is not None:
                blocks.append((cur_label, "\n".join(cur_lines)))
            cur_label = m.group(1)
            cur_lines = [line]
        elif cur_label is not None:
            cur_lines.append(line)
    if cur_label is not None:
        blocks.append((cur_label, "\n".join(cur_lines)))
    return blocks


# ---------------------------------------------------------------- 检索（BM25）
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[a-zA-Z0-9]{2,}")


def tokenize(text: str) -> list[str]:
    low = (text or "").lower()
    tokens: list[str] = []
    for run in _CJK_RE.findall(low):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    tokens.extend(_WORD_RE.findall(low))
    return tokens


class _BM25:
    def __init__(self, docs: list[dict]):
        self.docs = docs
        self.doc_len: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.df: dict[str, int] = Counter()
        for i, d in enumerate(docs):
            toks = tokenize(d.get("text", ""))
            self.doc_len.append(len(toks))
            for term, tf in Counter(toks).items():
                self.postings[term].append((i, tf))
                self.df[term] += 1
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 1.0

    def search(self, query: str, k: int = 6) -> list[tuple[int, float]]:
        q = tokenize(query)
        if not q:
            return []
        n = len(self.docs)
        k1, b = 1.5, 0.75
        scores: dict[int, float] = defaultdict(float)
        for term in set(q):
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = math.log(1 + (n - self.df[term] + 0.5) / (self.df[term] + 0.5))
            for doc, tf in plist:
                dl = self.doc_len[doc]
                scores[doc] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / self.avgdl))
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:k]
        return [(doc, score) for doc, score in ranked if score > 0]


_kb: dict | None = None
_chunks: list[dict] | None = None
_index: _BM25 | None = None

# 速成课清单里不展示的「课程通知」「结课」；保留原始 md，读取时过滤
HIDDEN_LECTURE_IDS = {"g03", "g12"}
HIDDEN_LECTURE_TITLES = {"课程通知", "结课"}


def _filter_hidden_lectures(kb: dict) -> dict:
    lectures = kb.get("lectures") or []
    hidden = [l for l in lectures if l.get("id") in HIDDEN_LECTURE_IDS or l.get("title") in HIDDEN_LECTURE_TITLES]
    if not hidden:
        return kb
    hidden_ids = {l.get("id") for l in hidden}
    kb["lectures"] = [l for l in lectures if l.get("id") not in hidden_ids]
    removed_topics = sum(len(l.get("sections") or []) for l in hidden)
    stats = kb.setdefault("stats", {})
    stats["lectures"] = len(kb["lectures"])
    stats["lecture_topics"] = max(0, int(stats.get("lecture_topics") or 0) - removed_topics)
    for ch, topics in (kb.get("lecture_topics_by_chapter") or {}).items():
        kb["lecture_topics_by_chapter"][ch] = [
            t for t in topics if t.get("lecture_id") not in hidden_ids
        ]
    return kb


def ensure_kb() -> None:
    if not config.KB_PATH.exists() or not config.CHUNKS_PATH.exists():
        build_kb()


def load_kb() -> dict:
    global _kb
    if _kb is None:
        ensure_kb()
        _kb = _filter_hidden_lectures(json.loads(config.KB_PATH.read_text(encoding="utf-8")))
    return _kb


def load_chunks() -> list[dict]:
    global _chunks
    if _chunks is None:
        ensure_kb()
        raw = json.loads(config.CHUNKS_PATH.read_text(encoding="utf-8"))
        _chunks = [c for c in raw if c.get("lecture_id") not in HIDDEN_LECTURE_IDS]
    return _chunks


def _index_get() -> _BM25:
    global _index
    if _index is None:
        _index = _BM25(load_chunks())
    return _index


def reset_cache() -> None:
    global _kb, _chunks, _index
    _kb = None
    _chunks = None
    _index = None


def retrieve(query: str, k: int = 6) -> list[dict]:
    idx = _index_get()
    docs = load_chunks()
    return [
        {
            "source": docs[i]["source"],
            "file": docs[i]["file"],
            "heading": docs[i]["heading"],
            "text": docs[i]["text"],
            "score": round(score, 3),
            "section_id": docs[i].get("section_id"),
        }
        for i, score in idx.search(query, k)
    ]


def top_sections(text: str, k: int = 5) -> list[dict]:
    """从一段文本里粗筛最相关的教材小节（离线兜底用）：按小节标题关键词命中 + 逆文档频率加权。"""
    doc_tokens = Counter(tokenize(text))
    if not doc_tokens:
        return []
    data = load_kb()
    infos: list[tuple[dict, dict, set[str]]] = []
    df: Counter = Counter()
    for ch in data["chapters"]:
        for sec in ch["sections"]:
            toks = set(tokenize(sec["title"]))
            infos.append((ch, sec, toks))
            for t in toks:
                df[t] += 1
    n = max(len(infos), 1)
    scored = []
    for ch, sec, toks in infos:
        score = 0.0
        for t in toks:
            c = doc_tokens.get(t, 0)
            if c:
                idf = math.log(1 + n / (1 + df[t]))
                score += (1 + math.log(c)) * idf
        if score > 0:
            scored.append((score, ch, sec))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "section_id": sec["id"],
            "title": sec["title"],
            "chapter_title": ch["title"],
            "score": round(score, 3),
        }
        for score, ch, sec in scored[:k]
    ]


# ---------------------------------------------------------------- 详情
def _page_markers(lines: list[str]) -> list[tuple[int, int]]:
    """md 里的「PDF 第 N 页」页标记：(行号, PDF 页码)。"""
    return [
        (i, int(m.group(1)))
        for i, line in enumerate(lines, 1)
        if (m := PAGE_MARKER_RE.search(line))
    ]


def _page_range(lines: list[str], start: int, end: int) -> list[int]:
    """一段 md 内容落在哪些 PDF 页上；页标记在每页内容之前。"""
    markers = _page_markers(lines)
    start_page = None
    for line_no, page_no in markers:
        if line_no <= start:
            start_page = page_no
        else:
            break
    if start_page is None:
        return []
    end_page = start_page
    for line_no, page_no in markers:
        if line_no <= end:
            end_page = page_no
        else:
            break
    return list(range(start_page, end_page + 1))


def find_section(section_id: str) -> dict | None:
    kb = load_kb()
    for ch in kb["chapters"]:
        for sec in ch["sections"]:
            if sec["id"] == section_id:
                return {"chapter": ch, "section": sec}
    return None


def point_detail(section_id: str, max_knowledge: int = 6000) -> dict | None:
    found = find_section(section_id)
    if not found:
        return None
    ch, sec = found["chapter"], found["section"]
    tb_lines = _read_lines(TEXTBOOK_FILE)
    knowledge = clean_md(
        "\n".join(tb_lines[sec["line_start"] - 1 : sec["line_end"]])
    )

    exercise = None
    exercise_pages: list[int] = []
    if sec.get("exercise_line"):
        ex_title = sec.get("exercise_title") or ""
        ex_lines = _read_lines(EXERCISE_FILE)
        exercise_pages = _page_range(ex_lines, *sec["exercise_line"])
        blocks = _problem_blocks(ex_lines, *sec["exercise_line"])
        problems = []
        for label, md in blocks[:12]:
            problems.append({"label": label, "md": _truncate(clean_md(md), 1600)})
        exercise = {
            "title": ex_title,
            "total": len(blocks),
            "problems": problems,
            "truncated": len(blocks) > 12,
        }

    return {
        "id": sec["id"],
        "title": sec["title"],
        "chapter_id": ch["id"],
        "chapter_title": ch["title"],
        "knowledge": _truncate(knowledge, max_knowledge),
        "knowledge_truncated": len(knowledge) > max_knowledge,
        "scan_pages": {
            "textbook": _page_range(tb_lines, sec["line_start"], sec["line_end"]),
            "exercise": exercise_pages,
        },
        "exercise": exercise,
        "lecture_topics": load_kb()["lecture_topics_by_chapter"].get(ch["id"], []),
    }


def lecture_detail(lecture_id: str) -> dict | None:
    """返回某一讲，并**按时间段拆分**成讲义小节（每节带自己的内容），供前端讲义化排版。"""
    kb = load_kb()
    lec = next((l for l in kb["lectures"] if l["id"] == lecture_id), None)
    if not lec:
        return None
    lec_lines = _read_lines(LECTURE_FILE)
    start = None
    for i, line in enumerate(lec_lines, 1):
        m = LECTURE_RE.match(line)
        if m and m.group(1) == lecture_id:
            start = i
            break
    if start is None:
        return None
    end = len(lec_lines)
    for i in range(start + 1, len(lec_lines) + 1):
        line = lec_lines[i - 1]
        if line.startswith("# ") or line.startswith("## "):
            end = i - 1
            break

    topics: list[dict] = []
    cur: dict | None = None
    for ln in range(start, end + 1):
        m = TOPIC_RE.match(lec_lines[ln - 1])
        if m:
            if cur is not None:
                cur["line_end"] = ln - 1
            cur = {
                "time": (m.group(1) or "").strip(),
                "title": m.group(2),
                "line_start": ln,
                "line_end": end,
            }
            topics.append(cur)
    if cur is not None:
        cur["line_end"] = end

    sections = []
    for t in topics:
        # 跳过小节标题行本身（标题由前端单独渲染），只保留正文
        body = clean_md("\n".join(lec_lines[t["line_start"] : t["line_end"]]))
        sections.append({"time": t["time"], "title": t["title"], "content": body})

    content = clean_md("\n".join(lec_lines[start - 1 : end]))
    return {
        "id": lec["id"],
        "title": lec["title"],
        "chapter_ids": lec["chapter_ids"],
        "sections": sections,
        "content": content,
        "char_count": len(content),
    }


def lecture_content(lecture_id: str) -> dict | None:
    return lecture_detail(lecture_id)


def taxonomy_for_client() -> dict:
    kb = load_kb()
    tb_lines = _read_lines(TEXTBOOK_FILE)
    chapters = []
    for ch in kb["chapters"]:
        secs = []
        for s in ch["sections"]:
            pages = _page_range(tb_lines, s["line_start"], s["line_end"])
            secs.append(
                {
                    "id": s["id"],
                    "title": s["title"],
                    "exercise_title": s.get("exercise_title"),
                    "pdf_page_start": pages[0] if pages else None,
                    "pdf_page_end": pages[-1] if pages else None,
                }
            )
        chapters.append(
            {
                "id": ch["id"],
                "title": ch["title"],
                "sections": secs,
                "lecture_topics": kb["lecture_topics_by_chapter"].get(ch["id"], []),
            }
        )
    return {"chapters": chapters, "lectures": kb["lectures"], "stats": kb["stats"]}


def taxonomy_compact() -> str:
    """给大模型看的考点清单（紧凑文本）。"""
    kb = load_kb()
    lines = []
    for ch in kb["chapters"]:
        lines.append(ch["title"])
        for s in ch["sections"]:
            lines.append(f"  {s['id']} {s['title']}")
        topics = kb["lecture_topics_by_chapter"].get(ch["id"], [])
        if topics:
            lines.append("  速成课要点：" + "；".join(t["title"] for t in topics[:12]))
    return "\n".join(lines)
