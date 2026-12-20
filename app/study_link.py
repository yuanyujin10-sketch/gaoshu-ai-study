"""学习端/管理端联动：数据实例码、宿主标记与核验接口（/api/study-link）。

- 同一 app.db 内单行随机非秘密 16 位小写十六进制实例码；
- 仅在首次创建记录且同目录没有 study-instance.txt 时排他新建，不补写、不覆盖；
- 核验只读，不新建空库；接口沿用统一 HTTPS/回环、no-store 与脱敏错误体。
"""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, Request

from . import db
from .routers import API_VERSION, SERVICE_NAME, SafeRoute
from .security import sha256_hex

INSTANCE_HEADER = "X-Gaoshu-Instance"
FINGERPRINT_HEADER = "X-Gaoshu-Instance-Fingerprint"
INSTANCE_MARKER_NAME = "study-instance.txt"
INSTANCE_CODE_RE = re.compile(r"^[0-9a-f]{16}$")
MAX_MARKER_BYTES = 64


def instance_mismatch_error() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={"code": "instance_mismatch", "message": "数据实例不匹配，请核对实例码"},
    )


def instance_unavailable_error() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"code": "instance_unavailable", "message": "数据实例校验不可用，请检查主机实例标记"},
    )


def marker_path():
    """标记文件固定与 app.db 同目录（同一数据目录）。"""
    return db.DB_PATH.parent / INSTANCE_MARKER_NAME


def _read_marker_code() -> str | None:
    path = marker_path()
    try:
        info = path.lstat()
    except OSError:
        return None
    reparse = getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or reparse:
        return None
    if info.st_size <= 0 or info.st_size > MAX_MARKER_BYTES:
        return None
    try:
        with open(path, "r", encoding="ascii") as fh:
            text = fh.read(MAX_MARKER_BYTES + 1).strip()
    except (OSError, UnicodeError):
        return None
    if len(text) > MAX_MARKER_BYTES or not INSTANCE_CODE_RE.fullmatch(text):
        return None
    return text


def initialize_instance(conn: sqlite3.Connection) -> None:
    """在 init_db 事务内首次创建记录与标记；失败安全拒绝，不阻断旧版启动。"""
    try:
        row = conn.execute("SELECT instance_id FROM study_instance WHERE id = 1").fetchone()
    except sqlite3.Error:
        return
    if row is not None:
        return  # 已有记录：即使标记缺失或冲突也不补写、不覆盖。
    path = marker_path()
    try:
        if os.path.lexists(path):
            return  # 没有记录但已有宿主文件：不生成、不覆盖。
    except OSError:
        return
    code = secrets.token_hex(8)
    try:
        with open(path, "x", encoding="ascii") as fh:
            fh.write(code)
    except FileExistsError:
        return
    except OSError:
        try:
            path.unlink()
        except OSError:
            pass
        return
    try:
        conn.execute("INSERT INTO study_instance (id, instance_id) VALUES (1, ?)", (code,))
    except sqlite3.Error:
        try:
            path.unlink()
        except OSError:
            pass


def _instance_code_from_conn(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("SELECT instance_id FROM study_instance WHERE id = 1").fetchone()
    except sqlite3.Error:
        raise instance_unavailable_error() from None
    if row is None:
        raise instance_unavailable_error()
    value = row[0]
    if not isinstance(value, str) or not INSTANCE_CODE_RE.fullmatch(value):
        raise instance_unavailable_error()
    return value


def _checked_code(conn: sqlite3.Connection) -> str:
    db_code = _instance_code_from_conn(conn)
    marker_code = _read_marker_code()
    if marker_code is None or marker_code != db_code:
        raise instance_unavailable_error()
    return db_code


def _fingerprint(conn: sqlite3.Connection) -> str:
    return sha256_hex("gaoshu-admin-v1:" + _checked_code(conn))


def verify_instance(conn: sqlite3.Connection, supplied_code) -> str:
    db_code = _checked_code(conn)
    if (
        not isinstance(supplied_code, str)
        or not INSTANCE_CODE_RE.fullmatch(supplied_code)
        or supplied_code != db_code
    ):
        raise instance_mismatch_error()
    return db_code


def instance_header_value(request: Request) -> str | None:
    """头缺失返回 None（旧工具兼容）；出现但重复/为空则返回无法匹配的值。"""
    if "x-gaoshu-instance" not in request.headers:
        return None
    values = request.headers.getlist("x-gaoshu-instance")
    return values[0] if len(values) == 1 else ""


@dataclass(frozen=True)
class AdminInstanceClaim:
    header: str
    value: str

    def verify(self, conn: sqlite3.Connection) -> str:
        if self.header == INSTANCE_HEADER:
            return verify_instance(conn, self.value)
        expected = _fingerprint(conn)
        if self.value != expected:
            raise instance_mismatch_error()
        return expected


def admin_instance_claim(request: Request) -> AdminInstanceClaim | None:
    legacy = instance_header_value(request)
    values = request.headers.getlist(FINGERPRINT_HEADER)
    if not values:
        return None if legacy is None else AdminInstanceClaim(INSTANCE_HEADER, legacy)
    if legacy is not None or len(values) != 1 or not re.fullmatch(r"[0-9a-f]{64}", values[0]):
        raise instance_mismatch_error()
    return AdminInstanceClaim(FINGERPRINT_HEADER, values[0])


router = APIRouter(prefix="/api/study-link", tags=["study-link"], route_class=SafeRoute)


@router.get("/v1/identity")
def identity():
    try:
        with closing(db.open_database("ro")) as conn:
            fingerprint = _fingerprint(conn)
    except (sqlite3.Error, OSError):
        raise instance_unavailable_error() from None
    return {"service": SERVICE_NAME, "version": API_VERSION, "fingerprint": fingerprint}


@router.get("/v1/check")
def check_instance(request: Request):
    supplied = instance_header_value(request)
    try:
        conn = db.open_database("ro")
    except (sqlite3.Error, OSError):
        raise instance_unavailable_error() from None
    with closing(conn):
        code = verify_instance(conn, supplied if supplied is not None else "")
    return {"service": SERVICE_NAME, "version": API_VERSION, "instance_id": code}
