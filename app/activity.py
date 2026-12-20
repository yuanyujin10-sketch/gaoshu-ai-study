"""用户学习活动日志、AI 对话历史与学习报告。"""
from __future__ import annotations

import json
from datetime import timedelta

from .db import connect
from .utils import now, now_iso


def log_event(user_id: int, kind: str, action: str, detail: str = "", page: str = "", meta=None) -> None:
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO activity_logs (user_id, kind, action, detail, page, meta_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    str(kind or "action")[:40],
                    str(action or "")[:80],
                    str(detail or "")[:4000],
                    str(page or "")[:80],
                    json.dumps(meta or {}, ensure_ascii=False)[:4000],
                    now_iso(),
                ),
            )
            conn.commit()
    except Exception:  # noqa: BLE001
        # 日志失败不能影响主流程
        pass


def log_ai_turn(user_id: int, session_id: str, mode: str, question: str, answer: str, page_context: str = "") -> None:
    sid = (session_id or "").strip()[:100] or f"legacy-{user_id}"
    m = "support" if mode == "support" else "teacher"
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO ai_messages (user_id, session_id, mode, role, content, page_context, created_at) "
                "VALUES (?, ?, ?, 'user', ?, ?, ?)",
                (user_id, sid, m, str(question or "")[:20000], str(page_context or "")[:300], now_iso()),
            )
            conn.execute(
                "INSERT INTO ai_messages (user_id, session_id, mode, role, content, page_context, created_at) "
                "VALUES (?, ?, ?, 'assistant', ?, ?, ?)",
                (user_id, sid, m, str(answer or "")[:40000], str(page_context or "")[:300], now_iso()),
            )
            conn.commit()
    except Exception:  # noqa: BLE001
        pass


def _mode(mode: str) -> str:
    return "support" if mode == "support" else "teacher"


def latest_ai(user_id: int, mode: str = "teacher") -> dict:
    m = _mode(mode)
    with connect() as conn:
        row = conn.execute(
            "SELECT session_id FROM ai_messages WHERE user_id = ? AND mode = ? "
            "ORDER BY id DESC LIMIT 1",
            (user_id, m),
        ).fetchone()
        if not row:
            return {"session_id": "", "messages": []}
        sid = row["session_id"]
        rows = conn.execute(
            "SELECT role, content, page_context, created_at FROM ai_messages "
            "WHERE user_id = ? AND mode = ? AND session_id = ? ORDER BY id ASC LIMIT 200",
            (user_id, m, sid),
        ).fetchall()
    return {"session_id": sid, "messages": [dict(r) for r in rows]}


def ai_sessions(user_id: int, mode: str = "teacher", limit: int = 30) -> list[dict]:
    m = _mode(mode)
    with connect() as conn:
        rows = conn.execute(
            "SELECT session_id, MIN(created_at) AS started_at, MAX(created_at) AS last_at, "
            "COUNT(*) AS message_count FROM ai_messages WHERE user_id = ? AND mode = ? "
            "GROUP BY session_id ORDER BY MAX(id) DESC LIMIT ?",
            (user_id, m, max(1, min(100, limit))),
        ).fetchall()
        out = []
        for r in rows:
            first = conn.execute(
                "SELECT content FROM ai_messages WHERE user_id = ? AND mode = ? AND session_id = ? "
                "AND role = 'user' ORDER BY id ASC LIMIT 1",
                (user_id, m, r["session_id"]),
            ).fetchone()
            d = dict(r)
            d["preview"] = (first["content"] if first else "")[:80]
            out.append(d)
    return out


