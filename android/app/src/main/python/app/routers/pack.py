"""Local textbook pack status / update endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from .. import pack_update

router = APIRouter(prefix="/api/pack", tags=["pack"])


@router.get("/status")
def pack_status():
    return pack_update.status()


@router.post("/update")
def pack_update_now():
    return pack_update.update()
