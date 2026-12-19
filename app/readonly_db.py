"""只读检查本地 SQLite 库；不加载应用配置，不建目录或初始化数据库。"""
import sqlite3
import stat
from pathlib import Path


def regular_file(path: Path) -> bool:
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not reparse


def open_readonly(db: Path) -> sqlite3.Connection:
    """停服检查用；调用方通过 contextlib.closing 释放连接。"""
    # mode=ro 仍可能为残缺 WAL 创建旁文件。静止库可有空 WAL，非空则必须有对应索引。
    try:
        if not regular_file(db):
            raise OSError
        sidecars = set()
        for suffix in ("-wal", "-shm", "-journal"):
            try:
                if not regular_file(db.with_name(db.name + suffix)):
                    raise OSError
            except FileNotFoundError:
                continue
            sidecars.add(suffix)
        if sidecars == {"-wal"} and not db.with_name(db.name + "-wal").lstat().st_size:
            sidecars.clear()
        if sidecars and sidecars != {"-wal", "-shm"}:
            raise OSError
        if sidecars:
            # 仅拦截连 WAL 文件头或首个共享索引块都放不下的截断副本，不作完整性鉴定。
            wal_size = db.with_name(db.name + "-wal").lstat().st_size
            shm_size = db.with_name(db.name + "-shm").lstat().st_size
            if 0 < wal_size < 32 or shm_size < 32768:
                raise OSError
    except OSError:
        raise OSError("请先停服，确认数据库及日志完整并已恢复后重试") from None
    uri = db.absolute().as_uri() + "?mode=ro"
    # 静止库使用 immutable 以免创建 WAL；存在 WAL 时不能忽略其中已提交的记录。
    if not sidecars:
        uri += "&immutable=1"
    conn = sqlite3.connect(uri, uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
