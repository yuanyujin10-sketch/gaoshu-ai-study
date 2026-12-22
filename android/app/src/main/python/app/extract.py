"""从上传文件中提取纯文本：md/txt/pdf/docx/pptx/图片。

扫描版 PDF 和图片会使用本地 RapidOCR 逐页识别；识别不出时会调用可选的视觉模型回调兜底。
"""
from __future__ import annotations

import io
import threading
from pathlib import Path

from . import office_convert
from .config import MAX_OCR_PAGES


class ExtractError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
TEXT_EXT = {".md", ".markdown", ".txt"}
SUPPORTED_EXT = TEXT_EXT | {".pdf", ".docx", ".pptx", ".doc", ".ppt"} | IMAGE_EXT

_OCR = None
_OCR_LOCK = threading.Lock()


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def _get_ocr():
    """惰性加载本地 OCR；首次加载较慢，加载后复用。"""
    global _OCR
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR = RapidOCR()
    return _OCR


def _ocr_pil(img) -> str:
    """对一张 PIL 图片做整页 OCR，返回按原顺序拼接的文字。"""
    try:
        from . import mobile_native

        native_text = mobile_native.ocr_text(img)
        if native_text:
            return native_text
    except Exception:  # noqa: BLE001
        pass
    try:
        import numpy as np

        with _OCR_LOCK:
            result, _ = _get_ocr()(np.array(img.convert("RGB")))
    except Exception:  # noqa: BLE001
        return ""
    lines: list[str] = []
    for item in result or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            text = str(item[1] or "").strip()
            if text:
                lines.append(text)
    return "\n".join(lines)


def _vision_fallback(vision_ocr, image_bytes: bytes, mime: str = "image/png") -> str:
    if not vision_ocr:
        return ""
    try:
        text = vision_ocr(image_bytes, mime) or ""
    except Exception:  # noqa: BLE001
        return ""
    return str(text).strip()


def _ocr_image(data: bytes, vision_ocr=None) -> str:
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise ExtractError(f"图片解析失败：{e}")
    text = _ocr_pil(img)
    if len(text.strip()) < 5 and vision_ocr:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        fallback = _vision_fallback(vision_ocr, buf.getvalue(), "image/png")
        if len(fallback) > len(text.strip()):
            text = fallback
    return text


def _ocr_pdf_pages_native(data: bytes, pages: list[str], need: list[int], vision_ocr=None) -> None:
    from . import mobile_native

    if not mobile_native.native_available():
        return
    path = None
    try:
        path = mobile_native.write_temp_pdf(data)
        for idx in need[:MAX_OCR_PAGES]:
            img = mobile_native.render_pdf_page_pil(path, idx + 1, 1.5)
            if img is None:
                continue
            text = _ocr_pil(img)
            if len(text.strip()) < 5 and vision_ocr:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                fallback = _vision_fallback(vision_ocr, buf.getvalue(), "image/png")
                if len(fallback) > len(text.strip()):
                    text = fallback
            if len(text.strip()) > len((pages[idx] or "").strip()):
                pages[idx] = text
    except Exception:  # noqa: BLE001
        pass
    finally:
        if path:
            try:
                Path(path).unlink()
            except OSError:
                pass


def _ocr_pdf_pages(data: bytes, pages: list[str], vision_ocr=None) -> None:
    """补全没有文字层的 PDF 页：逐页渲染 -> 本地 OCR -> 视觉模型兜底。"""
    need = [i for i, t in enumerate(pages) if len((t or "").strip()) < 12]
    if not need or MAX_OCR_PAGES <= 0:
        return
    try:
        import pypdfium2 as pdfium
    except Exception:  # noqa: BLE001
        _ocr_pdf_pages_native(data, pages, need, vision_ocr)
        return
    try:
        doc = pdfium.PdfDocument(io.BytesIO(data))
    except Exception:  # noqa: BLE001
        return
    try:
        for idx in need[:MAX_OCR_PAGES]:
            try:
                img = doc[idx].render(scale=1.5).to_pil().convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            text = _ocr_pil(img)
            if len(text.strip()) < 5 and vision_ocr:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                fallback = _vision_fallback(vision_ocr, buf.getvalue(), "image/png")
                if len(fallback) > len(text.strip()):
                    text = fallback
            if len(text.strip()) > len((pages[idx] or "").strip()):
                pages[idx] = text
    finally:
        doc.close()


def extract_text(filename: str, data: bytes, vision_ocr=None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXT:
        raise ExtractError(
            "不支持的文件类型，支持 .md .txt .pdf .docx .pptx .doc .ppt 和常见图片（.png .jpg .jpeg .webp .bmp）；"
            "旧版 .doc/.ppt 会自动调用本机 Word/WPS 转换为新格式后读取。"
        )
    if ext in (".doc", ".ppt"):
        try:
            data = office_convert.convert_legacy(data, ext)
        except office_convert.ConvertError as e:
            raise ExtractError(str(e))
        ext = ".docx" if ext == ".doc" else ".pptx"
    if ext in TEXT_EXT:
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
            _ocr_pdf_pages(data, pages, vision_ocr)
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
    elif ext in IMAGE_EXT:
        text = _ocr_image(data, vision_ocr)
    else:
        raise ExtractError("不支持的文件类型")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        if ext == ".pdf":
            hint = "已尝试 OCR 但仍未识别出文字；请上传更清晰的扫描件"
        elif ext in IMAGE_EXT:
            hint = "图片里没有识别出文字，请换一张更清晰的图片"
        else:
            hint = "文件里没有提取到文字"
        if vision_ocr:
            hint += "。本地 OCR 和视觉模型都没有读出内容"
        else:
            hint += "；配置支持识图的视觉模型后还会用多模态 AI 再试一次"
        raise ExtractError(hint + "。")
    return text
