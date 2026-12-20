"""业务查询只选择可展示的列；身份取自当前用户关联，不把角色和个人资料带出。"""
from __future__ import annotations

ANONYMOUS = "匿名用户"

# 统一别名 r 为业务记录、u 为其关联用户。关联缺失时保留业务记录，身份默认匿名。
_USERNAME = f"CASE WHEN u.is_admin = 0 THEN u.username ELSE '{ANONYMOUS}' END AS username"
_IDENTITY = f"CASE WHEN u.is_admin = 0 THEN u.id END AS user_id, {_USERNAME}"

ORDERS = f"""
    SELECT r.id, r.plan_id, r.plan_name, r.days, r.list_cents, r.discount_percent,
           r.final_cents, r.status, r.created_at, r.paid_at, r.note, {_IDENTITY}
    FROM orders r LEFT JOIN users u ON u.id = r.user_id
"""

FEEDBACK = f"""
    SELECT r.id, r.content, r.status, r.reward_percent, r.created_at, r.decided_at, {_IDENTITY}
    FROM feedback r LEFT JOIN users u ON u.id = r.user_id
"""

TICKETS = f"""
    SELECT r.id, r.category, r.title, r.severity, r.raw_text, r.organized_md,
           r.status, r.admin_note, r.created_at, r.updated_at, {_IDENTITY}
    FROM support_tickets r LEFT JOIN users u ON u.id = r.user_id
"""

INVITED = f"""
    SELECT r.status, r.created_at, r.rewarded_at, {_USERNAME}
    FROM referrals r LEFT JOIN users u ON u.id = r.referee_id
    WHERE r.referrer_id = ? ORDER BY r.id DESC
"""


def admin_records(conn, query: str, status: str | None):
    """query 只传本模块定义的业务查询，筛选在分页前完成。"""
    where = " WHERE r.status = ?" if status else ""
    return conn.execute(
        query + where + " ORDER BY r.id DESC LIMIT 200", (status,) if status else ()
    ).fetchall()
