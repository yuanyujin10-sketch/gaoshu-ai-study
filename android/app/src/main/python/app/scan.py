"""Offline document scanner helpers: edge detection, perspective correction, enhancement.

The camera photo is processed locally with Pillow + NumPy.  It intentionally
fail-softs to the original image when no large, bright document quadrilateral
can be found; OCR and manual question cropping still work in that case.
"""
from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def _open_rgb(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    img = img.convert("RGB")
    if max(img.size) > 2600:
        img.thumbnail((2600, 2600), Image.LANCZOS)
    return img


def _otsu(gray: np.ndarray) -> int:
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    total = gray.size
    sum_total = np.dot(np.arange(256, dtype=np.float64), hist)
    weight_bg = 0.0
    sum_bg = 0.0
    best_var = -1.0
    threshold = 0
    for i in range(256):
        weight_bg += hist[i]
        if weight_bg <= 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg <= 0:
            break
        sum_bg += i * hist[i]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_total - sum_bg) / weight_fg
        var = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if var > best_var:
            best_var = var
            threshold = i
    return threshold


def _largest_component(mask: np.ndarray) -> list[tuple[int, int]]:
    if mask.size == 0:
        return []
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    best: list[tuple[int, int]] = []
    for y in range(h):
        row = mask[y]
        for x in range(w):
            if not row[x] or visited[y, x]:
                continue
            stack = [(y, x)]
            visited[y, x] = True
            component: list[tuple[int, int]] = []
            while stack:
                cy, cx = stack.pop()
                component.append((cy, cx))
                if cy > 0 and mask[cy - 1, cx] and not visited[cy - 1, cx]:
                    visited[cy - 1, cx] = True
                    stack.append((cy - 1, cx))
                if cy + 1 < h and mask[cy + 1, cx] and not visited[cy + 1, cx]:
                    visited[cy + 1, cx] = True
                    stack.append((cy + 1, cx))
                if cx > 0 and mask[cy, cx - 1] and not visited[cy, cx - 1]:
                    visited[cy, cx - 1] = True
                    stack.append((cy, cx - 1))
                if cx + 1 < w and mask[cy, cx + 1] and not visited[cy, cx + 1]:
                    visited[cy, cx + 1] = True
                    stack.append((cy, cx + 1))
            if len(component) > len(best):
                best = component
    return best


def _quad_area(points: list[tuple[float, float]]) -> float:
    area = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        area += x1 * y2 - x2 * y1
    return abs(area) / 2.0


def _find_corners(img: Image.Image) -> list[tuple[float, float]] | None:
    scale = min(1.0, 640.0 / max(img.size))
    small = img.copy()
    if scale < 1.0:
        small = small.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    gray = small.convert("L")
    blur = gray.filter(ImageFilter.GaussianBlur(2))
    arr = np.asarray(blur)
    threshold = _otsu(arr)
    mask = arr > threshold
    if mask.mean() > 0.92 or mask.mean() < 0.03:
        return None
    # 黑暗/噪声画面会被 Otsu 粗切成“一半亮一半暗”；纸张亮区应明显偏白。
    if mask.any() and float(arr[mask].mean()) < 150.0:
        return None
    mask_img = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    mask_img = mask_img.filter(ImageFilter.MaxFilter(17)).filter(ImageFilter.MinFilter(17))
    mask = np.asarray(mask_img) > 127
    component = _largest_component(mask)
    if len(component) < 80:
        return None
    points = np.array([(x, y) for (y, x) in component], dtype=np.float64)
    tl = points[np.argmin(points[:, 0] + points[:, 1])]
    tr = points[np.argmax(points[:, 0] - points[:, 1])]
    br = points[np.argmax(points[:, 0] + points[:, 1])]
    bl = points[np.argmin(points[:, 0] - points[:, 1])]
    corners = [(float(tl[0]), float(tl[1])), (float(tr[0]), float(tr[1])), (float(br[0]), float(br[1])), (float(bl[0]), float(bl[1]))]
    area = _quad_area(corners)
    image_area = small.width * small.height
    if area < image_area * 0.12 or area > image_area * 0.99:
        return None
    # 四个角太接近或边太短时放弃，交给后续手动裁题。
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        if math.hypot(x1 - x2, y1 - y2) < max(40.0, min(small.width, small.height) * 0.12):
            return None
    sx = img.width / small.width
    sy = img.height / small.height
    return [(x * sx, y * sy) for x, y in corners]


