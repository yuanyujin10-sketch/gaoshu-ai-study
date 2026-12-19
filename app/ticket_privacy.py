"""本地工单文件与历史副本。check 仅盘点，不读取原件正文；export 仅从数据库重建。"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import stat
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from .business_records import ANONYMOUS, TICKETS
from .readonly_db import open_readonly, regular_file

STATUS_LABELS = {
    "pending": "待处理",
    "processing": "处理中",
    "resolved": "已解决",
    "rejected": "已拒绝",
}


def _directory(folder: Path, *, create: bool = False) -> None:
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if not stat.S_ISDIR(info.st_mode) or reparse:
        raise OSError("工单目录不能是链接")


def write_ticket_file(folder: Path, row, *, anonymous: bool = False) -> None:
    """只接受已脱敏的工单投影。历史副本强制匿名，同名文件永不覆盖。"""
    _directory(folder, create=True)
    author = ANONYMOUS
    if not anonymous and row["user_id"] is not None:
        author = f"{row['username']}（user_id={row['user_id']}）"
    status = STATUS_LABELS.get(row["status"], row["status"])
    note = f"- 处理备注：{row['admin_note']}\n" if row["admin_note"] else ""
    content = (
        f"# 反馈 / 申诉 #{row['id']} · {row['title']}\n\n"
        f"- 提交人：{author}\n"
        f"- 分类：{row['category']}\n"
        f"- 严重程度：{row['severity']}\n"
        f"- 提交时间：{row['created_at']}\n"
        f"- 状态：{status}\n{note}\n"
        f"## 整理后的内容\n\n{row['organized_md']}\n\n---\n\n## 用户原话\n\n{row['raw_text']}\n"
    )
    path = folder / f"ticket_{int(row['id'])}.md"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)


def _check(conn, data_dir: Path, all_users: bool) -> None:
    rows = conn.execute(
        "SELECT r.id, u.is_admin FROM support_tickets r LEFT JOIN users u ON u.id = r.user_id"
    )
    known, selected = set(), set()
    for row in rows:
        filename = f"ticket_{int(row['id'])}.md"
        known.add(filename)
        if all_users or row["is_admin"] != 0:
            selected.add(filename)

    folder = data_dir / "support"
    originals = set()
    skipped = 0
    if folder.exists():
        _directory(folder)
        for path in folder.iterdir():
            if not re.fullmatch(r"ticket_[1-9][0-9]{0,18}\.md", path.name):
                skipped += 1
                continue
            if not regular_file(path):
                skipped += 1
                continue
            originals.add(path.name)
    print(
        f"目标工单：{len(selected)}，待复核原件：{len(originals & selected)}，"
        f"缺失原件：{len(selected - originals)}，孤立原件：{len(originals - known)}，"
        f"跳过的非规范项：{skipped}。只盘点文件名和元信息，未读取原件正文。"
    )


def _export(conn, data_dir: Path, all_users: bool) -> None:
    where = "" if all_users else " WHERE u.is_admin IS NULL OR u.is_admin <> 0"
    rows = conn.execute(TICKETS + where + " ORDER BY r.id")
    parent = data_dir / "support_redacted"
    _directory(parent, create=True)
    folder = Path(tempfile.mkdtemp(prefix="tickets_", dir=parent))
    count = 0
    for row in rows:
        write_ticket_file(folder, row, anonymous=True)
        count += 1
    print(f"已生成 {count} 份匿名副本：{parent.name}/{folder.name}。原件未修改，正文需人工复核。")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("check", "export"))
    parser.add_argument("--all", action="store_true", help="处理全部工单（含已撤权账号），副本全部匿名")
    args = parser.parse_args(argv)
    # 不能导入会自动建目录的配置或调用会建表、迁移和设置 WAL 的常规连接。
    base = Path(__file__).resolve().parent.parent
    configured = os.environ.get("GAOSHU_DATA_DIR")
    if not configured and (base / ".env").exists():
        print("请显式设置 GAOSHU_DATA_DIR，工单工具不加载 .env。", file=sys.stderr)
        return 1
    data_dir = Path(configured) if configured else base / "data"
    db = data_dir / "app.db"
    try:
        with closing(open_readonly(db)) as conn:
            if args.action == "check":
                _check(conn, data_dir, args.all)
            else:
                _export(conn, data_dir, args.all)
    except (OSError, sqlite3.Error, ValueError):
        print("工单处理失败，请停服核对目录、权限及数据库和日志完整性；不要使用未完成的副本。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
