"""独立桌面管理工具使用的只读账号目录接口（/api/admin-directory）。

- 仅使用专用工具会话表 admin_directory_sessions，与网页 sessions 完全分离；
- 登录只允许经审核（user_version=1）且不超过 2 名的 is_admin=1 专用账号；
- 所有失败返回 {detail:{code,message}}，不记录请求参数、口令或令牌；
- 查询接口只读，字段白名单固定，汇总与分页在同一只读事务快照内计算。
"""
from __future__ import annotations

import sqlite3
import threading
import time
from collections import OrderedDict, deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import db, growth
from ..admin_accounts import ADMIN_LIMIT
from ..security import hash_password, new_token, sha256_hex, verify_password
from ..utils import now, parse_iso

SERVICE_NAME = "gaoshu-ai-study"
API_VERSION = 1
# 工具只读会话绝对过期时间（秒）：最高 30 分钟。
LOGIN_SESSION_SECONDS = 1800
# 登录失败限流：来源（TCP 对端地址）30 次/60 秒；账号（去首尾空白后的用户名）5 次/300 秒。
LOGIN_SOURCE_MAX_FAILURES = 30
LOGIN_SOURCE_WINDOW_SECONDS = 60
LOGIN_ACCOUNT_MAX_FAILURES = 5
LOGIN_ACCOUNT_WINDOW_SECONDS = 300
_SOURCE_KEYS_LIMIT = 1024
_ACCOUNT_KEYS_LIMIT = 4096
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_DUMMY_PASSWORD_HASH = hash_password(new_token())


class _SafeRoute(APIRoute):
    """隐藏 422 原始入参（尤其是登录口令），并把未预期异常收敛为固定中文错误体。"""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            try:
                return await original(request)
            except RequestValidationError:
                raise HTTPException(
                    status_code=422, detail={"code": "invalid_request", "message": "请求参数无效"}
                ) from None
            except HTTPException:
                raise
            except StarletteHTTPException as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail={"code": "invalid_request", "message": "请求无效"},
                    headers=getattr(exc, "headers", None),
                ) from None
            except Exception:
                raise HTTPException(
                    status_code=500,
                    detail={"code": "internal_error", "message": "服务暂时不可用，请稍后再试"},
                ) from None

        return handler


class _FailureWindow:
    """按 key 记录失败时间的有界滑动窗口；仅驻留内存，不写日志。"""

    def __init__(self, limit: int, window_seconds: float, max_keys: int) -> None:
        self._limit = limit
        self._window = float(window_seconds)
        self._max_keys = max_keys
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, deque[float]] = OrderedDict()

    def retry_after(self, key: str, at: float) -> float:
        with self._lock:
            events = self._entries.get(key)
            if not events:
                return 0.0
            cutoff = at - self._window
            while events and events[0] <= cutoff:
                events.popleft()
            if not events:
                self._entries.pop(key, None)
                return 0.0
            if len(events) < self._limit:
                return 0.0
            return max(0.0, self._window - (at - events[0]))

    def record_failure(self, key: str, at: float) -> None:
        with self._lock:
            events = self._entries.get(key)
            if events is not None:
                cutoff = at - self._window
                while events and events[0] <= cutoff:
                    events.popleft()
                if not events:
                    self._entries.pop(key, None)
                    events = None
            if events is None:
                while len(self._entries) >= self._max_keys:
                    self._entries.popitem(last=False)
                events = deque()
                self._entries[key] = events
            else:
                self._entries.move_to_end(key)
            events.append(at)
            while len(events) > self._limit:
                events.popleft()

    def clear(self, key: str) -> None:
        with self._lock:
            self._entries.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()


_login_sources = _FailureWindow(
    LOGIN_SOURCE_MAX_FAILURES, LOGIN_SOURCE_WINDOW_SECONDS, _SOURCE_KEYS_LIMIT
)
_login_accounts = _FailureWindow(
    LOGIN_ACCOUNT_MAX_FAILURES, LOGIN_ACCOUNT_WINDOW_SECONDS, _ACCOUNT_KEYS_LIMIT
)


def reset_login_rate_limits() -> None:
    """仅供测试隔离：清空内存中的登录失败计数。"""
    _login_sources.reset()
    _login_accounts.reset()


def _monotonic() -> float:
    return time.monotonic()


def _now() -> datetime:
    return now()


