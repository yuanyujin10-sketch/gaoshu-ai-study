"""Python access to Android native capabilities (ML Kit OCR and later PDF/voice)."""
from __future__ import annotations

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
