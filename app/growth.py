"""试用/测试服/永久免费规则：测试服、3 天试用、反馈/分享解锁。"""
from __future__ import annotations

from .config import load_pricing
from .db import connect
from .utils import add_days_iso, now, now_iso, parse_iso


def settings() -> dict:
    return load_pricing().get("growth") or {}


def trial_days() -> int:
    try:
        return max(1, min(30, int(settings().get("trial_days", 3))))
    except (TypeError, ValueError):
        return 3


def initial_plan() -> tuple[str, str | None]:
    """新账号身份：测试服（默认）或直接开 3 天试用。"""
    if settings().get("new_user_plan", "test") == "test":
        return "test", None
    return "trial", add_days_iso(trial_days())


def is_active_row(row) -> bool:
    d = dict(row) if not isinstance(row, dict) else row
    if d.get("is_admin") or d.get("plan") in ("test", "forever"):
        return True
    exp = parse_iso(d.get("plan_expires_at"))
    return bool(exp and exp > now())


def feedback_count(conn, user_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM feedback WHERE user_id = ? AND status = 'accepted'",
        (user_id,),
    ).fetchone()
    return int(row["c"] if row else 0)


def share_count(conn, user_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM share_visits WHERE user_id = ?", (user_id,)
    ).fetchone()
    return int(row["c"] if row else 0)


def eligible(conn, user_id: int) -> bool:
    if not conn.execute("SELECT 1 FROM users WHERE id = ? AND is_admin = 0", (user_id,)).fetchone():
        return False
    g = settings()
    need_fb = max(1, int(g.get("feedback_required", 3) or 3))
    need_share = max(1, int(g.get("share_required", 3) or 3))
    return feedback_count(conn, user_id) >= need_fb or share_count(conn, user_id) >= need_share


def grant_forever(conn, user_id: int) -> bool:
    cur = conn.execute(
        "UPDATE users SET plan = 'forever', plan_expires_at = NULL "
        "WHERE id = ? AND is_admin = 0 AND plan <> 'forever'",
        (user_id,),
    )
    return bool(cur.rowcount)


def maybe_grant(conn, user_id: int) -> bool:
    if eligible(conn, user_id):
        return grant_forever(conn, user_id)
    return False


def record_share_visit(conn, user_id: int, visitor_token: str) -> bool:
    """记录一次独立访客；同一个访客重复打开不重复计数。返回是否新增。"""
    cur = conn.execute(
        "INSERT OR IGNORE INTO share_visits (user_id, visitor_token, created_at) "
        "SELECT id, ?, ? FROM users WHERE id = ? AND is_admin = 0",
        (visitor_token, now_iso(), user_id),
    )
    if cur.rowcount:
        maybe_grant(conn, user_id)
        return True
    return False


def convert_to_normal(conn, user_id: int) -> bool:
    """测试服 → 普通用户：从现在开始 3 天试用；已达标则直接永久免费。"""
    cur = conn.execute(
        "UPDATE users SET plan = 'trial', plan_expires_at = ? "
        "WHERE id = ? AND is_admin = 0 AND plan = 'test'",
        (add_days_iso(trial_days()), user_id),
    )
    if not cur.rowcount:
        return False
    maybe_grant(conn, user_id)
    return True


def status(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute(
            "SELECT plan, plan_expires_at, is_admin, referral_code FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return {}
        fb = feedback_count(conn, user_id)
        shares = share_count(conn, user_id)
    g = settings()
    plan = row["plan"]
    admin = bool(row["is_admin"])
    code = None if admin else row["referral_code"]
    public_base = (g.get("public_base_url") or "").strip().rstrip("/")
    return {
        "plan": plan,
        "plan_expires_at": row["plan_expires_at"],
        "is_active": is_active_row(row),
        "is_admin": admin,
        "is_test": not admin and plan == "test",
        "is_forever": not admin and plan == "forever",
        "trial_days": trial_days(),
        "feedback_required": int(g.get("feedback_required", 3) or 3),
        "share_required": int(g.get("share_required", 3) or 3),
        "feedback_accepted": fb,
        "share_visits": shares,
        "share_url_configured": bool((g.get("share_url") or "").strip()),
        "share_code": code,
        "share_link": (public_base + "/s/" + code) if code else None,
        "public_base_url": public_base,
    }
