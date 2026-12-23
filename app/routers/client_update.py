"""远端公告和版本信息：小主机只存轻量 JSON，本地版启动时检查。"""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import platform as platform_module
from ..db import connect
from ..deps import admin_user
from ..utils import now_iso

router = APIRouter(prefix="/api/client", tags=["client"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

DEFAULT_ANNOUNCEMENT = {"id": "", "title": "", "body": "", "active": False}
DEFAULT_UPDATE = {
    "version": "1.0.2",
    "download_url": "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.0.2-local/GaoshuAI-Windows-Local-1.0.2.zip",
    "notes": "高数 AI 学习包 Windows 本地版 v1.0.2",
    "mandatory": False,
}


class AnnouncementIn(BaseModel):
    id: str = Field(default="", max_length=100)
    title: str = Field(default="", max_length=160)
    body: str = Field(default="", max_length=4000)
    active: bool = False


class UpdateIn(BaseModel):
    version: str = Field(default="", max_length=40)
    download_url: str = Field(default="", max_length=800)
    notes: str = Field(default="", max_length=4000)
    mandatory: bool = False


class MessagesIn(BaseModel):
    announcement: AnnouncementIn = Field(default_factory=AnnouncementIn)
    update: UpdateIn = Field(default_factory=UpdateIn)


def _load(key: str, default: dict) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT value FROM site_settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return dict(default)
    try:
        value = json.loads(row["value"])
    except (TypeError, ValueError):
        return dict(default)
    out = dict(default)
    if isinstance(value, dict):
        out.update({k: v for k, v in value.items() if k in out})
    return out


def _save(key: str, value: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO site_settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, json.dumps(value, ensure_ascii=False), now_iso()),
        )
        conn.commit()


def _messages() -> dict:
    return {
        "ok": True,
        "announcement": _load("client_announcement", DEFAULT_ANNOUNCEMENT),
        "update": _load("client_update", DEFAULT_UPDATE),
        "server_time": now_iso(),
    }


@router.get("/update")
def check_update():
    if os.environ.get("GAOSHU_LOCAL_MODE") == "1":
        # 公告/更新仍由主站轻量接口提供；账号接口地址单独由 GAOSHU_PLATFORM_URL 控制。
        base_url = (os.environ.get("GAOSHU_UPDATE_URL") or "https://viberteach.com").rstrip("/")
        try:
            import httpx

            resp = httpx.get(base_url + "/api/client/update", timeout=6)
            if resp.status_code != 200:
                return {"ok": False, "error": "平台暂时不可用"}
            data = resp.json()
        except Exception:
            return {"ok": False, "error": "暂时无法连接平台"}
        # 主站更新清单目前只发布 Windows 安装器。Mac 第一版不消费 Windows 更新地址，
        # 保留公告、隐藏更新提示，避免把 macOS 用户引向 Windows 安装器。
        if platform_module.client_platform() == "macos-local":
            if isinstance(data, dict):
                data = dict(data)
                data["update"] = {
                    "version": platform_module.APP_VERSION,
                    "download_url": "",
                    "notes": "macOS 第一版暂不支持应用内自动更新",
                    "mandatory": False,
                }
        return data
    return _messages()


@admin_router.get("/client-messages")
def get_messages():
    return _messages()


def _safe_url(url: str) -> str:
    value = str(url or "").strip()
    if value.startswith("/") and not value.startswith("//"):
        return value
    if value.startswith("https://") or value.startswith("http://"):
        return value
    return ""


@admin_router.put("/client-messages")
def save_messages(payload: MessagesIn):
    announcement = payload.announcement.model_dump()
    update = payload.update.model_dump()
    announcement["id"] = announcement["id"].strip()[:100]
    announcement["title"] = announcement["title"].strip()[:160]
    announcement["body"] = announcement["body"].strip()[:4000]
    update["version"] = update["version"].strip()[:40]
    update["download_url"] = _safe_url(update["download_url"])[:800]
    update["notes"] = update["notes"].strip()[:4000]
    if not update["version"]:
        raise HTTPException(400, detail={"code": "bad_version", "message": "版本号不能为空"})
    _save("client_announcement", announcement)
    _save("client_update", update)
    return _messages()