def ai_history(user_id: int, mode: str = "teacher", session_id: str = "", limit: int = 200) -> list[dict]:
    m = _mode(mode)
    limit = max(1, min(500, limit))
    with connect() as conn:
        if session_id:
            rows = conn.execute(
                "SELECT session_id, role, content, page_context, created_at FROM ai_messages "
                "WHERE user_id = ? AND mode = ? AND session_id = ? ORDER BY id ASC LIMIT ?",
                (user_id, m, session_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT session_id, role, content, page_context, created_at FROM ai_messages "
                "WHERE user_id = ? AND mode = ? ORDER BY id ASC LIMIT ?",
                (user_id, m, limit),
            ).fetchall()
    return [dict(r) for r in rows]


def recent_events(user_id: int, limit: int = 100, days: int | None = None, kind: str = "") -> list[dict]:
    limit = max(1, min(500, limit))
    clauses = ["user_id = ?"]
    params: list = [user_id]
    if days:
        since = (now() - timedelta(days=max(1, min(365, int(days))))).isoformat(timespec="seconds")
        clauses.append("created_at >= ?")
        params.append(since)
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, kind, action, detail, page, meta_json, created_at FROM activity_logs "
            f"WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def all_events(limit: int = 200, days: int | None = None, user_id: int | None = None, kind: str = "") -> list[dict]:
    limit = max(1, min(1000, limit))
    clauses = []
    params: list = []
    if user_id is not None:
        if not 0 < user_id < 2**63:
            return []
        clauses.append("a.user_id = ?")
        params.append(user_id)
    if kind:
        clauses.append("a.kind = ?")
        params.append(kind)
    if days:
        since = (now() - timedelta(days=max(1, min(365, int(days))))).isoformat(timespec="seconds")
        clauses.append("a.created_at >= ?")
        params.append(since)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(
            "SELECT a.id, a.user_id, a.kind, a.action, a.detail, a.page, a.created_at, u.username "
            "FROM activity_logs a JOIN users u ON u.id = a.user_id AND u.is_admin = 0 "
            f"{where} ORDER BY a.id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def all_ai_recent(limit: int = 200, user_id: int | None = None, mode: str = "") -> list[dict]:
    limit = max(1, min(1000, limit))
    clauses = []
    params: list = []
    if user_id is not None:
        if not 0 < user_id < 2**63:
            return []
        clauses.append("m.user_id = ?")
        params.append(user_id)
    if mode:
        clauses.append("m.mode = ?")
        params.append(mode)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(
            "SELECT m.id, m.user_id, m.session_id, m.mode, m.role, m.content, m.created_at, u.username "
            "FROM ai_messages m JOIN users u ON u.id = m.user_id AND u.is_admin = 0 "
            f"{where} ORDER BY m.id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def _fallback_report(user_id: int, days: int, events: list[dict], chats: list[dict]) -> str:
    lines = [f"# 学习报告（最近 {days} 天）", "", f"生成时间：{now_iso()}", ""]
    lines.append("## 学习概况")
    lines.append(f"- 活动记录：{len(events)} 条")
    lines.append(f"- AI 对话消息：{len(chats)} 条")
    pages = {}
    for e in events:
        if e.get("page"):
            pages[e["page"]] = pages.get(e["page"], 0) + 1
    if pages:
        lines.append("- 最常打开的页面：" + "、".join(f"{k}（{v} 次）" for k, v in sorted(pages.items(), key=lambda kv: -kv[1])[:6]))
    lines.extend(["", "## 最近学习活动"])
    if events:
        for e in events[:60]:
            detail = f"：{e['detail']}" if e.get("detail") else ""
            lines.append(f"- {str(e.get('created_at',''))[:16].replace('T', ' ')} · {e.get('page','') or '-'} · {e.get('action','')}{detail}")
    else:
        lines.append("- 暂无活动记录")
    lines.extend(["", "## AI 对话中的问题"])
    user_chats = [c for c in chats if c.get("role") == "user"]
    if user_chats:
        for c in user_chats[-40:]:
            lines.append(f"- [{c.get('mode','')}] {str(c.get('content',''))[:300]}")
    else:
        lines.append("- 暂无 AI 对话记录")
    lines.extend(["", "## 建议继续", "- 从最近一次 AI 提问和资料分析报告里挑出还没弄懂的点，进入题库/抽题继续训练。"])
    return "\n".join(lines)


def build_report(user_id: int, days: int = 7, cfg: dict | None = None) -> dict:
    days = max(1, min(365, int(days or 7)))
    since = (now() - timedelta(days=days)).isoformat(timespec="seconds")
    with connect() as conn:
        events = [
            dict(r)
            for r in conn.execute(
                "SELECT id, kind, action, detail, page, created_at FROM activity_logs "
                "WHERE user_id = ? AND created_at >= ? ORDER BY id DESC LIMIT 200",
                (user_id, since),
            ).fetchall()
        ]
        chats = [
            dict(r)
            for r in conn.execute(
                "SELECT mode, session_id, role, content, page_context, created_at FROM ai_messages "
                "WHERE user_id = ? AND created_at >= ? ORDER BY id DESC LIMIT 200",
                (user_id, since),
            ).fetchall()
        ]
    chats.reverse()
    fallback = _fallback_report(user_id, days, events, chats)
    ai_used = False
    markdown = fallback
    if cfg:
        try:
            from . import llm

            event_lines = "\n".join(
                f"- {str(e.get('created_at',''))[:16]} [{e.get('kind')}/{e.get('action')}] "
                f"{e.get('page') or ''} {str(e.get('detail') or '')[:300]}"
                for e in events[:150]
            ) or "（无）"
            chat_lines = "\n".join(
                f"- {str(c.get('created_at',''))[:16]} [{c.get('mode')}/{c.get('role')}] "
                f"{str(c.get('content') or '')[:600]}"
                for c in chats[-80:]
            ) or "（无）"
            prompt = (
                "你是高数学习教练。根据下面最近的真实学习活动日志和 AI 对话记录，写一份中文学习报告/学习笔记，用 Markdown 输出。\n"
                "必须包括：1) 学习概况（打开了哪些页面、主要学了什么）；2) 遇到的疑问和 AI 对话里反复出现的知识点；"
                "3) 掌握情况与薄弱点；4) 下一步具体建议（优先给出可执行的章节/题型/训练路线）。"
                "不要编造日志里没有的内容，不要提 API Key、日志表名等内部实现。\n\n"
                f"时间范围：最近 {days} 天\n\n【活动日志】\n{event_lines}\n\n【AI 对话】\n{chat_lines}"
            )
            answer = llm.call_chat(
                cfg,
                [
                    {"role": "system", "content": "你是严谨、具体的高数学习教练，只输出 Markdown 学习报告。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.25,
                timeout=90.0,
            )
            if answer and answer.strip():
                markdown = answer.strip()
                ai_used = True
        except Exception:  # noqa: BLE001
            pass
    return {
        "markdown": markdown,
        "ai_used": ai_used,
        "days": days,
        "events": len(events),
        "ai_messages": len(chats),
    }
