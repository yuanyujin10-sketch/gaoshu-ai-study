"""内置 AI 业务层：问答、考情计划、资料分析、搜题、速成课讲解。

所有函数在用户未配置 API Key 或调用失败时，都尽量退化为离线结果（ai_used=False），
而不是直接 500。
"""
from __future__ import annotations

import base64
import re
from pathlib import Path

from . import bank, kb, llm
from .help import HELP_GUIDE, offline_support_answer

SKILL_PATH = Path(__file__).resolve().parent.parent / "skills" / "内置AI.md"
SUPPORT_SKILL_PATH = Path(__file__).resolve().parent.parent / "skills" / "客服.md"
_FALLBACK_SKILL = (
    "你是「高数 AI 学习包」的内置 AI，专门辅导《高等数学（同济第七版·上册）》的期末考试。"
    "回答时先定位考点（第X章·第X节），再讲知识点、做题思路，公式用 LaTeX，"
    "引用资料标注【教材·小节】或【速成课·讲】，不确定时明确说明。"
)


def skill_text() -> str:
    try:
        return SKILL_PATH.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_SKILL


# ---------------------------------------------------------------- 通用
def _json_chat(cfg: dict, messages: list[dict], *, timeout: float = 120.0):
    """JSON 任务：优先让服务商强制 JSON 输出；解析失败时最多纠正一次。"""
    last_answer = ""
    for attempt in range(2):
        answer = llm.call_chat(
            cfg,
            messages,
            temperature=0.2 if attempt == 0 else 0.0,
            timeout=timeout,
            response_format={"type": "json_object"},
        )
        obj = llm.parse_json_block(answer)
        if obj is not None:
            return obj, answer
        last_answer = answer or ""
        messages = list(messages) + [
            {"role": "assistant", "content": last_answer[:4000] or "（空输出）"},
            {"role": "user", "content": "你上一次的输出不是合法 JSON。请只输出一个 JSON 对象，不要 Markdown 围栏、不要解释、不要省略。"},
        ]
    return None, last_answer


def _context(hits: list[dict], limit: int = 5, chars: int = 1500) -> str:
    parts = []
    for h in hits[:limit]:
        parts.append(f"【{h['source']}·{h['heading']}】\n{h['text'][:chars]}")
    return "\n\n".join(parts)


def _question_context(qcards: list[dict], limit: int = 4) -> str:
    parts = []
    for c in qcards[:limit]:
        heading = f"{c['source']}·{c.get('section_title') or c.get('chapter_title')}·{c['number']}"
        sol = (c.get("solution") or "").strip()
        if sol:
            body = f"题目：{(c.get('stem') or '')[:600]}\n解答：{sol[:800]}"
        else:
            body = (c.get("stem") or "")[:900]
        parts.append(f"【题库·{heading}】\n{body}")
    return "\n\n".join(parts)


def _question_sources(qcards: list[dict], limit: int = 4) -> list[dict]:
    return [
        {
            "source": "题库",
            "heading": f"{c['source']} · {c.get('section_title') or c.get('chapter_title')} · {c['number']}",
        }
        for c in qcards[:limit]
    ]


def _sources(hits: list[dict], n: int = 6) -> list[dict]:
    out, seen = [], set()
    for h in hits:
        key = (h["source"], h["heading"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"source": h["source"], "heading": h["heading"]})
        if len(out) >= n:
            break
    return out


def _fallback_answer(hits: list[dict], error: str | None) -> str:
    lines = []
    if error:
        lines.append(f"> 本次未能调用 AI：{error}")
        lines.append("")
    lines.append("以下是知识库中与问题最相关的内容（离线检索结果）：")
    lines.append("")
    for h in hits[:3]:
        lines.append(f"### {h['source']} · {h['heading']}")
        lines.append(h["text"][:600].strip())
        lines.append("")
    lines.append("（提示：配置并验证「我的 API Key」后，这里会由内置 AI 给出完整讲解与做题思路。）")
    return "\n".join(lines)


