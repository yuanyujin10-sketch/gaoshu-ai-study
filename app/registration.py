"""注册前分享门槛：24 小时匿名凭证、3 位独立访客、注册事务内单次消费。

- 浏览器只持有私密随机 Cookie gs_registration（HttpOnly）；库内仅存 sha256 摘要；
- 公开分享码随机不可预测，仅用于 /join/{code}，不能换取注册进度；
- 匿名访客记录只存 sha256_hex(公开分享码 + ":" + 访客 Cookie 值) 脱敏摘要，不存客户端原文、真实 IP 等；
- 通过 anonymous 分享注册的新普通账号写 registration_gates，历史账号无行即豁免；
- 注册成功后在 registration_gates.public_code 保留原公开分享码，已消费链接仍静态跳到落地页（不再计数）。
"""
from __future__ import annotations

import hmac
import ipaddress
import re
import secrets
import sqlite3
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response

from .config import load_pricing
from .db import connect
from .security import sha256_hex
from .utils import add_days_iso, now, now_iso, parse_iso

COOKIE_NAME = "gs_registration"
SHARE_REQUIRED = 3
CREDENTIAL_DAYS = 1  # 24 小时有效
_HOST_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_IPV6_NETLOC_RE = re.compile(r"^\[([0-9A-Fa-f:.]+)\](?::(\d{1,5}))?$")
_HOST_NETLOC_RE = re.compile(r"^([A-Za-z0-9.-]+)(?::(\d{1,5}))?$")


def _valid_http_url(raw, *, landing: bool) -> str:
    """校验已配置/存储的绝对 HTTP(S) 地址；无效返回空串。

    规则：仅 https（任意有效主机/IP）或 http（仅 127.0.0.1/localhost/[::1]）；
    不含用户信息/@、空白/控制字符、反斜杠；显式端口须为 1-65535；
    public_base_url 不允许路径（"/" 除外）和查询串；落地页 share_url 允许路径与查询串；均不允许片段。
    """
    if not isinstance(raw, str):
        return ""
    value = raw.strip()
    if not value or len(value) > 2048:
        return ""
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in value) or "\\" in value:
        return ""
    if "#" in value or (not landing and "?" in value):
        return ""
    try:
        split = urlsplit(value)
    except ValueError:
        return ""
    scheme = split.scheme.lower()
    if scheme not in ("http", "https") or split.fragment:
        return ""
    if not landing and split.query:
        return ""
    netloc = split.netloc
    if not netloc or "@" in netloc:
        return ""
    if netloc.startswith("["):
        match = _IPV6_NETLOC_RE.fullmatch(netloc)
        if not match:
            return ""
        host = match.group(1)
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return ""
        if address.version != 6:
            return ""
        port = match.group(2)
    else:
        match = _HOST_NETLOC_RE.fullmatch(netloc)
        if not match:
            return ""
        host = match.group(1)
        port = match.group(2)
        if host.startswith(".") or host.endswith(".") or ".." in host:
            return ""
        try:
            address = ipaddress.ip_address(host)
            if address.version != 4:
                return ""
        except ValueError:
            if re.fullmatch(r"[0-9.]+", host):
                return ""
            labels = host.split(".")
            if len(host) > 253 or any(not _HOST_LABEL_RE.fullmatch(label) for label in labels):
                return ""
    if port is not None and not (1 <= int(port) <= 65535):
        return ""
    if scheme == "http":
        if host.lower() not in ("localhost", "127.0.0.1") and host != "::1":
            return ""
    if not landing and split.path not in ("", "/"):
        return ""
    return value


def valid_public_base_url(raw) -> str:
    """已配置的 public_base_url 合法则返回去尾斜杠的根地址，否则返回空串（按未配置处理）。"""
    return _valid_http_url(raw, landing=False).rstrip("/")


def valid_share_url(raw) -> str:
    """已配置的学习落地页 share_url 合法则返回原地址，否则返回空串（回退 /intro）。"""
    return _valid_http_url(raw, landing=True)