def _unauthorized() -> HTTPException:
    return HTTPException(401, detail={"code": "unauthorized", "message": "登录已失效，请重新登录"})


def _login_failed() -> HTTPException:
    return HTTPException(401, detail={"code": "login_failed", "message": "用户名或密码错误"})


def _iso_out(value) -> str | None:
    """把库内时间规范化为带时区的 ISO 字符串；空值或无法解析返回 None。"""
    if not value or not isinstance(value, str):
        return None
    parsed = parse_iso(value)
    if parsed is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat()


def _ascii_lower(value: str) -> str:
    return value.translate(_ASCII_LOWER)


def _source_key(request: Request) -> str:
    # 只使用 TCP 对端地址；不信任 X-Forwarded-For / X-Real-IP 等可伪造请求头。
    client = request.client
    host = getattr(client, "host", None) if client is not None else None
    return (host or "unknown")[:128]


def _account_key(username: str) -> str:
    return username if len(username) <= 128 else sha256_hex(username)


def _record_login_failure(source: str, account: str, at: float) -> None:
    _login_sources.record_failure(source, at)
    _login_accounts.record_failure(account, at)


def _role_ok(conn: sqlite3.Connection, row) -> bool:
    """每次核对当前 is_admin、数据库审核版本与管理员名额上限。"""
    if row is None or row["is_admin"] != 1:
        return False
    try:
        if not db.session_role_allowed(conn, row["is_admin"]):
            return False
    except RuntimeError:
        return False
    count = conn.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1").fetchone()[0]
    return int(count) <= ADMIN_LIMIT


def _bearer_token(request: Request) -> str:
    authorization = request.headers.get("authorization")
    if not authorization:
        raise _unauthorized()
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise _unauthorized()
    token = parts[1]
    if not token or len(token) > 256:
        raise _unauthorized()
    return token


def _authenticate(request: Request, *, read_transaction: bool = False) -> tuple[sqlite3.Connection, dict]:
    """校验工具专属 Bearer 令牌，并核对当前权限、数据库审核与角色上限。

    read_transaction=True 时在同一只读事务内完成授权复核与后续列表读取。
    """
    token = _bearer_token(request)
    conn = db.connect()
    try:
        if read_transaction:
            conn.execute("BEGIN")
        row = conn.execute(
            "SELECT s.token_hash, s.expires_at, u.id, u.username, u.is_admin "
            "FROM admin_directory_sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ?",
            (sha256_hex(token),),
        ).fetchone()
        if row is None or not _role_ok(conn, row):
            raise _unauthorized()
        expires_at = parse_iso(row["expires_at"])
        if expires_at is None or expires_at <= _now():
            raise _unauthorized()
        return conn, {
            "id": int(row["id"]),
            "username": row["username"],
            "token_hash": row["token_hash"],
        }
    except BaseException:
        try:
            conn.rollback()
        finally:
            conn.close()
        raise


class LoginIn(BaseModel):
    username: str
    password: str


KindFilter = Literal["all", "admin", "test", "trial", "paid", "forever", "free"]
AccessFilter = Literal["all", "ready", "pending", "expired", "inactive"]
SessionFilter = Literal["all", "valid", "none"]

router = APIRouter(prefix="/api/admin-directory", tags=["admin-directory"], route_class=_SafeRoute)


@router.get("/info")
def info():
    return {"service": SERVICE_NAME, "version": API_VERSION}


