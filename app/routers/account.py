"""账号设置：API Key 管理、服务商预设、设备信息。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import llm
from ..config import PROVIDER_PRESETS
from ..db import connect
from ..deps import current_user, public_user
from ..security import decrypt_secret, encrypt_secret, mask_key
from ..utils import now_iso

router = APIRouter(prefix="/api/account", tags=["account"])


class KeyIn(BaseModel):
    provider: str = "dsh"
    base_url: str | None = None
    model: str | None = None
    vision_model: str | None = None
    api_key: str | None = None


def _key_info(row) -> dict | None:
    if not row:
        return None
    key = decrypt_secret(row["key_cipher"]) or ""
    return {
        "provider": row["provider"],
        "base_url": row["base_url"],
        "model": row["model"],
        "vision_model": row["vision_model"] or "",
        "key_masked": mask_key(key),
        "has_key": bool(key),
    }


def _resolve_cfg(payload: KeyIn, existing_row) -> dict:
    provider = (payload.provider or "dsh").strip()
    if provider not in PROVIDER_PRESETS:
        raise HTTPException(400, detail={"code": "bad_provider", "message": "不支持的服务商"})
    preset = PROVIDER_PRESETS[provider]
    key = (payload.api_key or "").strip()
    if not key and existing_row:
        key = decrypt_secret(existing_row["key_cipher"]) or ""
    if not key:
        raise HTTPException(400, detail={"code": "missing_key", "message": "请填写 API Key"})

    base_url = (payload.base_url or "").strip()
    if not base_url:
        base_url = preset.get("base_url") or (existing_row["base_url"] if existing_row else "")
    if not base_url.startswith(("http://", "https://")):
        raise HTTPException(400, detail={"code": "bad_base_url", "message": "API 地址需以 http:// 或 https:// 开头"})

    model = (payload.model or "").strip()
    if not model:
        model = preset.get("model") or (existing_row["model"] if existing_row else "")
    if not model:
        raise HTTPException(400, detail={"code": "bad_model", "message": "请填写模型名称"})

    if payload.vision_model is not None and payload.vision_model.strip():
        vision_model = payload.vision_model.strip()
    else:
        vision_model = preset.get("vision_model") or (
            (existing_row["vision_model"] or "") if existing_row else ""
        )
    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "vision_model": vision_model,
        "key": key,
    }


@router.get("")
def account(user: dict = Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
    return {
        "user": public_user(user),
        "api_key": _key_info(row),
        "active_device": {
            "device_id": user.get("session_device_id"),
            "device_name": user.get("session_device_name"),
        },
    }


@router.get("/providers")
def providers():
    return {
        "providers": [
            {"id": pid, **{k: v for k, v in preset.items()}}
            for pid, preset in PROVIDER_PRESETS.items()
        ]
    }


@router.put("/key")
def save_key(payload: KeyIn, user: dict = Depends(current_user)):
    with connect() as conn:
        existing = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
        cfg = _resolve_cfg(payload, existing)
        cipher = encrypt_secret(cfg["key"])
        conn.execute(
            "INSERT INTO api_keys (user_id, provider, base_url, model, vision_model, key_cipher, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, base_url=excluded.base_url, "
            "model=excluded.model, vision_model=excluded.vision_model, key_cipher=excluded.key_cipher, "
            "updated_at=excluded.updated_at",
            (
                user["id"],
                cfg["provider"],
                cfg["base_url"],
                cfg["model"],
                cfg["vision_model"],
                cipher,
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
        info = _key_info(row)
    return {"ok": True, "api_key": info, "message": "API Key 已保存（加密存储，仅用于代你调用 AI 服务）"}


@router.post("/key/validate")
def validate_key(payload: KeyIn, user: dict = Depends(current_user)):
    with connect() as conn:
        existing = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
        cfg = _resolve_cfg(payload, existing)
    ok, message = llm.validate_config(cfg)
    return {"ok": ok, "message": message}


@router.delete("/key")
def delete_key(user: dict = Depends(current_user)):
    with connect() as conn:
        conn.execute("DELETE FROM api_keys WHERE user_id = ?", (user["id"],))
        conn.commit()
    return {"ok": True, "message": "API Key 已删除"}


# ------------------------------------------------------------ 前置「一键配置助手」导入
def _read_local_setup() -> dict | None:
    try:
        import json

        from ..config import LOCAL_SETUP_PATH

        if not LOCAL_SETUP_PATH.exists():
            return None
        data = json.loads(LOCAL_SETUP_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


@router.get("/local-setup")
def local_setup_info(user: dict = Depends(current_user)):
    data = _read_local_setup()
    if not data or not data.get("api_key"):
        return {"found": False}
    return {
        "found": True,
        "provider": data.get("provider", "dsh"),
        "base_url": data.get("base_url", ""),
        "model": data.get("model", ""),
        "vision_model": data.get("vision_model", ""),
        "has_key": True,
    }


@router.post("/key/import-local")
def import_local_setup(user: dict = Depends(current_user)):
    from ..config import LOCAL_SETUP_PATH

    data = _read_local_setup()
    if not data or not data.get("api_key"):
        raise HTTPException(404, detail={"code": "no_local_setup", "message": "没有找到本机助手的配置，请先运行「一键配置API.cmd」"})
    payload = KeyIn(
        provider=data.get("provider") or "dsh",
        base_url=data.get("base_url") or "",
        model=data.get("model") or "",
        vision_model=data.get("vision_model") or "",
        api_key=data.get("api_key") or "",
    )
    with connect() as conn:
        existing = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
        cfg = _resolve_cfg(payload, existing)
        conn.execute(
            "INSERT INTO api_keys (user_id, provider, base_url, model, vision_model, key_cipher, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, base_url=excluded.base_url, "
            "model=excluded.model, vision_model=excluded.vision_model, key_cipher=excluded.key_cipher, "
            "updated_at=excluded.updated_at",
            (
                user["id"],
                cfg["provider"],
                cfg["base_url"],
                cfg["model"],
                cfg["vision_model"],
                encrypt_secret(cfg["key"]),
                now_iso(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user["id"],)).fetchone()
    try:
        LOCAL_SETUP_PATH.unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True, "api_key": _key_info(row), "message": "已导入本机助手保存的 API Key"}
