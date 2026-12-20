"""本体永久免费与注册后问卷门槛：历史账号全部豁免，不修改旧数据。"""
from __future__ import annotations

import json

from .config import load_pricing
from .db import connect
from .registration import SHARE_REQUIRED, gate_required, valid_public_base_url
from .utils import now_iso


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


def settings() -> dict:
    return load_pricing().get("growth") or {}


def access_gate_enabled() -> bool:
    """有效门槛恒开：忽略 GAOSHU_ACCESS_GATE 与历史本地开关。"""
    return True


def effective_access_gate() -> dict:
    return {"access_gate_enabled": access_gate_enabled(), "access_gate_source": "fixed"}


def gate_share_required() -> int:
    """固定分享 3 位独立访客。"""
    return SHARE_REQUIRED


def trial_days() -> int:
    """仅供旧管理员迁移提示读取；不再用于新账号或使用限制。"""
    try:
        return max(1, min(30, int(settings().get("trial_days", 3))))
    except (TypeError, ValueError):
        return 3


def initial_plan() -> tuple[str, str | None]:
    """新普通账号：本体永久免费（内部沿用 forever，无到期、无折扣）。"""
    return "forever", None


class AdminActionNotAllowed(PermissionError):
    """管理员专用的拒绝异常：管理员免做分享/问卷等门槛。"""


def is_admin_role(row) -> bool:
    """只有经审核的专用角色 is_admin=1 才是管理员；plan=admin 不提供任何放行。"""
    d = dict(row) if not isinstance(row, dict) else row
    return d.get("is_admin") == 1


def is_active_row(row) -> bool:
    """本体永久免费：历史套餐值仅作展示，不再限制使用。"""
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
    return clean


def gate_completed(user: dict) -> bool:
    """历史账号与管理员直接放行；仅注册标记账号须 share_visits>=3 且已填问卷。"""
    if is_admin_role(user):
        return True
    with connect() as conn:
        if not gate_required(conn, user["id"]):
            return True
        done_survey = survey_done(conn, user["id"])
        shares = share_count(conn, user["id"])
    return bool(done_survey and shares >= gate_share_required())


def gate_status(user_id: int) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return {}
        row_d = dict(row)
        is_admin = is_admin_role(row_d)
        if is_admin:
            # 管理员免做门槛：不暴露历史邀请链接或旧进度。
            shares = 0
            done_survey = False
            required = False
        else:
            shares = share_count(conn, user_id)
            done_survey = survey_done(conn, user_id)
            required = gate_required(conn, user_id)
    enabled = True
    need_share = gate_share_required()
    share_link = ""
    public_base = valid_public_base_url(settings().get("public_base_url"))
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
        done_survey = survey_done(conn, user_id)
        admin = is_admin_role(row)
        required = False if admin else gate_required(conn, user_id)
    g = settings()
    plan = row["plan"]
    if admin:
        shares = 0
        done_survey = False
    code = None if admin else row["referral_code"]
    public_base = valid_public_base_url(g.get("public_base_url"))
    need_share = gate_share_required()
    return {
        "plan": plan,
        "plan_expires_at": row["plan_expires_at"],
        "is_active": is_active_row(row),
        "is_admin": admin,
        "is_test": not admin and plan == "test",
        "is_forever": not admin and plan == "forever",
        "trial_days": trial_days(),
        "feedback_required": int(g.get("feedback_required", 3) or 3),
        "share_required": need_share,
        "feedback_accepted": fb,
        "share_visits": shares,
        "share_done": shares >= need_share,
        "survey_done": done_survey,
        "gate_required": required,
        "gate_done": (not required) or (done_survey and shares >= need_share),
        "gate_enabled": True,
        "share_url_configured": bool((g.get("share_url") or "").strip()),
        "share_code": code,
        "share_link": ((public_base + "/s/" + code) if public_base else ("/s/" + code)) if code else None,
        "public_base_url": public_base,
    }
