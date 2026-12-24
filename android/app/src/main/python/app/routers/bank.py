"""题库接口：题卡列表/详情、按速成课知识点取相关题卡、原书页图。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response

from .. import bank, crops, custom_bank, mistakes, tagging
from ..deps import active_user

router = APIRouter(prefix="/api/bank", tags=["bank"])


def _decorate(card: dict) -> dict:
    if card.get("custom"):
        card = dict(card)
        card.setdefault("tags", [])
        return card
    card = dict(card)
    card["tags"] = tagging.tags_for_card(card)
    return card


def _find_card(user_id: int, card_id: str) -> dict | None:
    if card_id.startswith("uc-"):
        return custom_bank.get_card(user_id, card_id)
    if card_id.startswith("mi-"):
        try:
            return mistakes.get_pool_card(user_id, int(card_id[3:]))
        except (TypeError, ValueError):
            return None
    return bank.card_detail(card_id)


def _multi(value: str) -> list[str]:
    """前端多选筛选用逗号拼接（兼容旧的单值参数）。"""
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _ids(value: str) -> list[int]:
    out: list[int] = []
    for item in _multi(value):
        try:
            out.append(int(item))
        except ValueError:
            continue
    return out


@router.get("/stats")
def stats(user: dict = Depends(active_user)):
    data = dict(bank.stats())
    custom = custom_bank.count_cards(user["id"])
    mistake_cards = len(mistakes.list_items(user["id"], ""))
    data["custom_cards"] = custom
    data["mistake_cards"] = mistake_cards
    data["total_cards"] = int(data.get("total_cards") or 0) + custom + mistake_cards
    return data


@router.get("/tags")
def tags(user: dict = Depends(active_user)):
    return {"items": tagging.list_tags()}


@router.get("/cards")
def cards(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    tag: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    custom_source_ids: str = "",
    mistake_folder_ids: str = "",
    user: dict = Depends(active_user),
):
    limit = max(1, min(50, limit))
    offset = max(0, offset)
    q = q.strip()
    chapters = set(_multi(chapter_id))
    sections = set(_multi(section_id))
    sources = set(_multi(source))
    tags = set(_multi(tag))
    custom_sources = _ids(custom_source_ids)
    mistake_folders = _ids(mistake_folder_ids)
    part_filter_active = bool(custom_sources or mistake_folders)
    combined: list[dict] = []
    if not sources or any(s != "自定义" for s in sources):
        global_items, _ = bank.list_cards("", "", "", q, 5000, 0)
        if sources:
            global_items = [c for c in global_items if c.get("source") in sources]
        combined.extend(global_items)
    if not sources or "自定义" in sources:
        if not part_filter_active or custom_sources:
            custom_items, _ = custom_bank.list_cards(
                user["id"],
                q=q,
                limit=5000,
                offset=0,
                source_ids=custom_sources if custom_sources else None,
            )
            combined.extend(custom_items)
        if not part_filter_active or mistake_folders:
            selected_ids = {str(c.get("id") or "") for c in combined}
            for item in mistakes.list_cards_for_pool(user["id"], mistake_folders if mistake_folders else None):
                if str(item.get("reference_id") or "") in selected_ids:
                    continue
                if q:
                    needle = q.lower()
                    hay = "\n".join([
                        str(item.get("title") or ""),
                        str(item.get("stem") or ""),
                        str(item.get("solution") or ""),
                        str(item.get("coord") or ""),
                    ]).lower()
                    if needle not in hay:
                        continue
                combined.append(item)
    combined = [_decorate(c) for c in combined]
    if chapters:
        combined = [c for c in combined if c.get("chapter_id") in chapters]
    if sections:
        combined = [c for c in combined if c.get("section_id") in sections]
    if tags:
        combined = [c for c in combined if tags & {t.get("id") for t in (c.get("tags") or [])}]
    total = len(combined)
    return {"items": combined[offset : offset + limit], "total": total, "limit": limit, "offset": offset}


@router.get("/cards/{card_id}")
def card_detail(card_id: str, user: dict = Depends(active_user)):
    card = _find_card(user["id"], card_id)
    if not card:
        raise HTTPException(404, detail={"code": "no_card", "message": "题卡不存在"})
    return _decorate(card)


@router.get("/topic")
def topic_cards(
    lecture_id: str,
    topic_index: int = 0,
    limit: int = 12,
    user: dict = Depends(active_user),
):
    limit = max(1, min(30, limit))
    return bank.topic_related(lecture_id, topic_index, limit)


@router.get("/page")
def page_image(card_id: str, user: dict = Depends(active_user)):
    data = bank.render_page(card_id)
    if not data:
        raise HTTPException(404, detail={"code": "no_page", "message": "原书页图不可用"})
    media_type = "image/jpeg" if data.startswith(b"\xff\xd8\xff") else "image/png"
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/pool")
def pool(
    chapter_id: str = "",
    section_id: str = "",
    source: str = "",
    tag: str = "",
    chapter_ids: list[str] = Query(default=[]),
    section_ids: list[str] = Query(default=[]),
    custom_source_ids: str = "",
    mistake_folder_ids: str = "",
    user: dict = Depends(active_user),
):
    items = []
    sources = set(_multi(source))
    tags = set(_multi(tag))
    custom_sources = _ids(custom_source_ids)
    mistake_folders = _ids(mistake_folder_ids)
    part_filter_active = bool(custom_sources or mistake_folders)
    if not sources or any(s != "自定义" for s in sources):
        global_items = bank.pool(
            chapter_id=chapter_id,
            section_id=section_id,
            source="",
            chapter_ids=chapter_ids,
            section_ids=section_ids,
        )
        if sources:
            global_items = [c for c in global_items if c.get("source") in sources]
        items.extend(global_items)
    if not sources or "自定义" in sources:
        wanted_ch = set(chapter_ids or []) | ({chapter_id} if chapter_id else set())
        wanted_sec = set(section_ids or []) | ({section_id} if section_id else set())
        if not part_filter_active or custom_sources:
            custom_items, _ = custom_bank.list_cards(
                user["id"], chapter_id=chapter_id, section_id=section_id, source="自定义",
                limit=5000, offset=0, source_ids=custom_sources if custom_sources else None,
            )
            if wanted_ch:
                custom_items = [c for c in custom_items if c.get("chapter_id") in wanted_ch]
            if wanted_sec:
                custom_items = [c for c in custom_items if c.get("section_id") in wanted_sec]
            items.extend(custom_items)
        if not part_filter_active or mistake_folders:
            selected_ids = {str(c.get("id") or "") for c in items}
            for item in mistakes.list_cards_for_pool(user["id"], mistake_folders if mistake_folders else None):
                if str(item.get("reference_id") or "") in selected_ids:
                    continue
                if wanted_ch and item.get("chapter_id") not in wanted_ch:
                    continue
                if wanted_sec and item.get("section_id") not in wanted_sec:
                    continue
                items.append(item)
    items = [_decorate(c) for c in items]
    if tags:
        items = [c for c in items if tags & {t.get("id") for t in (c.get("tags") or [])}]
    return {"items": items, "total": len(items)}


@router.get("/quiz/{card_id}")
def quiz_card(card_id: str, user: dict = Depends(active_user)):
    """抽题模式：返回题卡与展示方式；截图题卡会尝试拆分题目/解析。"""
    custom = custom_bank.get_card(user["id"], card_id)
    if custom:
        return {
            "card": _decorate(custom),
            "mode": "image_full",
            "can_hide": False,
            "question_image": f"/api/bank/quiz-image?card_id={card_id}&part=question",
            "answer_image": f"/api/bank/quiz-image?card_id={card_id}&part=answer",
        }
    if card_id.startswith("mi-"):
        try:
            card = mistakes.get_pool_card(user["id"], int(card_id[3:]))
        except (TypeError, ValueError):
            card = None
        if not card:
            raise HTTPException(404, detail={"code": "no_card", "message": "错题卡不存在"})
        image = f"/api/mistakes/items/{card_id[3:]}/image" if card.get("has_image") else ""
        return {
            "card": _decorate(card),
            "mode": "image_full" if image else "text",
            "can_hide": False,
            "question_image": image,
            "answer_image": image,
        }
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
def quiz_image(card_id: str, part: str = "question", user: dict = Depends(active_user)):
    custom = custom_bank.get_card(user["id"], card_id)
    if custom:
        path = custom_bank.image_path(user["id"], card_id + ".png")
        if not path.exists():
            raise HTTPException(404, detail={"code": "no_image", "message": "自定义题卡截图不存在"})
        return FileResponse(str(path), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    if card_id.startswith("mi-"):
        try:
            path = mistakes.item_image_path(user["id"], int(card_id[3:]))
        except (TypeError, ValueError):
            path = None
        if not path or not path.exists():
            raise HTTPException(404, detail={"code": "no_image", "message": "错题快照不存在"})
        return FileResponse(str(path), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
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
def crop_image(card_id: str, user: dict = Depends(active_user)):
    """单题裁剪图（只针对文字不完整的题卡）；不存在时按需生成一次。"""
    custom = custom_bank.get_card(user["id"], card_id)
    if custom:
        path = custom_bank.image_path(user["id"], card_id + ".png")
        if not path.exists():
            raise HTTPException(404, detail={"code": "no_image", "message": "自定义题卡截图不存在"})
        return FileResponse(str(path), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    if card_id.startswith("mi-"):
        try:
            path = mistakes.item_image_path(user["id"], int(card_id[3:]))
        except (TypeError, ValueError):
            path = None
        if not path or not path.exists():
            raise HTTPException(404, detail={"code": "no_image", "message": "错题快照不存在"})
        return FileResponse(str(path), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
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