def _perspective_coeffs(dst: list[tuple[float, float]], src: list[tuple[float, float]]) -> tuple[float, ...]:
    rows = []
    values = []
    for (x, y), (u, v) in zip(dst, src):
        rows.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        values.append(u)
        rows.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        values.append(v)
    coeffs = np.linalg.solve(np.array(rows, dtype=np.float64), np.array(values, dtype=np.float64))
    return tuple(float(x) for x in coeffs)


def _warp(img: Image.Image, corners: list[tuple[float, float]]) -> Image.Image:
    tl, tr, br, bl = corners
    width_top = math.hypot(tr[0] - tl[0], tr[1] - tl[1])
    width_bottom = math.hypot(br[0] - bl[0], br[1] - bl[1])
    height_left = math.hypot(bl[0] - tl[0], bl[1] - tl[1])
    height_right = math.hypot(br[0] - tr[0], br[1] - tr[1])
    width = max(1, int(round(max(width_top, width_bottom))))
    height = max(1, int(round(max(height_left, height_right))))
    if max(width, height) > 2600:
        factor = 2600.0 / max(width, height)
        width = max(1, int(round(width * factor)))
        height = max(1, int(round(height * factor)))
    dest = [(0.0, 0.0), (width, 0.0), (width, height), (0.0, height)]
    coeffs = _perspective_coeffs(dest, [tl, tr, br, bl])
    return img.transform((width, height), Image.PERSPECTIVE, coeffs, resample=Image.BICUBIC)


def _enhance(img: Image.Image) -> Image.Image:
    # 保留颜色和手写标注，只做轻度白平衡和对比增强。
    out = ImageOps.autocontrast(img, cutoff=0.6)
    out = ImageEnhance.Contrast(out).enhance(1.12)
    out = ImageEnhance.Sharpness(out).enhance(1.08)
    return out


def open_image(data: bytes) -> Image.Image:
    """Decode, apply EXIF orientation and keep a sensible working resolution."""
    return _open_rgb(data)


def detect_corners(img: Image.Image) -> list[tuple[float, float]] | None:
    try:
        return _find_corners(img)
    except Exception:
        return None


def rotate_image(img: Image.Image, rotation: int) -> Image.Image:
    angle = int(rotation or 0) % 360
    if angle not in (90, 180, 270):
        return img
    return img.rotate(-angle, expand=True, resample=Image.BICUBIC)


def warp_document(
    img: Image.Image,
    corners: list[tuple[float, float]] | None = None,
    rotation: int = 0,
    enhance: bool = True,
) -> tuple[Image.Image, dict]:
    """Warp a four-corner document, optionally rotate and enhance it."""
    corrected = bool(corners and len(corners) == 4)
    if corrected:
        out = _warp(img, corners)
    else:
        out = img.copy()
    out = rotate_image(out, rotation)
    if enhance:
        out = _enhance(out)
    return out, {"corrected": corrected, "corners": corners, "rotation": int(rotation or 0) % 360}


def warp_quad(img: Image.Image, corners: list[tuple[float, float]]) -> Image.Image:
    """Rectify one slanted question quadrilateral into an axis-aligned crop."""
    return _warp(img, corners)


def correct_document(data: bytes) -> tuple[Image.Image, dict]:
    """Return (corrected_or_original_image, meta). Never raises for bad detection."""
    img = _open_rgb(data)
    try:
        corners = _find_corners(img)
        if corners:
            return warp_document(img, corners, 0, True)
    except Exception:
        # 扫描增强失败时保留原图，仍允许 OCR 和手动裁题。
        pass
    return img, {"corrected": False, "corners": None, "rotation": 0}
