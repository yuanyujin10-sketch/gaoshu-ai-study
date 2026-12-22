"""应考模式接口：课本、考情计划、资料分析、速成课、搜题、内置 AI 问答。"""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from .. import activity, ai, bank, extract, growth, kb, llm
from ..billing import is_active
from ..config import MAX_TEXT_CHARS, MAX_UPLOAD_MB
from ..db import connect
from ..deps import active_user, current_user
from ..utils import now_iso

router = APIRouter(prefix="/api", tags=["study"])


class PlanIn(BaseModel):
    exam_date: str | None = None
    focus: str = ""
    section_ids: list[str] = []
    include_materials: bool = True
    material_ids: list[int] = []


class AskIn(BaseModel):
    question: str
    selected_text: str = ""
    page_context: str = ""
    history: list[dict] = []
    mode: str = "teacher"  # teacher=AI 老师（数学）；support=AI 客服（软件帮助）
    session_id: str = ""
    image: str = ""  # 用户上传/拖入的图片（data URL，仅 AI 老师模式使用）


class SolveTextIn(BaseModel):
    text: str


class ScriptIn(BaseModel):
    focus: str = ""
    mode: str = "explain"


def _cfg(user: dict) -> dict | None:
    return llm.get_user_config(user["id"])


# ---------------------------------------------------------------- 课本
@router.get("/taxonomy")
def taxonomy(user: dict = Depends(active_user)):
    data = kb.taxonomy_for_client()
    data["pdf_page_count"] = bank.source_page_count("textbook_example")
    return data


@router.get("/source-page/{kind}/{page}")
def source_page(kind: str, page: int, user: dict = Depends(active_user)):
    """教材/习题全解的单页原书图（PDF 页切分；课本阅读与拖到 AI 用）。"""
    if kind not in ("textbook", "exercise"):
        raise HTTPException(400, detail={"code": "bad_kind", "message": "kind 只能是 textbook 或 exercise"})
    pdf_kind = "textbook_example" if kind == "textbook" else "exercise"
    data = bank.render_source_page(pdf_kind, page)
    if not data:
        raise HTTPException(404, detail={"code": "no_page", "message": "原书页图暂时不可用"})
    media_type = "image/jpeg" if data.startswith(b"\xff\xd8\xff") else "image/png"
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/points/{point_id}")
def point_detail(point_id: str, user: dict = Depends(active_user)):
    d = kb.point_detail(point_id)
    if not d:
        raise HTTPException(404, detail={"code": "no_point", "message": "考点不存在"})
    return d


@router.get("/points/{point_id}/scan")
def point_scan(point_id: str, kind: str = "textbook", user: dict = Depends(active_user)):
    """课本阅读：把该节教材页/习题全解页拼成一张原书扫描图。"""
    d = kb.point_detail(point_id)
    if not d:
        raise HTTPException(404, detail={"code": "no_point", "message": "考点不存在"})
    if kind not in ("textbook", "exercise"):
        raise HTTPException(400, detail={"code": "bad_kind", "message": "kind 只能是 textbook 或 exercise"})
    pages = (d.get("scan_pages") or {}).get(kind) or []
    if not pages:
        raise HTTPException(404, detail={"code": "no_scan", "message": "这节没有原书扫描页"})
    pdf_kind = "textbook_example" if kind == "textbook" else "exercise"
    data = bank.render_source_pages(pdf_kind, pages, f"point_{point_id}_{kind}")
    if not data:
        raise HTTPException(404, detail={"code": "no_scan", "message": "原书页图暂时不可用"})
    media_type = "image/jpeg" if data.startswith(b"\xff\xd8\xff") else "image/png"
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- 内置 AI 问答
@router.post("/ai/ask")
def ask(payload: AskIn, user: dict = Depends(current_user)):
    q = payload.question.strip()
    if len(q) < 2:
        raise HTTPException(400, detail={"code": "bad_question", "message": "问题太短了"})
    if len(q) > 4000:
        q = q[:4000]
    selected = (payload.selected_text or "").strip()[:4000]
    page_context = (payload.page_context or "").strip()[:300]
    image = (payload.image or "").strip()
    if image:
        if len(image) > 8_000_000:
            raise HTTPException(
                400, detail={"code": "image_too_large", "message": "图片太大了，请压缩到 5MB 以内"}
            )
        if not re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,", image, re.I):
            raise HTTPException(
                400, detail={"code": "bad_image", "message": "图片格式不支持（请用 PNG/JPG/WebP/GIF）"}
            )
    history = []
    for m in (payload.history or [])[-8:]:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        content = str(m.get("content") or "").strip()[:2000]
        if role in ("user", "assistant") and content:
            history.append({"role": role, "content": content})
    if payload.mode == "support":
        # AI 客服/帮助始终可用（付费墙下也一样），离线帮助不消耗任何额度
        answer = ai.ask_support(_cfg(user), q, page_context=page_context, history=history)
        activity.log_ai_turn(user["id"], payload.session_id, "support", q, answer.get("answer") or "", page_context)
        return answer
    if not is_active(user):
        raise HTTPException(
            403,
            detail={
                "code": "trial_expired",
                "message": "试用已结束：开通套餐，或完成反馈/分享任务后继续使用。",
            },
        )
    if not growth.gate_completed(user):
        raise HTTPException(
            403,
            detail={
                "code": "access_gate",
                "message": "使用 AI 老师前请先完成分享和简单问卷。",
            },
        )
    answer = ai.ask_builtin(
        _cfg(user),
        q,
        selected_text=selected,
        page_context=page_context,
        history=history,
        image=image,
    )
    activity.log_ai_turn(user["id"], payload.session_id, "teacher", q, answer.get("answer") or "", page_context)
    return answer


