"""模拟卷生成接口：按考点/时长/题型抽取原题，生成含答案解析的 PDF。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import mock_exam
from ..deps import active_user

router = APIRouter(prefix="/api", tags=["mock-exam"])


class MockExamIn(BaseModel):
    minutes: int = 90
    section_ids: list[str] = []
    include_materials: bool = True
    source: str = ""
    type_counts: dict[str, int] = {}
    title: str = ""
    custom_source_ids: list[int] = []
    mistake_folder_ids: list[int] = []


@router.post("/mock-exams")
def create_mock_exam(payload: MockExamIn, user: dict = Depends(active_user)):
    try:
        return mock_exam.generate_exam(
            user["id"],
            payload.minutes,
            payload.section_ids,
            include_materials=payload.include_materials,
            source=payload.source,
            type_counts=payload.type_counts,
            title=payload.title,
            custom_source_ids=payload.custom_source_ids,
            mistake_folder_ids=payload.mistake_folder_ids,
        )
    except mock_exam.MockExamError as e:
        raise HTTPException(400, detail={"code": "mock_exam_failed", "message": str(e)})


@router.get("/mock-exams")
def list_mock_exams(user: dict = Depends(active_user)):
    return {"items": mock_exam.list_exams(user["id"])}


@router.get("/mock-exams/{exam_id}")
def get_mock_exam(exam_id: int, user: dict = Depends(active_user)):
    exam = mock_exam.get_exam(user["id"], exam_id)
    if not exam:
        raise HTTPException(404, detail={"code": "no_mock_exam", "message": "模拟卷不存在"})
    return exam


@router.get("/mock-exams/{exam_id}/pdf")
def mock_exam_pdf(exam_id: int, user: dict = Depends(active_user)):
    path = mock_exam.pdf_path(user["id"], exam_id)
    if not path:
        raise HTTPException(404, detail={"code": "no_mock_exam", "message": "模拟卷 PDF 不存在"})
    return FileResponse(str(path), media_type="application/pdf", filename=f"模拟卷_{exam_id}.pdf")
