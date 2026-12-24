"""External textbook pack updater.

A pack is data-only.  The engine still lives in the APK / installer; this
module only synchronizes the active pack's content files.  Files are compared
by SHA-256, so a content release only transfers changed files.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import config

_LOCK = threading.Lock()
_STATE_PATH = config.PACK_ROOT / "installed.json"
_DEFAULT_PACK_ID = "gaoshu-tongji-7"
_MAX_BYTES = 2 * 1024 * 1024 * 1024


def _base_url() -> str:
    return config.PACK_BASE_URL.rstrip("/")


def _fetch_json(url: str, timeout: float = 20) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GaoshuAI-PackUpdater/1", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("pack metadata is not an object")
    return value


def _select_pack(latest: dict[str, Any]) -> tuple[dict[str, Any], str]:
    packs = latest.get("packs") or []
    if not isinstance(packs, list):
        raise ValueError("latest manifest has invalid packs")
    if config.PACK_DIR:
        wanted = config.PACK_DIR.name
        for item in packs:
            if isinstance(item, dict) and item.get("id") == wanted:
                return item, _base_url()
    for item in packs:
        if isinstance(item, dict) and item.get("id") == _DEFAULT_PACK_ID:
            base = str(item.get("base_url") or _base_url()).rstrip("/")
            return item, base
    if packs and isinstance(packs[0], dict):
        base = str(packs[0].get("base_url") or _base_url()).rstrip("/")
        return packs[0], base
    raise ValueError("no textbook pack in latest manifest")


def _local_rel_path(rel: str) -> Path | None:
    """Map a pack-relative path to the file the running app actually reads."""
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return None
    if config.PACK_DIR:
        root = config.PACK_DIR
        return root / rel
    if rel.startswith("data/"):
        return config.DATA_DIR / rel[len("data/"):]
    if rel.startswith("source/"):
        return config.DATA_DIR / "AI炼化" / rel[len("source/"):]
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _changed_files(files: Any) -> tuple[list[tuple[str, dict[str, Any], Path]], int, int]:
    if not isinstance(files, dict):
        raise ValueError("pack manifest has invalid files")
    changed: list[tuple[str, dict[str, Any], Path]] = []
    changed_bytes = 0
    checked = 0
    for rel, meta in files.items():
        if not isinstance(meta, dict):
            continue
        destination = _local_rel_path(str(rel))
        if destination is None:
            continue
        checked += 1
        expected = str(meta.get("sha256") or "").lower()
        size = int(meta.get("size") or 0)
        if not expected or not destination.is_file() or destination.stat().st_size != size:
            changed.append((str(rel), meta, destination))
            changed_bytes += max(size, 0)
            continue
        try:
            if _sha256(destination) != expected:
                changed.append((str(rel), meta, destination))
                changed_bytes += max(size, 0)
        except OSError:
            changed.append((str(rel), meta, destination))
            changed_bytes += max(size, 0)
    return changed, changed_bytes, checked


def _manifest_for(latest: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any]]:
    info, base = _select_pack(latest)
    manifest = _fetch_json(base + "/manifest.json")
    return manifest, base, info


def status() -> dict[str, Any]:
    """Return the pack version and how many files currently need updating."""
    latest = _fetch_json(config.PACK_UPDATE_URL)
    manifest, base, info = _manifest_for(latest)
    changed, changed_bytes, checked = _changed_files(manifest.get("files"))
    installed: dict[str, Any] = {}
    if _STATE_PATH.exists():
        try:
            installed = json.loads(_STATE_PATH.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            installed = {}
    return {
        "ok": True,
        "pack_id": manifest.get("id") or info.get("id") or _DEFAULT_PACK_ID,
        "remote_version": manifest.get("version") or info.get("version") or "",
        "installed_version": installed.get("version") or "",
        "base_url": base,
        "checked_files": checked,
        "changed_files": len(changed),
        "download_bytes": changed_bytes,
        "up_to_date": not changed,
        "active_pack": str(config.PACK_DIR) if config.PACK_DIR else "",
    }


def _download_one(item: tuple[str, dict[str, Any], Path], base: str) -> tuple[str, int]:
    rel, meta, destination = item
    expected = str(meta.get("sha256") or "").lower()
    expected_size = int(meta.get("size") or 0)
    if not expected or not 0 <= expected_size <= _MAX_BYTES:
        raise ValueError("invalid pack file metadata: " + rel)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".pack-tmp")
    url = base + "/" + urllib.parse.quote(rel, safe="/")
    req = urllib.request.Request(url, headers={"User-Agent": "GaoshuAI-PackUpdater/1"})
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=90) as response, temp.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                total += len(chunk)
                if total > expected_size + 1024 * 1024:
                    raise ValueError("pack file too large: " + rel)
                digest.update(chunk)
                handle.write(chunk)
        if total != expected_size or digest.hexdigest() != expected:
            raise ValueError("pack file hash mismatch: " + rel)
        os.replace(temp, destination)
        return rel, total
    finally:
        try:
            temp.unlink()
        except OSError:
            pass


def update() -> dict[str, Any]:
    """Synchronize changed pack files; returns a result suitable for the UI."""
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "error": "pack update already running"}
    try:
        latest = _fetch_json(config.PACK_UPDATE_URL)
        manifest, base, info = _manifest_for(latest)
        changed, changed_bytes, checked = _changed_files(manifest.get("files"))
        if not changed:
            result = {
                "ok": True,
                "updated": 0,
                "changed_files": 0,
                "checked_files": checked,
                "version": manifest.get("version") or "",
                "message": "教材包已是最新版本",
            }
        else:
            total = 0
            errors: list[str] = []
            with ThreadPoolExecutor(max_workers=6) as pool:
                futures = [pool.submit(_download_one, item, base) for item in changed]
                for future in futures:
                    try:
                        _, size = future.result()
                        total += size
                    except Exception as exc:  # network / hash failures
                        errors.append(str(exc))
            if errors:
                result = {
                    "ok": False,
                    "updated": len(changed) - len(errors),
                    "failed": len(errors),
                    "errors": errors[:8],
                    "message": "部分教材文件更新失败，已保留旧文件；可重试",
                }
            else:
                result = {
                    "ok": True,
                    "updated": len(changed),
                    "checked_files": checked,
                    "bytes": total,
                    "version": manifest.get("version") or "",
                    "message": "教材包更新完成，重新打开软件后生效",
                }
        if result.get("ok"):
            state = {
                "pack_id": manifest.get("id") or info.get("id") or _DEFAULT_PACK_ID,
                "version": manifest.get("version") or info.get("version") or "",
                "updated_at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
                "files": len(manifest.get("files") or {}),
            }
            _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            _STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    except Exception as exc:
        return {"ok": False, "error": str(exc), "message": "检查教材包更新失败"}
    finally:
        _LOCK.release()
