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


def access_gate_source() -> str:
    """当前门槛开关的实际来源：环境变量优先于页面保存的配置。"""
    return "env" if os.environ.get("GAOSHU_ACCESS_GATE") is not None else "settings"


def effective_access_gate() -> dict:
    return {
        "access_gate_enabled": access_gate_enabled(),
        "access_gate_source": access_gate_source(),
    }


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
    """新账号身份：测试服（默认）或直接开 3 天试用。"""
    if settings().get("new_user_plan", "test") == "test":
        return "test", None
    return "trial", add_days_iso(trial_days())


class AdminActionNotAllowed(PermissionError):
    """管理员专用的拒绝异常：管理员不参与普通用户的分享/问卷等增值任务。"""


def is_admin_role(row) -> bool:
    """只有经审核的专用角色 is_admin=1 才是管理员；plan=admin 不提供任何放行。"""
    d = dict(row) if not isinstance(row, dict) else row
    return d.get("is_admin") == 1


def is_active_row(row) -> bool:
    d = dict(row) if not isinstance(row, dict) else row
    if is_admin_role(d) or d.get("plan") in ("test", "forever"):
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
    """校验并保存简单问卷；管理员不可提交，用户答完不可用空值绕过。"""
    row = conn.execute("SELECT is_admin FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row or row["is_admin"] != 0:
        raise AdminActionNotAllowed("管理员账号无需填写使用前问卷")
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


def gate_completed(user: dict) -> bool:
    if not access_gate_enabled() or is_admin_role(user):
        return True
    with connect() as conn:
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
    is_admin = is_admin_role(row_d)
    if is_admin:
        # 管理员免做分享与问卷：不暴露历史邀请链接或旧进度。
        shares = 0
        done_survey = False
    required = enabled and not is_admin
    need_share = gate_share_required()
    share_link = ""
    public_base = (settings().get("public_base_url") or "").strip().rstrip("/")
    code = "" if is_admin else (row_d.get("referral_code") or "")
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
            "SELECT id, plan, plan_expires_at, is_admin, referral_code FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return {}
        fb = feedback_count(conn, user_id)
        shares = share_count(conn, user_id)
    g = settings()
    plan = row["plan"]
    admin = is_admin_role(row)
    if admin:
        shares = 0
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
        "share_required": gate_share_required(),
        "feedback_accepted": fb,
        "share_visits": shares,
        "share_url_configured": bool((g.get("share_url") or "").strip()),
        "share_code": code,
        "share_link": ((public_base + "/s/" + code) if public_base else ("/s/" + code)) if code else None,
        "public_base_url": public_base,
    }
