"""注册后使用门槛：仅注册标记的新账号须填写简单问卷（分享 3 人在注册前完成）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import growth
from ..db import connect
from ..deps import current_user

router = APIRouter(prefix="/api/access", tags=["access"])


class SurveyIn(BaseModel):
    answers: dict


def _admin_not_allowed() -> HTTPException:
    return HTTPException(
        status_code=403,
        detail={"code": "admin_not_allowed", "message": "管理员账号无需填写使用前问卷"},
    )


@router.get("/status")
def status(user: dict = Depends(current_user)):
    return growth.gate_status(user["id"])


@router.post("/survey")
def survey(payload: SurveyIn, user: dict = Depends(current_user)):
    if growth.is_admin_role(user):
        raise _admin_not_allowed()
    with connect() as conn:
        try:
            growth.complete_survey(conn, user["id"], payload.answers)
        except growth.AdminActionNotAllowed as e:
            raise _admin_not_allowed() from e
        except ValueError as e:
            raise HTTPException(400, detail={"code": "bad_survey", "message": str(e)}) from e
        conn.commit()
    return growth.gate_status(user["id"])