# ---------------------------------------------------------------- 考情与复习计划
@router.post("/plans")
def create_plan(payload: PlanIn, user: dict = Depends(active_user)):
    valid = []
    for sid in payload.section_ids:
        if kb.find_section(sid) and sid not in valid:
            valid.append(sid)
    focus = (payload.focus or "").strip()[:500]
    material_rows = []
    if payload.material_ids or payload.include_materials:
        with connect() as conn:
            if payload.material_ids:
                mids = []
                for mid in payload.material_ids[:50]:
                    try:
                        n = int(mid)
                    except (TypeError, ValueError):
                        continue
                    if n not in mids:
                        mids.append(n)
                if mids:
                    marks = ",".join("?" for _ in mids)
                    material_rows = conn.execute(
                        f"SELECT id, filename, analysis_json, created_at FROM materials "
                        f"WHERE user_id = ? AND id IN ({marks}) ORDER BY id DESC",
                        [user["id"], *mids],
                    ).fetchall()
            elif payload.include_materials:
                material_rows = conn.execute(
                    "SELECT id, filename, analysis_json, created_at FROM materials "
                    "WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                    (user["id"],),
                ).fetchall()
    materials = []
    for row in material_rows:
        try:
            result_obj = json.loads(row["analysis_json"] or "{}")
        except ValueError:
            result_obj = {}
        analysis = {}
        if isinstance(result_obj, dict):
            if isinstance(result_obj.get("analysis"), dict):
                analysis = result_obj["analysis"]
            elif isinstance(result_obj.get("exam_points"), list):
                analysis = result_obj
        materials.append(
            {
                "id": row["id"],
                "filename": row["filename"],
                "analysis": analysis,
                "result": result_obj if isinstance(result_obj, dict) else {},
            }
        )
    material_ids = [m["id"] for m in materials]
    result = ai.generate_plan(_cfg(user), payload.exam_date, focus, valid, materials=materials)
    result_sections = result.get("section_ids") or []
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO study_plans (user_id, title, exam_date, focus, section_ids, material_ids, content, ai_used, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user["id"],
                result["title"],
                payload.exam_date,
                focus,
                json.dumps(result_sections, ensure_ascii=False),
                json.dumps(material_ids, ensure_ascii=False),
                result["content"],
                1 if result["ai_used"] else 0,
                now_iso(),
            ),
        )
        plan_id = cur.lastrowid
        conn.commit()
    return {
        "id": plan_id,
        "title": result["title"],
        "content": result["content"],
        "ai_used": result["ai_used"],
        "error": result.get("error"),
        "section_ids": result_sections,
        "material_ids": material_ids,
    }


@router.get("/plans")
def list_plans(user: dict = Depends(active_user)):
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, title, exam_date, focus, ai_used, section_ids, material_ids, created_at FROM study_plans "
            "WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/plans/{plan_id}")
def get_plan(plan_id: int, user: dict = Depends(active_user)):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM study_plans WHERE id = ? AND user_id = ?", (plan_id, user["id"])
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_plan", "message": "计划不存在"})
    return dict(row)


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: int, user: dict = Depends(active_user)):
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM study_plans WHERE id = ? AND user_id = ?", (plan_id, user["id"])
        )
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, detail={"code": "no_plan", "message": "计划不存在"})
    return {"ok": True}


