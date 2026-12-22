"""AI 客服：反馈/申诉整理、提交、管理端处理。"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import ai, llm, platform
from ..config import DATA_DIR
from ..db import connect
from ..deps import admin_user, current_user
from ..utils import now_iso

router = APIRouter(prefix="/api/support", tags=["support"])
admin_router = APIRouter(
    prefix="/api/admin/support", tags=["admin"], dependencies=[Depends(admin_user)]
)

STATUS_LABELS = {
    "pending": "待处理",
    "processing": "处理中",
    "resolved": "已解决",
    "rejected": "已拒绝",
}


class OrganizeIn(BaseModel):
    text: str


class TicketIn(BaseModel):
    raw_text: str
    title: str | None = None
    category: str | None = None
    severity: str | None = None
    markdown: str | None = None
    ai_used: bool = False


class StatusIn(BaseModel):
    status: str
    note: str | None = None


def _ticket_dict(row, with_md: bool = True) -> dict:
    d = dict(row)
    d["status_label"] = STATUS_LABELS.get(d.get("status"), d.get("status"))
    if not with_md:
        d = {k: v for k, v in d.items() if k not in ("organized_md", "raw_text")}
    return d


def _write_ticket_file(ticket_id, username, user_id, raw, title, category, severity, md, ts):
    folder = DATA_DIR / "support"
    folder.mkdir(parents=True, exist_ok=True)
    content = (
        f"# 反馈 / 申诉 #{ticket_id} · {title}\n\n"
        f"- 提交人：{username}（user_id={user_id}）\n"
        f"- 分类：{category}\n"
        f"- 严重程度：{severity}\n"
        f"- 提交时间：{ts}\n"
        f"- 状态：待处理\n\n"
        f"## 整理后的内容\n\n{md}\n\n---\n\n## 用户原话\n\n{raw}\n"
    )
    path = folder / f"ticket_{ticket_id}.md"
    path.write_text(content, encoding="utf-8")
    return path


@router.post("/organize")
def organize(payload: OrganizeIn, user: dict = Depends(current_user)):
    text = (payload.text or "").strip()
    if len(text) < 2:
        raise HTTPException(400, detail={"code": "empty", "message": "先写点内容再整理"})
    cfg = llm.get_user_config(user["id"])
    return ai.organize_support(cfg, text[:4000])


@router.post("/tickets")
def create_ticket(payload: TicketIn, user: dict = Depends(current_user)):
    raw = (payload.raw_text or "").strip()[:4000]
    if len(raw) < 2:
        raise HTTPException(400, detail={"code": "empty", "message": "问题描述太短"})
    title = (payload.title or "").strip()[:60]
    category = (payload.category or "").strip()
    severity = (payload.severity or "").strip()
    md = (payload.markdown or "").strip()[:8000]
    ai_used = bool(payload.ai_used)
    if not md:
        cfg = llm.get_user_config(user["id"])
        res = ai.organize_support(cfg, raw)
        md = (res.get("markdown") or ai.ticket_template(raw))[:8000]
        title = title or res.get("title") or "用户反馈"
        category = category or res.get("category") or "其他"
        severity = severity or res.get("severity") or "中"
        ai_used = bool(res.get("ai_used"))
    title = title or "用户反馈"
    if category not in ai.SUPPORT_CATEGORIES:
        category = "其他"
    if severity not in ("低", "中", "高"):
        severity = "中"
    ts = now_iso()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO support_tickets (user_id, category, title, severity, raw_text, "
            "organized_md, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (user["id"], category, title, severity, raw, md, ts, ts),
        )
        ticket_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
    try:
        _write_ticket_file(
            ticket_id, user.get("username", ""), user["id"], raw, title, category, severity, md, ts
        )
    except OSError:
        pass
    platform_sent = None
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        content = (title + "\n\n" + md + "\n\n" + raw).strip()
        platform_sent = platform.service().send_feedback(content)
    return {"ticket": _ticket_dict(row), "ai_used": ai_used, "platform_sent": platform_sent}


@router.get("/tickets")
def my_tickets(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM support_tickets WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return {"items": [_ticket_dict(r, with_md=False) for r in rows]}


@router.get("/tickets/{ticket_id}")
def my_ticket(ticket_id: int, user: dict = Depends(current_user)):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM support_tickets WHERE id = ? AND user_id = ?",
            (ticket_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_ticket", "message": "记录不存在"})
    return {"ticket": _ticket_dict(row)}


@admin_router.get("/tickets")
def admin_tickets(status: str = "all"):
    with connect() as conn:
        if status in STATUS_LABELS:
            rows = conn.execute(
                "SELECT t.*, u.username FROM support_tickets t JOIN users u ON u.id = t.user_id "
                "WHERE t.status = ? ORDER BY t.id DESC LIMIT 200",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT t.*, u.username FROM support_tickets t JOIN users u ON u.id = t.user_id "
                "ORDER BY t.id DESC LIMIT 200"
            ).fetchall()
    return {"items": [_ticket_dict(r) for r in rows]}


@admin_router.post("/tickets/{ticket_id}/status")
def update_ticket_status(ticket_id: int, payload: StatusIn):
    if payload.status not in STATUS_LABELS:
        raise HTTPException(400, detail={"code": "bad_status", "message": "状态无效"})
    with connect() as conn:
        row = conn.execute("SELECT id FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code": "no_ticket", "message": "记录不存在"})
        conn.execute(
            "UPDATE support_tickets SET status = ?, admin_note = COALESCE(?, admin_note), "
            "updated_at = ? WHERE id = ?",
            (payload.status, (payload.note or None), now_iso(), ticket_id),
        )
        conn.commit()
        row = conn.execute(
            "SELECT t.*, u.username FROM support_tickets t JOIN users u ON u.id = t.user_id "
            "WHERE t.id = ?",
            (ticket_id,),
        ).fetchone()
    return {"ticket": _ticket_dict(row), "message": "已更新为 " + STATUS_LABELS[payload.status]}
