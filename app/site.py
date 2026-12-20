"""可编辑的公开介绍文章（H5 落地页）与 Markdown 渲染。"""
from __future__ import annotations

import html
import json
import re

from .db import connect
from .utils import now_iso

DEFAULT_INTRO = {
    "title": "高数 AI 学习包",
    "subtitle": "把课本、题库、速成课、复习计划和 AI 答疑放进一个地方，按你的考试范围走完一遍。",
    "cover": "",
    "body": """## 为什么做它

高数复习真正麻烦的地方，往往不是“没有资料”，而是资料散落在教材、PDF、PPT、题库和群文件里：

- 课堂讲过，但复习时找不到对应知识点；
- 题目很多，却不知道先刷哪些、哪些和考试范围有关；
- 复习计划写得很满，执行时又不知道下一步该点哪里。

所以我把它做成一条能走完的路线：**识别考情 → 确认范围 → 生成计划 → 直接训练 → 问 AI → 留下学习报告**。

## 它能帮你做什么

- **课本 / 速成课**：按章节看知识点、原书页面和讲义，配合 AI 讲解。
- **题库 / 抽题**：教材例题、课后习题和自定义题库，支持按考点筛选与随机训练。
- **考情分析 / 复习计划**：上传期末资料，确认考试范围，生成带执行入口的复习计划。
- **模拟卷**：按考点范围和知识点权重抽题，生成可打印的 PDF。
- **AI 老师 / AI 客服**：讲题、答疑、查软件用法，并保存历史记录。
- **学习报告**：根据学习日志和 AI 对话生成可导出的学习报告。

## 创意点

- **把“资料分析”和“复习计划”拆开**：先看清楚考试范围，再决定怎么复习，不会把资料报告直接当成计划。
- **计划不是一张纸**：计划弹窗里可以直接跳到课本、题库、抽题、速成课和模拟卷，点进去还能返回原计划。
- **AI 分工明确**：AI 老师只讲高数，AI 客服专门解决软件操作、配置和反馈问题，两个面板可以同时打开。
- **学习过程留痕**：打开过哪些页面、看了什么、和 AI 聊了什么，都能生成学习报告，而不是学完就忘。

## 能解决哪些需求

- **期末临时抱佛脚**：快速锁定高数考试重点，按计划突击薄弱章节。
- **长期高数学习**：把课本、题库、速成课和 AI 答疑串成日常学习路径。
- **考前自测**：用题库抽题和模拟卷检查掌握情况。
- **不会的题**：把题卡或原书页拖给 AI 老师，问思路、步骤和易错点。
- **学习复盘**：根据学习日志和 AI 对话生成可导出的报告和笔记。

## 软件界面预览

![考情分析和智能生成复习计划](/static/intro/02-plan.png)

*复习计划可以直接执行：开始抽题、题库练习、看速成课、生成模拟卷，或者回到考情分析修改。*

![题库与题卡](/static/intro/03-bank.png)

*教材例题、课后习题和自己上传的资料题卡放在同一个题库里，支持按章节、来源和知识点筛选。*

![AI 老师与 AI 客服](/static/intro/04-ai.png)

*AI 老师负责讲高数，AI 客服负责软件使用和反馈；两个面板可以同时打开、拖动和缩放。*

## 加入交流群

QQ 群：**617896063**

![高数复习 AI 助手交流群二维码](/static/intro/qq-group.png?v=2)

*扫码加入 QQ 群，获取使用帮助、反馈问题和交流复习经验。*
""",
    "cta_text": "立即在线使用",
    "cta_url": "/",
    "download_text": "下载 Windows 桌面版",
    "download_url": "/download/windows",
    "contact": "QQ 群：617896063\n软件内右下角「AI 客服」→「反馈 / 申诉」",
    "share_desc": "一个能看课、刷题、做计划、生成模拟卷和问 AI 的高数学习工具。",
}

