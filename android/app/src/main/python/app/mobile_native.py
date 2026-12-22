"""Python access to Android native capabilities (ML Kit OCR and later PDF/voice)."""
from __future__ import annotations

import io
import json
import os
import tempfile
from pathlib import Path

_bridge = None


def _get_bridge():
    global _bridge
    if _bridge is None:
        from com.viberteach.gaoshu import NativeBridge  # type: ignore

        _bridge = NativeBridge
    return _bridge


def native_available() -> bool:
    try:
        return _get_bridge() is not None
    except Exception:  # noqa: BLE001
        return False


def _save_temp_image(image) -> str:
    base = Path(os.environ.get("HOME") or tempfile.gettempdir()) / "ocr_tmp"
    base.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="ocr_", suffix=".png", dir=str(base))
    os.close(fd)
    image.save(path, format="PNG")
    return path


def ocr_result(image) -> dict | None:
    """Run Android ML Kit OCR on a PIL image and return the bridge JSON."""
    try:
        bridge = _get_bridge()
    except Exception:  # noqa: BLE001
        return None
    path = None
    try:
        path = _save_temp_image(image)
        raw = bridge.ocrImage(path)
        if not raw:
            return None
        data = json.loads(str(raw))
        if not isinstance(data, dict) or data.get("error"):
            return None
        return data
    except Exception:  # noqa: BLE001
        return None
    finally:
        if path:
            try:
                Path(path).unlink()
            except OSError:
                pass


def ocr_entries(image) -> list[dict]:
    data = ocr_result(image)
    if not data:
        return []
    return [item for item in (data.get("lines") or []) if isinstance(item, dict)]


def ocr_text(image) -> str:
    data = ocr_result(image)
    if not data:
        return ""
    text = str(data.get("text") or "").strip()
    if text:
        return text
    lines = []
    for item in data.get("lines") or []:
        line = str(item.get("text") or "").strip() if isinstance(item, dict) else ""
        if line:
            lines.append(line)
    return "\n".join(lines)


def _pdf_temp_path(suffix: str) -> str:
    base = Path(os.environ.get("HOME") or tempfile.gettempdir()) / "pdf_tmp"
    base.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="pdf_", suffix=suffix, dir=str(base))
    os.close(fd)
    return path


def write_temp_pdf(data: bytes) -> str:
    path = _pdf_temp_path(".pdf")
    Path(path).write_bytes(data)
    return path


def pdf_page_count(path) -> int:
    try:
        bridge = _get_bridge()
        return int(bridge.pdfPageCount(str(path)))
    except Exception:  # noqa: BLE001
        return 0


def render_pdf_page(path, page_no: int, scale: float = 1.7) -> bytes | None:
    """Render a 1-based PDF page to JPEG on Android; returns None on failure."""
    if int(page_no) < 1:
        return None
    try:
        bridge = _get_bridge()
    except Exception:  # noqa: BLE001
        return None
    out_path = None
    try:
        out_path = _pdf_temp_path(".jpg")
        ok = bridge.renderPdfPageToJpeg(str(path), int(page_no) - 1, float(scale), out_path)
        if not ok:
            return None
        data = Path(out_path).read_bytes()
        return data if data else None
    except Exception:  # noqa: BLE001
        return None
    finally:
        if out_path:
            try:
                Path(out_path).unlink()
            except OSError:
                pass


def render_pdf_page_pil(path, page_no: int, scale: float = 1.7):
    data = render_pdf_page(path, page_no, scale)
    if not data:
        return None
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(data))
        image.load()
        return image.convert("RGB")
    except Exception:  # noqa: BLE001
        return None
