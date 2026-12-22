"""Pre-render the built-in textbook/exercise PDF pages for offline Android use.

Run from a host Python environment that has pypdfium2 and Pillow, for example:
    C:\\dsww\\gaoshu-ai-study\\.venv\\Scripts\\python.exe tools\\render-source-pages.py

The generated files are large and are intentionally gitignored in this repository.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pypdfium2 as pdfium


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--pdf-dir",
        default=r"C:\dsww\gaoshu-ai-study\教材",
        help="Directory containing the textbook and exercise-solution PDFs",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1] / "app/src/main/python/seed/data/page_cache"),
        help="Android seed page_cache directory",
    )
    parser.add_argument("--scale", type=float, default=1.5)
    parser.add_argument("--quality", type=int, default=90)
    args = parser.parse_args()

    pdf_dir = Path(args.pdf_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    kinds: dict[str, Path | None] = {"textbook_example": None, "exercise": None}
    for path in sorted(pdf_dir.glob("*.pdf")):
        if "习题全解" in path.name:
            kinds["exercise"] = path
        elif "高等数学" in path.name and "习题" not in path.name:
            kinds["textbook_example"] = path

    counts: dict[str, int] = {}
    for kind, pdf in kinds.items():
        if pdf is None:
            raise SystemExit(f"missing PDF for {kind}")
        doc = pdfium.PdfDocument(str(pdf))
        counts[kind] = len(doc)
        for index in range(len(doc)):
            out = out_dir / f"source_{kind}_{index + 1}.jpg"
            if out.exists() and out.stat().st_size > 1000:
                continue
            image = doc[index].render(scale=args.scale).to_pil().convert("RGB")
            image.save(out, format="JPEG", quality=args.quality, optimize=True)
        doc.close()
    (out_dir / "source_page_counts.json").write_text(
        json.dumps(counts, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"done: {counts}")


if __name__ == "__main__":
    main()
