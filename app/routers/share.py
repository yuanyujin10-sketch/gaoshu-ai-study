"""公开分享链接：/join/{码} 注册前分享计数；/s/{旧邀请码} 兼容记录访客（不再发奖励）。"""
from __future__ import annotations

import re
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .. import registration, site
from ..config import BASE_DIR, DATA_DIR, load_pricing
from ..db import connect
from ..utils import now_iso

router = APIRouter(tags=["share"])
VISITOR_COOKIE = "gs_share_visitor"
_COOKIE_AGE = 365 * 24 * 3600
_VISITOR_RE = re.compile(r"^[A-Za-z0-9._~-]{1,64}$")


def _landing_target() -> str:
    """既有安全学习落地页：校验通过的已配置 share_url，否则回退站内 /intro。"""
    return registration.valid_share_url((load_pricing().get("growth") or {}).get("share_url")) or "/intro"


def _visitor_token(request: Request) -> tuple[str, bool]:
    """读取访客 Cookie；超长或字符非法则忽略并重新生成，避免把任意客户端原文带入库。"""
    raw = request.cookies.get(VISITOR_COOKIE)
    if isinstance(raw, str) and _VISITOR_RE.fullmatch(raw):
        return raw, False
    return secrets.token_urlsafe(16), True


@router.get("/join/{code}")
def join_redirect(code: str, request: Request):
    """匿名注册分享链接：只按私有凭证/访客 Cookie 计数，不向持有链接者暴露进度。

    注册成功后原公开码仍静态 302 到落地页但不再计数；未知或过期且未消费的链接返回 404。
    """
    code = code.strip()
    token = request.cookies.get(registration.COOKIE_NAME)
    visitor, is_new_cookie = _visitor_token(request)
    registration.record_join_visit(code, token, visitor)
    response = RedirectResponse(_landing_target(), status_code=302)
    response.headers["Cache-Control"] = "no-store"
    if is_new_cookie:
        response.set_cookie(
            VISITOR_COOKIE,
            visitor,
            max_age=_COOKIE_AGE,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )
    return response


@router.get("/s/{code}")
def share_redirect(code: str, request: Request):
    code = code.strip().upper()
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE referral_code = ? AND is_admin = 0", (code,)
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_share", "message": "分享链接不存在"})
    visitor, is_new_cookie = _visitor_token(request)
    with connect() as conn:
        # 旧分享链接保持兼容，仅记录访客，不再触发授权/折扣等奖励。
        conn.execute(
            "INSERT OR IGNORE INTO share_visits (user_id, visitor_token, created_at) "
            "SELECT id, ?, ? FROM users WHERE id = ? AND is_admin = 0",
            (visitor, now_iso(), row["id"]),
        )
        conn.commit()
    response = RedirectResponse(_landing_target(), status_code=302)
    if is_new_cookie:
        response.set_cookie(
            VISITOR_COOKIE,
            visitor,
            max_age=_COOKIE_AGE,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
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
