"""公开分享链接：/s/{邀请码} 记录独立访客并跳到问卷/产品介绍。"""
from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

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


@router.get("/share-form-preview", response_class=HTMLResponse)
def share_form_preview():
    """公开问卷格式预览（不接提交、不写库）。"""
    file = Path(__file__).resolve().parents[1] / "static" / "share-form-preview.html"
    return FileResponse(file, media_type="text/html; charset=utf-8")


@router.get("/intro", response_class=HTMLResponse)
def intro():
    return HTMLResponse(
        """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>高数 AI 学习包</title>
<style>
body{margin:0;font-family:"Segoe UI","Microsoft YaHei",sans-serif;background:#f4f6fb;color:#1b2333;line-height:1.7}
.wrap{max-width:720px;margin:0 auto;padding:44px 20px}.card{background:#fff;border:1px solid #e8ecf6;border-radius:18px;padding:28px;box-shadow:0 14px 40px rgba(30,45,90,.08)}
h1{font-size:26px;margin:0 0 10px}.sub{color:#68728a;margin-bottom:22px}.item{padding:10px 0;border-top:1px solid #eef1f8}.btn{display:inline-block;margin-top:20px;background:#3b5bfd;color:#fff;text-decoration:none;padding:11px 20px;border-radius:10px}
</style></head><body><div class="wrap"><div class="card">
<h1>高数 AI 学习包</h1><div class="sub">把高数复习做成一条能走完的路：看课、做题、计划、模拟卷、AI 答疑都在一个地方。</div>
<div class="item">📚 课本 / 速成课：按章节和小节查，配有原书页图和知识点。</div>
<div class="item">🗂️ 题库：教材例题、课后习题，也能上传自己的 PDF / 图片自动切题。</div>
<div class="item">🎯 复习计划：按考试日期和范围生成计划，报告里能直接跳转到对应题卡。</div>
<div class="item">📝 模拟卷：按考点范围和知识点卡权重抽题，生成可打印的模拟卷。</div>
<div class="item">🤖 AI 老师 / AI 客服：老师讲题，客服回答软件使用问题和接收反馈。</div>
<a class="btn" href="/">打开高数 AI 学习包 →</a>
<p class="sub" style="margin-top:22px">注册账号并完成分享与简单问卷后即可使用。</p>
</div></div></body></html>"""
    )
