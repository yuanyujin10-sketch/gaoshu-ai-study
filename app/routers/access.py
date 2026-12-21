"""使用前门槛：转发 + 简单问卷。"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import growth, platform
from ..db import connect
from ..deps import current_user

router = APIRouter(prefix="/api/access", tags=["access"])


class SurveyIn(BaseModel):
    answers: dict


def _raise(err: platform.PlatformError) -> None:
    raise HTTPException(status_code=err.status, detail={"code": err.code, "message": err.message})


@router.get("/status")
def status(user: dict = Depends(current_user)):
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        try:
            return platform.service().access_status()
        except platform.PlatformError as exc:
            _raise(exc)
    return growth.gate_status(user["id"])


@router.post("/survey")
def survey(payload: SurveyIn, user: dict = Depends(current_user)):
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        try:
            svc = platform.service()
            result = svc.submit_survey(payload.answers)
            if result.get("gate_done"):
                svc.report("ready")
            return result
        except platform.PlatformError as exc:
            _raise(exc)
    with connect() as conn:
        try:
            growth.complete_survey(conn, user["id"], payload.answers)
        except ValueError as e:
            raise HTTPException(400, detail={"code": "bad_survey", "message": str(e)}) from e
        conn.commit()
    return growth.gate_status(user["id"])
