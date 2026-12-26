"""应用入口：FastAPI + 静态前端。"""
from __future__ import annotations

import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import bank, kb, ui_update
from .config import STATIC_DIR
from .db import connect, init_db
from .routers import access, account, activity as activity_router, admin, auth, bank as bank_router, billing, client_feedback, client_ui, client_update, custom_bank, mock_exam, pack, platform, preflight, share, site as site_router, study, support, voice


class _OverlayStaticFiles(StaticFiles):
    """Serve the active UI overlay first, then the packaged static files."""

    def lookup_path(self, path: str):
        if path.startswith(("/", "\\")):
            return "", None
        for root in ui_update.static_roots():
            directory = str(root)
            joined_path = os.path.join(directory, path)
            if self.follow_symlink:
                full_path = os.path.abspath(joined_path)
                base = os.path.abspath(directory)
            else:
                full_path = os.path.realpath(joined_path)
                base = os.path.realpath(directory)
            if os.path.commonpath([full_path, base]) != base:
                continue
            try:
                return full_path, os.stat(full_path)
            except (FileNotFoundError, NotADirectoryError):
                continue
        return "", None


def _start_parent_watchdog() -> None:
    """macOS 桌面外壳带上父进程 PID；外壳被强杀后后端也要退出，避免端口/进程残留。"""
    raw = (os.environ.get("GAOSHU_PARENT_PID") or "").strip()
    if not raw:
        return
    try:
        expected = int(raw)
    except ValueError:
        return
    if expected <= 0:
        return

    def watch() -> None:
        while True:
            if os.getppid() != expected:
                os._exit(0)
            time.sleep(1.0)

    threading.Thread(target=watch, daemon=True, name="gaoshu-parent-watchdog").start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _start_parent_watchdog()
    init_db()
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        # 本地版自动进入的只能是普通本地用户，绝不能让旧版本遗留管理员权限。
        with connect() as conn:
            # 本地学生端不保留任何本地管理员；管理员只在主机侧独立工具中。
            conn.execute("UPDATE users SET is_admin = 0, plan = 'forever'")
            # 旧的本地会话不能继续访问受保护内容；新会话必须由平台握手创建。
            conn.execute("DELETE FROM sessions")
            conn.commit()
    kb.ensure_kb()
    bank.ensure_bank()
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        ui_update.start_auto_update()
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
app.include_router(platform.router)
app.include_router(client_feedback.router)
app.include_router(client_ui.router)
app.include_router(client_update.router)
app.include_router(client_update.admin_router)
app.include_router(bank_router.router)
app.include_router(pack.router)
app.include_router(share.router)

if STATIC_DIR.exists():
    app.mount("/static", _OverlayStaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index():
    index_file = ui_update.find_static_file("index.html")
    if index_file is None:
        return {"message": "前端尚未构建，请查看 README"}
    return FileResponse(str(index_file))


@app.get("/api/health")
def health():
    return {"ok": True, "name": "gaoshu-ai-study"}
