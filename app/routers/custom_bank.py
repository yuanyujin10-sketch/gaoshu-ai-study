"""自定义题库接口：上传 PDF/图片，AI/OCR 智能切题并打标签。"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from .. import config, custom_bank, llm
from ..deps import active_user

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
