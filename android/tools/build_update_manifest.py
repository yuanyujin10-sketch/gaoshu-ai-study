from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a latest.json update manifest.")
    parser.add_argument("--apk", required=True)
    parser.add_argument("--version-code", type=int, required=True)
    parser.add_argument("--version-name", required=True)
    parser.add_argument("--pack-manifest", default=None)
    parser.add_argument("--apk-url", default="")
    parser.add_argument("--pack-url", default="")
    parser.add_argument("--changelog", default="")
    parser.add_argument(
        "--mirror",
        action="append",
        default=[],
        metavar="NAME=URL",
        help="Download mirror in priority order, e.g. github=https://... . May be repeated.",
    )
    parser.add_argument("--out", default=str(ROOT / "dist" / "updates" / "latest.json"))
    args = parser.parse_args()
    apk = Path(args.apk).resolve()
    if not apk.exists():
        raise SystemExit(f"APK not found: {apk}")
    mirrors = []
    for raw in args.mirror:
        name, sep, url = raw.partition("=")
        name, url = name.strip(), url.strip()
        if not sep or not name or not url:
            raise SystemExit(f"Bad --mirror value (expected NAME=URL): {raw}")
        if not (url.startswith("https://") or url.startswith("http://") or url.startswith("/")):
            raise SystemExit(f"Bad --mirror URL: {url}")
        mirrors.append({"name": name[:40], "url": url[:800]})
    data = {
        "schema": 1,
        "generated_at": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "app": {
            "versionCode": args.version_code,
            "versionName": args.version_name,
            "url": args.apk_url,
            "sha256": sha256(apk),
            "size": apk.stat().st_size,
            "mirrors": mirrors,
            "changelog": args.changelog,
            "minSupportedVersionCode": 10,
        },
        "packs": [],
        "ui": None,
        "signature": None,
    }
    if args.pack_manifest:
        pack_manifest = Path(args.pack_manifest).resolve()
        pack = json.loads(pack_manifest.read_text(encoding="utf-8"))
        data["packs"].append(
            {
                "id": pack.get("id"),
                "version": pack.get("version"),
                "minEngineVersion": pack.get("minEngineVersion"),
                "url": args.pack_url,
                "sha256": sha256(pack_manifest),
                "size": sum(item.get("size", 0) for item in pack.get("files", {}).values()),
            }
        )
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"manifest={out}")
    print(f"app={args.version_name} ({args.version_code}) apk_bytes={apk.stat().st_size}")


if __name__ == "__main__":
    main()