# ---------------------------------------------------------------- 内置 AI 问答（AI 老师面板）
def ask_builtin(
    cfg: dict | None,
    question: str,
    selected_text: str = "",
    page_context: str = "",
    history: list[dict] | None = None,
    image: str = "",
) -> dict:
    selected_text = (selected_text or "").strip()[:4000]
    page_context = (page_context or "").strip()[:300]
    image = (image or "").strip()
    query = "\n".join(x for x in (page_context, selected_text, question) if x)
    hits = kb.retrieve(query, 8)
    qcards = bank.search(query, 4)
    sources = _sources(hits) + _question_sources(qcards)
    if not cfg:
        return {
            "answer": _fallback_answer(hits, "尚未配置 API Key"),
            "sources": sources,
            "ai_used": False,
        }
    vision_model = (cfg.get("vision_model") or "").strip()
    if image and not vision_model:
        return {
            "answer": "当前 API 配置没有填写「视觉模型」，AI 老师暂时看不了图片。"
            "请到左侧「我的 API Key」填写支持识图的模型（DeepSeek 默认 deepseek-flash 即可）。",
            "sources": sources,
            "ai_used": False,
        }
    messages: list[dict] = [{"role": "system", "content": skill_text()}]
    for m in (history or [])[-8:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": str(m["content"])[:2000]})

    parts = []
    if page_context:
        parts.append(f"【用户当前所在页面】{page_context}")
    if selected_text:
        parts.append(
            f"【用户选中的内容（要针对它回答；若其中有错误或歧义请指出）】\n{selected_text}"
        )
    parts.append(f"【检索到的参考资料】\n{_context(hits)}")
    if qcards:
        parts.append(f"【题库中的相关题卡（教材例题/课后习题，含原书解答；可引用）】\n{_question_context(qcards)}")
    if image:
        parts.append(
            "【用户上传了图片（可能是题目、公式或截图）。请先看懂图片里的内容；"
            "如果是题目，请先识别题目，再结合用户的问题给出考点、思路和解答。】"
        )
    parts.append(
        "请针对用户的问题作答：先明确回答用户问的那一点，再给考点定位、关键步骤/公式与必要的延伸；"
        "紧扣选中内容或问题，不要输出空话、套话和泛泛的学习建议；引用资料时标注来源。"
        "如果题库里有相关例题/习题，可以点明题号并说明它和当前问题的联系。\n\n"
        f"用户的问题：{question}"
    )
    prompt_text = "\n\n".join(parts)
    if image:
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image_url", "image_url": {"url": image}},
                ],
            }
        )
    else:
        messages.append({"role": "user", "content": prompt_text})
    try:
        answer = llm.call_chat(cfg, messages, temperature=0.2, model=vision_model if image else None)
        return {"answer": answer, "sources": sources, "ai_used": True}
    except llm.LLMError as e:
        return {"answer": _fallback_answer(hits, e.message), "sources": sources, "ai_used": False}


# ---------------------------------------------------------------- AI 客服（帮助 + 反馈整理）
SUPPORT_CATEGORIES = ["使用咨询", "故障报错", "功能建议", "收费与退款", "账号与 API Key", "内容问题", "其他"]


def support_skill_text() -> str:
    try:
        base = SUPPORT_SKILL_PATH.read_text(encoding="utf-8")
    except OSError:
        base = "你是「高数 AI 学习包」的 AI 客服，只依据帮助文档回答软件功能与操作问题。"
    return base + "\n\n" + HELP_GUIDE


