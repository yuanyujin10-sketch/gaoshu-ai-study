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
    "body": """

## 为什么做它：一张表看清区别

高数复习真正难的，不是没有资料，而是资料散、范围不清、计划落不了地、卡题时没人问。这个软件把课本、题库、速成课、考情分析、复习计划、模拟卷和 AI 答疑放进同一条复习路径。

| 常规复习 | 这里的复习 |
|---|---|
| 先翻一堆文件，才知道要学什么 | 先做考情分析，把考试范围圈出来 |
| 计划写完就结束 | 计划每个环节都能点进对应的训练 |
| 题不会就离开页面去搜 | 题卡、选中的文字和公式直接问 AI 老师 |
| 资料是一堆文件 | 资料是能检索的知识库和能练的题卡 |
| 学完没有记录 | 学习日志、对话历史和学习报告可回看 |

AI 老师只讲高数，AI 客服负责软件用法、配置和报错；AI 会先检索知识库，再结合当前页面、选中的文字或公式和最近对话作答，不是联网搜索；它还参与考情分析、复习计划、模拟卷抽题和题库打标签。AI 需要填写自己的 API Key，默认按 DeepSeek 接口预置，token 费用由服务商按实际用量收取；AI 会出错，最终仍要自己理解和核对。

## 这套软件怎么用：功能分区

软件内置 AI 客服，有不懂的可以直接问它。

整个软件按复习顺序分成几块。 [查看模块演示](/demo)

### 复习前：先确定“要考什么”

- **应考首页**先做一次使用前自检，把账号、API Key、模型、知识库、题库、题卡截图、教材 PDF、本地 OCR、模拟卷 PDF 等逐项检查一遍，哪项没配好会给出入口。
- **考情分析**用来上传老师发的 PPT、往年卷或复习资料（支持拖拽、扫描件也能 OCR），确认会考的考点和考情。
- **智能生成复习计划**把确认的范围、资料报告和考情整理成一份能保存的计划，计划里的每一步都能直接点进对应训练。

### 学习与训练：按计划往下走

- **课本**：左侧目录按节定位教材页码，中间读整本教材的原书页面，每页可以点“问 AI”，下方保留本节题卡。
- **速成课**：10 讲内容整理成讲义，知识点做成卡片，带题型、方法、易错等标签；可以点“AI 讲解本讲”。
- **题库**：教材例题、课后习题和自己上传的题卡放在一起，能按章节、来源、知识点筛选，也能看到题卡的原书页位置。
- **抽题模式**：按章节、小节、来源抽题，先自己做，再对解析；每道题可以自评“会了 / 有点模糊 / 不会”，最后给出本次练习的掌握情况。
- **模拟卷生成**：按考点范围、考试时长和题型组一套带参考答案与解析的卷子，可用复习计划里的范围。

### 模拟卷里的 AI 到底做了什么

- **选范围**：考点范围（可全选 / 全不选 / 按章，也能带入复习计划）、考试时长、原题来源、各类题型数量（0 = 自动）。
- **挑题**：有 AI 复习计划时，把计划里的 P0/P1/P2/P3 优先级通过知识点标签落到每道题上；覆盖到哪个等级，就按等级加权（P0=50、P1=30、P2=10、P3=5，同等级只计一次），再做加权随机抽题——分数高的题更容易被抽到，但不是简单把最高分全选。没有复习计划时，改用速成课的覆盖权重。抽题还会尽量覆盖不同章节；时间不够时先删低分题，题量不足再按分数补题。
- **成卷**：把题目和解析完整的原题截图拼成 PDF，附参考答案与解析；结果里会显示抽题依据、每题的知识点等级和覆盖率报告，可以逐题问 AI，并自动保存到“我的模拟卷”。
- **边界**：题目都来自题库里的原题（教材例题、课后习题或你上传的题卡）；AI 做的是按范围、权重和时长挑题组卷，**不是凭空编新题**。

### 答疑与记录：卡住时有人接着

- 右侧的 **AI 老师**只讲高数，支持划选正文、公式、上传图片或把题卡拖进去提问。
- 右下角的 **AI 客服**负责软件用法、配置、分享、问卷和报错；没有 API Key 也能离线帮助。两个面板可以同时打开。
- **学习日志、AI 历史和学习报告**会把做过的题、看过的页面和问过的问题留下来，方便复盘。

### 设置与支持

左下角「设置」里有我的 API Key、账号与设备等；管理员另有管理后台。Windows 本地版可下载使用。输入框支持全局语音输入，桌面版使用 Windows 原生中文语音识别。

## 写在最后：费用、转发和一点心里话

- **费用**：这个软件本身不收费。AI 功能需要你填写自己的 AI 服务 API Key，token 费用由服务商按实际用量收取；默认按 DeepSeek 的接口预置，日常使用一般花费不高（具体以服务商计费为准）。
- **转发**：如果觉得它对复习有帮助，麻烦大家转发给身边正在备考高数的同学；使用中遇到问题可以在 QQ 群里反馈。
- **更新消息**：后续更新、调整和通知都会发在 QQ 群 **617896063**，请大家务必进群接收消息，避免错过；介绍页下方有群二维码。
- **一点心里话**：做软件不易，功能结构复杂起来之后，很多内容难免有疏忽和没想到的地方，请大家多海涵。遇到问题、有建议，或者觉得哪里不对，欢迎在软件里的「AI 客服 → 反馈 / 申诉」提出来，我们会认真看、认真改。
- **不会用怎么办**：软件里有什么不会用的，都可以直接问软件内的「AI 客服」；它知道各个功能在哪、怎么配置，也负责收集你的意见。

QQ 群：**617896063**

![高数复习 AI 助手交流群二维码](/static/intro/qq-group.png?v=2)

*扫码加入 QQ 群，后续更新会在群里通知；也可以获取使用帮助、反馈问题和交流复习经验。*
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
        r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*|#[A-Za-z0-9_-]+)\)",
        lambda m: (
            '<a class="md-button" href="' + m.group(2) + '">' + m.group(1) + "</a>"
            if m.group(2).startswith("#") or m.group(2) == "/demo"
            else '<a href="' + m.group(2) + '" target="_blank" rel="noopener">' + m.group(1) + "</a>"
        ),
        s,
    )
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    return s


def _split_table_row(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|"):
        value = value[:-1]
    return [part.strip() for part in value.split("|")]


def _is_table_separator(line: str) -> bool:
    cells = _split_table_row(line)
    return len(cells) >= 2 and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells)


def md_to_html(text: str) -> str:
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    list_kind = ""
    in_code = False
    code: list[str] = []
    skip_until = -1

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

    for i, line in enumerate(lines):
        if i <= skip_until:
            continue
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
            anchor = ' id="ui-preview"' if heading.group(2).strip() == "软件界面预览" else ""
            out.append(f"<h{level}{anchor}>" + inline_md(heading.group(2)) + f"</h{level}>")
            continue
        if stripped in ("---", "***", "___"):
            flush_para()
            close_list()
            out.append("<hr>")
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and _is_table_separator(lines[i + 1]):
            flush_para()
            close_list()
            headers = _split_table_row(stripped)
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].strip() and "|" in lines[j]:
                rows.append(_split_table_row(lines[j]))
                j += 1
            skip_until = j - 1
            width = len(headers)
            out.append('<div class="table-wrap"><table class="md-table"><thead><tr>')
            out.extend("<th>" + inline_md(cell) + "</th>" for cell in headers)
            out.append("</tr></thead><tbody>")
            for row in rows:
                cells = (row + [""] * width)[:width]
                out.append("<tr>" + "".join("<td>" + inline_md(cell) + "</td>" for cell in cells) + "</tr>")
            out.append("</tbody></table></div>")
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
        '<a class="btn primary" href="' + html.escape(download_url) + '">' + download_text + '</a>'
        if download_url and download_url != cta_url else ""
    )
    mac_html = '<a class="btn primary" href="/static/intro/mac.html">下载 macOS 版</a>'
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
        '<link rel="stylesheet" href="/static/intro.css?v=6">'
        '</head><body>'
        '<header class="top"><a class="brand" href="/"><span class="mark">∫</span><span>' + title + '</span></a>'
        '<a class="login" href="/demo">模块演示</a></header>'
        '<main class="wrap">' + qq_side +
        '<section class="hero">'
        '<div class="eyebrow">高数 · 应考 · AI 学习</div>'
        '<h1>' + title + '</h1>'
        '<p class="sub">' + subtitle + '</p>'
        '<div class="actions platforms">'
        '<a class="btn primary" href="' + html.escape(cta_url) + '">' + cta_text + '</a>'
        + download_html + mac_html + '</div>'
        '<div class="actions actions-sub"><a class="btn ghost" href="/demo">查看模块演示</a></div>'
        '<div class="hero-note">'
        '<p>下载后解压，双击 GaoshuAI.exe 即可使用；无需安装 Python，题库和资料都在本地。</p>'
        '<p>macOS 版为未公证 DMG，首次打开需右键 App → 打开。</p>'
        + ('<p>' + html.escape(contact).replace("\n", " · ") + '</p>' if contact else '')
        + '<p>后续更新在 QQ 群通知。</p>'
        '</div>'
        + cover_html +
        '</section>'
        '<article class="article md">' + body + '</article>'
        '<footer>高数 AI 学习包 · 软件不收费，AI 服务按实际用量计费</footer>'
        '</main></body></html>'
    )
