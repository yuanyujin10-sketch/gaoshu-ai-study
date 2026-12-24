"""错题集接口：文件夹、题目快照、任意关系图。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import mistakes
from ..deps import active_user

router = APIRouter(prefix="/api/mistakes", tags=["mistakes"])


class FolderIn(BaseModel):
    name: str = Field(default="", max_length=60)
    parent_id: int | None = None


class FolderRenameIn(BaseModel):
    name: str = Field(default="", max_length=60)


class ItemIn(BaseModel):
    kind: str = Field(default="custom", max_length=20)
    ref_id: str = Field(default="", max_length=80)
    folder_id: int | None = None


class ItemMoveIn(BaseModel):
    folder_id: int | None = None


class RelationIn(BaseModel):
    source_type: str = Field(default="item", max_length=20)
    source_id: int
    target_type: str = Field(default="item", max_length=20)
    target_id: int
    label: str = Field(default="", max_length=60)


def _raise(exc: mistakes.MistakeError) -> HTTPException:
    return HTTPException(400, detail={"code": "mistake_error", "message": str(exc)})


@router.get("/tree")
def tree(user: dict = Depends(active_user)):
    return {
        "ok": True,
        "folders": mistakes.list_folders(user["id"]),
        "stats": mistakes.stats(user["id"]),
    }


@router.get("/folders")
def folders(user: dict = Depends(active_user)):
    return {"ok": True, "items": mistakes.list_folders(user["id"])}


@router.post("/folders")
def create_folder(payload: FolderIn, user: dict = Depends(active_user)):
    try:
        folder = mistakes.create_folder(user["id"], payload.name, payload.parent_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "folder": folder}


@router.patch("/folders/{folder_id}")
def rename_folder(folder_id: int, payload: FolderRenameIn, user: dict = Depends(active_user)):
    try:
        folder = mistakes.rename_folder(user["id"], folder_id, payload.name)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "folder": folder}


@router.delete("/folders/{folder_id}")
def delete_folder(folder_id: int, user: dict = Depends(active_user)):
    try:
        mistakes.delete_folder(user["id"], folder_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True}


@router.get("/items")
def items(folder_id: str = "", user: dict = Depends(active_user)):
    try:
        rows = mistakes.list_items(user["id"], folder_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "items": rows}


@router.post("/items")
def add_item(payload: ItemIn, user: dict = Depends(active_user)):
    try:
        item = mistakes.add_item(user["id"], payload.kind, payload.ref_id, payload.folder_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "item": item}


@router.patch("/items/{item_id}")
def move_item(item_id: int, payload: ItemMoveIn, user: dict = Depends(active_user)):
    try:
        item = mistakes.move_item(user["id"], item_id, payload.folder_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "item": item}


@router.delete("/items/{item_id}")
def delete_item(item_id: int, user: dict = Depends(active_user)):
    try:
        mistakes.delete_item(user["id"], item_id)
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True}


@router.get("/items/{item_id}/image")
def item_image(item_id: int, user: dict = Depends(active_user)):
    path = mistakes.item_image_path(user["id"], item_id)
    if path is None or not path.is_file():
        raise HTTPException(404, detail={"code": "no_image", "message": "错题快照图片不存在"})
    media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(str(path), media_type=media, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/relations")
def relations(user: dict = Depends(active_user)):
    return {"ok": True, "items": mistakes.list_relations(user["id"])}


@router.post("/relations")
def create_relation(payload: RelationIn, user: dict = Depends(active_user)):
    try:
        relation = mistakes.create_relation(
            user["id"],
            payload.source_type,
            payload.source_id,
            payload.target_type,
            payload.target_id,
            payload.label,
        )
    except mistakes.MistakeError as exc:
        raise _raise(exc)
    return {"ok": True, "relation": relation}


@router.delete("/relations/{relation_id}")
def delete_relation(relation_id: int, user: dict = Depends(active_user)):
    mistakes.delete_relation(user["id"], relation_id)
    return {"ok": True}


@router.get("/graph")
def graph(user: dict = Depends(active_user)):
    return {"ok": True, **mistakes.graph(user["id"])}


@router.get("/stats")
def stats(user: dict = Depends(active_user)):
    return {"ok": True, **mistakes.stats(user["id"])}
