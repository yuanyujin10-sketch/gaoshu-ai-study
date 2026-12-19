"""公开分享链接：/s/{邀请码} 记录独立访客并跳到问卷/产品介绍。"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import growth
from ..config import load_pricing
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
    if not share_url:
        return HTMLResponse(
            "<html><body style=\"font-family:sans-serif;padding:48px\">"
            "<h2>链接正在准备中</h2><p>管理员还没有配置问卷/产品介绍链接，请稍后再试。</p>"
            "</body></html>",
            status_code=503,
        )
    visitor = request.cookies.get(VISITOR_COOKIE)
    is_new_cookie = not visitor
    if not visitor:
        visitor = secrets.token_urlsafe(16)
    if not row["is_admin"]:
        with connect() as conn:
            growth.record_share_visit(conn, row["id"], visitor)
            conn.commit()
    response = RedirectResponse(share_url, status_code=302)
    if is_new_cookie:
        response.set_cookie(
            VISITOR_COOKIE,
            visitor,
            max_age=_COOKIE_AGE,
            httponly=True,
            samesite="lax",
        )
    return response
