"""管理工具写协议：独立短期令牌，原只读目录会话失效时同步失效。"""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import ConfigDict

from .. import control_store, db, study_link
from ..security import new_token, sha256_hex, verify_password
from ..utils import parse_iso
from . import API_VERSION, SERVICE_NAME, SafeRoute, directory

LOGIN_SESSION_SECONDS = 600
_MAX_ID = 2**63 - 1


class LoginIn(directory.LoginIn):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


def _invalid_request() -> HTTPException:
    return HTTPException(422, detail={"code": "invalid_request", "message": "请求参数无效"})


async def _envelope(request: Request, response: Response) -> study_link.AdminInstanceClaim:
    claim = study_link.admin_instance_claim(request)
    if claim is None or claim.header != study_link.FINGERPRINT_HEADER:
        raise study_link.instance_mismatch_error()

    path = request.scope["route"].path
    query = request.query_params.multi_items()
    if query and not (path.endswith("/trash") and len(query) == 1 and query[0][0] == "page"):
        raise _invalid_request()
    if path.endswith(("/info", "/login")) and "authorization" in request.headers:
        raise _invalid_request()
    if path.endswith(("/login", "/actions")):
        types = request.headers.getlist("content-type")
        if len(types) != 1 or types[0].partition(";")[0].strip().lower() != "application/json":
            raise _invalid_request()
    elif await request.body():
        raise _invalid_request()

    # 异常走独立的错误响应，不携带该成功头。
    response.headers[claim.header] = claim.value
    return claim


router = APIRouter(prefix="/api/admin-control/v1", tags=["admin-control"], route_class=SafeRoute)


@contextmanager
def _transaction(claim: study_link.AdminInstanceClaim, *, write: bool = False):
    """只打开已有实例。读操作固定快照；写操作先验实例，取得锁后再次确认。"""
    try:
        with closing(db.open_database("rw" if write else "ro")) as conn, conn:
            if write:
                claim.verify(conn)
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            claim.verify(conn)
            yield conn
    except (sqlite3.Error, OSError):
        raise study_link.instance_unavailable_error() from None


@router.get("/info")
def info(claim: study_link.AdminInstanceClaim = Depends(_envelope)):
    with _transaction(claim):
        return {"service": SERVICE_NAME, "version": API_VERSION, "actions": control_store.ACTIONS}


def _directory_admin(conn, username):
    return conn.execute(
        "SELECT u.id, u.username, u.password_hash, u.is_admin, u.account_status, "
        "d.token_hash, d.expires_at FROM users u "
        "JOIN admin_directory_sessions d ON d.user_id = u.id WHERE u.username = ?",
        (username,),
    ).fetchone()


def _valid_admin(conn, row, now) -> bool:
    if row is None or row["account_status"] != "active" or not directory._role_ok(conn, row):
        return False
    expiry = parse_iso(row["expires_at"])
    return expiry is not None and expiry > now


@router.post("/login")
def login(payload: LoginIn, request: Request, claim: study_link.AdminInstanceClaim = Depends(_envelope)):
    username = payload.username.strip()
    source = directory._source_key(request)
    account = directory._account_key(username)
    at = directory._monotonic()
    wait = max(
        directory._login_sources.retry_after(source, at),
        directory._login_accounts.retry_after(account, at),
    )
    if wait > 0:
        raise HTTPException(
            429, detail={"code": "rate_limited", "message": "尝试次数过多，请稍后再试"},
            headers={"Retry-After": str(max(1, int(wait + 0.999)))},
        )

    def fail():
        directory._record_login_failure(source, account, at)
        raise directory._login_failed()

    if len(username) > 64 or len(payload.password) > 256:
        fail()
    # 耗时验密不占写锁；没有有效目录记录也走相同的密码计算。
    with _transaction(claim) as conn:
        row = _directory_admin(conn, username)
        valid = _valid_admin(conn, row, directory._now())
    stored = row["password_hash"] if row is not None else directory._DUMMY_PASSWORD_HASH
    if not verify_password(payload.password, stored) or not valid:
        fail()

    with _transaction(claim, write=True) as conn:
        fresh = _directory_admin(conn, username)
        now = directory._now()
        # sqlite3.Row 比较包含用户、口令哈希、权限、原目录会话摘要和截止时间。
        if fresh != row or not _valid_admin(conn, fresh, now):
            fail()
        expiry = min(parse_iso(fresh["expires_at"]), now + timedelta(seconds=LOGIN_SESSION_SECONDS))
        expires_at = expiry.astimezone(timezone.utc).isoformat(timespec="seconds")
        token = new_token()
        conn.execute("DELETE FROM admin_control_sessions WHERE user_id = ?", (fresh["id"],))
        conn.execute(
            "INSERT INTO admin_control_sessions (token_hash, user_id, directory_hash, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (sha256_hex(token), fresh["id"], fresh["token_hash"], expires_at),
        )
    directory._login_accounts.clear(account)
    return {"token": token, "expires_at": expires_at, "username": fresh["username"], "version": API_VERSION}


def _authenticate(conn, digest: str) -> int:
    row = conn.execute(
        "SELECT u.id, u.is_admin, u.account_status, d.expires_at, c.expires_at AS control_expires "
        "FROM admin_control_sessions c JOIN admin_directory_sessions d "
        "ON d.token_hash = c.directory_hash AND d.user_id = c.user_id "
        "JOIN users u ON u.id = c.user_id WHERE c.token_hash = ?",
        (digest,),
    ).fetchone()
    now = directory._now()
    if not _valid_admin(conn, row, now):
        raise directory._unauthorized()
    expiry = parse_iso(row["control_expires"])
    if expiry is None or expiry <= now:
        raise directory._unauthorized()
    return int(row["id"])


@contextmanager
def _authorized(request, claim, *, write=False):
    if len(request.headers.getlist("authorization")) != 1:
        raise directory._unauthorized()
    digest = sha256_hex(directory._bearer_token(request))
    if write:
        with _transaction(claim) as conn:
            original = _authenticate(conn, digest)
    with _transaction(claim, write=write) as conn:
        actor_id = _authenticate(conn, digest)
        if write and actor_id != original:
            raise directory._unauthorized()
        yield conn, actor_id


@router.post("/logout")
def logout(request: Request, claim: study_link.AdminInstanceClaim = Depends(_envelope)):
    with _authorized(request, claim, write=True) as (conn, actor_id):
        conn.execute("DELETE FROM admin_control_sessions WHERE user_id = ?", (actor_id,))
    return {"ok": True}


@router.get("/users/{id}")
def user_detail(
    request: Request, user_id: int = Path(alias="id", ge=1, le=_MAX_ID),
    claim: study_link.AdminInstanceClaim = Depends(_envelope),
):
    with _authorized(request, claim) as (conn, _):
        return control_store.get_user(conn, user_id)


@router.get("/trash")
def trash(
    request: Request, page: int = Query(default=1, ge=1, le=_MAX_ID),
    claim: study_link.AdminInstanceClaim = Depends(_envelope),
):
    with _authorized(request, claim) as (conn, _):
        return control_store.list_trash(conn, page)


@router.post("/actions")
def actions(
    request: Request, payload: control_store.ActionIn,
    claim: study_link.AdminInstanceClaim = Depends(_envelope),
):
    with _authorized(request, claim, write=True) as (conn, actor_id):
        if directory._bearer_token(request) in payload.reason:
            raise _invalid_request()
        return control_store.execute_action(conn, actor_id, payload)
