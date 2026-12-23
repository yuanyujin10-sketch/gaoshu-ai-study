from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED_DATA = ROOT / "android" / "app" / "src" / "main" / "python" / "seed" / "data"
SOURCE_MD = ROOT / "android" / "app" / "src" / "main" / "python" / "AI炼化"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def build(pack_id: str, out_dir: Path, copy_source: bool) -> dict:
    if not SEED_DATA.exists():
        raise SystemExit(f"seed data not found: {SEED_DATA}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    shutil.copytree(SEED_DATA, out_dir / "data")
    if copy_source and SOURCE_MD.exists():
        shutil.copytree(SOURCE_MD, out_dir / "source")
    files = {}
    for path in sorted(out_dir.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            rel = path.relative_to(out_dir).as_posix()
            files[rel] = {"size": path.stat().st_size, "sha256": sha256(path)}
    manifest = {
        "id": pack_id,
        "schemaVersion": 1,
        "subject": "高数",
        "textbook": "高等数学",
        "edition": "同济第七版",
        "volume": "上册",
        "version": "1.0.0",
        "minEngineVersion": "0.11.0",
        "createdAt": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "source": {"type": "internal-baseline", "license": "TBD"},
        "features": {
            "plan": True,
            "quiz": True,
            "mock": True,
            "speedCourse": True,
            "flashcards": True,
        },
        "files": files,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a runtime textbook pack from the current seed data.")
    parser.add_argument("--id", default="gaoshu-tongji-7")
    parser.add_argument("--out", default=str(ROOT / "dist" / "packs" / "gaoshu-tongji-7"))
    parser.add_argument("--no-source", action="store_true", help="Do not copy AI炼化 source markdown into the pack")
    args = parser.parse_args()
    out = Path(args.out).resolve()
    manifest = build(args.id, out, not args.no_source)
    total = sum(item["size"] for item in manifest["files"].values())
    print(f"pack={out}")
    print(f"files={len(manifest['files'])} payload_bytes={total} payload_mb={total / 1048576:.1f}")


if __name__ == "__main__":
    main()