_FIELDS = {
    "title": 120,
    "subtitle": 300,
    "cover": 600,
    "body": 50000,
    "cta_text": 60,
    "cta_url": 600,
    "download_text": 60,
    "download_url": 600,
    "contact": 500,
    "share_desc": 300,
}


def _clean(data: dict) -> dict:
    src = data if isinstance(data, dict) else {}
    out = {}
    for key, limit in _FIELDS.items():
        value = src.get(key)
        if value is None:
            value = DEFAULT_INTRO.get(key, "")
        out[key] = str(value).strip()[:limit]
    if not out["title"]:
        out["title"] = DEFAULT_INTRO["title"]
    if not out["cta_text"]:
        out["cta_text"] = DEFAULT_INTRO["cta_text"]
    if not out["cta_url"]:
        out["cta_url"] = DEFAULT_INTRO["cta_url"]
    return out


def get_intro() -> dict:
    with connect() as conn:
        row = conn.execute("SELECT value FROM site_settings WHERE key = 'intro'").fetchone()
    saved = {}
    if row:
        try:
            saved = json.loads(row["value"])
        except (TypeError, ValueError):
            saved = {}
    return _clean(saved)


def save_intro(data: dict) -> dict:
    clean = _clean(data)
    with connect() as conn:
        conn.execute(
            "INSERT INTO site_settings (key, value, updated_at) VALUES ('intro', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (json.dumps(clean, ensure_ascii=False), now_iso()),
        )
        conn.commit()
    return clean


def _safe_url(url: str, fallback: str = "/") -> str:
    text = str(url or "").strip()
    if not text:
        return fallback
    if text.startswith("/") and not text.startswith("//"):
        return text
    if re.match(r"^https?://", text, re.I):
        return text
    return fallback


def inline_md(text: str) -> str:
    """轻量 Markdown 行内渲染；原始 HTML 会被转义。"""
    s = html.escape(str(text or ""))
    # 图片/链接先处理，避免 URL 被后续规则改写
    s = re.sub(
        r"!\[([^\]]*)\]\((https?://[^)\s]+|/[^)\s]*)\)",
        lambda m: '<img src="' + m.group(2) + '" alt="' + m.group(1) + '" loading="lazy">',
        s,
    )
    s = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)",
        lambda m: '<a href="' + m.group(2) + '" target="_blank" rel="noopener">' + m.group(1) + "</a>",
        s,
    )
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    return s


def md_to_html(text: str) -> str:
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    list_kind = ""
    in_code = False
    code: list[str] = []

    def flush_para():
        nonlocal para
        if para:
            out.append("<p>" + "<br>".join(inline_md(x) for x in para) + "</p>")
            para = []

    def close_list():
        nonlocal list_kind
        if list_kind:
            out.append("</" + list_kind + ">")
            list_kind = ""

    for line in lines:
        if line.strip().startswith("```"):
            if in_code:
                out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
                code = []
                in_code = False
            else:
                flush_para()
                close_list()
                in_code = True
            continue
        if in_code:
            code.append(line)
            continue
        stripped = line.strip()
        if not stripped:
            flush_para()
            close_list()
            continue
        heading = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading:
            flush_para()
            close_list()
            level = len(heading.group(1))
            out.append(f"<h{level}>" + inline_md(heading.group(2)) + f"</h{level}>")
            continue
        if stripped in ("---", "***", "___"):
            flush_para()
            close_list()
            out.append("<hr>")
            continue
        ul = re.match(r"^[-*]\s+(.+)$", stripped)
        ol = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if ul or ol:
            flush_para()
            kind = "ul" if ul else "ol"
            if list_kind != kind:
                close_list()
                list_kind = kind
                out.append("<" + kind + ">")
            out.append("<li>" + inline_md((ul or ol).group(1)) + "</li>")
            continue
        if stripped.startswith("> "):
            flush_para()
            close_list()
            out.append("<blockquote>" + inline_md(stripped[2:]) + "</blockquote>")
            continue
        close_list()
        para.append(stripped)
    flush_para()
    close_list()
    if in_code:
        out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
    return "\n".join(out)