def _share_link(share_code: str) -> str:
    public_base = valid_public_base_url((load_pricing().get("growth") or {}).get("public_base_url"))
    path = "/join/" + share_code
    return (public_base + path) if public_base else path


def _expired(expires_at) -> bool:
    exp = parse_iso(expires_at)
    return exp is None or exp <= now()


def cleanup_expired(conn: sqlite3.Connection, now_s: str | None = None) -> None:
    """清理过期匿名凭证；访客记录由外键 ON DELETE CASCADE 级联删除。需在调用方事务内执行。"""
    cutoff = now_s or now_iso()
    conn.execute("DELETE FROM registration_shares WHERE expires_at <= ?", (cutoff,))


def _count_visits(conn: sqlite3.Connection, share_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM registration_share_visits WHERE share_id = ?", (share_id,)
    ).fetchone()
    return int(row["c"] if row else 0)


def _payload(share_code: str, visits: int, expires_at: str) -> dict:
    return {
        "share_link": _share_link(share_code),
        "share_visits": visits,
        "share_required": SHARE_REQUIRED,
        "share_done": visits >= SHARE_REQUIRED,
        "expires_at": expires_at,
    }


def _lookup(conn: sqlite3.Connection, token: str | None):
    if not token:
        return None
    row = conn.execute(
        "SELECT id, token_hash, share_code, expires_at FROM registration_shares WHERE token_hash = ?",
        (sha256_hex(token),),
    ).fetchone()
    if row is None or _expired(row["expires_at"]):
        return None
    return row


def _set_cookie(response: Response, request: Request, token: str, expires_at: str) -> None:
    exp = parse_iso(expires_at)
    max_age = max(1, int((exp - now()).total_seconds())) if exp else CREDENTIAL_DAYS * 86400
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=min(max_age, CREDENTIAL_DAYS * 86400),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def clear_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


def _new_share_code(conn: sqlite3.Connection) -> str:
    while True:
        code = secrets.token_urlsafe(12)
        used_share = conn.execute(
            "SELECT 1 FROM registration_shares WHERE share_code = ?", (code,)
        ).fetchone()
        used_gate = conn.execute(
            "SELECT 1 FROM registration_gates WHERE public_code = ?", (code,)
        ).fetchone()
        if not used_share and not used_gate:
            return code


def start_or_resume(request: Request, response: Response) -> dict:
    """POST /api/auth/registration/start：创建或恢复匿名注册凭证并写私有 Cookie。"""
    token = request.cookies.get(COOKIE_NAME)
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        now_s = now_iso()
        cleanup_expired(conn, now_s)
        row = _lookup(conn, token)
        if row is None:
            token = secrets.token_urlsafe(32)
            share_code = _new_share_code(conn)
            expires_at = add_days_iso(CREDENTIAL_DAYS)
            conn.execute(
                "INSERT INTO registration_shares (token_hash, share_code, created_at, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (sha256_hex(token), share_code, now_s, expires_at),
            )
            visits = 0
        else:
            share_code = row["share_code"]
            expires_at = row["expires_at"]
            visits = _count_visits(conn, row["id"])
        conn.commit()
    _set_cookie(response, request, token, expires_at)
    response.headers["Cache-Control"] = "no-store"
    return _payload(share_code, visits, expires_at)


def status(request: Request) -> dict:
    """GET /api/auth/registration/status：普通轮询只读同一快照；仅凭证失效时才清理过期行。"""
    token = request.cookies.get(COOKIE_NAME)
    with connect() as conn:
        conn.execute("BEGIN")
        row = _lookup(conn, token)
        visits = _count_visits(conn, row["id"]) if row is not None else 0
        conn.rollback()
    if row is None:
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cleanup_expired(conn, now_iso())
            conn.commit()
        raise HTTPException(
            status_code=410,
            detail={"code": "registration_expired", "message": "注册分享凭证已失效，请重新发起"},
            headers={"Cache-Control": "no-store"},
        )
    return _payload(row["share_code"], visits, row["expires_at"])


