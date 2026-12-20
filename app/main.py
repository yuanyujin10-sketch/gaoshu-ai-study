"""应用入口：FastAPI + 静态前端。"""
from __future__ import annotations

import ipaddress
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler as default_http_exception_handler
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import bank, kb
from .config import STATIC_DIR
from .db import init_db
from .routers import (
    access, account, activity as activity_router, admin, auth, bank as bank_router,
    billing, custom_bank, directory, mock_exam, preflight, share, site as site_router,
    study, support, voice,
)

ADMIN_DIRECTORY_PREFIX = "/api/admin-directory"


def _is_admin_directory_path(path: str) -> bool:
    return path == ADMIN_DIRECTORY_PREFIX or path.startswith(ADMIN_DIRECTORY_PREFIX + "/")


def _is_loopback_host(host: str | None) -> bool:
    if not host or not isinstance(host, str):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def _admin_directory_transport_allowed(request: Request) -> bool:
    """仅接受 HTTPS（受信任 ASGI/TLS 终止），或直连对端为真实回环 IP 的 HTTP。"""
    scheme = request.url.scheme
    if scheme == "https":
        return True
    if scheme == "http":
        client = request.client
        return _is_loopback_host(client.host if client is not None else None)
    return False


class _AdminDirectoryLogFilter(logging.Filter):
    """访问日志只保留专用目录接口路径，避免把搜索关键词写入本地日志。"""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            target = args[2]
            path = target.split("?", 1)[0]
            if _is_admin_directory_path(path):
                record.args = (*args[:2], path, *args[3:])
        return True


logging.getLogger("uvicorn.access").addFilter(_AdminDirectoryLogFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    kb.ensure_kb()
    bank.ensure_bank()
    yield


app = FastAPI(title="高数 AI 学习包", version="1.0.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(access.router)
app.include_router(activity_router.router)
app.include_router(voice.router)
app.include_router(site_router.router)
app.include_router(account.router)
app.include_router(study.router)
app.include_router(mock_exam.router)
app.include_router(preflight.router)
app.include_router(custom_bank.router)
app.include_router(billing.router)
app.include_router(billing.feedback_router)
app.include_router(admin.router)
app.include_router(support.router)
app.include_router(support.admin_router)
app.include_router(bank_router.router)
app.include_router(share.router)
# 独立桌面管理工具专用只读目录：独立路由、独立会话，不复用 /api/admin 的网页管理员依赖。
app.include_router(directory.router)


@app.middleware("http")
async def _guard_admin_directory(request: Request, call_next):
    if _is_admin_directory_path(request.url.path):
        if not _admin_directory_transport_allowed(request):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": {
                        "code": "https_required",
                        "message": "该接口必须通过 HTTPS 访问（仅本机回环地址允许 HTTP）",
                    }
                },
                headers={"Cache-Control": "no-store"},
            )
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    return await call_next(request)


@app.exception_handler(StarletteHTTPException)
async def _safe_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if not _is_admin_directory_path(request.url.path):
        return await default_http_exception_handler(request, exc)
    detail = exc.detail
    if not (isinstance(detail, dict) and isinstance(detail.get("code"), str) and isinstance(detail.get("message"), str)):
        code, message = {
            404: ("not_found", "接口不存在"),
            405: ("method_not_allowed", "请求方法不允许"),
        }.get(exc.status_code, ("request_failed", "请求失败"))
        detail = {"code": code, "message": message}
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detail},
        headers=getattr(exc, "headers", None),
    )

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return {"message": "前端尚未构建，请查看 README"}
    return FileResponse(str(index_file))


@app.get("/api/health")
def health():
    return {"ok": True, "name": "gaoshu-ai-study"}
