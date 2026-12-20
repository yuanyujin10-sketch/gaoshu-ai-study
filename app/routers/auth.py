"""账号：注册、登录（单设备）、登出、找回密码、修改密码。"""
from __future__ import annotations

import os
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import growth
from ..config import SESSION_DAYS, load_pricing
from ..db import connect
from ..deps import current_user, public_user
from ..security import (
    hash_password,
    new_referral_code,
    new_token,
    sha256_hex,
    verify_password,
)
from ..utils import add_days_iso, now_iso

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fff]{2,32}$")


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


def _revoke_all(conn, user_id: int) -> None:
    conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0", (user_id,))


@router.post("/local")
def local_login():
    """Windows 本地版：自动创建/复用本机单用户并登录，不暴露给在线部署。"""
    if os.environ.get("GAOSHU_LOCAL_MODE") != "1":
        raise HTTPException(404, detail={"code": "not_found", "message": "本地模式未启用"})
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = 'local'").fetchone()
        if row is None:
            code = new_referral_code()
            while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
                code = new_referral_code()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, email, recovery_question, recovery_answer_hash, "
                "is_admin, referral_code, referred_by, discount_percent, plan, plan_expires_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "local",
                    hash_password(new_token()),
                    None,
                    None,
                    None,
                    1,
                    code,
                    None,
                    0,
                    "admin",
                    None,
                    now_iso(),
                ),
            )
            user_id = cur.lastrowid
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        token = _start_session(conn, row["id"], "local-app", "本地版")
        conn.commit()
    return {"token": token, "user": public_user(row)}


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

    with connect() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise HTTPException(409, detail={"code": "user_exists", "message": "用户名已被注册"})

        user_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        is_admin = 1 if user_count == 0 else 0

        referred_by = None
        discount = 0
        if payload.referral_code:
            ref = conn.execute(
                "SELECT id FROM users WHERE referral_code = ?", (payload.referral_code.strip().upper(),)
            ).fetchone()
            if ref:
                referred_by = ref["id"]
                discount = int(load_pricing()["discount"].get("referee_welcome_percent", 0))

        # 生成唯一邀请码
        code = new_referral_code()
        while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
            code = new_referral_code()

        if is_admin:
            initial_plan, initial_expiry = "admin", None
        else:
            initial_plan, initial_expiry = growth.initial_plan()
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, email, recovery_question, recovery_answer_hash, "
            "is_admin, referral_code, referred_by, discount_percent, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                username,
                hash_password(payload.password),
                (payload.email or "").strip() or None,
                (payload.recovery_question or "").strip() or None,
                hash_password(payload.recovery_answer.strip()) if payload.recovery_question and payload.recovery_answer else None,
                is_admin,
                code,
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
        _revoke_all(conn, row["id"])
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
            "SELECT recovery_question FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
    if not row or not row["recovery_question"]:
        raise HTTPException(404, detail={"code": "no_recovery", "message": "该账号没有设置密保问题，请联系管理员重置密码"})
    return {"question": row["recovery_question"]}


@router.post("/reset_password")
def reset_password(payload: ResetPasswordIn):
    if len(payload.new_password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "新密码至少 6 位"})
    with connect() as conn:
        row = conn.execute(
            "SELECT id, recovery_question, recovery_answer_hash FROM users WHERE username = ?",
            (payload.username.strip(),),
        ).fetchone()
        if not row or not row["recovery_question"] or not row["recovery_answer_hash"]:
            raise HTTPException(404, detail={"code": "no_recovery", "message": "该账号没有设置密保问题，请联系管理员重置密码"})
        if not verify_password(payload.answer.strip(), row["recovery_answer_hash"]):
            raise HTTPException(400, detail={"code": "bad_answer", "message": "密保答案不正确"})
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), row["id"]),
        )
        _revoke_all(conn, row["id"])
        conn.commit()
    return {"ok": True, "message": "密码已重置，请重新登录"}


@router.post("/change_password")
def change_password(payload: ChangePasswordIn, user: dict = Depends(current_user)):
    if len(payload.new_password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "新密码至少 6 位"})
    with connect() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not verify_password(payload.old_password, row["password_hash"]):
            raise HTTPException(400, detail={"code": "bad_password", "message": "原密码不正确"})
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), user["id"]),
        )
        # 其他设备上的会话全部失效（当前会话保留）
        conn.execute(
            "UPDATE sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0 AND token_hash <> ?",
            (user["id"], user["session_token_hash"]),
        )
        conn.commit()
    return {"ok": True, "message": "密码已修改"}