@router.post("/login")
def login(payload: LoginIn, request: Request):
    username = payload.username.strip()
    password = payload.password
    at = _monotonic()
    source = _source_key(request)
    account = _account_key(username)
    wait = max(_login_sources.retry_after(source, at), _login_accounts.retry_after(account, at))
    if wait > 0:
        retry_after = max(1, int(wait + 0.999))
        raise HTTPException(
            status_code=429,
            detail={"code": "rate_limited", "message": "尝试次数过多，请稍后再试"},
            headers={"Retry-After": str(retry_after)},
        )
    if len(username) > 64 or len(password) > 256:
        _record_login_failure(source, account, at)
        raise _login_failed()

    with closing(db.connect()) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash, is_admin FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        stored_hash = row["password_hash"] if row is not None else _DUMMY_PASSWORD_HASH
        password_ok = verify_password(password, stored_hash)
        role_ok = bool(row is not None and _role_ok(conn, row))
        if not (password_ok and role_ok):
            _record_login_failure(source, account, at)
            raise _login_failed()

        conn.execute("BEGIN IMMEDIATE")
        fresh = conn.execute(
            "SELECT id, username, password_hash, is_admin FROM users WHERE id = ?",
            (row["id"],),
        ).fetchone()
        if (
            fresh is None
            or fresh["is_admin"] != 1
            or fresh["password_hash"] != row["password_hash"]
            or not _role_ok(conn, fresh)
        ):
            conn.rollback()
            _record_login_failure(source, account, at)
            raise _login_failed()

        token = new_token()
        expires_at = (_now() + timedelta(seconds=LOGIN_SESSION_SECONDS)).astimezone(timezone.utc).isoformat(
            timespec="seconds"
        )
        # 同一管理员重新登录替换其旧工具会话；不影响其他管理员与网页会话。
        conn.execute("DELETE FROM admin_directory_sessions WHERE user_id = ?", (fresh["id"],))
        conn.execute(
            "INSERT INTO admin_directory_sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (sha256_hex(token), fresh["id"], expires_at),
        )
        conn.commit()
        result = {
            "token": token,
            "expires_at": expires_at,
            "username": fresh["username"],
            "version": API_VERSION,
        }

    _login_accounts.clear(account)
    return result


