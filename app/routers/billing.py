"""收费、订单、兑换码、邀请、反馈（降价）。"""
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


class OrderIn(BaseModel):
    plan_id: str


class RedeemIn(BaseModel):
    code: str


class FeedbackIn(BaseModel):
    content: str


def _plans(pricing: dict) -> list[dict]:
    return [p for p in pricing["plans"] if p.get("id") != "admin"]


def _start_purchase(conn, user_id: int):
    # 角色检查、建单或消费兑换码在同一个写事务内，避免旧会话绕过。
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT discount_percent FROM users WHERE id = ? AND is_admin = 0", (user_id,)
    ).fetchone()
    if not row:
        raise HTTPException(403, detail={"code": "admin_billing", "message": "此账号无需购买或兑换"})
    return row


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
        "plans": _plans(pricing),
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
def create_order(payload: OrderIn, user: dict = Depends(current_user)):
    with connect() as conn:
        row = _start_purchase(conn, user["id"])
        plan = next((p for p in _plans(load_pricing()) if p.get("id") == payload.plan_id), None)
        if not plan:
            raise HTTPException(404, detail={"code": "no_plan", "message": "套餐不存在"})
        discount, final = billing.compute_order_price(dict(row), int(plan["price_cents"]))
        cur = conn.execute(
            "INSERT INTO orders (user_id, plan_id, plan_name, days, list_cents, discount_percent, "
            "final_cents, status, created_at, note) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (
                user["id"],
                plan["id"],
                plan["name"],
                int(plan["days"]),
                int(plan["price_cents"]),
                discount,
                final,
                now_iso(),
                None,
            ),
        )
        order_id = cur.lastrowid
        if final <= 0:
            order = billing.apply_order_paid(conn, order_id)
            message = f"已开通「{plan['name']}」{plan['days']} 天"
            payment_note = None
        else:
            order = dict(conn.execute(ORDERS + " WHERE r.id = ?", (order_id,)).fetchone())
            message = "订单已创建"
            payment_note = (
                "内测阶段尚未接入在线支付：请把订单号发给管理员完成支付，"
                "管理员确认后会自动开通。"
            )
        conn.commit()
    return {"order": order, "message": message, "payment_note": payment_note}


@router.get("/orders")
def my_orders(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            ORDERS + " WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 50", (user["id"],)
        ).fetchall()
    return {"orders": [dict(r) for r in rows]}


@router.post("/redeem")
def redeem(payload: RedeemIn, user: dict = Depends(current_user)):
    with connect() as conn:
        _start_purchase(conn, user["id"])
        code = payload.code.strip().upper()
        if not code:
            raise HTTPException(400, detail={"code": "bad_code", "message": "请输入兑换码"})
        c = conn.execute("SELECT * FROM redeem_codes WHERE code = ?", (code,)).fetchone()
        if not c:
            raise HTTPException(404, detail={"code": "no_code", "message": "兑换码不存在"})
        if c["expires_at"] and c["expires_at"] <= now_iso():
            raise HTTPException(400, detail={"code": "expired_code", "message": "兑换码已过期"})
        if c["used_count"] >= c["max_uses"]:
            raise HTTPException(400, detail={"code": "used_code", "message": "兑换码已被用完"})
        used = conn.execute(
            "SELECT 1 FROM redemptions WHERE code_id = ? AND user_id = ?", (c["id"], user["id"])
        ).fetchone()
        if used:
            raise HTTPException(400, detail={"code": "used_by_me", "message": "你已经使用过这个兑换码"})
        conn.execute(
            "INSERT INTO redemptions (code_id, user_id, created_at) VALUES (?, ?, ?)",
            (c["id"], user["id"], now_iso()),
        )
        conn.execute("UPDATE redeem_codes SET used_count = used_count + 1 WHERE id = ?", (c["id"],))
        if c["kind"] == "days":
            expiry = billing.activate_days(conn, user["id"], int(c["value"]), "code")
            message = f"兑换成功：已获得 {c['value']} 天使用时长，到期时间 {expiry[:10]}"
        elif c["kind"] == "discount":
            new = billing.grant_discount(conn, user["id"], int(c["value"]))
            message = f"兑换成功：下次下单减免 {c['value']}%（当前累计 {new}%）"
        else:
            raise HTTPException(400, detail={"code": "bad_code_kind", "message": "兑换码类型无效"})
        conn.commit()
    return {"ok": True, "message": message}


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
        "reward_percent": (
            load_pricing()["discount"].get("referral_reward_percent", 0)
            if me["referral_code"] is not None else None
        ),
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
    if user.get("is_admin"):
        return {"ok": True, "message": "感谢反馈，已提交。"}
    pct = load_pricing()["discount"].get("suggestion_reward_percent", 0)
    required = int((load_pricing().get("growth") or {}).get("feedback_required", 3) or 3)
    return {
        "ok": True,
        "message": f"感谢反馈！被采纳后会获得 {pct}% 的下次下单减免；累计 {required} 条被采纳反馈可永久免费。",
    }


@feedback_router.get("")
def my_feedback(user: dict = Depends(current_user)):
    with connect() as conn:
        rows = conn.execute(
            FEEDBACK + " WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 50", (user["id"],)
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
