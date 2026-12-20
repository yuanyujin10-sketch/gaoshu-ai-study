"""应用入口：FastAPI + 静态前端。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import bank, kb
from .config import STATIC_DIR
from .db import init_db
from .routers import access, account, activity as activity_router, admin, auth, bank as bank_router, billing, custom_bank, mock_exam, preflight, share, site as site_router, study, support, voice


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
