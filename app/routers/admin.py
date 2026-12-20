"""管理员接口：历史记录只读、反馈审核、增长设置（仅分享链接可配）。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import activity, growth
from ..business_records import FEEDBACK, ORDERS, admin_records
from ..config import load_pricing, save_pricing
from ..db import connect, user_columns
from ..deps import admin_user, public_user
from ..registration import valid_public_base_url, valid_share_url
from ..utils import now_iso

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

_CODES = (
    "SELECT id, code, kind, value, note, max_uses, used_count, expires_at, created_at "
    "FROM redeem_codes"
)


class DecisionIn(BaseModel):
    accept: bool


class GrowthIn(BaseModel):
    # 仅这两个地址可改；旧客户端多传的开关/人数等字段一律忽略。
    share_url: str | None = None
    public_base_url: str | None = None


def _closed() -> HTTPException:
    return HTTPException(
        410,
        detail={"code": "billing_closed", "message": "高数本体已永久免费，旧收费功能已关闭"},
    )


def _student_filter(conn, alias: str = "") -> str:
    """旧网页后台仅排除软删学生；未迁移旧表没有该列时不过滤。"""
    return f" AND {alias}account_status <> 'deleted'" if "account_status" in user_columns(conn) else ""



def _growth_view(data: dict) -> dict:
    view = dict(data.get("growth") or {})
    # 有效门槛恒开、分享人数恒为 3；其余旧字段只读保留以兼容旧客户端。
    view["access_gate_enabled"] = True
    view["share_required"] = 3
    return view


def _effective_gate() -> dict:
    effective = dict(growth.effective_access_gate())
    effective["access_gate_enabled"] = True
    return effective


@router.get("/overview")
def overview():
    with connect() as conn:
        sf = _student_filter(conn, "u.")
        counts = {
            "users": conn.execute(
                f"SELECT COUNT(*) AS c FROM users u WHERE u.is_admin = 0{sf}"
            ).fetchone()["c"],
            "questionnaire_responses": conn.execute(
                "SELECT COUNT(*) AS c FROM questionnaire_responses q "
                f"JOIN users u ON u.id = q.user_id WHERE u.is_admin = 0{sf}"
            ).fetchone()["c"],
            "materials": conn.execute(
                "SELECT COUNT(*) AS c FROM materials m "
                f"JOIN users u ON u.id = m.user_id WHERE u.is_admin = 0{sf}"
            ).fetchone()["c"],
        }
        for table in ("orders", "feedback", "redeem_codes"):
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
        rows = admin_records(conn, ORDERS, status if status in ("pending", "paid") else None)
    return {"orders": [dict(r) for r in rows]}


@router.post("/orders/{order_id}/paid")
def mark_paid(order_id: int):
    raise _closed()


@router.get("/feedback")
def feedback_list(status: str = "all"):
    with connect() as conn:
        selected = status if status in ("pending", "accepted", "rejected") else None
        rows = admin_records(conn, FEEDBACK, selected)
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
        sf = _student_filter(conn, "u.")
        rows = conn.execute(
            "SELECT q.*, u.username FROM questionnaire_responses q "
            f"JOIN users u ON u.id = q.user_id WHERE u.is_admin = 0{sf} "
            "ORDER BY q.id DESC LIMIT 300"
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
    """只记录采纳/拒绝历史，不再发折扣或解锁（本体已永久免费）。"""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(FEEDBACK + " WHERE r.id = ?", (feedback_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code": "no_feedback", "message": "反馈不存在"})
        if row["status"] != "pending":
            raise HTTPException(400, detail={"code": "already_decided", "message": "这条反馈已经处理过了"})
        if payload.accept:
            conn.execute(
                "UPDATE feedback SET status = 'accepted', reward_percent = 0, decided_at = ? WHERE id = ?",
                (now_iso(), feedback_id),
            )
            message = "已采纳"
        else:
            conn.execute(
                "UPDATE feedback SET status = 'rejected', decided_at = ? WHERE id = ?",
                (now_iso(), feedback_id),
            )
            message = "已拒绝"
        conn.commit()
    return {"ok": True, "message": message}


@router.get("/codes")
def codes():
    with connect() as conn:
        rows = conn.execute(_CODES + " ORDER BY id DESC LIMIT 200").fetchall()
    return {"codes": [dict(r) for r in rows]}


@router.post("/codes")
def create_code():
    raise _closed()


@router.post("/users/{user_id}/grant")
def grant(user_id: int):
    raise _closed()


@router.get("/users")
def users(q: str = ""):
    with connect() as conn:
        has_status = "account_status" in user_columns(conn)
        columns = (
            "id, username, email, is_admin, plan, plan_expires_at, discount_percent, "
            "referral_code, created_at" + (", account_status" if has_status else "")
        )
        sf = " AND account_status <> 'deleted'" if has_status else ""
        where = " AND username LIKE ?" if q else ""
        rows = conn.execute(
            f"SELECT {columns} FROM users WHERE is_admin = 0{sf}{where} ORDER BY id DESC LIMIT 100",
            (f"%{q}%",) if q else (),
        ).fetchall()
    return {"users": [public_user(r) for r in rows]}


@router.get("/growth")
def get_growth():
    data = load_pricing()
    with connect() as conn:
        sf = _student_filter(conn)
        rows = conn.execute(
            "SELECT plan, COUNT(*) AS c FROM users WHERE is_admin = 0 "
            f"AND plan IN ('test', 'trial', 'forever'){sf} GROUP BY plan"
        ).fetchall()
        counts = {"test_users": 0, "trial_users": 0, "forever_users": 0}
        counts.update({r["plan"] + "_users": r["c"] for r in rows})
    return {
        "growth": _growth_view(data),
        "counts": counts,
        "effective": _effective_gate(),
    }


@router.put("/growth")
def set_growth(payload: GrowthIn):
    updates = {}
    if payload.share_url is not None:
        raw = payload.share_url.strip()
        if raw:
            cleaned = valid_share_url(raw)
            if not cleaned:
                raise HTTPException(400, detail={
                    "code": "bad_url",
                    "message": "share_url 必须是公网 HTTPS（或本机回环 HTTP）落地页地址，不能包含账号密码或片段",
                })
            updates["share_url"] = cleaned
        else:
            updates["share_url"] = ""
    if payload.public_base_url is not None:
        raw = payload.public_base_url.strip()
        if raw:
            cleaned = valid_public_base_url(raw)
            if not cleaned:
                raise HTTPException(400, detail={
                    "code": "bad_url",
                    "message": "public_base_url 必须是公网 HTTPS（或本机回环 HTTP）的根地址，不能包含账号密码、查询参数、片段或路径",
                })
            updates["public_base_url"] = cleaned
        else:
            updates["public_base_url"] = ""
    data = load_pricing()
    current = dict(data.get("growth") or {})
    # 只改这两个可编辑项，原收费/门槛配置字段原样保留。
    current.update(updates)
    data["growth"] = current
    save_pricing(data)
    return {"ok": True, "growth": _growth_view(data), "effective": _effective_gate()}


@router.post("/users/{user_id}/to-normal")
def to_normal(user_id: int):
    raise _closed()


@router.post("/test-users/convert")
def convert_test_users():
    raise _closed()
