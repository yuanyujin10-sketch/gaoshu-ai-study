"""收费逻辑：折扣、开通天数、邀请奖励、订单生效。"""
from __future__ import annotations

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
    """给用户增加下次下单的减免百分比，返回新值。"""
    row = conn.execute("SELECT discount_percent FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise ValueError("用户不存在")
    new = clamp_discount((row["discount_percent"] or 0) + int(percent))
    conn.execute("UPDATE users SET discount_percent = ? WHERE id = ?", (new, user_id))
    return new


def activate_days(conn, user_id: int, days: int, plan: str | None = None) -> str:
    """开通/续期若干天，返回新的到期时间。"""
    row = conn.execute("SELECT plan_expires_at FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise ValueError("用户不存在")
    current = parse_iso(row["plan_expires_at"])
    base = current if current and current > now() else now()
    new_expiry = add_days_iso(int(days), base)
    if plan:
        conn.execute(
            "UPDATE users SET plan_expires_at = ?, plan = ? WHERE id = ?",
            (new_expiry, plan, user_id),
        )
    else:
        conn.execute(
            "UPDATE users SET plan_expires_at = ? WHERE id = ?", (new_expiry, user_id)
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
    referee = conn.execute(
        "SELECT referred_by FROM users WHERE id = ?", (referee_id,)
    ).fetchone()
    if not referee or not referee["referred_by"]:
        return None
    ref = conn.execute(
        "SELECT * FROM referrals WHERE referee_id = ? AND status = 'pending'", (referee_id,)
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
    """把订单标记为已支付并完成开通。幂等：已支付直接返回。"""
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order:
        raise ValueError("订单不存在")
    if order["status"] == "paid":
        return dict(order)
    conn.execute(
        "UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ?", (now_iso(), order_id)
    )
    activate_days(conn, order["user_id"], order["days"], order["plan_id"])
    if order["discount_percent"] > 0:
        conn.execute(
            "UPDATE users SET discount_percent = 0 WHERE id = ?", (order["user_id"],)
        )
    referral_reward(conn, order["user_id"])
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return dict(row)


def compute_order_price(user_row, list_cents: int) -> tuple[int, int]:
    """返回 (使用的折扣百分比, 最终价格分)。"""
    discount = clamp_discount(user_row.get("discount_percent") or 0)
    final = int(round(list_cents * (100 - discount) / 100))
    return discount, final
