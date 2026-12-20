"""学习活动、AI 对话历史与学习报告接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import activity, llm
from ..deps import active_user, current_user

router = APIRouter(prefix="/api/activity", tags=["activity"])


class EventIn(BaseModel):
    kind: str = "action"
    action: str
    detail: str = ""
    page: str = ""
    meta: dict = {}


class ReportIn(BaseModel):
    days: int = 7


@router.post("/event")
def track_event(payload: EventIn, user: dict = Depends(current_user)):
    activity.log_event(
        user["id"],
        payload.kind or "action",
        payload.action,
        payload.detail,
        payload.page,
        payload.meta,
    )
    return {"ok": True}


@router.get("/events")
def events(limit: int = 100, days: int | None = None, kind: str = "", user: dict = Depends(current_user)):
    return {"items": activity.recent_events(user["id"], limit=limit, days=days, kind=kind)}


@router.get("/ai/latest")
def ai_latest(mode: str = "teacher", user: dict = Depends(current_user)):
    return activity.latest_ai(user["id"], mode)


@router.get("/ai/sessions")
def ai_sessions(mode: str = "teacher", limit: int = 30, user: dict = Depends(current_user)):
    return {"items": activity.ai_sessions(user["id"], mode, limit=limit)}


@router.get("/ai/history")
def ai_history(mode: str = "teacher", session_id: str = "", limit: int = 200, user: dict = Depends(current_user)):
    return {"items": activity.ai_history(user["id"], mode, session_id=session_id, limit=limit)}


@router.post("/report")
def report(payload: ReportIn, user: dict = Depends(active_user)):
    cfg = None
    try:
        cfg = llm.get_user_config(user["id"])
    except Exception:  # noqa: BLE001
        cfg = None
    days = max(1, min(365, int(payload.days or 7)))
    res = activity.build_report(user["id"], days=days, cfg=cfg)
    activity.log_event(user["id"], "report", "generate_learning_report", f"最近 {days} 天", "report")
    return res
