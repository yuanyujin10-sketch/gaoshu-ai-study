"""收费逻辑：折扣、开通天数、邀请奖励、订单生效。"""
from __future__ import annotations

from .business_records import ORDERS
from .config import load_pricing
from .utils import add_days_iso, now, now_iso, parse_iso


def pricing() -> dict:
    return load_pricing()


def max_discount() -> int:
    return int(pricing()["discount"].get("max_percent", 80))


def clamp_discount(value) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = 0
    return max(0, min(max_discount(), v))


def grant_discount(conn, user_id: int, percent: int) -> int:
    """增加普通用户折扣；专用账号不参与，返回未改动的原值。"""
    row = conn.execute(
        "SELECT discount_percent, is_admin FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not row:
        raise ValueError("用户不存在")
    if row["is_admin"]:
        return row["discount_percent"]
    new = clamp_discount((row["discount_percent"] or 0) + int(percent))
    conn.execute("UPDATE users SET discount_percent = ? WHERE id = ? AND is_admin = 0", (new, user_id))
    return new


def activate_days(conn, user_id: int, days: int, plan: str | None = None) -> str | None:
    """为普通用户续期；专用账号保留原套餐和到期时间。"""
    row = conn.execute(
        "SELECT plan_expires_at, is_admin FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not row:
        raise ValueError("用户不存在")
    if row["is_admin"]:
        return row["plan_expires_at"]
    if plan == "admin":
        raise ValueError("管理员不是收费套餐")
    current = parse_iso(row["plan_expires_at"])
    base = current if current and current > now() else now()
    new_expiry = add_days_iso(int(days), base)
    conn.execute(
        "UPDATE users SET plan_expires_at = ?, plan = COALESCE(?, plan) "
        "WHERE id = ? AND is_admin = 0",
        (new_expiry, plan or None, user_id),
    )
    return new_expiry


def is_active(user_row) -> bool:
    d = dict(user_row) if not isinstance(user_row, dict) else user_row
    if d.get("is_admin") or d.get("plan") in ("test", "forever"):
        return True
    exp = parse_iso(d.get("plan_expires_at"))
    return bool(exp and exp > now())


def referral_reward(conn, referee_id: int) -> int | None:
    """被邀请人首次成功开通后，给邀请人发降价奖励；返回奖励百分比。"""
    ref = conn.execute(
        "SELECT r.id, r.referrer_id FROM referrals r "
        "JOIN users invitee ON invitee.id = r.referee_id AND invitee.referred_by = r.referrer_id "
        "JOIN users inviter ON inviter.id = r.referrer_id "
        "WHERE r.referee_id = ? AND r.status = 'pending' "
        "AND invitee.is_admin = 0 AND inviter.is_admin = 0",
        (referee_id,),
    ).fetchone()
    if not ref:
        return None
    percent = int(pricing()["discount"].get("referral_reward_percent", 0))
    grant_discount(conn, ref["referrer_id"], percent)
    conn.execute(
        "UPDATE referrals SET status = 'rewarded', rewarded_at = ? WHERE id = ?",
        (now_iso(), ref["id"]),
    )
    return percent


def apply_order_paid(conn, order_id: int) -> dict:
    """原子认领待支付订单；旧管理员订单只确认支付，不开通、扣折扣或发奖。"""
    changed = conn.execute(
        "UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ? AND status <> 'paid'",
        (now_iso(), order_id),
    ).rowcount
    order = conn.execute(ORDERS + " WHERE r.id = ?", (order_id,)).fetchone()
    if not order:
        raise ValueError("订单不存在")
    # 业务投影只给当前普通账号保留 user_id；权益写入另有独立的 is_admin 条件。
    user_id = order["user_id"]
    if changed and user_id is not None:
        activate_days(conn, user_id, order["days"], order["plan_id"])
        if order["discount_percent"] > 0:
            conn.execute(
                "UPDATE users SET discount_percent = 0 WHERE id = ? AND is_admin = 0", (user_id,)
            )
        referral_reward(conn, user_id)
    return dict(order)


def compute_order_price(user_row, list_cents: int) -> tuple[int, int]:
    """返回 (使用的折扣百分比, 最终价格分)。"""
    discount = clamp_discount(user_row.get("discount_percent") or 0)
    final = int(round(list_cents * (100 - discount) / 100))
    return discount, final
