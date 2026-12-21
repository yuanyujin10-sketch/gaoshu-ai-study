"""试用/测试服/永久免费规则：测试服、3 天试用、反馈/分享解锁，以及使用前分享+问卷门槛。"""
from __future__ import annotations

import json
import os

from .config import load_pricing
from .db import connect
from .utils import add_days_iso, now, now_iso, parse_iso


SURVEY_QUESTIONS = [
    {
        "id": "source",
        "label": "你是从哪里知道这个软件的？",
        "type": "choice",
        "options": ["小红书", "视频平台", "朋友推荐", "其他"],
        "required": True,
    },
    {
        "id": "purpose",
        "label": "你主要用它准备什么？",
        "type": "choice",
        "options": ["期末", "考研", "专升本", "其他"],
        "required": True,
    },
    {
        "id": "usage_mode",
        "label": "你是期末临时抱佛脚，还是用于长期高数学习？",
        "type": "choice",
        "options": ["期末临时抱佛脚", "长期高数学习", "两者都有"],
        "required": True,
    },
    {
        "id": "improve",
        "label": "希望它会有什么功能",
        "type": "text",
        "placeholder": "选填，一句话就行",
        "required": False,
    },
]


def access_gate_enabled() -> bool:
    env = os.environ.get("GAOSHU_ACCESS_GATE")
    if env is not None:
        return env.strip().lower() in ("1", "true", "yes", "on")
    return bool(settings().get("access_gate_enabled", True))


def gate_share_required() -> int:
    try:
        n = int(settings().get("share_required", 3) or 3)
    except (TypeError, ValueError):
        n = 3
    return max(3, min(5, n))


def settings() -> dict:
    return load_pricing().get("growth") or {}


def trial_days() -> int:
    try:
        return max(1, min(30, int(settings().get("trial_days", 3))))
    except (TypeError, ValueError):
        return 3


def initial_plan() -> tuple[str, str | None]:
    """软件已改为免费：新账号直接是永久免费，不再进入试用。"""
    return "forever", None


def is_active_row(row) -> bool:
    """软件已改为免费：不再按试用/套餐锁定。"""
    return True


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
    g = settings()
    need_fb = max(1, int(g.get("feedback_required", 3) or 3))
    need_share = gate_share_required()
    return feedback_count(conn, user_id) >= need_fb or share_count(conn, user_id) >= need_share


def survey_done(conn, user_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM questionnaire_responses WHERE user_id = ?", (user_id,)
    ).fetchone()
    return bool(row)


def survey_questions() -> list[dict]:
    return [dict(q) for q in SURVEY_QUESTIONS]


def complete_survey(conn, user_id: int, answers: dict) -> dict:
    """校验并保存简单问卷；用户答完不可用空值绕过。"""
    if not isinstance(answers, dict):
        raise ValueError("问卷答案格式不正确")
    clean: dict[str, str] = {}
    for q in SURVEY_QUESTIONS:
        raw = answers.get(q["id"])
        value = str(raw or "").strip()
        if q.get("required") and not value:
            raise ValueError(f"请回答：{q['label']}")
        if q["type"] == "choice":
            if value and value not in q["options"]:
                raise ValueError(f"「{q['label']}」的选项无效")
        if len(value) > 500:
            value = value[:500]
        clean[q["id"]] = value
    now_s = now_iso()
    conn.execute(
        "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET answers_json = excluded.answers_json, updated_at = excluded.updated_at",
        (user_id, json.dumps(clean, ensure_ascii=False), now_s, now_s),
    )
    maybe_grant(conn, user_id)
    return clean


def set_platform_access_done(conn, local_user_id: int, done: bool) -> None:
    """记录本机映射账号在主机账号服务上的使用前门槛状态。"""
    conn.execute(
        "UPDATE platform_accounts SET access_done = ? WHERE local_user_id = ?",
        (1 if done else 0, local_user_id),
    )


