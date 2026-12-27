"""远端公告和版本信息：小主机只存轻量 JSON，本地版启动时检查。"""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db import connect
from ..deps import admin_user
from ..utils import now_iso

router = APIRouter(prefix="/api/client", tags=["client"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

DEFAULT_ANNOUNCEMENT = {"id": "", "title": "", "body": "", "active": False}
# 镜像按优先级排列：GitHub 第一，小主机第二。客户端没实现回退时继续用 download_url，
# 该字段保持不变以兼容旧客户端。
DEFAULT_UPDATE = {
    "version": "1.1.8.1",
    "download_url": "https://viberteach.com/download/windows",
    "notes": "高数 AI 学习包 Windows 本地版 v1.1.8.1：注册时密保问题（含答案）或 QQ 邮箱至少填一项；登录页可打开找回密码页（密保问题 / QQ 邮箱验证码）",
    "mandatory": False,
    "sha256": "931babef036187133d3db45de0c638c08d392b00700a185d620445ae83f298f3",
    "size": 456710585,
    "mirrors": [
        {
            "name": "github",
            "url": "https://github.com/yuanyujin10-sketch/gaoshu-ai-study/releases/download/v1.1.8.1-local/GaoshuAI-Setup-Offline-1.1.8.1.exe",
        },
        {
            "name": "viberteach",
            "url": "https://viberteach.com/downloads/GaoshuAI-Setup-Offline-1.1.8.1.exe",
        },
    ],
}


class AnnouncementIn(BaseModel):
    id: str = Field(default="", max_length=100)
    title: str = Field(default="", max_length=160)
    body: str = Field(default="", max_length=4000)
    active: bool = False


class MirrorIn(BaseModel):
    name: str = Field(default="", max_length=40)
    url: str = Field(default="", max_length=800)


class UpdateIn(BaseModel):
    version: str = Field(default="", max_length=40)
    download_url: str = Field(default="", max_length=800)
    notes: str = Field(default="", max_length=4000)
    mandatory: bool = False
    sha256: str | None = Field(default=None, max_length=64)
    size: int | None = Field(default=None, ge=0)
    mirrors: list[MirrorIn] | None = None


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
        platform = (os.environ.get("GAOSHU_UPDATE_URL") or "https://viberteach.com").rstrip("/")
        try:
            import httpx

            resp = httpx.get(platform + "/api/client/update", timeout=6)
            if resp.status_code != 200:
                return {"ok": False, "error": "平台暂时不可用"}
            return resp.json()
        except Exception:
            return {"ok": False, "error": "暂时无法连接平台"}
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
    current = _load("client_update", DEFAULT_UPDATE)
    # 旧的更新控制台只提交 version/download_url/notes/mandatory；没提交的镜像字段沿用已保存值，
    # 避免管理后台保存一次就把 mirrors/sha256/size 清空。
    for key in ("sha256", "size", "mirrors"):
        if key not in payload.update.model_fields_set:
            update[key] = current.get(key, DEFAULT_UPDATE.get(key))
    announcement["id"] = announcement["id"].strip()[:100]
    announcement["title"] = announcement["title"].strip()[:160]
    announcement["body"] = announcement["body"].strip()[:4000]
    update["version"] = update["version"].strip()[:40]
    update["download_url"] = _safe_url(update["download_url"])[:800]
    update["notes"] = update["notes"].strip()[:4000]
    update["sha256"] = "".join(
        ch for ch in str(update.get("sha256") or "").strip().lower() if ch in "0123456789abcdef"
    )[:64]
    try:
        update["size"] = max(0, int(update.get("size") or 0))
    except (TypeError, ValueError):
        update["size"] = 0
    mirrors = []
    for item in (update.get("mirrors") or [])[:5]:
        if isinstance(item, MirrorIn):
            item = item.model_dump()
        if not isinstance(item, dict):
            continue
        url = _safe_url(item.get("url", ""))
        if not url:
            continue
        name = str(item.get("name") or "").strip()[:40] or f"mirror{len(mirrors) + 1}"
        mirrors.append({"name": name, "url": url[:800]})
    update["mirrors"] = mirrors
    if not update["version"]:
        raise HTTPException(400, detail={"code": "bad_version", "message": "版本号不能为空"})
    _save("client_announcement", announcement)
    _save("client_update", update)
    return _messages()
