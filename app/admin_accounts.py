"""专用管理员生命周期：仅供受信任的本机 CLI 调用，不提供提权接口。"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import config, db, growth
from .readonly_db import open_readonly
from .security import hash_password, new_referral_code, sha256_hex, verify_password
from .utils import add_days_iso, now_iso

ADMIN_LIMIT = 2
USERNAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fff]{2,32}$")


def validate_admin_password(username: str, password: str) -> None:
    kinds = sum(bool(re.search(pattern, password)) for pattern in (r"[A-Z]", r"[a-z]", r"[0-9]", r"[^\w\s]|_"))
    if not 12 <= len(password) <= 128 or kinds < 3 or password.casefold() == username.casefold():
        raise ValueError("管理员密码需为 12–128 位，含大写字母、小写字母、数字、特殊字符中至少三类，且不能与用户名相同")


def unique_referral_code(conn: sqlite3.Connection) -> str:
    code = new_referral_code()
    while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
        code = new_referral_code()
    return code


def revoke_sessions(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0", (user_id,))


@contextmanager
def _admin_write() -> Iterator[sqlite3.Connection]:
    with closing(db.open_database("rw")) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if db.admin_version(conn) != db.ADMIN_VERSION:
            raise RuntimeError(db.REVIEW_REQUIRED)
        yield conn


def create_admin(username: str, password: str) -> int:
    """只新建；不允许把已注册的同名账号升级为管理员。"""
    username = username.strip()
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("用户名需为 2-32 位中文/字母/数字/下划线")
    validate_admin_password(username, password)
    db.init_db()
    password_hash = hash_password(password)
    with _admin_write() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise ValueError("用户名已被占用，不能提升已有账号")
        if conn.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1").fetchone()[0] >= ADMIN_LIMIT:
            raise ValueError(f"管理员名额已满（最多 {ADMIN_LIMIT} 名）")
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, plan_expires_at, created_at) "
            "VALUES (?, ?, 1, ?, 'admin', NULL, ?)",
            (username, password_hash, unique_referral_code(conn), now_iso()),
        )
        return cur.lastrowid


def list_admins() -> list[sqlite3.Row]:
    if not db.DB_PATH.exists():
        return []
    with closing(open_readonly(db.DB_PATH)) as conn:
        conn.execute("BEGIN")
        if db.admin_version(conn) == 0:
            if _migration_plan(conn, frozenset(), None):
                raise RuntimeError(db.REVIEW_REQUIRED)
            return []
        return conn.execute("SELECT id, username FROM users WHERE is_admin = 1 ORDER BY id").fetchall()


def reset_password(username: str, password: str, *, admin: bool) -> None:
    """管理者和普通账号使用不同的命令，强制校验目标角色。"""
    if admin:
        validate_admin_password(username, password)
    elif len(password) < 6:
        raise ValueError("密码至少 6 位")
    password_hash = hash_password(password)
    with _admin_write() as conn:
        status = ", account_status" if "account_status" in db.user_columns(conn) else ""
        row = conn.execute(
            f"SELECT id{status} FROM users WHERE username = ? AND is_admin = ?", (username, admin)
        ).fetchone()
        if not row:
            raise ValueError("用户不存在")
        if not db.account_is_active(row):
            raise ValueError("账号已停用或已删除")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, row["id"]))
        revoke_sessions(conn, row["id"])


def _trial_days() -> int:
    # load_pricing 在文件不存在时会写默认文件。只读预览不能触发该副作用。
    return growth.trial_days() if config.PRICING_PATH.exists() else config.DEFAULT_GROWTH["trial_days"]


def _demote(conn: sqlite3.Connection, row: sqlite3.Row, fallback: str | None, days: int) -> None:
    if row["plan"] == "admin":
        if fallback not in ("test", "trial"):
            raise ValueError("撤销 admin 套餐必须指定 --fallback test 或 --fallback trial")
        conn.execute(
            "UPDATE users SET is_admin = 0, plan = ?, plan_expires_at = ? WHERE id = ?",
            (fallback, add_days_iso(days) if fallback == "trial" else None, row["id"]),
        )
    else:
        conn.execute("UPDATE users SET is_admin = 0 WHERE id = ?", (row["id"],))


def revoke_admin(username: str, fallback: str | None) -> None:
    with _admin_write() as conn:
        status = ", account_status" if "account_status" in db.user_columns(conn) else ""
        row = conn.execute(
            f"SELECT id, plan{status} FROM users WHERE username = ? AND is_admin = 1", (username,)
        ).fetchone()
        if not row:
            raise ValueError("管理员不存在")
        if not db.account_is_active(row):
            raise ValueError("管理员已停用或已删除")
        days = _trial_days() if row["plan"] == "admin" and fallback == "trial" else 0
        _demote(conn, row, fallback, days)
        revoke_sessions(conn, row["id"])


@dataclass(frozen=True)
class MigrationPlan:
    rows: tuple[sqlite3.Row, ...]
    keep_ids: frozenset[int]
    fallback: str | None
    trial_days: int
    confirmation: str | None


def _has_table(conn: sqlite3.Connection, table: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone())


def _migration_plan(
    conn: sqlite3.Connection, keep_ids: frozenset[int], fallback: str | None,
) -> MigrationPlan | None:
    if db.admin_version(conn) != 0 or not _has_table(conn, "users"):
        return None
    if len(keep_ids) > ADMIN_LIMIT or fallback not in (None, "test", "trial"):
        raise ValueError("迁移选项无效")
    rows = tuple(conn.execute(
        "SELECT id, username, is_admin, plan, plan_expires_at, password_hash FROM users "
        f"WHERE {db.ADMIN_TRACES} ORDER BY id"
    ))
    if not keep_ids.issubset({r["id"] for r in rows if r["is_admin"] == 1}):
        raise ValueError("--keep-id 只能选择旧库中 is_admin=1 的账号 ID")
    if not rows:
        return None
    needs_fallback = any(r["id"] not in keep_ids and r["plan"] == "admin" for r in rows)
    days = _trial_days() if needs_fallback and fallback == "trial" else 0
    confirmation = None
    if not needs_fallback or fallback:
        # 绑定数据库、待审账号快照和所选动作；预览与执行之间任一变化均需重新确认。
        snapshot = (str(db.DB_PATH.resolve()), [tuple(r) for r in rows], sorted(keep_ids), fallback, days)
        confirmation = sha256_hex(json.dumps(snapshot))[:16]
    return MigrationPlan(rows, keep_ids, fallback, days, confirmation)


def preview_migration(keep_ids: Sequence[int], fallback: str | None) -> MigrationPlan | None:
    keep = frozenset(keep_ids)
    if len(keep) != len(keep_ids) or len(keep) > ADMIN_LIMIT:
        raise ValueError(f"--keep-id 不能重复且最多保留 {ADMIN_LIMIT} 名管理员")
    if fallback not in (None, "test", "trial"):
        raise ValueError("--fallback 必须为 test 或 trial")
    if not db.DB_PATH.exists():
        return None
    with closing(open_readonly(db.DB_PATH)) as conn:
        conn.execute("BEGIN")
        return _migration_plan(conn, keep, fallback)


def _backup_database() -> Path:
    """调用方持有 BEGIN IMMEDIATE；用另一只读连接备份已提交内容（包括 WAL）。"""
    fd, name = tempfile.mkstemp(prefix="app-before-admin-", suffix=".db", dir=db.DB_PATH.parent)
    os.close(fd)
    path = Path(name)
    try:
        with closing(db.open_database("ro")) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)
            target.execute("PRAGMA journal_mode = DELETE")
            if target.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RuntimeError("数据库备份校验失败")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def apply_migration(plan: MigrationPlan, confirmation: str | None, prompt: Callable[[str], str]) -> Path:
    if not confirmation or confirmation != plan.confirmation:
        raise ValueError("须先用相同参数预览，再显式指定 --apply --confirm 并提供正确确认码")
    # 所有新密码在取得写锁之前通过验证；取消或中途失败不留下半迁移账号。
    hashes = {}
    for row in plan.rows:
        if row["id"] in plan.keep_ids:
            password = prompt(row["username"])
            validate_admin_password(row["username"], password)
            if verify_password(password, row["password_hash"]):
                raise ValueError("保留的管理员必须使用不同于旧密码的新密码")
            hashes[row["id"]] = hash_password(password)

    with closing(db.open_database("rw")) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if _migration_plan(conn, plan.keep_ids, plan.fallback) != plan:
            raise ValueError("数据库或迁移选项已变化，请重新预览")
        backup = _backup_database()
        has_sessions = _has_table(conn, "sessions")
        for row in plan.rows:
            if row["id"] in plan.keep_ids:
                conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hashes[row["id"]], row["id"]))
            else:
                _demote(conn, row, plan.fallback, plan.trial_days)
            if has_sessions:
                revoke_sessions(conn, row["id"])
        db.mark_admin_reviewed(conn)
    return backup