def ask_support(
    cfg: dict | None,
    question: str,
    page_context: str = "",
    history: list[dict] | None = None,
) -> dict:
    question = (question or "").strip()[:4000]
    page_context = (page_context or "").strip()[:300]
    if not cfg:
        return {
            "answer": offline_support_answer(question, page_context),
            "sources": [],
            "ai_used": False,
        }
    messages: list[dict] = [{"role": "system", "content": support_skill_text()}]
    for m in (history or [])[-8:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": str(m["content"])[:2000]})
    parts = []
    if page_context:
        parts.append(f"【用户当前所在页面】{page_context}")
    parts.append(f"【用户的问题】{question}")
    parts.append(
        "请只依据帮助文档与当前页面回答，先给结论，再分步骤说清在界面哪里、点什么；"
        "不要编造帮助文档里没有的功能；不要输出空话。"
    )
    messages.append({"role": "user", "content": "\n\n".join(parts)})
    try:
        answer = llm.call_chat(cfg, messages, temperature=0.2, timeout=90.0)
        return {"answer": answer, "sources": [], "ai_used": True}
    except llm.LLMError as e:
        return {
            "answer": f"（AI 客服本次调用失败：{e.message}）\n\n{offline_support_answer(question, page_context)}",
            "sources": [],
            "ai_used": False,
        }


def ticket_template(
    raw_text: str, title: str = "用户反馈", category: str = "其他", severity: str = "中"
) -> str:
    return (
        f"# {title}\n\n"
        f"- 分类：{category}\n- 严重程度：{severity}\n- 提交时间：（提交时自动补全）\n\n"
        "## 问题描述\n" + (raw_text or "").strip()[:4000] + "\n\n"
        "## 影响\n（待补充）\n\n"
        "## 期望处理结果\n（待补充）\n\n"
        "> 以上为按模板整理的原始描述；配置 API Key 后 AI 客服会自动整理成更完整的反馈文档。"
    )


def organize_support(cfg: dict | None, raw_text: str) -> dict:
    """把用户零碎的反馈/不满整理成结构化申诉文档。"""
    raw = (raw_text or "").strip()[:4000]
    offline = {
        "ai_used": False,
        "title": "用户反馈",
        "category": "其他",
        "severity": "中",
        "markdown": ticket_template(raw),
        "error": None,
    }
    if not raw:
        offline["error"] = "内容为空"
        return offline
    if not cfg:
        offline["error"] = "尚未配置 API Key，已按模板整理，可手动修改后再提交"
        return offline
    prompt = (
        "请把用户的反馈/不满整理成一份给开发者看的「反馈 / 申诉」文档。要求：忠实保留用户说的事实，"
        "不要编造细节；用户没说的信息（如期望结果）写「未说明」，不要替用户承诺；不要写入 API Key、密码等敏感内容。\n\n"
        "只输出一个 JSON 对象：\n"
        '{"title":"一句话标题（≤30字）",'
        '"category":"使用咨询|故障报错|功能建议|收费与退款|账号与 API Key|内容问题|其他",'
        '"severity":"低|中|高","markdown":"完整的 Markdown 文档"}\n'
        "markdown 结构：\n"
        "# 标题\n\n- 分类：…\n- 严重程度：…\n\n"
        "## 问题描述\n（整理后的描述，保留用户原意）\n\n"
        "## 影响\n（对学习/使用的影响）\n\n"
        "## 期望处理结果\n（用户期望，没提就写未说明）\n\n"
        "## 用户原话\n（引用用户原话）\n\n"
        "全部用简体中文。\n\n"
        f"【用户的原话】\n{raw}"
    )
    messages = [
        {"role": "system", "content": "你是严谨的产品客服文档整理助手，只整理事实，不编造。"},
        {"role": "user", "content": prompt},
    ]
    try:
        obj, answer = _json_chat(cfg, messages, timeout=90.0)
    except llm.LLMError as e:
        offline["error"] = f"AI 整理失败：{e.message}；已按模板整理"
        return offline
    if not obj:
        offline["markdown"] = (answer or "")[:8000]
        offline["ai_used"] = True
        offline["error"] = "AI 返回格式异常，已直接使用其文本"
        return offline
    title = str(obj.get("title") or "用户反馈").strip()[:60] or "用户反馈"
    category = str(obj.get("category") or "其他").strip()
    if category not in SUPPORT_CATEGORIES:
        category = "其他"
    severity = str(obj.get("severity") or "中").strip()
    if severity not in ("低", "中", "高"):
        severity = "中"
    md = str(obj.get("markdown") or "").strip()
    if not md:
        md = ticket_template(raw, title, category, severity)
    return {
        "ai_used": True,
        "title": title,
        "category": category,
        "severity": severity,
        "markdown": md[:8000],
        "error": None,
    }


# ---------------------------------------------------------------- 资料分析
def _lookup_sections() -> tuple[dict, list[tuple[str, str]]]:
    data = kb.load_kb()
    by_id: dict[str, dict] = {}
    ordered: list[tuple[str, str]] = []
    for ch in data["chapters"]:
        for sec in ch["sections"]:
            by_id[sec["id"]] = {
                "title": sec["title"],
                "chapter_title": ch["title"],
                "id": sec["id"],
            }
            ordered.append((sec["id"], _norm(sec["title"])))
    return by_id, ordered


def _norm(s: str) -> str:
    return re.sub(r"[^\u4e00-\u9fff0-9a-zA-Z]", "", s or "")


def _guess_section(text: str, by_id: dict, ordered: list[tuple[str, str]]) -> str | None:
    t = _norm(text)
    if not t:
        return None
    if t in by_id:
        return t
    for sid, sname in ordered:
        if sname and (sname in t or t in sname or sname[:4] == t[:4]):
            return sid
    return None


def _normalize_analysis(obj: dict) -> dict:
    by_id, ordered = _lookup_sections()
    eps = []
    for ep in (obj.get("exam_points") or [])[:12]:
        if not isinstance(ep, dict):
            continue
        sid = ep.get("section_id") or ""
        if sid not in by_id:
            sid = _guess_section(str(ep.get("title") or ""), by_id, ordered) or None
        info = by_id.get(sid) if sid else None
        try:
            importance = int(ep.get("importance") or 3)
        except (TypeError, ValueError):
            importance = 3
        eps.append(
            {
                "section_id": sid,
                "title": info["title"] if info else str(ep.get("title") or "未分类考点"),
                "chapter_title": info["chapter_title"] if info else "",
                "importance": max(1, min(5, importance)),
                "why": str(ep.get("why") or ""),
                "keywords": [str(x) for x in (ep.get("keywords") or [])][:6],
            }
        )
    plan = []
    for item in (obj.get("cram_plan") or [])[:8]:
        if not isinstance(item, dict):
            continue
        sids = [
            s
            for s in (item.get("section_ids") or [])
            if isinstance(s, str) and s in by_id
        ]
        try:
            minutes = int(item.get("minutes") or 30)
        except (TypeError, ValueError):
            minutes = 30
        plan.append(
            {
                "priority": len(plan) + 1,
                "title": str(item.get("title") or "突击任务"),
                "section_ids": sids,
                "minutes": max(5, min(240, minutes)),
                "actions": [str(x) for x in (item.get("actions") or [])][:5]
                or ["看该节知识点整理", "做对应习题"],
            }
        )
    tips = [str(x) for x in (obj.get("tips") or [])][:6]
    return {
        "summary": str(obj.get("summary") or ""),
        "exam_points": eps,
        "cram_plan": plan,
        "tips": tips,
    }


def _offline_analysis(text: str, error: str | None) -> dict:
    top = kb.top_sections(text, 5)
    eps, plan = [], []
    for i, t in enumerate(top):
        eps.append(
            {
                "section_id": t["section_id"],
                "title": t["title"],
                "chapter_title": t["chapter_title"],
                "importance": max(1, 5 - i),
                "why": "资料中与该节相关的内容出现较多（离线关键词匹配，仅供参考）",
                "keywords": [],
            }
        )
        plan.append(
            {
                "priority": i + 1,
                "title": f"突击 {t['title']}",
                "section_ids": [t["section_id"]],
                "minutes": 30,
                "actions": ["看知识点整理", "做习题全解对应题目", "看速成课对应要点"],
            }
        )
    summary = "离线分析：未配置 API Key，已用关键词匹配找出最相关的考点。"
    if error:
        summary += f"（AI 调用失败：{error}）"
    return {
        "summary": summary,
        "exam_points": eps,
        "cram_plan": plan,
        "tips": ["配置 API Key 后可获得更精确的考点分析与突击排序。"],
    }


def analyze_material(cfg: dict | None, filename: str, text: str) -> dict:
    hits = kb.retrieve(text[:6000], 6)
    sources = _sources(hits)
    base = {"sources": sources, "ai_used": False, "error": None}
    if not cfg:
        analysis = _offline_analysis(text, "尚未配置 API Key")
        base["analysis"] = analysis
        base["error"] = "尚未配置 API Key，当前为离线关键词分析"
        return base
    prompt = (
        "请分析下面这份备考资料（模拟题/复习PPT/历年真题），找出它覆盖的考点，"
        "并给出突击复习顺序。\n\n"
        f"【可用考点清单（section_id 标题）】\n{kb.taxonomy_compact()}\n\n"
        f"【相关知识库片段】\n{_context(hits, limit=5, chars=800)}\n\n"
        f"【资料文本（来自文件：{filename}）】\n{text[:14000]}\n\n"
        "只输出一个 JSON 对象，格式：\n"
        '{"summary":"一句话总结资料主要考什么",'
        '"exam_points":[{"section_id":"ch1-s3","title":"第三节 函数的极限","importance":5,'
        '"why":"材料中的理由/依据","keywords":["…"]}],'
        '"cram_plan":[{"priority":1,"title":"突击任务名","section_ids":["ch1-s3"],'
        '"minutes":30,"actions":["具体动作1","具体动作2"]}],'
        '"tips":["考试提醒"]}\n'
        "要求：section_id 必须来自上面的考点清单；importance 为 1-5；"
        "exam_points 按重要度从高到低，最多 10 个；cram_plan 给 3-6 条、按顺序排列；"
        "全部用简体中文；不要输出 JSON 以外的内容。"
    )
    messages = [
        {"role": "system", "content": skill_text()},
        {"role": "user", "content": prompt},
    ]
    try:
        obj, answer = _json_chat(cfg, messages, timeout=120.0)
    except llm.LLMError as e:
        base["analysis"] = _offline_analysis(text, e.message)
        base["error"] = e.message
        return base
    if obj is None:
        analysis = _offline_analysis(text, None)
        analysis["summary"] = "AI 返回内容不是有效 JSON，已退回离线分析。"
        base["analysis"] = analysis
        base["error"] = "AI 返回格式异常，已使用离线结果"
        return base
    analysis = _normalize_analysis(obj)
    if not analysis["exam_points"] and not analysis["cram_plan"]:
        analysis = _offline_analysis(text, None)
        base["error"] = "AI 未识别出考点，已使用离线结果"
    base["analysis"] = analysis
    base["ai_used"] = True
    return base


# ---------------------------------------------------------------- 搜题
def _normalize_solve(obj: dict, text: str) -> dict:
    by_id, ordered = _lookup_sections()
    eps = []
    for ep in (obj.get("exam_points") or [])[:6]:
        if isinstance(ep, dict):
            sid = ep.get("section_id") or ""
            if sid not in by_id:
                sid = _guess_section(str(ep.get("title") or ""), by_id, ordered) or None
            info = by_id.get(sid) if sid else None
            eps.append(
                {
                    "section_id": sid,
                    "title": info["title"] if info else str(ep.get("title") or ""),
                }
            )
        elif isinstance(ep, str):
            sid = _guess_section(ep, by_id, ordered)
            info = by_id.get(sid) if sid else None
            eps.append({"section_id": sid, "title": info["title"] if info else ep})
    approach = obj.get("approach") or []
    if isinstance(approach, str):
        approach = [approach]
    return {
        "recognized_text": str(obj.get("recognized_text") or text or ""),
        "exam_points": eps,
        "approach": [str(x) for x in approach][:12],
        "answer": str(obj.get("answer") or ""),
        "key_points": [str(x) for x in (obj.get("key_points") or [])][:10],
    }


def _offline_solve(text: str, error: str | None) -> dict:
    top = kb.top_sections(text, 4)
    hits = kb.retrieve(text, 4)
    return {
        "recognized_text": text,
        "exam_points": [
            {"section_id": t["section_id"], "title": t["title"]} for t in top
        ],
        "approach": [
            "先判断题目属于上面的哪个考点（看下方相关知识点）。",
            "回忆该考点的定义/定理/常用方法，写出对应条件。",
            "按步骤计算并检查定义域、条件等易错点。",
        ],
        "answer": "",
        "key_points": [],
        "sources": _sources(hits),
        "ai_used": False,
        "error": error,
    }


def _solve_text(cfg: dict | None, text: str, recognized: str | None = None) -> dict:
    hits = kb.retrieve(text[:3000], 6)
    qcards = bank.search(text[:3000], 4)
    sources = _sources(hits) + _question_sources(qcards)
    if not cfg:
        out = _offline_solve(text, "尚未配置 API Key，无法生成解答")
        out["sources"] = sources
        out["recognized_text"] = recognized or text
        return out
    prompt = (
        "请解答下面这道高数题，并判断考点、给出做题思路。\n\n"
        f"【可用考点清单（section_id 标题）】\n{kb.taxonomy_compact()}\n\n"
        f"【相关知识库片段】\n{_context(hits, limit=5, chars=900)}\n\n"
        + (f"【题库中的相关题卡（教材例题/课后习题）】\n{_question_context(qcards)}\n\n" if qcards else "")
        + f"【题目】\n{text[:6000]}\n\n"
        "只输出一个 JSON 对象，格式：\n"
        '{"recognized_text":"题目原文",'
        '"exam_points":[{"section_id":"ch3-s2","title":"第二节 洛必达法则"}],'
        '"approach":["第一步…","第二步…"],'
        '"answer":"最终答案与关键步骤（可用 markdown/LaTeX）",'
        '"key_points":["易错点/口诀"]}\n'
        "要求：先判断考点再解答；approach 用有序步骤；answer 给出完整但精简的解答；"
        "全部用简体中文；不要输出 JSON 以外的内容。"
    )
    messages = [
        {"role": "system", "content": skill_text()},
        {"role": "user", "content": prompt},
    ]
    try:
        obj, answer = _json_chat(cfg, messages, timeout=120.0)
    except llm.LLMError as e:
        out = _offline_solve(text, f"AI 调用失败：{e.message}")
        out["sources"] = sources
        out["recognized_text"] = recognized or text
        return out
    if obj is None:
        out = _offline_solve(text, None)
        out["sources"] = sources
        out["recognized_text"] = recognized or text
        out["answer"] = answer or ""
        out["ai_used"] = True
        return out
    out = _normalize_solve(obj, text)
    if recognized:
        out["recognized_text"] = recognized
    if not out["exam_points"]:
        out["exam_points"] = [
            {"section_id": t["section_id"], "title": t["title"]}
            for t in kb.top_sections(text, 3)
        ]
    out["sources"] = sources
    out["ai_used"] = True
    out["error"] = None
    return out


def solve_text(cfg: dict | None, text: str) -> dict:
    return _solve_text(cfg, text)


VISION_TRANSCRIBE_PROMPT = (
    "请把图片里的高数题目完整转录为文字：保留题号、所有条件、公式（用 LaTeX，行内 $...$）和选项。"
    "只转录，不要解答，不要编造看不清的内容；看不清的地方用 □ 标出。"
)

MATERIAL_PAGE_TRANSCRIBE_PROMPT = (
    "请把图片里的整页内容完整转录为文字：保留标题、题号、所有条件、公式（用 LaTeX，行内 $...$）、选项和顺序。"
    "只转录，不要解答，不要编造看不清的内容；看不清的地方用 □ 标出。"
)


def transcribe_image(cfg: dict | None, image_bytes: bytes, mime: str = "image/png") -> str:
    """用视觉模型把一页扫描图转成文字（资料 OCR 兜底；失败抛出 LLMError）。"""
    if not cfg:
        raise llm.LLMError("尚未配置 API Key")
    if not (cfg.get("vision_model") or "").strip():
        raise llm.LLMError("当前 API 配置没有填写「视觉模型」")
    data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    return llm.call_vision(
        cfg,
        data_url,
        MATERIAL_PAGE_TRANSCRIBE_PROMPT,
        system="你是严谨的扫描页转录助手，只转录，不解答。",
        model=cfg.get("vision_model"),
    ).strip()


def solve_image(cfg: dict | None, image_bytes: bytes, mime: str = "image/png") -> dict:
    if not cfg:
        return {
            "recognized_text": "",
            "exam_points": [],
            "approach": [],
            "answer": "",
            "key_points": [],
            "sources": [],
            "ai_used": False,
            "error": "拍照搜题需要先配置 API Key（以及在「我的 API Key」里填写支持识图的视觉模型）。",
        }
    if not (cfg.get("vision_model") or "").strip():
        return {
            "recognized_text": "",
            "exam_points": [],
            "approach": [],
            "answer": "",
            "key_points": [],
            "sources": [],
            "ai_used": False,
            "error": "当前 API 配置没有填写「视觉模型」。请到「我的 API Key」填写支持识图的模型名（例如 qwen-vl-plus、gpt-4o-mini 等）。",
        }
    data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    try:
        text = llm.call_vision(
            cfg,
            data_url,
            VISION_TRANSCRIBE_PROMPT,
            system="你是严谨的题目转录助手，只转录，不解答。",
            model=cfg.get("vision_model"),
        )
    except llm.LLMError as e:
        return {
            "recognized_text": "",
            "exam_points": [],
            "approach": [],
            "answer": "",
            "key_points": [],
            "sources": [],
            "ai_used": False,
            "error": f"识图失败：{e.message}",
        }
    text = text.strip()
    if not text:
        return {
            "recognized_text": "",
            "exam_points": [],
            "approach": [],
            "answer": "",
            "key_points": [],
            "sources": [],
            "ai_used": False,
            "error": "没有从图片中识别出文字，请换一张更清晰的图片。",
        }
    out = _solve_text(cfg, text, recognized=text)
    # 如果文本模型和视觉模型是同一个，上面会再调用一次；否则用文本模型解析
    return out


# ---------------------------------------------------------------- 考情与复习计划
def _sections_info(section_ids: list[str]) -> list[dict]:
    out = []
    for sid in section_ids:
        found = kb.find_section(sid)
        if found:
            out.append(
                {
                    "section_id": sid,
                    "title": found["section"]["title"],
                    "chapter_title": found["chapter"]["title"],
                    "topics": kb.load_kb()["lecture_topics_by_chapter"].get(
                        found["chapter"]["id"], []
                    ),
                }
            )
    return out


def generate_plan(
    cfg: dict | None,
    exam_date: str | None,
    focus: str,
    section_ids: list[str],
    materials: list[dict] | None = None,
) -> dict:
    materials = materials or []

    def _analysis_of(mat: dict) -> dict:
        analysis = mat.get("analysis")
        if isinstance(analysis, dict):
            return analysis
        result = mat.get("result")
        if isinstance(result, dict) and isinstance(result.get("analysis"), dict):
            return result["analysis"]
        return mat if isinstance(mat.get("exam_points"), list) else {}

    # 左侧资料分析按考点汇总：重复出现的考点分值更高
    material_points: dict[str, dict] = {}
    for mat in materials:
        analysis = _analysis_of(mat)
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
            rec = material_points.setdefault(sid, {"score": 0, "count": 0})
            rec["score"] += max(1, min(5, imp))
            rec["count"] += 1
    mat_sids = sorted(
        material_points,
        key=lambda sid: (-material_points[sid]["score"], -material_points[sid]["count"], sid),
    )[:24]

    infos = _sections_info(section_ids)
    seen = {i["section_id"] for i in infos}
    for i in _sections_info(mat_sids):
        if i["section_id"] not in seen:
            infos.append(i)
            seen.add(i["section_id"])
    days_left = None
    if exam_date:
        try:
            from datetime import date

            y, m, d = [int(x) for x in exam_date.split("-")]
            days_left = (date(y, m, d) - date.today()).days
        except (ValueError, TypeError):
            days_left = None

    # 没有选考点时，按考情描述检索；再没有就用全部小节
    if not infos:
        if focus:
            tops = kb.top_sections(focus, 8)
            infos = _sections_info([t["section_id"] for t in tops])
        if not infos:
            data = kb.load_kb()
            infos = _sections_info(
                [s["id"] for ch in data["chapters"] for s in ch["sections"]]
            )

    listing = "\n".join(
        f"- {i['section_id']} {i['chapter_title']} · {i['title']}" for i in infos
    )
    used_ids = [i["section_id"] for i in infos]
    material_block = ""
    if materials:
        mlines = ["【左侧上传资料的分析结果（用户上传的资料报告；请与右侧勾选一并考虑）】"]
        for mat in materials[:8]:
            analysis = _analysis_of(mat)
            filename = str(mat.get("filename") or "资料")
            summary = str(analysis.get("summary") or "").strip()
            mlines.append(f"- {filename}：{summary or '（无总结）'}")
            for ep in (analysis.get("exam_points") or [])[:6]:
                if not isinstance(ep, dict):
                    continue
                mlines.append(
                    f"  · {ep.get('title', '未分类考点')}（重要度 {ep.get('importance', 3)}/5）：{ep.get('why', '')}"
                )
        if material_points:
            top_titles = []
            for sid in mat_sids[:12]:
                found = kb.find_section(sid)
                if found:
                    top_titles.append(found["section"]["title"])
            if top_titles:
                mlines.append("资料综合重点：" + "、".join(top_titles))
        material_block = "\n".join(mlines) + "\n"
    title = (focus[:24] + " · 复习计划") if focus else "复习计划"

    if cfg:
        topic_hint = ""
        for i in infos[:6]:
            topics = "；".join(t["title"] for t in i["topics"][:8])
            if topics:
                topic_hint += f"\n{i['title']} 相关速成课要点：{topics}"
        date_line = (
            f"距离考试还有 {days_left} 天" if days_left is not None and days_left >= 0 else ""
        )
        date_block = f"考试日期：{exam_date}（{date_line}）\n" if exam_date else ""
        prompt = (
            "请为下面这些高数考点生成一份复习计划（Markdown 格式）。\n"
            f"{date_block}"
            f"考情/学校重点：{focus or '未填写'}\n"
            f"{material_block}"
            f"需要复习的考点（右侧确认会考 + 左侧资料分析合并）：\n{listing}\n{topic_hint}\n\n"
            "要求：\n"
            "1. 先给一个「优先级排序」：用 P0/P1/P2/P3 标注（P0 最高，P1 次之），每个考点单独一行，"
            "行内必须带 section_id（如 ch2-s4），并说明理由（结合考频/分值/性价比）；\n"
            "2. 给出按阶段/天数安排的复习顺序与节奏（不必按日历排期）；\n"
            "3. 每个考点给出：要看的速成课要点/知识点 + 要做的习题 + 易错提醒；\n"
            "4. 用 Markdown，公式用 LaTeX，简洁能执行；\n"
            "5. 右侧勾选的考点表示用户确认会考，要优先；左侧资料分析是证据和补充，也要纳入；"
            "未勾选不等于不考，不要因为某个考点没勾选就排除。"
        )
        try:
            content = llm.call_chat(
                cfg,
                [{"role": "system", "content": skill_text()}, {"role": "user", "content": prompt}],
                temperature=0.3,
                timeout=120.0,
            )
            return {
                "title": title,
                "content": content,
                "ai_used": True,
                "error": None,
                "section_ids": used_ids,
            }
        except llm.LLMError as e:
            error = e.message
    else:
        error = "尚未配置 API Key，已生成离线复习清单"

    # 离线模板
    lines = [f"# {title}", ""]
    if exam_date:
        lines.append(f"- 考试日期：{exam_date}" + (f"（还有 {days_left} 天）" if days_left is not None and days_left >= 0 else ""))
    if focus:
        lines.append(f"- 考情/重点：{focus}")
    if materials:
        lines.append(f"- 已纳入左侧资料分析：{len(materials)} 份")
    lines.append("")
    lines.append("## 复习顺序（建议）")
    lines.append("")
    for idx, i in enumerate(infos[:20], 1):
        lines.append(
            f"{idx}. **{i['chapter_title']} · {i['title']}** — 看知识点整理 → 做习题全解对应题目 → 看速成课要点"
        )
    lines.append("")
    lines.append("> 这是离线模板：配置并验证 API Key 后，内置 AI 会按你的考情给出更细致的倒排计划和刷题建议。")
    if error:
        lines.insert(1, f"> {error}")
    return {
        "title": title,
        "content": "\n".join(lines),
        "ai_used": False,
        "error": error,
        "section_ids": used_ids,
    }


# ---------------------------------------------------------------- 速成课讲解 / 视频脚本
def lecture_explain(cfg: dict | None, lecture_id: str, focus: str = "", mode: str = "explain") -> dict:
    detail = kb.lecture_detail(lecture_id)
    if not detail:
        return {"content": "", "ai_used": False, "error": "没有找到这一讲"}
    content = detail["content"]
    hits = kb.retrieve((focus + " " + detail["title"]).strip(), 5) if focus else []
    if not cfg:
        if mode == "video":
            lines = [f"# {detail['title']} · 视频分镜脚本（离线模板）", ""]
            lines.append("以下按原速成课时间段生成分镜骨架；配置 API Key 后可让 AI 扩充口播稿与例题。")
            lines.append("")
            lines.append("| 时间段 | 画面/讲义要点 | 口播提示 |")
            lines.append("|---|---|---|")
            for s in detail["sections"]:
                lines.append(f"| {s['time']} | {s['title']} | 按书面稿讲解本节要点 |")
            lines.append("")
            lines.append("## 书面稿原文")
            lines.append("")
            lines.append(content[:12000])
            return {"content": "\n".join(lines), "ai_used": False, "error": "尚未配置 API Key，已生成离线分镜骨架"}
        return {
            "content": f"（尚未配置 API Key，以下是本讲书面稿原文）\n\n{content}",
            "ai_used": False,
            "error": "尚未配置 API Key",
        }

    if mode == "video":
        task = (
            f"请把这一讲的书面稿整理成可直接录制的「AI 教学视频」分镜脚本："
            f"每一节给出时间段、画面/板书要点、口播稿（口语化、可以照着念）、易错提醒。"
            f"用 Markdown 表格或分节格式；公式用 LaTeX。"
        )
    else:
        task = (
            "请用自己的话把这一讲讲透：先列本讲涉及的考点，再按逻辑讲知识点和做题方法，"
            "指出考场上最常考的题型和易错点，并给出值得记的结论。公式用 LaTeX。"
        )
    prompt = f"{task}\n\n【本讲标题】{detail['title']}\n\n【本讲书面稿】\n{content[:12000]}"
    if focus:
        prompt += f"\n\n【检索到的相关片段】\n{_context(hits, limit=3, chars=700)}\n\n【用户关注】{focus}"
    try:
        out = llm.call_chat(
            cfg,
            [{"role": "system", "content": skill_text()}, {"role": "user", "content": prompt}],
            temperature=0.3,
            timeout=120.0,
        )
        return {"content": out, "ai_used": True, "error": None}
    except llm.LLMError as e:
        return {"content": content[:12000], "ai_used": False, "error": e.message}
