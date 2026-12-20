"""学生管理业务。调用方须在 BEGIN IMMEDIATE 内核验控制会话并负责提交或回滚。"""
from __future__ import annotations

import json
import re
import sqlite3

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .utils import now_iso

CONTROL_SCHEMA = """
CREATE TABLE IF NOT EXISTS admin_control_sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  directory_hash TEXT NOT NULL REFERENCES admin_directory_sessions(token_hash) ON DELETE CASCADE,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admin_control_audit (
  request_id TEXT PRIMARY KEY NOT NULL,
  actor_id INTEGER NOT NULL,
  target_id INTEGER NOT NULL,
  action TEXT NOT NULL,
  reason TEXT NOT NULL,
  created_at TEXT NOT NULL,
  before_version INTEGER,
  after_version INTEGER NOT NULL,
  before_status TEXT,
  after_status TEXT NOT NULL,
  changed_fields TEXT NOT NULL
);
"""

ACTIONS = ("create", "update", "reset_password", "disable", "enable", "delete", "restore")
_MAX_ID = 2**63 - 1
_TARGET = {"user_id", "expected_version"}
_PROFILE = {"username", "email"}


class ActionIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)

    action: str
    request_id: str = Field(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
    reason: str
    confirmed: bool
    user_id: int | None = Field(default=None, ge=1, le=_MAX_ID)
    expected_version: int | None = Field(default=None, ge=1, le=_MAX_ID)
    username: str | None = None
    email: str | None = Field(default=None, repr=False)
    password: str | None = Field(default=None, min_length=8, max_length=128, repr=False)

    @field_validator("reason", "username", "email")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def validate_action(self):
        from .admin_accounts import USERNAME_RE

        fields = self.model_fields_set - {"action", "request_id", "reason", "confirmed"}
        if not self.confirmed or self.action not in ACTIONS or any(getattr(self, k) is None for k in fields):
            raise ValueError("操作或参数无效")
        if self.action == "create":
            valid = {"username", "password"} <= fields <= _PROFILE | {"password"}
        elif self.action == "update":
            valid = _TARGET < fields <= _TARGET | _PROFILE
        elif self.action == "reset_password":
            valid = fields == _TARGET | {"password"}
        else:
            valid = fields == _TARGET
        if not valid:
            raise ValueError("操作字段不匹配")
        if self.username is not None and not USERNAME_RE.fullmatch(self.username):
            raise ValueError("用户名无效")
        if self.email and (len(self.email) > 254 or not re.fullmatch(
            r"[^@\s\x00-\x1f\x7f]+@[^@.\s\x00-\x1f\x7f]+(?:\.[^@.\s\x00-\x1f\x7f]+)+", self.email
        )):
            raise ValueError("邮箱无效")
        if (not 1 <= len(self.reason) <= 120 or not self.reason.isprintable()
                or "@" in self.reason or re.search(r"(?i)\bbearer\s+", self.reason)
                or (self.password and self.password in self.reason)):
            raise ValueError("请填写不含敏感信息的操作原因")
        return self


def _error(status, code, message):
    return HTTPException(status, detail={"code": code, "message": message})


_COLUMNS = "id, username, email, is_admin, account_status, account_version, deleted_from"


def _student(conn, user_id):
    if type(user_id) is not int or not 1 <= user_id <= _MAX_ID:
        raise _error(422, "invalid_request", "账号编号无效")
    row = conn.execute(f"SELECT {_COLUMNS} FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise _error(404, "not_found", "账号不存在")
    if row["is_admin"] != 0:
        raise _error(403, "forbidden", "仅可管理学生账号")
    return row


def _detail(row):
    email = row["email"] or ""
    return {
        "id": row["id"], "username": row["username"],
        "email_masked": ("***@***" if "@" in email else "***") if email else "",
        "status": row["account_status"], "version": row["account_version"],
        "restore_status": row["deleted_from"] if row["account_status"] == "deleted" else None,
    }


def get_user(conn: sqlite3.Connection, user_id: int) -> dict:
    return _detail(_student(conn, user_id))


def list_trash(conn: sqlite3.Connection, page: int) -> dict:
    if type(page) is not int or not 1 <= page <= _MAX_ID // 50:
        raise _error(422, "invalid_request", "页码无效")
    where = "FROM users WHERE is_admin = 0 AND account_status = 'deleted'"
    total = conn.execute(f"SELECT COUNT(*) {where}").fetchone()[0]
    rows = conn.execute(f"SELECT {_COLUMNS} {where} ORDER BY id DESC LIMIT 50 OFFSET ?", ((page - 1) * 50,))
    return {"page": page, "total": total, "items": [_detail(row) for row in rows]}


def _fields(p):
    if p.action == "reset_password":
        return ["password", "recovery_question", "recovery_answer"]
    if p.action in ("create", "update"):
        return sorted(p.model_fields_set & {"username", "password", "email"})
    return ["account_status"]


def _replay(conn, audit, actor_id, p, fields):
    # 不保存请求快照或口令摘要；仅在成功版本仍是当前版本时与业务行比对。
    from .security import verify_password

    conflict = _error(409, "idempotency_conflict", "请求编号已占用或账号已变化")
    if (audit["actor_id"] != actor_id or audit["action"] != p.action or audit["reason"] != p.reason
            or audit["before_version"] != p.expected_version or audit["changed_fields"] != fields
            or (p.user_id is not None and audit["target_id"] != p.user_id)):
        raise conflict
    row = _student(conn, audit["target_id"])
    if (row["account_version"] != audit["after_version"]
            or (p.username is not None and p.username != row["username"])
            or (p.email is not None and p.email != (row["email"] or ""))):
        raise conflict
    if p.password is not None:
        stored = conn.execute("SELECT password_hash FROM users WHERE id = ?", (row["id"],)).fetchone()[0]
        if not verify_password(p.password, stored):
            raise conflict
    return _detail(row)


def _change(conn, p, row):
    from .admin_accounts import revoke_sessions, unique_referral_code
    from .security import hash_password

    state = row["account_status"] if row else None
    if row and (
        (state == "deleted") != (p.action == "restore")
        or (p.action == "restore" and row["deleted_from"] not in ("active", "disabled"))
        or (p.action == "disable" and state != "active")
        or (p.action == "enable" and state != "disabled")
    ):
        raise _error(409, "invalid_state", "当前账号状态不允许该操作")
    if p.username is not None and conn.execute(
        "SELECT 1 FROM users WHERE username = ? AND id IS NOT ?", (p.username, p.user_id)
    ).fetchone():
        raise _error(409, "duplicate_username", "用户名已占用")
    if p.action == "create":
        return conn.execute(
            "INSERT INTO users (username, password_hash, email, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, ?, 0, ?, 'forever', ?)",
            (p.username, hash_password(p.password), p.email or None, unique_referral_code(conn), now_iso()),
        ).lastrowid
    if p.action == "update":
        conn.execute(
            "UPDATE users SET username = ?, email = ? WHERE id = ? AND is_admin = 0",
            (p.username or row["username"], (p.email or None) if p.email is not None else row["email"], p.user_id),
        )
    elif p.action == "reset_password":
        conn.execute(
            "UPDATE users SET password_hash = ?, recovery_question = NULL, recovery_answer_hash = NULL "
            "WHERE id = ? AND is_admin = 0", (hash_password(p.password), p.user_id),
        )
        revoke_sessions(conn, p.user_id)
    else:
        status = {"disable": "disabled", "enable": "active", "delete": "deleted",
                  "restore": row["deleted_from"]}[p.action]
        conn.execute(
            "UPDATE users SET account_status = ?, deleted_from = ? WHERE id = ? AND is_admin = 0",
            (status, state if status == "deleted" else None, p.user_id),
        )
    return p.user_id


def execute_action(conn: sqlite3.Connection, actor_id: int, payload: ActionIn) -> dict:
    p = payload
    if not conn.in_transaction:
        raise RuntimeError("管理操作必须在写事务内执行")
    audit = conn.execute("SELECT * FROM admin_control_audit WHERE request_id = ?", (p.request_id,)).fetchone()
    fields = json.dumps(_fields(p))
    if audit:
        user = _replay(conn, audit, actor_id, p, fields)
    else:
        row = _student(conn, p.user_id) if p.action != "create" else None
        if row and row["account_version"] != p.expected_version:
            raise _error(409, "stale_version", "账号已变化，请刷新后重新确认")
        user = get_user(conn, _change(conn, p, row))
        conn.execute(
            "INSERT INTO admin_control_audit (request_id, actor_id, target_id, action, reason, created_at, "
            "before_version, after_version, before_status, after_status, changed_fields) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (p.request_id, actor_id, user["id"], p.action, p.reason, now_iso(), p.expected_version,
             user["version"], row["account_status"] if row else None, user["status"], fields),
        )
    return {"ok": True, "action": p.action, "request_id": p.request_id, "user": user, "replayed": bool(audit)}
