"""Build a Windows UI-only hot-update release directory and manifest.

The engine/installer version is independent from the UI version.  Publish the
generated directory to the downloads server and place windows-ui.json under the
site's /static/updates/ path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_JS_VERSION_RE = re.compile(r"const UI_VERSION = '([^']+)';")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Windows UI 热更新清单和文件目录")
    parser.add_argument("--static-dir", default=str(ROOT / "app" / "static"))
    parser.add_argument("--version", required=True, help="UI 版本，例如 1.1.7.1")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--min-engine", default="1.1.7")
    parser.add_argument("--engine-version", default="")
    args = parser.parse_args()

    version = args.version.strip()
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]{0,80}", version) or ".." in version:
        raise SystemExit("UI 版本号不合法")
    static_dir = Path(args.static_dir)
    if not static_dir.is_dir():
        raise SystemExit(f"static 目录不存在：{static_dir}")
    meta_path = static_dir / "ui-version.json"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"无法读取 ui-version.json：{exc}")
    if str(meta.get("version") or "").strip() != version:
        raise SystemExit(f"ui-version.json 版本是 {meta.get('version')}，与 --version {version} 不一致")
    app_js = (static_dir / "app.js").read_text(encoding="utf-8")
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")
    for needle in (r"['\\(', '\\)']", r"['\\[', '\\]']"):
        if needle not in index_html:
            raise SystemExit("MathJax 未同时配置 $/$$ 与 \\(...\\)/\\[...\\]，拒绝发布界面")
    if r"\\\[([\s\S]+?)\\\]" not in app_js or r"\\\(([\s\S]+?)\\\)" not in app_js:
        raise SystemExit("公式引用/划选包装未兼容原始 LaTeX 分隔符，拒绝发布界面")
    match = APP_JS_VERSION_RE.search(app_js)
    if not match or match.group(1) != version:
        raise SystemExit("app.js 的 UI_VERSION 与 --version 不一致")
    engine = args.engine_version.strip()
    if engine and str(meta.get("engine_min") or "").strip() and meta.get("engine_min") != engine:
        raise SystemExit("ui-version.json 的 engine_min 与 --engine-version 不一致")

    out_dir = Path(args.out_dir)
    release_dir = out_dir / f"windows-{version}"
    if release_dir.exists():
        shutil.rmtree(release_dir)
    release_dir.mkdir(parents=True)
    files: dict[str, dict] = {}
    for path in sorted(static_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(static_dir).as_posix()
        if rel.startswith("__pycache__/") or rel.endswith(".pyc"):
            continue
        target = release_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        files[rel] = {"sha256": _sha256(path), "size": path.stat().st_size}
    base_url = args.base_url.strip().rstrip("/") or f"https://viberteach.com/downloads/ui/windows-{version}"
    manifest = {
        "schema": 1,
        "id": "windows-ui",
        "version": version,
        "min_engine": args.min_engine,
        "base_url": base_url,
        "files": files,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "windows-ui.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ui_manifest={out_dir / 'windows-ui.json'} files={len(files)} bytes={sum(v['size'] for v in files.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
