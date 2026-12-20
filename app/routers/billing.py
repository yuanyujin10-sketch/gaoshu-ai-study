"""本体免费后的兼容接口：旧收费写入口已关闭，仅保留历史只读与反馈。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import billing, growth
from ..business_records import FEEDBACK, INVITED, ORDERS
from ..config import load_pricing
from ..db import connect
from ..deps import current_user
from ..utils import now_iso

router = APIRouter(prefix="/api/billing", tags=["billing"])
feedback_router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackIn(BaseModel):
    content: str


def _closed(user: dict) -> None:
    """旧收费写入口：管理员保持原有 403，普通账号统一 410，不产生任何写入。"""
    if user.get("is_admin"):
        raise HTTPException(403, detail={"code": "admin_billing", "message": "此账号无需购买或兑换"})
    raise HTTPException(410, detail={"code": "billing_closed", "message": "高数本体已永久免费，旧收费功能已关闭"})


@router.get("/plans")
def plans(user: dict = Depends(current_user)):
    with connect() as conn:
        row = conn.execute(
            "SELECT plan, plan_expires_at, discount_percent, referral_code, is_admin "
            "FROM users WHERE id = ?", (user["id"],)
        ).fetchone()
    u = dict(row)
    pricing = load_pricing()
    return {
        "plans": [],
        "discount": pricing["discount"],
        "growth": growth.status(user["id"]),
        "user": {
            "plan": u["plan"],
            "plan_expires_at": u["plan_expires_at"],
            "discount_percent": u["discount_percent"],
            "is_admin": bool(u["is_admin"]),
            "referral_code": None if u["is_admin"] else u["referral_code"],
            "is_active": billing.is_active(u),
        },
    }


@router.post("/order")
def create_order(user: dict = Depends(current_user)):
    _closed(user)


@router.get("/orders")
def my_orders(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            ORDERS + " WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 50", (user["id"],)
        ).fetchall()
    return {"orders": [dict(r) for r in rows]}


@router.post("/redeem")
def redeem(user: dict = Depends(current_user)):
    _closed(user)


@router.get("/referral")
def referral(user: dict = Depends(current_user)):
    with connect() as conn:
        me = conn.execute(
            "SELECT CASE WHEN is_admin = 0 THEN referral_code END AS referral_code "
            "FROM users WHERE id = ?", (user["id"],)
        ).fetchone()
        rows = conn.execute(INVITED, (user["id"],)).fetchall()
    return {
        "referral_code": me["referral_code"],
        "invited": [dict(r) for r in rows],
        "reward_percent": 0 if me["referral_code"] is not None else None,
    }


@feedback_router.post("")
def submit_feedback(payload: FeedbackIn, user: dict = Depends(current_user)):
    content = payload.content.strip()
    if len(content) < 2:
        raise HTTPException(400, detail={"code": "empty", "message": "请写点内容"})
    if len(content) > 2000:
        content = content[:2000]
    with connect() as conn:
        conn.execute(
            "INSERT INTO feedback (user_id, content, status, created_at) VALUES (?, ?, 'pending', ?)",
            (user["id"], content, now_iso()),
        )
        conn.commit()
    return {"ok": True, "message": "感谢反馈，已提交。"}


@feedback_router.get("")
def my_feedback(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            FEEDBACK + " WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 50", (user["id"],)
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
