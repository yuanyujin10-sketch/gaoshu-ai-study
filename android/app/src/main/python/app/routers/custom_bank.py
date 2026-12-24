"""自定义题库接口：上传 PDF/图片，AI/OCR 智能切题并打标签。"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import config, custom_bank, llm
from ..deps import active_user


class ScanPoint(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class ScanBox(BaseModel):
    x0: float = Field(default=0.0, ge=0.0, le=1.0)
    y0: float = Field(default=0.0, ge=0.0, le=1.0)
    x1: float = Field(default=1.0, ge=0.0, le=1.0)
    y1: float = Field(default=1.0, ge=0.0, le=1.0)
    quad: list[ScanPoint] | None = None


class ScanRewarpIn(BaseModel):
    corners: list[ScanPoint] = Field(default_factory=list)
    rotation: int = 0
    use_ai: bool = False


class ScanCommitIn(BaseModel):
    token: str = Field(default="", max_length=80)
    boxes: list[ScanBox] = Field(default_factory=list)
    add_to_mistakes: bool = False
    folder_id: int | None = None
    use_ai: bool = False

router = APIRouter(prefix="/api/custom-bank", tags=["custom-bank"])


def _err(code: str, message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.get("/sources")
def sources(user: dict = Depends(active_user)):
    return {"items": custom_bank.list_sources(user["id"])}


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: dict = Depends(active_user)):
    filename = Path(file.filename or "上传题目.pdf").name
    ext = Path(filename).suffix.lower()
    if ext not in custom_bank.SUPPORTED_EXTS:
        raise _err("bad_type", "自定义题库目前支持 PDF、PNG、JPG、JPEG、WEBP、BMP；Word/PPT 请先另存为 PDF")
    data = await file.read()
    if not data:
        raise _err("empty_file", "文件是空的")
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise _err("too_large", f"文件超过 {config.MAX_UPLOAD_MB} MB 限制")
    source_id = custom_bank.create_source(user["id"], filename)
    cfg = None
    try:
        cfg = llm.get_user_config(user["id"])
    except Exception:  # noqa: BLE001
        cfg = None
    try:
        result = await run_in_threadpool(custom_bank.finish_upload, user["id"], source_id, filename, data, cfg)
    except custom_bank.CustomBankError as e:
        raise _err("slice_failed", str(e))
    except Exception as e:  # noqa: BLE001
        raise _err("process_failed", f"处理失败：{e}")
    rows = [s for s in custom_bank.list_sources(user["id"]) if s["id"] == source_id]
    return {"ok": True, "source": rows[0] if rows else {"id": source_id, "filename": filename, **result}, "cards": result.get("cards", 0)}


@router.post("/scan/prepare")
async def scan_prepare(
    file: UploadFile = File(...),
    use_ai: bool = Form(False),
    user: dict = Depends(active_user),
):
    filename = Path(file.filename or "扫描档.jpg").name
    data = await file.read()
    if not data:
        raise _err("empty_file", "扫描图片是空的")
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise _err("too_large", f"图片超过 {config.MAX_UPLOAD_MB} MB 限制")
    cfg = None
    if use_ai:
        try:
            cfg = llm.get_user_config(user["id"])
        except Exception:  # noqa: BLE001
            cfg = None
    try:
        result = await run_in_threadpool(custom_bank.prepare_scan, user["id"], filename, data, cfg)
    except custom_bank.CustomBankError as exc:
        raise _err("scan_failed", str(exc))
    except Exception as exc:  # noqa: BLE001
        raise _err("scan_failed", f"扫描处理失败：{exc}")
    return result


@router.get("/scan/{token}/page")
def scan_page(token: str, user: dict = Depends(active_user)):
    data, mime = custom_bank.scan_page_image(user["id"], token)
    if not data:
        raise _err("no_scan_page", "扫描档已过期或不存在", 404)
    return Response(content=data, media_type=mime or "image/jpeg", headers={"Cache-Control": "private, max-age=600"})


@router.get("/scan/{token}/original")
def scan_original(token: str, user: dict = Depends(active_user)):
    data, mime = custom_bank.scan_original_image(user["id"], token)
    if not data:
        raise _err("no_scan_original", "原始扫描照片已过期或不存在", 404)
    return Response(content=data, media_type=mime or "image/jpeg", headers={"Cache-Control": "private, max-age=600"})


@router.post("/scan/{token}/rewarp")
async def scan_rewarp(token: str, payload: ScanRewarpIn, user: dict = Depends(active_user)):
    if not payload.corners:
        raise _err("no_corners", "请先调整纸张四角")
    cfg = None
    if payload.use_ai:
        try:
            cfg = llm.get_user_config(user["id"])
        except Exception:  # noqa: BLE001
            cfg = None
    try:
        result = await run_in_threadpool(
            custom_bank.rewarp_scan,
            user["id"],
            token,
            [point.dict() for point in payload.corners],
            payload.rotation,
            cfg,
        )
    except custom_bank.CustomBankError as exc:
        raise _err("scan_rewarp_failed", str(exc))
    except Exception as exc:  # noqa: BLE001
        raise _err("scan_rewarp_failed", f"重新拉平失败：{exc}")
    return result


@router.post("/scan/commit")
async def scan_commit(payload: ScanCommitIn, user: dict = Depends(active_user)):
    if not payload.token:
        raise _err("no_token", "扫描会话不存在")
    cfg = None
    if payload.use_ai:
        try:
            cfg = llm.get_user_config(user["id"])
        except Exception:  # noqa: BLE001
            cfg = None
    try:
        result = await run_in_threadpool(
            custom_bank.commit_scan,
            user["id"],
            payload.token,
            [box.dict() for box in payload.boxes],
            cfg,
            payload.add_to_mistakes,
            payload.folder_id,
        )
    except custom_bank.CustomBankError as exc:
        raise _err("scan_save_failed", str(exc))
    except Exception as exc:  # noqa: BLE001
        raise _err("scan_save_failed", f"保存扫描题卡失败：{exc}")
    return result


@router.get("/sources/{source_id}/page/{page_no}")
def source_page(source_id: int, page_no: int, user: dict = Depends(active_user)):
    data, mime = custom_bank.source_page_image(user["id"], source_id, max(1, page_no))
    if not data:
        raise _err("no_original", "原文件页图不可用：这份题库没有保存原文件，或页码不存在", 404)
    return Response(content=data, media_type=mime or "image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.delete("/sources/{source_id}")
def remove_source(source_id: int, user: dict = Depends(active_user)):
    if not custom_bank.delete_source(user["id"], source_id):
        raise _err("no_source", "自定义题库不存在", 404)
    return {"ok": True}