def record_join_visit(code: str, request_token: str | None, visitor_token: str) -> str:
    """记录一次公开分享链接访问：自访不计、同一访客去重、满 3 人后不再记录。

    返回 "active"（未过期链接）或 "consumed"（已注册成功的旧公开码，静态跳转不再计数）；
    未知或过期且未消费的链接抛 404。
    """
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        now_s = now_iso()
        cleanup_expired(conn, now_s)
        row = conn.execute(
            "SELECT id, token_hash, expires_at FROM registration_shares WHERE share_code = ?", (code,)
        ).fetchone()
        if row is None or _expired(row["expires_at"]):
            consumed = conn.execute(
                "SELECT 1 FROM registration_gates WHERE public_code = ?", (code,)
            ).fetchone()
            conn.commit()
            if consumed:
                return "consumed"
            raise HTTPException(404, detail={"code": "no_share", "message": "分享链接不存在"})
        if request_token and hmac.compare_digest(sha256_hex(request_token), row["token_hash"]):
            conn.commit()
            return "active"  # 同一浏览器自己打开自己的分享链接不计数
        if _count_visits(conn, row["id"]) < SHARE_REQUIRED:
            visitor_digest = sha256_hex(code + ":" + visitor_token)
            conn.execute(
                "INSERT OR IGNORE INTO registration_share_visits (share_id, visitor_token, created_at) "
                "VALUES (?, ?, ?)",
                (row["id"], visitor_digest, now_s),
            )
        conn.commit()
        return "active"


def has_valid_proof(token: str | None) -> bool:
    """注册前只读预检，提前拒绝缺凭证/无效凭证请求，避免无门槛时做昂贵密码运算。"""
    if not token:
        return False
    with connect() as conn:
        conn.execute("BEGIN")
        ok = proof(conn, token) is not None
        conn.rollback()
    return ok


def proof(conn: sqlite3.Connection, token: str | None) -> dict | None:
    """在注册写事务内校验调用方凭证；无效、过期或未满 3 人均返回 None。"""
    row = _lookup(conn, token)
    if row is None or _count_visits(conn, row["id"]) < SHARE_REQUIRED:
        return None
    return {"id": row["id"], "token_hash": row["token_hash"], "share_code": row["share_code"]}


def bind_to_user(conn: sqlite3.Connection, share_id: int, user_id: int) -> bool:
    """注册事务内：转移 3 份访客记录、写新人问卷门槛并单次消费凭证。"""
    share = conn.execute(
        "SELECT share_code FROM registration_shares WHERE id = ?", (share_id,)
    ).fetchone()
    if share is None:
        return False
    visits = conn.execute(
        "SELECT visitor_token, created_at FROM registration_share_visits "
        "WHERE share_id = ? ORDER BY id ASC LIMIT ?",
        (share_id, SHARE_REQUIRED),
    ).fetchall()
    if len(visits) < SHARE_REQUIRED:
        return False
    deleted = conn.execute("DELETE FROM registration_shares WHERE id = ?", (share_id,))
    if deleted.rowcount != 1:
        return False
    for visit in visits:
        conn.execute(
            "INSERT OR IGNORE INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
            (user_id, visit["visitor_token"], visit["created_at"]),
        )
    # public_code 仅用于让已发出的分享链接在注册后仍能静态跳到落地页，不参与计数。
    conn.execute(
        "INSERT INTO registration_gates (user_id, public_code) VALUES (?, ?)",
        (user_id, share["share_code"]),
    )
    return True


def gate_required(conn: sqlite3.Connection, user_id: int) -> bool:
    """仅通过匿名分享注册的普通账号有 registration_gates 记录；管理员与历史账号豁免。"""
    row = conn.execute(
        "SELECT u.is_admin FROM users u JOIN registration_gates g ON g.user_id = u.id WHERE u.id = ?",
        (user_id,),
    ).fetchone()
    return bool(row is not None and row["is_admin"] == 0)