def gate_completed(user: dict) -> bool:
    if not access_gate_enabled() or user.get("is_admin"):
        return True
    with connect() as conn:
        # Windows 本地版的门槛由主机账号服务裁决；本机只缓存结果，避免本地
        # share_visits/questionnaire 与主机不一致导致“主机已完成但本机仍拦截”。
        if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
            mapped = conn.execute(
                "SELECT access_done FROM platform_accounts WHERE local_user_id = ?", (user["id"],)
            ).fetchone()
            if mapped is not None:
                return bool(mapped["access_done"])
        done_survey = survey_done(conn, user["id"])
        shares = share_count(conn, user["id"])
    return bool(done_survey and shares >= gate_share_required())


def gate_status(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return {}
        shares = share_count(conn, user_id)
        done_survey = survey_done(conn, user_id)
    row_d = dict(row)
    enabled = access_gate_enabled()
    is_admin = bool(row_d.get("is_admin"))
    required = enabled and not is_admin
    need_share = gate_share_required()
    share_link = ""
    public_base = (settings().get("public_base_url") or "").strip().rstrip("/")
    code = row_d.get("referral_code") or ""
    if code:
        share_link = (public_base + "/s/" + code) if public_base else ("/s/" + code)
    return {
        "gate_required": required,
        "gate_done": (not required) or (done_survey and shares >= need_share),
        "gate_enabled": enabled,
        "is_admin": is_admin,
        "share_required": need_share,
        "share_visits": shares,
        "share_done": shares >= need_share,
        "survey_done": done_survey,
        "survey_questions": survey_questions(),
        "share_url_configured": bool((settings().get("share_url") or "").strip()),
        "share_link": share_link,
        "public_base_url": public_base,
    }


def grant_forever(conn, user_id: int) -> bool:
    row = conn.execute("SELECT plan, is_admin FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return False
    if row["is_admin"] or row["plan"] == "forever":
        return False
    conn.execute(
        "UPDATE users SET plan = 'forever', plan_expires_at = NULL WHERE id = ?", (user_id,)
    )
    return True


def maybe_grant(conn, user_id: int) -> bool:
    if eligible(conn, user_id):
        return grant_forever(conn, user_id)
    return False


def record_share_visit(conn, user_id: int, visitor_token: str) -> bool:
    """记录一次独立访客；同一个访客重复打开不重复计数。返回是否新增。"""
    cur = conn.execute(
        "INSERT OR IGNORE INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
        (user_id, visitor_token, now_iso()),
    )
    if cur.rowcount:
        maybe_grant(conn, user_id)
        return True
    return False


def convert_to_normal(conn, user_id: int) -> bool:
    """测试服 → 普通用户：从现在开始 3 天试用；已达标则直接永久免费。"""
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row or row["is_admin"] or row["plan"] != "test":
        return False
    conn.execute(
        "UPDATE users SET plan = 'trial', plan_expires_at = ? WHERE id = ?",
        (add_days_iso(trial_days()), user_id),
    )
    maybe_grant(conn, user_id)
    return True


def status(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return {}
        fb = feedback_count(conn, user_id)
        shares = share_count(conn, user_id)
    g = settings()
    plan = row["plan"]
    code = row["referral_code"]
    public_base = (g.get("public_base_url") or "").strip().rstrip("/")
    return {
        "plan": plan,
        "plan_expires_at": row["plan_expires_at"],
        "is_active": is_active_row(row),
        "is_admin": bool(row["is_admin"]),
        "is_test": plan == "test",
        "is_forever": plan == "forever",
        "trial_days": trial_days(),
        "feedback_required": int(g.get("feedback_required", 3) or 3),
        "share_required": gate_share_required(),
        "feedback_accepted": fb,
        "share_visits": shares,
        "share_url_configured": bool((g.get("share_url") or "").strip()),
        "share_code": code,
        "share_link": (public_base + "/s/" + code) if public_base else ("/s/" + code),
        "public_base_url": public_base,
    }