@router.post("/logout")
def logout(request: Request):
    conn, admin = _authenticate(request)
    try:
        conn.execute(
            "DELETE FROM admin_directory_sessions WHERE token_hash = ? AND user_id = ?",
            (admin["token_hash"], admin["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}


@router.get("/users")
def list_users(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    kind: KindFilter = Query(default="all"),
    access: AccessFilter = Query(default="all"),
    session: SessionFilter = Query(default="all"),
    q: str = Query(default="", max_length=64),
):
    conn, _admin = _authenticate(request, read_transaction=True)
    try:
        return _directory_snapshot(conn, page, page_size, kind, access, session, q)
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()


_METRICS_AND_DERIVED_CTE = """
WITH metrics AS (
  SELECT u.id, u.username, u.is_admin, u.plan, u.plan_expires_at, u.created_at, u.last_login_at,
         CASE WHEN u.is_admin THEN 0
              ELSE (SELECT COUNT(*) FROM share_visits sv WHERE sv.user_id = u.id) END AS share_visits,
         CASE WHEN u.is_admin THEN 0
              WHEN EXISTS (SELECT 1 FROM questionnaire_responses q WHERE q.user_id = u.id) THEN 1
              ELSE 0 END AS survey_done,
         CASE WHEN EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.user_id = u.id AND s.revoked = 0 AND gaoshu_ts_gt(s.expires_at)
              ) THEN 1 ELSE 0 END AS has_session,
         CASE WHEN u.is_admin THEN 1
              WHEN u.plan IN ('test', 'forever') THEN 1
              WHEN gaoshu_ts_gt(u.plan_expires_at) THEN 1
              ELSE 0 END AS active
  FROM users u
),
derived AS (
  SELECT m.*,
         CASE WHEN m.is_admin THEN 'admin'
              WHEN lower(trim(COALESCE(m.plan, ''))) IN ('test', 'trial', 'forever')
                THEN lower(trim(COALESCE(m.plan, '')))
              WHEN lower(trim(COALESCE(m.plan, ''))) IN ('', 'free') THEN 'free'
              ELSE 'paid' END AS kind,
         CASE WHEN m.is_admin THEN 0 ELSE ? END AS gate_required,
         CASE WHEN m.is_admin THEN 'ready'
              WHEN m.active = 0 AND gaoshu_ts_le(m.plan_expires_at) = 1 THEN 'expired'
              WHEN m.active = 0 THEN 'inactive'
              WHEN ? = 1 AND (m.survey_done = 0 OR m.share_visits < ?) THEN 'pending'
              ELSE 'ready' END AS access
  FROM metrics m
)
"""

_SUMMARY_SQL = _METRICS_AND_DERIVED_CTE + """
SELECT COUNT(*) AS total,
       COALESCE(SUM(CASE WHEN kind = 'admin' THEN 1 ELSE 0 END), 0) AS admins,
       COALESCE(SUM(CASE WHEN access = 'ready' THEN 1 ELSE 0 END), 0) AS ready,
       COALESCE(SUM(CASE WHEN access = 'pending' THEN 1 ELSE 0 END), 0) AS pending,
       COALESCE(SUM(CASE WHEN access = 'expired' THEN 1 ELSE 0 END), 0) AS expired,
       COALESCE(SUM(CASE WHEN access = 'inactive' THEN 1 ELSE 0 END), 0) AS inactive,
       COALESCE(SUM(has_session), 0) AS valid_sessions
FROM derived
"""

_FILTER_SQL = """
WHERE (? = 'all' OR kind = ?)
  AND (? = 'all' OR access = ?)
  AND (? = 'all'
       OR (? = 'valid' AND has_session = 1)
       OR (? = 'none' AND has_session = 0))
  AND (? = 0 OR instr(lower(username), ?) > 0 OR (? IS NOT NULL AND id = ?))
"""

_COUNT_SQL = _METRICS_AND_DERIVED_CTE + "SELECT COUNT(*) FROM derived " + _FILTER_SQL
_PAGE_SQL = (
    _METRICS_AND_DERIVED_CTE
    + "SELECT id, username, kind, access, gate_required, survey_done, share_visits, has_session, "
    "created_at, last_login_at, plan_expires_at FROM derived "
    + _FILTER_SQL
    + "ORDER BY id DESC LIMIT ? OFFSET ?"
)


def _directory_snapshot(
    conn: sqlite3.Connection,
    page: int,
    page_size: int,
    kind_filter: str,
    access_filter: str,
    session_filter: str,
    q: str,
) -> dict:
    # 门槛与生效规则和合并后的 growth / billing.is_active 保持一致；管理员按契约展示为免门槛、免到期。
    gate_flag = 1 if growth.access_gate_enabled() else 0
    share_required = int(growth.gate_share_required())
    now_dt = _now()

    def ts_gt(value) -> int:
        parsed = parse_iso(value)
        return 1 if (parsed is not None and parsed > now_dt) else 0

    def ts_le(value) -> int:
        parsed = parse_iso(value)
        return 1 if (parsed is not None and parsed <= now_dt) else 0

    # 单一请求时间 now_dt 同时用于账号生效、到期判定与有效网页会话判定；不读取整库明细。
    conn.create_function("gaoshu_ts_gt", 1, ts_gt)
    conn.create_function("gaoshu_ts_le", 1, ts_le)

    cte_params = (gate_flag, gate_flag, share_required)
    summary_row = conn.execute(_SUMMARY_SQL, cte_params).fetchone()
    summary = {
        "total": int(summary_row["total"] or 0),
        "admins": int(summary_row["admins"] or 0),
        "ready": int(summary_row["ready"] or 0),
        "pending": int(summary_row["pending"] or 0),
        "expired": int(summary_row["expired"] or 0),
        "inactive": int(summary_row["inactive"] or 0),
        "valid_sessions": int(summary_row["valid_sessions"] or 0),
    }

    q_active = 1 if q else 0
    q_lower = _ascii_lower(q)
    q_id = None
    if q.isascii() and q.isdigit():
        candidate = int(q)
        if 0 <= candidate <= 9223372036854775807:
            q_id = candidate
    filter_params = (
        kind_filter, kind_filter,
        access_filter, access_filter,
        session_filter, session_filter, session_filter,
        q_active, q_lower, q_id, q_id,
    )
    total = int(conn.execute(_COUNT_SQL, (*cte_params, *filter_params)).fetchone()[0])
    offset = (page - 1) * page_size
    items: list[dict] = []
    # 超界页直接返回空页，绝不把超过 SQLite 整数范围的 offset 绑定进 SQL。
    if offset < total:
        rows = conn.execute(_PAGE_SQL, (*cte_params, *filter_params, page_size, offset)).fetchall()
        for row in rows:
            created_at = _iso_out(row["created_at"]) or (
                row["created_at"] if isinstance(row["created_at"], str) else ""
            )
            items.append({
                "id": int(row["id"]),
                "username": row["username"],
                "kind": row["kind"],
                "access": row["access"],
                "created_at": created_at,
                "last_login_at": _iso_out(row["last_login_at"]),
                "plan_expires_at": None if row["kind"] == "admin" else _iso_out(row["plan_expires_at"]),
                "gate_required": bool(row["gate_required"]),
                "survey_done": bool(row["survey_done"]),
                "share_visits": int(row["share_visits"]),
                "share_required": share_required,
                "has_session": bool(row["has_session"]),
            })

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "as_of": now_dt.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "summary": summary,
        "items": items,
    }
