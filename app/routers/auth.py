"""账号：注册（新人先分享满 3 位独立访客）、登录（单设备）、登出、找回密码、修改密码。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import registration
from ..admin_accounts import USERNAME_RE, revoke_sessions, unique_referral_code, validate_admin_password
from ..config import SESSION_DAYS
from ..db import account_is_active, connect, optional_user_columns, session_role_allowed
from ..deps import current_user, public_user
from ..security import (
    hash_password,
    new_token,
    sha256_hex,
    verify_password,
)
from ..utils import add_days_iso, now_iso
from . import SafeRoute

router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=SafeRoute)
NO_RECOVERY = {"code": "no_recovery", "message": "该账号没有设置密保问题，请联系管理员重置密码"}
SHARE_REQUIRED = {"code": "share_required", "message": "请先让 3 位独立访客打开你的分享链接，再完成注册"}


@router.post("/registration/start")
def registration_start(request: Request, response: Response):
    """创建或恢复匿名注册凭证（仅设置私有 HttpOnly Cookie，不在响应体暴露）。"""
    return registration.start_or_resume(request, response)


@router.get("/registration/status")
def registration_status(request: Request, response: Response):
    payload = registration.status(request)
    response.headers["Cache-Control"] = "no-store"
    return payload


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
def register(payload: RegisterIn, request: Request, response: Response):
    username = payload.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(400, detail={"code": "bad_username", "message": "用户名需为 2-32 位中文/字母/数字/下划线"})
    if len(payload.password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "密码至少 6 位"})
    if not payload.device_id.strip():
        raise HTTPException(400, detail={"code": "bad_device", "message": "缺少设备标识"})
    if payload.recovery_question and payload.recovery_answer and len(payload.recovery_answer.strip()) < 2:
        raise HTTPException(400, detail={"code": "bad_answer", "message": "密保答案至少 2 个字符"})

    credential = request.cookies.get(registration.COOKIE_NAME)
    # 只读预检在昂贵口令哈希之前：缺凭证、凭证无效/过期或未满 3 人直接 403，不消费凭证。
    if not registration.has_valid_proof(credential):
        raise HTTPException(403, detail=SHARE_REQUIRED)
    password_hash = hash_password(payload.password)
    answer_hash = (
        hash_password(payload.recovery_answer.strip()) if payload.recovery_question and payload.recovery_answer else None
    )
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        now_s = now_iso()
        registration.cleanup_expired(conn, now_s)
        # 写事务内二次核验调用方私有凭证且必须已满 3 位独立访客；失败不消费凭证，可重试。
        proof = registration.proof(conn, credential)
        if proof is None:
            raise HTTPException(403, detail=SHARE_REQUIRED)
        exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise HTTPException(409, detail={"code": "user_exists", "message": "用户名已被注册"})

        # 本体永久免费：新普通账号 plan=forever（兼容旧字段），无到期、无折扣、不接受邀请码奖励。
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, email, recovery_question, recovery_answer_hash, "
            "is_admin, referral_code, referred_by, discount_percent, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, NULL, 0, 'forever', NULL, ?)",
            (
                username,
                password_hash,
                (payload.email or "").strip() or None,
                (payload.recovery_question or "").strip() or None,
                answer_hash,
                unique_referral_code(conn),
                now_s,
            ),
        )
        user_id = cur.lastrowid
        # 事务内转移 3 份访客记录至 share_visits、登记新人问卷门槛并单次消费凭证（防并发重用）。
        if not registration.bind_to_user(conn, proof["id"], user_id):
            raise HTTPException(403, detail=SHARE_REQUIRED)
        token = _start_session(conn, user_id, payload.device_id.strip(), payload.device_name)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
    registration.clear_cookie(response, request)
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "user": public_user(row)}


@router.post("/login")
def login(payload: LoginIn):
    with connect() as conn:
        select = "id, username, password_hash, is_admin" + "".join(
            f", {c}" for c in optional_user_columns(conn)
        )
        row = conn.execute(
            f"SELECT {select} FROM users WHERE username = ?", (payload.username.strip(),)
        ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]) or not account_is_active(row):
            raise HTTPException(401, detail={"code": "bad_credentials", "message": "用户名或密码错误"})

        # 校验口令期间若发生重置，不得用已经失效的旧凭据再签发会话。
        conn.execute("BEGIN IMMEDIATE")
        fresh = conn.execute(f"SELECT {select} FROM users WHERE id = ?", (row["id"],)).fetchone()
        if (
            fresh is None
            or fresh["username"] != row["username"]
            or fresh["password_hash"] != row["password_hash"]
            or fresh["is_admin"] != row["is_admin"]
            or (
                "account_version" in fresh.keys()
                and fresh["account_version"] != row["account_version"]
            )
            or not session_role_allowed(conn, fresh["is_admin"])
            or not account_is_active(fresh)
        ):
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
        extra = ", account_status" if "account_status" in optional_user_columns(conn) else ""
        row = conn.execute(
            f"SELECT id, recovery_question{extra} FROM users WHERE username = ? AND is_admin = 0",
            (username.strip(),),
        ).fetchone()
    if not row or not account_is_active(row) or not row["recovery_question"]:
        raise HTTPException(404, detail=NO_RECOVERY)
    return {"question": row["recovery_question"]}


@router.post("/reset_password")
def reset_password(payload: ResetPasswordIn):
    if len(payload.new_password) < 6:
        raise HTTPException(400, detail={"code": "bad_password", "message": "新密码至少 6 位"})
    with connect() as conn:
        extras = [c for c in ("account_status", "account_version") if c in optional_user_columns(conn)]
        select = "id, password_hash, recovery_question, recovery_answer_hash" + "".join(
            f", {c}" for c in extras
        )
        row = conn.execute(
            f"SELECT {select} FROM users WHERE username = ? AND is_admin = 0",
            (payload.username.strip(),),
        ).fetchone()
        if (
            not row
            or not account_is_active(row)
            or not row["recovery_question"]
            or not row["recovery_answer_hash"]
        ):
            raise HTTPException(404, detail=NO_RECOVERY)
        if not verify_password(payload.answer.strip(), row["recovery_answer_hash"]):
            raise HTTPException(400, detail={"code": "bad_answer", "message": "密保答案不正确"})
        if {"account_status", "account_version"} <= set(row.keys()):
            # 与管理员重置并发时，旧密保/旧版本/旧口令任一变化即拒绝，避免用旧答案夺回账号。
            changed = conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND is_admin = 0 "
                "AND account_status = 'active' AND password_hash = ? AND recovery_answer_hash = ? "
                "AND account_version = ?",
                (
                    hash_password(payload.new_password), row["id"], row["password_hash"],
                    row["recovery_answer_hash"], row["account_version"],
                ),
            )
        else:
            changed = conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND is_admin = 0 "
                "AND password_hash = ? AND recovery_answer_hash = ?",
                (
                    hash_password(payload.new_password), row["id"], row["password_hash"],
                    row["recovery_answer_hash"],
                ),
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
