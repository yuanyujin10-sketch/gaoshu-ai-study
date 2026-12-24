"""Local UI-only hot-update status and control endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from .. import ui_update

router = APIRouter(prefix="/api/client/ui", tags=["client-ui"])


@router.get("/current")
def ui_current():
    return ui_update.current_status()


@router.get("/status")
def ui_status():
    return ui_update.status()


@router.post("/update")
def ui_update_now():
    return ui_update.update()


@router.post("/rollback")
def ui_rollback():
    return ui_update.rollback()
