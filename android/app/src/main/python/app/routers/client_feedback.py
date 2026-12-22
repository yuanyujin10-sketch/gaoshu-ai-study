"""本地客户端 -> 平台的反馈通道。

只负责把本地版「AI 客服 → 反馈 / 申诉」写入平台支持工单；不做账号管理。
管理员在现有「反馈 / 申诉」后台通过用户名「本地客户端」查看。
"""
from __future__ import annotations

import sqlite3
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..db import connect
from ..security import hash_password, new_referral_code, new_token
from ..utils import now_iso

router = APIRouter(prefix="/api/client", tags=["client"])

SYSTEM_USERNAME = "本地客户端"
FEEDBACK_WINDOW_SECONDS = 600
FEEDBACK_MAX_REQUESTS = 5


class ClientFeedbackIn(BaseModel):
    raw_text: str = Field(..., max_length=8000)
    title: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=60)
    severity: str | None = Field(default=None, max_length=10)
    markdown: str | None = Field(default=None, max_length=12000)
    app_version: str | None = Field(default=None, max_length=80)
    client_id: str | None = Field(default=None, max_length=120)


def _system_user_id(conn) -> int:
    row = conn.execute("SELECT id FROM users WHERE username = ?", (SYSTEM_USERNAME,)).fetchone()
    if row:
        return int(row["id"])
    code = new_referral_code()
    while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
        code = new_referral_code()
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, 0, ?, 'forever', ?)",
            (SYSTEM_USERNAME, hash_password(new_token()), code, now_iso()),
        )
        return int(cur.lastrowid)
    except sqlite3.IntegrityError:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (SYSTEM_USERNAME,)).fetchone()
        if not row:
            raise
        return int(row["id"])


def _client_ip(request: Request) -> str:
    for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
        value = (request.headers.get(header) or "").split(",")[0].strip()
        if value:
            return value[:120]
    return (request.client.host if request.client else "unknown")[:120]


def _enforce_feedback_limit(conn, ip: str) -> None:
    """公共反馈接口的简单限流：同一 IP 10 分钟最多 5 条。"""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS client_feedback_rate ("
        "client_key TEXT PRIMARY KEY, window_started REAL NOT NULL, count INTEGER NOT NULL)"
    )
    now_ts = time.time()
    row = conn.execute(
        "SELECT window_started, count FROM client_feedback_rate WHERE client_key = ?", (ip,)
    ).fetchone()
    if row and now_ts - float(row["window_started"]) < FEEDBACK_WINDOW_SECONDS:
        if int(row["count"]) >= FEEDBACK_MAX_REQUESTS:
            raise HTTPException(
                429,
                detail={"code": "rate_limited", "message": "提交太频繁，请稍后再试"},
                headers={"Retry-After": str(FEEDBACK_WINDOW_SECONDS)},
            )
        conn.execute(
            "UPDATE client_feedback_rate SET count = count + 1 WHERE client_key = ?", (ip,)
        )
    else:
        conn.execute(
            "INSERT INTO client_feedback_rate (client_key, window_started, count) VALUES (?, ?, 1) "
            "ON CONFLICT(client_key) DO UPDATE SET window_started = excluded.window_started, count = 1",
            (ip, now_ts),
        )
    conn.commit()


@router.post("/feedback")
def receive_feedback(payload: ClientFeedbackIn, request: Request):
    raw = (payload.raw_text or "").strip()
    if len(raw) < 2:
        raise HTTPException(400, detail={"code": "empty", "message": "问题描述太短"})
    raw = raw[:4000]
    md = (payload.markdown or "").strip()[:8000] or raw
    title = (payload.title or "").strip()[:60] or "本地版用户反馈"
    category = (payload.category or "").strip()[:40] or "其他"
    severity = (payload.severity or "").strip()
    if severity not in ("低", "中", "高"):
        severity = "中"
    meta = []
    if payload.app_version:
        meta.append("版本=" + payload.app_version.strip()[:80])
    if payload.client_id:
        meta.append("客户端=" + payload.client_id.strip()[:120])
    if meta:
        raw = raw + "\n\n[本地版] " + "；".join(meta)
    ts = now_iso()
    with connect() as conn:
        _enforce_feedback_limit(conn, _client_ip(request))
        user_id = _system_user_id(conn)
        cur = conn.execute(
            "INSERT INTO support_tickets (user_id, category, title, severity, raw_text, "
            "organized_md, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (user_id, category, ("[本地版] " + title)[:80], severity, raw, md, ts, ts),
        )
        ticket_id = int(cur.lastrowid)
        conn.commit()
    return {"ok": True, "ticket_id": ticket_id, "source": "local"}
