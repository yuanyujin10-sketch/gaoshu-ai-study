"""依赖注入：当前登录用户、管理权限。"""
from fastapi import Depends, Header, HTTPException

from . import growth
from .billing import is_active
from .db import connect, session_role_allowed
from .security import sha256_hex
from .utils import now_iso


def _auth_error(code: str, message: str, status: int = 401) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _auth_error("unauthorized", "请先登录")
    token = authorization.split(" ", 1)[1].strip()
    token_hash = sha256_hex(token)
    with connect() as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            """
            SELECT u.*, s.token_hash AS session_token_hash, s.device_id AS session_device_id,
                   s.device_name AS session_device_name, s.expires_at AS session_expires_at
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.revoked = 0
            """,
            (token_hash,),
        ).fetchone()
        if row and not session_role_allowed(conn, row["is_admin"]):
            row = None
    if not row or (row["session_expires_at"] or "") <= now_iso():
        raise _auth_error(
            "session_expired",
            "登录已失效（可能已在其他设备登录），请重新登录",
        )
    return dict(row)


def admin_user(user: dict = Depends(current_user)) -> dict:
    if user.get("is_admin") != 1:
        raise _auth_error("forbidden", "需要管理员权限", status=403)
    return user


def active_user(user: dict = Depends(current_user)) -> dict:
    """内容/功能入口：试用到期后所有功能锁定，只保留登录、收费/任务、账号设置。"""
    if not is_active(user):
        raise _auth_error(
            "trial_expired",
            "试用已结束：开通套餐，或完成 3 条被采纳反馈 / 让 3 位同学打开分享链接后继续使用。",
            status=403,
        )
    if not growth.gate_completed(user):
        raise _auth_error(
            "access_gate",
            "使用前请先完成两个步骤：把专属链接转发给 3–5 位同学，并填写一份简单问卷。",
            status=403,
        )
    return user


def entitled_user(user: dict = Depends(current_user)) -> dict:
    """兼容旧调用：AI 功能入口也按同一套试用/测试服/永久免费规则。"""
    return active_user(user)


def public_user(row) -> dict:
    d = dict(row)
    return {
        "id": d["id"],
        "username": d["username"],
        "email": d.get("email"),
        "is_admin": bool(d.get("is_admin")),
        "plan": d.get("plan"),
        "plan_expires_at": d.get("plan_expires_at"),
        "discount_percent": d.get("discount_percent", 0),
        "referral_code": None if d.get("is_admin") else d.get("referral_code"),
        "created_at": d.get("created_at"),
        "active_device_name": d.get("active_device_name"),
        "is_active": is_active(d),
    }


def refresh_user(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise _auth_error("unauthorized", "用户不存在")
    return dict(row)
