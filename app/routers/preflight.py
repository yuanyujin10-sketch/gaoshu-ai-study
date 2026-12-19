"""应考首页一键自检接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import preflight
from ..deps import current_user

router = APIRouter(prefix="/api", tags=["preflight"])


class PreflightIn(BaseModel):
    deep: bool = False


@router.post("/preflight")
def run_preflight(payload: PreflightIn, user: dict = Depends(current_user)):
    return preflight.run_preflight(user, deep=payload.deep)
