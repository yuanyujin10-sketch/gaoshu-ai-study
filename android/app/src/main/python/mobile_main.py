"""Minimal Android Python/FastAPI spike for the Gaoshu mobile build."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

app = FastAPI(title="Gaoshu Android PoC")
_started = False


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>高数 Android 运行时验证</title></head>
<body style="font-family: sans-serif; padding: 24px">
<h1>Python 运行时启动成功</h1>
<p>FastAPI + Uvicorn 已在 Android 本机回环端口运行。</p>
<p>下一步将接入现有高数 AI 学习包后端与静态前端。</p>
</body></html>"""


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "python": "android", "platform": "android-poc"}


def start_server(port: int = 8765) -> None:
    global _started
    if _started:
        return
    _started = True
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(port),
        log_level="warning",
        access_log=False,
    )
