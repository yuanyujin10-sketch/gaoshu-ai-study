"""题库接口：题卡列表/详情、按速成课知识点取相关题卡、原书页图。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response

from .. import bank, crops
from ..deps import current_user

router = APIRouter(prefix="/api/bank", tags=["bank"])


@router.get("/stats")
def stats(user: dict = Depends(current_user)):
    return bank.stats()


@router.get("/cards")
def cards(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    user: dict = Depends(current_user),
):
    limit = max(1, min(50, limit))
    offset = max(0, offset)
    items, total = bank.list_cards(chapter_id, section_id, source, q.strip(), limit, offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/cards/{card_id}")
def card_detail(card_id: str, user: dict = Depends(current_user)):
    card = bank.card_detail(card_id)
    if not card:
        raise HTTPException(404, detail={"code": "no_card", "message": "题卡不存在"})
    return card


@router.get("/topic")
def topic_cards(
    lecture_id: str,
    topic_index: int = 0,
    limit: int = 12,
    user: dict = Depends(current_user),
):
    limit = max(1, min(30, limit))
    return bank.topic_related(lecture_id, topic_index, limit)


@router.get("/page")
def page_image(card_id: str, user: dict = Depends(current_user)):
    data = bank.render_page(card_id)
    if not data:
        raise HTTPException(404, detail={"code": "no_page", "message": "原书页图不可用"})
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/pool")
def pool(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    chapter_ids: list[str] = Query(default=[]),
    section_ids: list[str] = Query(default=[]),
    user: dict = Depends(current_user),
):
    items = bank.pool(
        chapter_id=chapter_id,
        section_id=section_id,
        source=source,
        chapter_ids=chapter_ids,
        section_ids=section_ids,
    )
    return {"items": items, "total": len(items)}


@router.get("/quiz/{card_id}")
def quiz_card(card_id: str, user: dict = Depends(current_user)):
    """抽题模式：返回题卡与展示方式；截图题卡会尝试拆分题目/解析。"""
    card = bank.card_detail(card_id)
    if not card:
        raise HTTPException(404, detail={"code": "no_card", "message": "题卡不存在"})
    can_hide = False
    if card.get("incomplete"):
        has_crop = crops.has_crop(card_id) or crops.ensure_crop(card)
        if not has_crop:
            mode = "image_missing"
        else:
            split = crops.question_image(card_id)
            mode = "image_split" if split else "image_full"
            can_hide = split
    else:
        mode = "text"
        can_hide = bool(card.get("solution")) and not card.get("combined") and bool((card.get("stem") or "").strip())
    return {
        "card": card,
        "mode": mode,
        "can_hide": can_hide,
        "question_image": f"/api/bank/quiz-image?card_id={card_id}&part=question",
        "answer_image": f"/api/bank/quiz-image?card_id={card_id}&part=answer",
    }


@router.get("/quiz-image")
def quiz_image(card_id: str, part: str = "question", user: dict = Depends(current_user)):
    card = bank.card_detail(card_id)
    if not card or not card.get("incomplete"):
        raise HTTPException(404, detail={"code": "no_crop", "message": "这张题卡没有单题截图"})
    if not crops.has_crop(card_id) and not crops.ensure_crop(card):
        raise HTTPException(404, detail={"code": "no_crop", "message": "题目截图暂时生成失败"})
    if part == "answer":
        path = crops.crop_url_path(card_id)
    else:
        if not crops.question_image(card_id):
            raise HTTPException(404, detail={"code": "no_split", "message": "未能拆分出题目部分"})
        path = crops.question_image_path(card_id)
    headers = {"Cache-Control": "public, max-age=86400"}
    return FileResponse(str(path), media_type="image/png", headers=headers)


@router.get("/crop")
def crop_image(card_id: str, user: dict = Depends(current_user)):
    """单题裁剪图（只针对文字不完整的题卡）；不存在时按需生成一次。"""
    card = bank.card_detail(card_id)
    if not card or not card.get("incomplete"):
        raise HTTPException(404, detail={"code": "no_crop", "message": "这张题卡没有单题截图"})
    if not crops.has_crop(card_id) and not crops.ensure_crop(card):
        raise HTTPException(404, detail={"code": "no_crop", "message": "题目截图暂时生成失败"})
    path = crops.crop_url_path(card_id)
    meta = crops.crop_meta(card_id)
    headers = {"Cache-Control": "public, max-age=86400"}
    if meta.get("pages"):
        headers["X-Crop-Pages"] = ",".join(str(p) for p in meta["pages"])
    if meta.get("book_pages"):
        headers["X-Crop-Book-Pages"] = ",".join(str(p) for p in meta["book_pages"])
    return FileResponse(str(path), media_type="image/png", headers=headers)