def render_intro_page(data: dict | None = None) -> str:
    d = _clean(data or get_intro())
    title = html.escape(d["title"])
    subtitle = html.escape(d["subtitle"])
    description = html.escape(d["share_desc"] or d["subtitle"])
    cover = _safe_url(d["cover"], "")
    cta_url = _safe_url(d["cta_url"], "/")
    cta_text = html.escape(d["cta_text"])
    download_url = _safe_url(d.get("download_url", ""), "")
    download_text = html.escape(d.get("download_text", "") or "下载 Windows 桌面版")
    contact = html.escape(d.get("contact", "") or "")
    download_html = (
        '<a class="btn ghost" href="' + html.escape(download_url) + '">' + download_text + '</a>'
        if download_url else ""
    )
    contact_html = (
        '<div class="contact">联系方式：' + contact + '</div>'
        if contact else ""
    )
    cover_html = (
        '<img class="cover" src="' + html.escape(cover) + '" alt="' + title + '" loading="lazy">'
        if cover else ""
    )
    body = md_to_html(d["body"])
    qq_side = (
        '<aside class="qq-side" aria-label="QQ群二维码">'
        '<div class="qq-side-title">加入QQ群</div>'
        '<a href="/static/intro/qq-group.png?v=2" target="_blank" rel="noopener">'
        '<img src="/static/intro/qq-group.png?v=2" alt="高数复习 AI 助手交流群二维码"></a>'
        '<div class="qq-side-no">617896063</div>'
        '<div class="qq-side-note">扫码加入交流群</div>'
        '</aside>'
    )
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>' + title + '</title>'
        '<meta name="description" content="' + description + '">'
        '<meta property="og:title" content="' + title + '">'
        '<meta property="og:description" content="' + description + '">'
        + ('<meta property="og:image" content="' + html.escape(cover) + '">' if cover else "") +
        '<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><rect width=%22100%22 height=%22100%22 rx=%2222%22 fill=%22%233b5bfd%22/><text x=%2250%22 y=%2272%22 font-size=%2266%22 text-anchor=%22middle%22 fill=%22white%22>∫</text></svg>">'
        '<link rel="stylesheet" href="/static/intro.css?v=2">'
        '</head><body>'
        '<header class="top"><a class="brand" href="/"><span class="mark">∫</span><span>' + title + '</span></a>'
        '<a class="login" href="/">登录 / 注册</a></header>'
        '<main class="wrap">' + qq_side +
        '<section class="hero">'
        '<div class="eyebrow">高数 · 应考 · AI 学习</div>'
        '<h1>' + title + '</h1>'
        '<p class="sub">' + subtitle + '</p>'
        '<div class="actions"><a class="btn primary" href="' + html.escape(cta_url) + '">' + cta_text + '</a>'
        '<a class="btn ghost" href="/">已有账号？进入</a></div>'
        + cover_html +
        '</section>'
        '<article class="article md">' + body + '</article>'
        '<section class="get" id="get"><h2>怎么得到这个软件？</h2>'
        '<p>可以直接在浏览器里使用，也可以下载 Windows 桌面版。</p>'
        '<div class="actions"><a class="btn primary" href="' + html.escape(cta_url) + '">' + cta_text + '</a>'
        + download_html + '</div>' + contact_html +
        '<p class="small">桌面版下载后解压运行；如果安装包尚未上传，请联系管理员获取。</p></section>'
        '<section class="bottom-cta"><h2>准备好开始复习了吗？</h2>'
        '<p>先注册账号，完成分享和简单问卷后进入软件。</p>'
        '<a class="btn primary" href="' + html.escape(cta_url) + '">' + cta_text + '</a></section>'
        '<footer>高数 AI 学习包 · 免费试用中</footer>'
        '</main></body></html>'
    )
