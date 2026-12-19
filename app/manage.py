"""服务器本机管理工具。用法：python -B -m app.manage --help。"""
from __future__ import annotations

import argparse
import getpass
import sqlite3
import sys
import warnings

from . import admin_accounts as accounts
from . import billing
from .db import connect, init_db
from .security import new_redeem_code
from .utils import add_days_iso, now_iso


def _prompt_password(username: str) -> str:
    # getpass 在无终端时可能回退到明文回显；此处禁止该回退。
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass(f"{username} 的新密码：")
        if password != getpass.getpass("再次输入新密码："):
            raise ValueError("两次密码不一致")
    return password


def cmd_admin_create(args):
    user_id = accounts.create_admin(args.username, _prompt_password(args.username))
    print(f"已创建专用管理员 #{user_id} {args.username}")
    return 0


def cmd_admin_list(_args):
    rows = accounts.list_admins()
    print(f"管理员名额：{len(rows)}/{accounts.ADMIN_LIMIT}")
    for row in rows:
        print(f"#{row['id']} {row['username']}")
    return 0


def cmd_admin_revoke(args):
    accounts.revoke_admin(args.username, args.fallback)
    print("已撤销管理员权限，原会话全部失效：", args.username)
    return 0


def cmd_reset_password(args):
    accounts.reset_password(args.username, _prompt_password(args.username), admin=args.cmd == "admin-reset")
    print("已重置密码，原会话全部失效：", args.username)
    return 0


def cmd_admin_migrate(args):
    if not args.apply and args.confirm:
        raise ValueError("--confirm 仅用于 --apply")
    plan = accounts.preview_migration(args.keep_id, args.fallback)
    if plan is None:
        if args.apply or args.keep_id:
            raise ValueError("没有待审核的旧管理员，无法执行迁移")
        print("未发现待审核的旧管理员，无需迁移。")
        return 0
    print("保留的管理员需重新设定密码并重新登录；以下所有账号的旧会话都将失效。")
    for row in plan.rows:
        keep = row["id"] in plan.keep_ids
        action = "保留管理员" if keep else "转为普通用户"
        target = row["plan"]
        if not keep and target == "admin":
            target = plan.fallback or "待指定"
            if plan.trial_days:
                target += f"（从迁移起 {plan.trial_days} 天）"
        print(f"#{row['id']} {row['username']} is_admin={row['is_admin']} {action}，套餐 {row['plan']} → {target}")
    if not plan.confirmation:
        print("须指定 --fallback test 或 --fallback trial 后重新预览。")
        return 1 if args.apply else 0
    if not args.apply:
        print("只读预览：停服后以相同选项追加以下参数，自动备份后再执行：")
        print("--apply --confirm", plan.confirmation)
        return 0
    path = accounts.apply_migration(plan, args.confirm, _prompt_password)
    print("管理员迁移成功。迁移前备份：", path)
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
        row = conn.execute("SELECT id FROM users WHERE username = ? AND is_admin = 0", (args.username,)).fetchone()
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
        rows = conn.execute(
            "SELECT id, username, plan, plan_expires_at, discount_percent FROM users WHERE is_admin = 0 ORDER BY id"
        ).fetchall()
    for r in rows:
        print(
            f"#{r['id']} {r['username']} plan={r['plan']} "
            f"expires={r['plan_expires_at']} discount={r['discount_percent']}%"
        )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -B -m app.manage", description="高数 AI 学习包 管理工具")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    sub.add_parser("admin-list", help="仅在本机核验管理员名额").set_defaults(func=cmd_admin_list)
    for command, func, help_text in (
        ("admin-create", cmd_admin_create, "新建专用管理员，不能提升已有账号"),
        ("admin-reset", cmd_reset_password, "重置管理员密码"),
        ("reset-password", cmd_reset_password, "重置普通用户密码"),
    ):
        p = sub.add_parser(command, help=help_text)
        p.add_argument("username")
        p.set_defaults(func=func)

    p = sub.add_parser("admin-revoke", help="撤销管理员权限", allow_abbrev=False)
    p.add_argument("username")
    p.add_argument("--fallback", choices=("test", "trial"), help="撤销 admin 套餐时必填，其他套餐保留")
    p.set_defaults(func=cmd_admin_revoke)

    p = sub.add_parser("admin-migrate", help="停服审核旧管理员，默认只读预览", allow_abbrev=False)
    p.add_argument("--keep-id", type=int, action="append", default=[], help="要保留的旧管理员 ID，最多两个，默认不保留")
    p.add_argument("--fallback", choices=("test", "trial"), help="撤销 admin 套餐时必填，其他套餐保留")
    p.add_argument("--apply", action="store_true", help="备份并提交，须先预览")
    p.add_argument("--confirm", help="相同迁移选项的预览确认码")
    p.set_defaults(func=cmd_admin_migrate)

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

    args, extra = parser.parse_known_args(argv)
    if extra:
        parser.error("不支持额外参数；请勿通过命令行传递密码")
    try:
        if args.cmd not in ("admin-migrate", "admin-list", "admin-create"):
            init_db()
        if args.cmd == "init-db":
            print("数据库已初始化")
            return 0
        return args.func(args)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        print("操作已取消；请在安全终端中输入密码", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        print(f"操作失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
