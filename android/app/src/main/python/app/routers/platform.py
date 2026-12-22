"""本地版账号握手：只代理主机账号服务，不在本地保存密码。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import platform

router = APIRouter(prefix="/api/platform", tags=["platform"])


class LoginIn(BaseModel):
    username: str
    password: str
    device_id: str
    device_name: str | None = None
    force: bool = False


class RegisterIn(BaseModel):
    username: str
    password: str
    email: str | None = None
    recovery_question: str | None = None
    recovery_answer: str | None = None
    device_id: str
    device_name: str | None = None


def _raise(err: platform.PlatformError) -> None:
    raise HTTPException(status_code=err.status, detail={"code": err.code, "message": err.message})


def _finish_auth(server_user: dict) -> dict:
    svc = platform.service()
    token, user = svc.start_local_session(server_user)
    access = svc.access_status()
    svc.report("ready" if access.get("gate_done") else "survey_pending")
    return {"token": token, "user": user, "platform_user": server_user, "access": access}


@router.get("/build")
def platform_build():
    return {"name": "gaoshu-ai-study", "version": platform.APP_VERSION, "platform": platform.PLATFORM_NAME}


@router.get("/session")
def platform_session():
    platform.trigger_account_sync()
    svc = platform.service()
    try:
        svc.health()
    except platform.PlatformError as exc:
        platform.clear_local_sessions()
        return {"local_mode": True, "server_available": False, "authenticated": False, "message": exc.message}
    try:
        server_user = svc.me()
    except platform.PlatformError as exc:
        if exc.status in (401, 403):
            platform.clear_local_sessions()
            return {
                "local_mode": True,
                "server_available": True,
                "authenticated": False,
                "message": exc.message,
            }
        platform.clear_local_sessions()
        return {"local_mode": True, "server_available": False, "authenticated": False, "message": exc.message}
    if not server_user:
        platform.clear_local_sessions()
        return {"local_mode": True, "server_available": True, "authenticated": False}
    try:
        token, local_user = svc.start_local_session(server_user)
        access = svc.access_status()
        svc.report("ready" if access.get("gate_done") else "survey_pending")
    except platform.PlatformError as exc:
        platform.clear_local_sessions()
        return {"local_mode": True, "server_available": False, "authenticated": False, "message": exc.message}
    return {
        "local_mode": True,
        "server_available": True,
        "authenticated": True,
        "token": token,
        "user": local_user,
        "platform_user": server_user,
        "access": access,
    }


@router.post("/login")
def platform_login(payload: LoginIn):
    svc = platform.service()
    try:
        server_user = svc.login(payload.dict())
        return _finish_auth(server_user)
    except platform.PlatformError as exc:
        _raise(exc)


@router.post("/logout")
def platform_logout():
    svc = platform.service()
    svc.logout()
    platform.clear_local_sessions()
    return {"ok": True}


@router.post("/registration/start")
def registration_start():
    try:
        return platform.service().registration_start()
    except platform.PlatformError as exc:
        _raise(exc)


@router.get("/registration/status")
def registration_status():
    try:
        return platform.service().registration_status()
    except platform.PlatformError as exc:
        _raise(exc)


@router.post("/register")
def register(payload: RegisterIn):
    svc = platform.service()
    try:
        server_user = svc.register(payload.dict())
        return _finish_auth(server_user)
    except platform.PlatformError as exc:
        _raise(exc)


@router.get("/access")
def platform_access():
    try:
        return platform.service().access_status()
    except platform.PlatformError as exc:
        _raise(exc)


@router.post("/access/survey")
def platform_survey(payload: dict):
    try:
        return platform.service().submit_survey(payload.get("answers") or {})
    except platform.PlatformError as exc:
        _raise(exc)
