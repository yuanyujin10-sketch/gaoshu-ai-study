"""管理员接口：订单确认、反馈审核、兑换码、用户授权。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import activity, billing, growth
from ..config import load_pricing, save_pricing
from ..db import connect
from ..deps import admin_user, public_user
from ..security import new_redeem_code
from ..utils import add_days_iso, now_iso

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])


class DecisionIn(BaseModel):
    accept: bool
    reward_percent: int | None = None


class CodeIn(BaseModel):
    kind: str
    value: int
    max_uses: int = 1
    note: str = ""
    expires_days: int = 90


class GrantIn(BaseModel):
    days: int = 0
    discount_percent: int = 0


class GrowthIn(BaseModel):
    access_gate_enabled: bool = True
    trial_days: int = 3
    new_user_plan: str = "test"
    feedback_required: int = 3
    share_required: int = 3
    share_url: str = ""
    public_base_url: str = ""


@router.get("/overview")
def overview():
    with connect() as conn:
        counts = {}
        for table in ("users", "orders", "materials", "feedback", "redeem_codes", "questionnaire_responses"):
            counts[table] = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
        counts["pending_orders"] = conn.execute(
            "SELECT COUNT(*) AS c FROM orders WHERE status = 'pending'"
        ).fetchone()["c"]
        counts["pending_feedback"] = conn.execute(
            "SELECT COUNT(*) AS c FROM feedback WHERE status = 'pending'"
        ).fetchone()["c"]
        counts["pending_support"] = conn.execute(
            "SELECT COUNT(*) AS c FROM support_tickets WHERE status = 'pending'"
        ).fetchone()["c"]
    return counts


@router.get("/orders")
def orders(status: str = "all"):
    with connect() as conn:
        if status in ("pending", "paid"):
            rows = conn.execute(
                "SELECT o.*, u.username FROM orders o JOIN users u ON u.id = o.user_id "
                "WHERE o.status = ? ORDER BY o.id DESC LIMIT 200",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT o.*, u.username FROM orders o JOIN users u ON u.id = o.user_id "
                "ORDER BY o.id DESC LIMIT 200"
            ).fetchall()
    return {"orders": [dict(r) for r in rows]}


@router.post("/orders/{order_id}/paid")
def mark_paid(order_id: int, admin: dict = Depends(admin_user)):
    with connect() as conn:
        try:
            order = billing.apply_order_paid(conn, order_id)
        except ValueError:
            raise HTTPException(404, detail={"code": "no_order", "message": "订单不存在"})
        conn.commit()
    return {"order": order, "message": "已确认支付并开通"}


@router.get("/feedback")
def feedback_list(status: str = "all"):
    with connect() as conn:
        if status in ("pending", "accepted", "rejected"):
            rows = conn.execute(
                "SELECT f.*, u.username FROM feedback f JOIN users u ON u.id = f.user_id "
                "WHERE f.status = ? ORDER BY f.id DESC LIMIT 200",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT f.*, u.username FROM feedback f JOIN users u ON u.id = f.user_id "
                "ORDER BY f.id DESC LIMIT 200"
            ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/activity")
def activity_log(limit: int = 200, days: int | None = None, user_id: int | None = None, kind: str = ""):
    return {"items": activity.all_events(limit=limit, days=days, user_id=user_id, kind=kind)}


@router.get("/ai-history")
def admin_ai_history(limit: int = 200, user_id: int | None = None, mode: str = ""):
    return {"items": activity.all_ai_recent(limit=limit, user_id=user_id, mode=mode)}


@router.get("/surveys")
def survey_responses():
    with connect() as conn:
        rows = conn.execute(
            "SELECT q.*, u.username FROM questionnaire_responses q "
            "JOIN users u ON u.id = q.user_id ORDER BY q.id DESC LIMIT 300"
        ).fetchall()
    items = []
    for row in rows:
        d = dict(row)
        try:
            d["answers"] = json.loads(d.pop("answers_json") or "{}")
        except ValueError:
            d["answers"] = {}
        items.append(d)
    return {"items": items}


@router.post("/feedback/{feedback_id}/decision")
def decide_feedback(feedback_id: int, payload: DecisionIn):
    with connect() as conn:
        row = conn.execute("SELECT * FROM feedback WHERE id = ?", (feedback_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code": "no_feedback", "message": "反馈不存在"})
        if row["status"] != "pending":
            raise HTTPException(400, detail={"code": "already_decided", "message": "这条反馈已经处理过了"})
        if payload.accept:
            default_pct = int(load_pricing()["discount"].get("suggestion_reward_percent", 0))
            pct = billing.clamp_discount(
                payload.reward_percent if payload.reward_percent is not None else default_pct
            )
            new_discount = billing.grant_discount(conn, row["user_id"], pct)
            conn.execute(
                "UPDATE feedback SET status = 'accepted', reward_percent = ?, decided_at = ? WHERE id = ?",
                (pct, now_iso(), feedback_id),
            )
            unlocked = growth.maybe_grant(conn, row["user_id"])
            conn.commit()
            extra = "；已达永久免费条件，已解锁" if unlocked else ""
            return {"ok": True, "message": f"已采纳，并给用户增加 {pct}% 降价（累计 {new_discount}%）{extra}"}
        conn.execute(
            "UPDATE feedback SET status = 'rejected', decided_at = ? WHERE id = ?",
            (now_iso(), feedback_id),
        )
        conn.commit()
    return {"ok": True, "message": "已拒绝"}


@router.get("/codes")
def codes():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM redeem_codes ORDER BY id DESC LIMIT 200").fetchall()
    return {"codes": [dict(r) for r in rows]}


@router.post("/codes")
def create_code(payload: CodeIn):
    if payload.kind not in ("days", "discount"):
        raise HTTPException(400, detail={"code": "bad_kind", "message": "kind 只能是 days 或 discount"})
    if payload.value <= 0:
        raise HTTPException(400, detail={"code": "bad_value", "message": "value 必须大于 0"})
    if payload.max_uses < 1:
        raise HTTPException(400, detail={"code": "bad_uses", "message": "max_uses 至少为 1"})
    with connect() as conn:
        code = new_redeem_code("D" if payload.kind == "days" else "R")
        while conn.execute("SELECT 1 FROM redeem_codes WHERE code = ?", (code,)).fetchone():
            code = new_redeem_code("D" if payload.kind == "days" else "R")
        expires = add_days_iso(payload.expires_days) if payload.expires_days and payload.expires_days > 0 else None
        conn.execute(
            "INSERT INTO redeem_codes (code, kind, value, note, max_uses, used_count, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (code, payload.kind, payload.value, payload.note, payload.max_uses, expires, now_iso()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM redeem_codes WHERE code = ?", (code,)).fetchone()
    return {"code": dict(row)}


@router.post("/users/{user_id}/grant")
def grant(user_id: int, payload: GrantIn):
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code": "no_user", "message": "用户不存在"})
        if payload.days:
            billing.activate_days(conn, user_id, payload.days)
        if payload.discount_percent:
            billing.grant_discount(conn, user_id, payload.discount_percent)
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"user": public_user(row), "message": "已发放"}


@router.get("/users")
def users(q: str = ""):
    with connect() as conn:
        if q:
            rows = conn.execute(
                "SELECT * FROM users WHERE username LIKE ? ORDER BY id DESC LIMIT 100",
                (f"%{q}%",),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users ORDER BY id DESC LIMIT 100").fetchall()
    return {"users": [public_user(r) for r in rows]}


@router.get("/growth")
def get_growth():
    data = load_pricing()
    with connect() as conn:
        counts = {
            "test_users": conn.execute("SELECT COUNT(*) AS c FROM users WHERE plan = 'test' AND is_admin = 0").fetchone()["c"],
            "trial_users": conn.execute("SELECT COUNT(*) AS c FROM users WHERE plan = 'trial'").fetchone()["c"],
            "forever_users": conn.execute("SELECT COUNT(*) AS c FROM users WHERE plan = 'forever'").fetchone()["c"],
        }
    return {"growth": data.get("growth") or {}, "counts": counts}


@router.put("/growth")
def set_growth(payload: GrowthIn):
    if payload.new_user_plan not in ("test", "trial"):
        raise HTTPException(400, detail={"code": "bad_plan", "message": "新用户身份只能是 test 或 trial"})
    if not (1 <= payload.trial_days <= 30):
        raise HTTPException(400, detail={"code": "bad_days", "message": "试用天数需在 1–30 天"})
    if not (1 <= payload.feedback_required <= 20):
        raise HTTPException(400, detail={"code": "bad_required", "message": "反馈任务数量需在 1–20"})
    if not (3 <= payload.share_required <= 5):
        raise HTTPException(400, detail={"code": "bad_required", "message": "转发人数需在 3–5 人"})
    for field, value in (("share_url", payload.share_url), ("public_base_url", payload.public_base_url)):
        value = (value or "").strip()
        if value and not (value.startswith("http://") or value.startswith("https://")):
            raise HTTPException(400, detail={"code": "bad_url", "message": f"{field} 必须以 http:// 或 https:// 开头"})
    data = load_pricing()
    data["growth"] = {
        "access_gate_enabled": bool(payload.access_gate_enabled),
        "trial_days": payload.trial_days,
        "new_user_plan": payload.new_user_plan,
        "feedback_required": payload.feedback_required,
        "share_required": max(3, min(5, int(payload.share_required or 3))),
        "share_url": payload.share_url.strip(),
        "public_base_url": payload.public_base_url.strip().rstrip("/"),
    }
    save_pricing(data)
    return {"ok": True, "growth": data["growth"]}


@router.post("/users/{user_id}/to-normal")
def to_normal(user_id: int):
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code": "no_user", "message": "用户不存在"})
        if row["is_admin"]:
            raise HTTPException(400, detail={"code": "admin_user", "message": "管理员账号不需要转换"})
        changed = growth.convert_to_normal(conn, user_id)
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not changed:
        raise HTTPException(400, detail={"code": "not_test", "message": "只有测试服账号可以转成普通用户"})
    return {"user": public_user(row), "message": "已转为普通用户并开始 3 天试用"}


@router.post("/test-users/convert")
def convert_test_users():
    with connect() as conn:
        rows = conn.execute("SELECT id FROM users WHERE plan = 'test' AND is_admin = 0").fetchall()
        changed = 0
        for row in rows:
            if growth.convert_to_normal(conn, row["id"]):
                changed += 1
        conn.commit()
    return {"converted": changed, "message": f"已把 {changed} 个测试服账号转为普通用户并开始试用"}
