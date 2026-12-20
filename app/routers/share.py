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
    """下载 Windows 桌面版；优先使用已上传的 zip。"""
    name = "高数AI学习包-Windows桌面版.zip"
    for directory in (BASE_DIR / "dist", DATA_DIR / "downloads"):
        path = directory / name
        if path.exists():
            return FileResponse(path, media_type="application/zip", filename=name)
    return HTMLResponse(
        '<!doctype html><meta charset="utf-8"><title>桌面版下载</title>'
        '<body style="font-family:Microsoft YaHei,sans-serif;padding:40px;line-height:1.8">'
        '<h1>Windows 桌面版安装包正在准备</h1>'
        '<p>当前还没有上传安装包。可以先用网页版；也可以加 QQ 群/联系管理员获取。</p>'
        '<p><a href="/">返回网页版</a></p></body>',
        status_code=404,
    )


@router.get("/share-form-preview", response_class=HTMLResponse)
def share_form_preview():
    """公开问卷格式预览（不接提交、不写库）。"""
    file = Path(__file__).resolve().parents[1] / "static" / "share-form-preview.html"
    return FileResponse(file, media_type="text/html; charset=utf-8")


@router.get("/intro", response_class=HTMLResponse)
def intro():
    return HTMLResponse(site.render_intro_page())
