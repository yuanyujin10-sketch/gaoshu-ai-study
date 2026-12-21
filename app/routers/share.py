"""公开分享链接：/s/{邀请码} 记录独立访客并跳到问卷/产品介绍。"""
from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .. import growth, site
from ..config import BASE_DIR, DATA_DIR, load_pricing
from ..db import connect

router = APIRouter(tags=["share"])
VISITOR_COOKIE = "gs_share_visitor"
_COOKIE_AGE = 365 * 24 * 3600


@router.get("/s/{code}")
def share_redirect(code: str, request: Request):
    code = code.strip().upper()
    share_url = ((load_pricing().get("growth") or {}).get("share_url") or "").strip()
    with connect() as conn:
        row = conn.execute(
            "SELECT id, is_admin, plan FROM users WHERE referral_code = ?", (code,)
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_share", "message": "分享链接不存在"})
    target = share_url or "/intro"
    visitor = request.cookies.get(VISITOR_COOKIE)
    is_new_cookie = not visitor
    if not visitor:
        visitor = secrets.token_urlsafe(16)
    if not row["is_admin"]:
        with connect() as conn:
            growth.record_share_visit(conn, row["id"], visitor)
            conn.commit()
    response = RedirectResponse(target, status_code=302)
    if is_new_cookie:
        response.set_cookie(
            VISITOR_COOKIE,
            visitor,
            max_age=_COOKIE_AGE,
            httponly=True,
            samesite="lax",
        )
    return response


@router.get("/download/windows")
def download_windows():
    """旧的在线桌面版入口统一转到本地版 GitHub 发布页。"""
    return RedirectResponse(
        "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.0.0-local/GaoshuAI-Windows-Local-1.0.2.zip",
        status_code=302,
    )


@router.get("/share-form-preview", response_class=HTMLResponse)
def share_form_preview():
    """公开问卷格式预览（不接提交、不写库）。"""
    file = Path(__file__).resolve().parents[1] / "static" / "share-form-preview.html"
    return FileResponse(file, media_type="text/html; charset=utf-8")


@router.get("/intro", response_class=HTMLResponse)
def intro():
    return HTMLResponse(site.render_intro_page())


@router.get("/demo", response_class=HTMLResponse)
def demo():
    file = Path(__file__).resolve().parents[1] / "static" / "demo.html"
    return FileResponse(file, media_type="text/html; charset=utf-8")


@router.get("/console/messages", response_class=HTMLResponse)
def console_messages():
    file = Path(__file__).resolve().parents[1] / "static" / "console-messages.html"
    return FileResponse(file, media_type="text/html; charset=utf-8")
