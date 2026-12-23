"""从 Windows 的 desktop/icon.ico 生成 macOS iconset（随后由 iconutil 转成 .icns）。"""
from __future__ import annotations

import os
import sys

from PIL import Image


def main() -> None:
    src, out_dir = sys.argv[1], sys.argv[2]
    image = Image.open(src)
    sizes = image.info.get("sizes") or set()
    if sizes:
        try:
            image.size = max(sizes)
        except Exception:  # noqa: BLE001
            pass
    image = image.convert("RGBA")
    if image.width < 512:
        image = image.resize((512, 512), Image.LANCZOS)
    os.makedirs(out_dir, exist_ok=True)
    specs = [
        (16, "icon_16x16.png"),
        (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),
        (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"),
        (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"),
        (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"),
        (1024, "icon_512x512@2x.png"),
    ]
    for size, name in specs:
        image.resize((size, size), Image.LANCZOS).save(os.path.join(out_dir, name))
    print(f"iconset written: {out_dir}")


if __name__ == "__main__":
    main()
