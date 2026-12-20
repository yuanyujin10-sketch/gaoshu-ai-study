"""使用前门槛：转发 + 简单问卷。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import growth
from ..db import connect
from ..deps import current_user

router = APIRouter(prefix="/api/access", tags=["access"])


class SurveyIn(BaseModel):
    answers: dict


@router.get("/status")
def status(user: dict = Depends(current_user)):
    return growth.gate_status(user["id"])


@router.post("/survey")
def survey(payload: SurveyIn, user: dict = Depends(current_user)):
    with connect() as conn:
        try:
            growth.complete_survey(conn, user["id"], payload.answers)
        except ValueError as e:
            raise HTTPException(400, detail={"code": "bad_survey", "message": str(e)}) from e
        conn.commit()
    return growth.gate_status(user["id"])
