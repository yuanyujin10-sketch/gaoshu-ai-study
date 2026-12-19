"""账号：注册、登录（单设备）、登出、找回密码、修改密码。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import growth
from ..admin_accounts import USERNAME_RE, revoke_sessions, unique_referral_code, validate_admin_password
from ..config import SESSION_DAYS, load_pricing
from ..db import connect, session_role_allowed
from ..deps import current_user, public_user
from ..security import (
    hash_password,
    new_token,
    sha256_hex,
    verify_password,
)
from ..utils import add_days_iso, now_iso

router = APIRouter(prefix="/api/auth", tags=["auth"])
NO_RECOVERY = {"code": "no_recovery", "message": "该账号没有设置密保问题，请联系管理员重置密码"}


class RegisterIn(BaseModel):
    username: str
    password: str
    email: str | None = None
    recovery_question: str | None = None
    recovery_answer: str | None = None
    referral_code: str | None = None
    device_id: str
    device_name: str | None = None


class LoginIn(BaseModel):
    username: str
    password: str
    device_id: str
    device_name: str | None = None
    force: bool = False


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str


class ResetPasswordIn(BaseModel):
    username: str
    answer: str
    new_password: str


def _start_session(conn, user_id: int, device_id: str, device_name: str | None) -> str:
    token = new_token()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, device_id, device_name, created_at, expires_at, revoked) "
        "VALUES (?, ?, ?, ?, ?, ?, 0)",
        (
            sha256_hex(token),
            user_id,
            device_id[:128],
            (device_name or "未命名设备")[:80],
            now_iso(),
            add_days_iso(SESSION_DAYS),
        ),
    )
    return token


def _active_sessions(conn, user_id: int):
    return conn.execute(
        "SELECT token_hash, device_id, device_name, expires_at FROM sessions "
        "WHERE user_id = ? AND revoked = 0 AND expires_at > ?",
        (user_id, now_iso()),
    ).fetchall()


@router.post("/register")
def register(payload: RegisterIn):
    username = payload.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(400, detail={"code": "bad_username", "message": "用户名需为 2-32 位中文/字母/数字/下划线"})
    if len(payload.password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "密码至少 6 位"})
    if not payload.device_id.strip():
        raise HTTPException(400, detail={"code": "bad_device", "message": "缺少设备标识"})
    if payload.recovery_question and payload.recovery_answer and len(payload.recovery_answer.strip()) < 2:
        raise HTTPException(400, detail={"code": "bad_answer", "message": "密保答案至少 2 个字符"})

    password_hash = hash_password(payload.password)
    answer_hash = (
        hash_password(payload.recovery_answer.strip()) if payload.recovery_question and payload.recovery_answer else None
    )
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise HTTPException(409, detail={"code": "user_exists", "message": "用户名已被注册"})

        referred_by = None
        discount = 0
        if payload.referral_code:
            ref = conn.execute(
                "SELECT id FROM users WHERE referral_code = ? AND is_admin = 0",
                (payload.referral_code.strip().upper(),),
            ).fetchone()
            if ref:
                referred_by = ref["id"]
                discount = int(load_pricing()["discount"].get("referee_welcome_percent", 0))

        initial_plan, initial_expiry = growth.initial_plan()
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, email, recovery_question, recovery_answer_hash, "
            "is_admin, referral_code, referred_by, discount_percent, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)",
            (
                username,
                password_hash,
                (payload.email or "").strip() or None,
                (payload.recovery_question or "").strip() or None,
                answer_hash,
                unique_referral_code(conn),
                referred_by,
                discount,
                initial_plan,
                initial_expiry,
                now_iso(),
            ),
        )
        user_id = cur.lastrowid
        if referred_by:
            conn.execute(
                "INSERT INTO referrals (referrer_id, referee_id, status, created_at) VALUES (?, ?, 'pending', ?)",
                (referred_by, user_id, now_iso()),
            )
        token = _start_session(conn, user_id, payload.device_id.strip(), payload.device_name)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
    return {"token": token, "user": public_user(row)}


@router.post("/login")
def login(payload: LoginIn):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (payload.username.strip(),)
        ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(401, detail={"code": "bad_credentials", "message": "用户名或密码错误"})

        # 校验口令期间若发生重置，不得用已经失效的旧凭据再签发会话。
        conn.execute("BEGIN IMMEDIATE")
        if not session_role_allowed(conn, row["is_admin"]) or not conn.execute(
            "SELECT 1 FROM users WHERE id = ? AND password_hash = ? AND is_admin = ?",
            (row["id"], row["password_hash"], row["is_admin"]),
        ).fetchone():
            raise HTTPException(401, detail={"code": "bad_credentials", "message": "用户名或密码错误"})
        active = _active_sessions(conn, row["id"])
        other = [s for s in active if s["device_id"] != payload.device_id.strip()]
        if other and not payload.force:
            device_name = other[0]["device_name"] or "另一台设备"
            raise HTTPException(
                409,
                detail={
                    "code": "device_conflict",
                    "message": f"该账号正在「{device_name}」上登录使用。一个账号同时只能登录一台设备；"
                    f"如要继续在此设备登录，另一台设备会被强制下线。",
                    "active_device_name": device_name,
                },
            )
        # 单设备策略：无论同设备还是强制登录，都注销掉该账号全部旧会话
        revoke_sessions(conn, row["id"])
        token = _start_session(conn, row["id"], payload.device_id.strip(), payload.device_name)
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), row["id"]))
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    return {"token": token, "user": public_user(row)}


@router.post("/logout")
def logout(user: dict = Depends(current_user)):
    with connect() as conn:
        conn.execute(
            "UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (user["session_token_hash"],)
        )
        conn.commit()
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {"user": public_user(user)}


@router.get("/recovery")
def recovery_question(username: str):
    with connect() as conn:
        row = conn.execute(
            "SELECT recovery_question FROM users WHERE username = ? AND is_admin = 0", (username.strip(),)
        ).fetchone()
    if not row or not row["recovery_question"]:
        raise HTTPException(404, detail=NO_RECOVERY)
    return {"question": row["recovery_question"]}


@router.post("/reset_password")
def reset_password(payload: ResetPasswordIn):
    if len(payload.new_password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "新密码至少 6 位"})
    with connect() as conn:
        row = conn.execute(
            "SELECT id, recovery_question, recovery_answer_hash FROM users WHERE username = ? AND is_admin = 0",
            (payload.username.strip(),),
        ).fetchone()
        if not row or not row["recovery_question"] or not row["recovery_answer_hash"]:
            raise HTTPException(404, detail=NO_RECOVERY)
        if not verify_password(payload.answer.strip(), row["recovery_answer_hash"]):
            raise HTTPException(400, detail={"code": "bad_answer", "message": "密保答案不正确"})
        changed = conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ? AND is_admin = 0",
            (hash_password(payload.new_password), row["id"]),
        )
        if not changed.rowcount:
            raise HTTPException(404, detail=NO_RECOVERY)
        revoke_sessions(conn, row["id"])
        conn.commit()
    return {"ok": True, "message": "密码已重置，请重新登录"}


@router.post("/change_password")
def change_password(payload: ChangePasswordIn, user: dict = Depends(current_user)):
    if user["is_admin"]:
        try:
            validate_admin_password(user["username"], payload.new_password)
        except ValueError as exc:
            raise HTTPException(400, detail={"code": "bad_password", "message": str(exc)}) from exc
    elif len(payload.new_password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "新密码至少 6 位"})
    if not verify_password(payload.old_password, user["password_hash"]):
        raise HTTPException(400, detail={"code": "bad_password", "message": "原密码不正确"})
    with connect() as conn:
        changed = conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ? AND is_admin = ? "
            "AND EXISTS (SELECT 1 FROM sessions WHERE token_hash = ? AND user_id = users.id "
            "AND revoked = 0 AND expires_at > ?)",
            (
                hash_password(payload.new_password), user["id"], user["password_hash"],
                user["is_admin"], user["session_token_hash"], now_iso(),
            ),
        )
        if not changed.rowcount:
            raise HTTPException(401, detail={"code": "session_expired", "message": "登录已失效，请重新登录"})
        if user["is_admin"]:
            revoke_sessions(conn, user["id"])
        else:
            conn.execute(
                "UPDATE sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0 AND token_hash <> ?",
                (user["id"], user["session_token_hash"]),
            )
        conn.commit()
    return {"ok": True, "message": "密码已修改，请重新登录" if user["is_admin"] else "密码已修改"}
