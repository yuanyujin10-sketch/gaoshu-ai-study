"""管理命令行工具。

用法（在项目根目录）：
  python tools/manage.py init-db
  python tools/manage.py promote <username>
  python tools/manage.py reset-password <username> <new_password>
  python tools/manage.py code --kind days|discount --value 7 --uses 1 --note "内测奖励"
  python tools/manage.py grant <username> --days 30 --discount 10
  python tools/manage.py list-users
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import billing  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.security import hash_password, new_redeem_code  # noqa: E402
from app.utils import add_days_iso, now_iso  # noqa: E402


def cmd_promote(args):
    with connect() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (args.username,)).fetchone()
        if not row:
            print("用户不存在:", args.username)
            return 1
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (row["id"],))
        conn.commit()
    print("已设为管理员:", args.username)
    return 0


def cmd_reset_password(args):
    if len(args.new_password) < 6:
        print("密码至少 6 位")
        return 1
    with connect() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (args.username,)).fetchone()
        if not row:
            print("用户不存在:", args.username)
            return 1
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(args.new_password), row["id"]),
        )
        conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (row["id"],))
        conn.commit()
    print("密码已重置，该用户需要重新登录:", args.username)
    return 0


def cmd_code(args):
    if args.kind not in ("days", "discount"):
        print("--kind 只能是 days 或 discount")
        return 1
    if args.value <= 0:
        print("--value 必须大于 0")
        return 1
    with connect() as conn:
        code = new_redeem_code("D" if args.kind == "days" else "R")
        while conn.execute("SELECT 1 FROM redeem_codes WHERE code = ?", (code,)).fetchone():
            code = new_redeem_code("D" if args.kind == "days" else "R")
        expires = add_days_iso(args.expires_days) if args.expires_days > 0 else None
        conn.execute(
            "INSERT INTO redeem_codes (code, kind, value, note, max_uses, used_count, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (code, args.kind, args.value, args.note, args.uses, expires, now_iso()),
        )
        conn.commit()
    print("兑换码:", code)
    print(f"类型: {args.kind}  数值: {args.value}  可用次数: {args.uses}")
    return 0


def cmd_grant(args):
    with connect() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (args.username,)).fetchone()
        if not row:
            print("用户不存在:", args.username)
            return 1
        if args.days:
            billing.activate_days(conn, row["id"], args.days)
        if args.discount:
            billing.grant_discount(conn, row["id"], args.discount)
        conn.commit()
    print(f"已给 {args.username} 发放: 天数 +{args.days}, 减免 +{args.discount}%")
    return 0


def cmd_list_users(_args):
    with connect() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    for r in rows:
        print(
            f"#{r['id']} {r['username']} admin={r['is_admin']} plan={r['plan']} "
            f"expires={r['plan_expires_at']} discount={r['discount_percent']}%"
        )
    return 0


def main():
    parser = argparse.ArgumentParser(description="高数 AI 学习包 管理工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db")

    p = sub.add_parser("promote")
    p.add_argument("username")
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("reset-password")
    p.add_argument("username")
    p.add_argument("new_password")
    p.set_defaults(func=cmd_reset_password)

    p = sub.add_parser("code")
    p.add_argument("--kind", default="days")
    p.add_argument("--value", type=int, default=7)
    p.add_argument("--uses", type=int, default=1)
    p.add_argument("--note", default="")
    p.add_argument("--expires-days", type=int, default=90)
    p.set_defaults(func=cmd_code)

    p = sub.add_parser("grant")
    p.add_argument("username")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--discount", type=int, default=0)
    p.set_defaults(func=cmd_grant)

    p = sub.add_parser("list-users")
    p.set_defaults(func=cmd_list_users)

    args = parser.parse_args()
    if args.cmd == "init-db":
        init_db()
        print("数据库已初始化")
        return 0
    init_db()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