# ---------------------------------------------------------------- 资料上传分析
@router.post("/materials")
def upload_material(file: UploadFile = File(...), user: dict = Depends(active_user)):
    data = file.file.read()
    if not data:
        raise HTTPException(400, detail={"code": "empty", "message": "文件为空"})
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, detail={"code": "too_large", "message": f"文件超过 {MAX_UPLOAD_MB}MB 限制"})
    filename = file.filename or "未命名"
    cfg = _cfg(user)
    vision_ocr = None
    if cfg and (cfg.get("vision_model") or "").strip():
        def _vision_ocr(image_bytes: bytes, mime: str = "image/png") -> str:
            try:
                return ai.transcribe_image(cfg, image_bytes, mime)
            except llm.LLMError:
                return ""

        vision_ocr = _vision_ocr
    try:
        # 扫描版 PDF/图片：提取不到文字层时自动逐页 OCR；仍不行再调用视觉模型兜底
        text = extract.extract_text(filename, data, vision_ocr=vision_ocr)
    except extract.ExtractError as e:
        raise HTTPException(400, detail={"code": "extract_failed", "message": e.message})
    text = text[: max(MAX_TEXT_CHARS * 2, 30000)]
    result = ai.analyze_material(cfg, filename, text)
    excerpt = text[:800]
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO materials (user_id, filename, excerpt, text_len, analysis_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                user["id"],
                filename[:200],
                excerpt,
                len(text),
                json.dumps(result, ensure_ascii=False),
                now_iso(),
            ),
        )
        material_id = cur.lastrowid
        conn.commit()
    return {
        "id": material_id,
        "filename": filename,
        "text_len": len(text),
        "result": result,
        "created_at": now_iso(),
    }


def _material_item(row) -> dict:
    d = dict(row)
    try:
        d["result"] = json.loads(d.pop("analysis_json") or "{}")
    except ValueError:
        d["result"] = {}
    return d


@router.get("/materials")
def list_materials(user: dict = Depends(active_user)):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM materials WHERE user_id = ? ORDER BY id DESC LIMIT 50", (user["id"],)
        ).fetchall()
    return {"items": [_material_item(r) for r in rows]}


@router.get("/materials/{material_id}")
def get_material(material_id: int, user: dict = Depends(active_user)):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM materials WHERE id = ? AND user_id = ?", (material_id, user["id"])
        ).fetchone()
    if not row:
        raise HTTPException(404, detail={"code": "no_material", "message": "资料分析不存在"})
    return _material_item(row)


@router.delete("/materials/{material_id}")
def delete_material(material_id: int, user: dict = Depends(active_user)):
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM materials WHERE id = ? AND user_id = ?", (material_id, user["id"])
        )
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, detail={"code": "no_material", "message": "资料分析不存在"})
    return {"ok": True}


# ---------------------------------------------------------------- 速成课
@router.get("/lectures")
def lectures(user: dict = Depends(active_user)):
    return {"lectures": kb.taxonomy_for_client()["lectures"]}


@router.get("/lectures/{lecture_id}")
def lecture_detail(lecture_id: str, user: dict = Depends(active_user)):
    d = kb.lecture_detail(lecture_id)
    if not d:
        raise HTTPException(404, detail={"code": "no_lecture", "message": "没有找到这一讲"})
    return d


@router.post("/lectures/{lecture_id}/script")
def lecture_script(lecture_id: str, payload: ScriptIn, user: dict = Depends(active_user)):
    if payload.mode not in ("explain", "video"):
        payload.mode = "explain"
    # 视频分镜脚本是创作者（管理员）自用的功能，普通用户只开放「AI 讲解本讲」
    if payload.mode == "video" and not user.get("is_admin"):
        raise HTTPException(
            403, detail={"code": "creator_only", "message": "视频分镜脚本仅供创作者（管理员）使用。"}
        )
    return ai.lecture_explain(_cfg(user), lecture_id, payload.focus.strip()[:300], payload.mode)


# ---------------------------------------------------------------- 搜题（文字 / 图片）
@router.post("/solve/text")
def solve_text(payload: SolveTextIn, user: dict = Depends(active_user)):
    text = payload.text.strip()
    if len(text) < 2:
        raise HTTPException(400, detail={"code": "bad_text", "message": "题目内容太短"})
    return ai.solve_text(_cfg(user), text[:6000])


@router.post("/solve/image")
def solve_image(file: UploadFile = File(...), user: dict = Depends(active_user)):
    data = file.file.read()
    if not data:
        raise HTTPException(400, detail={"code": "empty", "message": "图片为空"})
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(413, detail={"code": "too_large", "message": "图片超过 8MB 限制"})
    mime = (file.content_type or "image/png").split(";")[0].strip()
    if not mime.startswith("image/"):
        raise HTTPException(400, detail={"code": "bad_file", "message": "请上传图片文件（jpg/png/webp 等）"})
    return ai.solve_image(_cfg(user), data, mime)
