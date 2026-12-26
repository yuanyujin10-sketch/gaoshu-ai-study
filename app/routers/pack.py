"""Local textbook pack status / update endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from .. import pack_update

router = APIRouter(prefix="/api/pack", tags=["pack"])


@router.get("/status")
def pack_status():
    try:
        return pack_update.status()
    except ValueError as exc:
        if "no textbook pack" not in str(exc):
            raise
        # 服务端还没有发布独立教材包时，仍保持“使用内置内容”的可说明状态。
        return {
            "ok": True,
            "no_pack": True,
            "pack_id": "",
            "remote_version": "",
            "installed_version": "",
            "checked_files": 0,
            "changed_files": 0,
            "download_bytes": 0,
            "up_to_date": True,
            "active_pack": "",
            "message": "服务端尚未发布独立教材包，当前使用内置内容",
        }


@router.post("/update")
def pack_update_now():
    return pack_update.update()
