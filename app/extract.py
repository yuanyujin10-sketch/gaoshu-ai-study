"""从上传文件中提取纯文本：md/txt/pdf/docx/pptx。"""
from __future__ import annotations

import io
from pathlib import Path


class ExtractError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


SUPPORTED_EXT = {".md", ".markdown", ".txt", ".pdf", ".docx", ".pptx"}


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXT:
        raise ExtractError(
            "不支持的文件类型，支持 .md .txt .pdf .docx .pptx（旧版 .doc/.ppt 请先另存为新格式）。"
        )
    if ext in (".md", ".markdown", ".txt"):
        text = _decode_text(data)
    elif ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception:  # noqa: BLE001
                    raise ExtractError("PDF 已加密，无法读取，请先去除密码。")
            pages = []
            for page in reader.pages[:120]:
                try:
                    pages.append(page.extract_text() or "")
                except Exception:  # noqa: BLE001
                    pages.append("")
            text = "\n".join(pages)
        except ExtractError:
            raise
        except Exception as e:  # noqa: BLE001
            raise ExtractError(f"PDF 解析失败：{e}")
    elif ext == ".docx":
        try:
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells))
            text = "\n".join(parts)
        except Exception as e:  # noqa: BLE001
            raise ExtractError(f"Word 文档解析失败：{e}")
    elif ext == ".pptx":
        try:
            from pptx import Presentation

            prs = Presentation(io.BytesIO(data))
            parts = []
            for idx, slide in enumerate(prs.slides, 1):
                parts.append(f"--- 第{idx}页 ---")
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        t = shape.text_frame.text.strip()
                        if t:
                            parts.append(t)
                    if getattr(shape, "has_table", False) and shape.has_table:
                        for row in shape.table.rows:
                            parts.append(" | ".join(c.text.strip() for c in row.cells))
                try:
                    if slide.has_notes_slide:
                        note = slide.notes_slide.notes_text_frame.text.strip()
                        if note:
                            parts.append("备注：" + note)
                except Exception:  # noqa: BLE001
                    pass
            text = "\n".join(parts)
        except Exception as e:  # noqa: BLE001
            raise ExtractError(f"PPT 解析失败：{e}")
    else:
        raise ExtractError("不支持的文件类型")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ExtractError("文件里没有提取到文字（可能是扫描版 PDF/纯图片，暂不支持 OCR）。")
    return text
