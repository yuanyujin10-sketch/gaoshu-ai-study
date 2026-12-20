"""公开介绍文章的管理接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import site
from ..deps import admin_user

router = APIRouter(prefix="/api", tags=["site"])


class IntroIn(BaseModel):
    title: str = ""
    subtitle: str = ""
    cover: str = ""
    body: str = ""
    cta_text: str = ""
    cta_url: str = "/"
    download_text: str = ""
    download_url: str = ""
    contact: str = ""
    share_desc: str = ""


@router.get("/admin/intro")
def admin_get_intro(user: dict = Depends(admin_user)):
    return site.get_intro()


@router.put("/admin/intro")
def admin_save_intro(payload: IntroIn, user: dict = Depends(admin_user)):
    return site.save_intro(payload.model_dump())
