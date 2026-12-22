"""Android 本地账号与 8100 账号服务的同步客户端。

账号仍以本机为主，离线可用；联网时把本机账号镜像到 8100，供后台查看。
本机数据丢失后，登录失败时会尝试用云端账号验证并恢复本机账号。
"""
from __future__ import annotations

import os

import httpx

DEFAULT_BASE = "https://viberteach.com/account-api"


def _base() -> str:
    return (os.environ.get("GAOSHU_ANDROID_CLOUD_URL") or DEFAULT_BASE).rstrip("/")


def _token() -> str:
    try:
        from java import jclass  # type: ignore

        value = jclass("com.viberteach.gaoshu.BuildConfig").ANDROID_SYNC_TOKEN
        if value:
            return str(value)
    except Exception:
        pass
    return (os.environ.get("GAOSHU_ANDROID_SYNC_TOKEN") or "").strip()


def enabled() -> bool:
    return bool(_token())


def _headers() -> dict:
    return {
        "X-Gaoshu-Android-Token": _token(),
        "Content-Type": "application/json",
        "User-Agent": "gaoshu-android/0.10",
    }


def _payload(row) -> dict:
    return {
        "username": row["username"],
        "password_hash": row["password_hash"],
        "email": row["email"] or "",
        "recovery_question": row["recovery_question"] or "",
        "recovery_answer_hash": row["recovery_answer_hash"] or "",
        "created_at": row["created_at"],
    }


def push_account(row, timeout: float = 8.0) -> bool:
    if not enabled():
        return False
    try:
        r = httpx.post(
            _base() + "/api/android/accounts",
            headers=_headers(),
            json=_payload(row),
            timeout=timeout,
        )
        return r.status_code in (200, 201, 409)
    except httpx.HTTPError:
        return False


def push_accounts(rows, timeout: float = 15.0) -> bool:
    if not enabled() or not rows:
        return False
    accounts = [_payload(row) for row in rows]
    try:
        r = httpx.post(
            _base() + "/api/android/accounts/bulk",
            headers=_headers(),
            json={"accounts": accounts},
            timeout=timeout,
        )
        return r.status_code in (200, 201)
    except httpx.HTTPError:
        return False


def verify_account(username: str, password: str, timeout: float = 12.0) -> dict | None:
    if not enabled():
        return None
    try:
        r = httpx.post(
            _base() + "/api/android/accounts/verify",
            headers=_headers(),
            json={"username": username, "password": password},
            timeout=timeout,
        )
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    try:
        data = r.json()
        user = data.get("user") if isinstance(data, dict) else None
        return user if isinstance(user, dict) else None
    except ValueError:
        return None
