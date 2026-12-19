"""AI 客服：反馈/申诉整理、提交、管理端处理。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import ai, llm
from ..business_records import TICKETS, admin_records
from ..config import DATA_DIR
from ..db import connect
from ..deps import admin_user, current_user
from ..ticket_privacy import STATUS_LABELS, write_ticket_file
from ..utils import now_iso

router = APIRouter(prefix="/api/support", tags=["support"])
admin_router = APIRouter(
    prefix="/api/admin/support", tags=["admin"], dependencies=[Depends(admin_user)]
)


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
        row = conn.execute(TICKETS + " WHERE r.id = ?", (ticket_id,)).fetchone()
        conn.commit()
    try:
        write_ticket_file(DATA_DIR / "support", row)
    except OSError:
        pass
    return {"ticket": _ticket_dict(row), "ai_used": ai_used}


@router.get("/tickets")
def my_tickets(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            TICKETS + " WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return {"items": [_ticket_dict(r, with_md=False) for r in rows]}


@router.get("/tickets/{ticket_id}")
def my_ticket(ticket_id: int, user: dict = Depends(current_user)):
    with connect() as conn:
        row = conn.execute(
            TICKETS + " WHERE r.id = ? AND r.user_id = ?",
            (ticket_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_ticket", "message": "记录不存在"})
    return {"ticket": _ticket_dict(row)}


@admin_router.get("/tickets")
def admin_tickets(status: str = "all"):
    with connect() as conn:
        rows = admin_records(conn, TICKETS, status if status in STATUS_LABELS else None)
    return {"items": [_ticket_dict(r) for r in rows]}


@admin_router.post("/tickets/{ticket_id}/status")
def update_ticket_status(ticket_id: int, payload: StatusIn):
    if payload.status not in STATUS_LABELS:
        raise HTTPException(400, detail={"code": "bad_status", "message": "状态无效"})
    with connect() as conn:
        cur = conn.execute(
            "UPDATE support_tickets SET status = ?, admin_note = COALESCE(?, admin_note), "
            "updated_at = ? WHERE id = ?",
            (payload.status, (payload.note or None), now_iso(), ticket_id),
        )
        if not cur.rowcount:
            raise HTTPException(404, detail={"code": "no_ticket", "message": "记录不存在"})
        row = conn.execute(TICKETS + " WHERE r.id = ?", (ticket_id,)).fetchone()
        conn.commit()
    return {"ticket": _ticket_dict(row), "message": "已更新为 " + STATUS_LABELS[payload.status]}
