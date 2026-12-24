"""UI-only hot updater.

The Windows engine (C# shell, Python runtime and backend) still ships in the
installer.  This module updates only the static web UI in the user's data
directory and serves it as an overlay on top of the packaged ``app/static``.
Files are compared by SHA-256, so a UI release downloads only changed files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from . import config
from .platform import APP_VERSION

_LOCK = threading.Lock()
_AUTO_STARTED = False
_STATE: dict[str, Any] | None = None
_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,80}$")
_MAX_BYTES = 2 * 1024 * 1024 * 1024


def _state_path() -> Path:
    return config.UI_ROOT / "active.json"


def _versions_dir() -> Path:
    return config.UI_ROOT / "versions"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_key(value: Any) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", str(value or "")))


def _safe_version(value: Any) -> str:
    version = str(value or "").strip()
    if not _VERSION_RE.fullmatch(version) or ".." in version:
        raise ValueError("界面版本号不合法")
    return version


def _safe_rel(value: Any) -> str | None:
    rel = str(value or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or rel.endswith("/"):
        return None
    parts = PurePosixPath(rel).parts
    if any(part in ("..", "") for part in parts):
        return None
    if any(part == "." for part in parts):
        return None
    return rel


def packaged_version() -> str:
    meta = config.STATIC_DIR / "ui-version.json"
    try:
        value = json.loads(meta.read_text(encoding="utf-8-sig"))
        version = str(value.get("version") or "").strip()
        if version:
            return version
    except (OSError, ValueError, TypeError):
        pass
    return str(APP_VERSION or "0.0.0")


def reset_cache() -> None:
    global _STATE
    _STATE = None


def _load_state_file() -> dict[str, Any]:
    path = _state_path()
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _state() -> dict[str, Any]:
    global _STATE
    if _STATE is None:
        _STATE = _load_state_file()
    return _STATE


def _write_state(state: dict[str, Any]) -> None:
    global _STATE
    config.UI_ROOT.mkdir(parents=True, exist_ok=True)
    path = _state_path()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    _STATE = state


def _state_overlay() -> tuple[Path | None, str]:
    state = _state()
    path_text = str(state.get("path") or "").strip()
    version = str(state.get("version") or "").strip()
    if not path_text or not version:
        return None, packaged_version()
    try:
        root = config.UI_ROOT.resolve()
        candidate = (config.UI_ROOT / path_text).resolve()
        candidate.relative_to(root)
    except (OSError, ValueError):
        return None, packaged_version()
    if not candidate.is_dir():
        return None, packaged_version()
    if _version_key(version) <= _version_key(packaged_version()):
        return None, packaged_version()
    return candidate, version


def active_version() -> str:
    overlay, version = _state_overlay()
    return version if overlay is not None else packaged_version()


def static_roots() -> list[Path]:
    overlay, _ = _state_overlay()
    roots: list[Path] = []
    if overlay is not None:
        roots.append(overlay)
    roots.append(config.STATIC_DIR)
    return roots


def find_static_file(rel: str) -> Path | None:
    safe = _safe_rel(rel)
    if not safe:
        return None
    for root in static_roots():
        candidate = root / safe
        if candidate.is_file():
            return candidate
    return None


def _fetch_json(url: str, timeout: float = 20) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "GaoshuAI-UIUpdater/1", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("界面清单格式不正确")
    return value


def _manifest(timeout: float = 20) -> dict[str, Any]:
    value = _fetch_json(config.UI_UPDATE_URL, timeout=timeout)
    version = _safe_version(value.get("version"))
    files = value.get("files")
    if not isinstance(files, dict):
        raise ValueError("界面清单缺少 files")
    base_url = str(value.get("base_url") or "").strip().rstrip("/")
    if not base_url:
        raise ValueError("界面清单缺少 base_url")
    min_engine = str(value.get("min_engine") or "").strip()
    if min_engine and _version_key(APP_VERSION) < _version_key(min_engine):
        raise ValueError(f"界面更新需要引擎 {min_engine}，当前为 {APP_VERSION}")
    clean: dict[str, dict[str, Any]] = {}
    for rel, meta in files.items():
        safe = _safe_rel(rel)
        if not safe or not isinstance(meta, dict):
            continue
        expected = str(meta.get("sha256") or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"界面文件校验值不合法：{safe}")
        try:
            size = int(meta.get("size") or 0)
        except (TypeError, ValueError):
            raise ValueError(f"界面文件大小不合法：{safe}")
        if size < 0 or size > _MAX_BYTES:
            raise ValueError(f"界面文件大小超出范围：{safe}")
        clean[safe] = {"sha256": expected, "size": size}
    if not clean:
        raise ValueError("界面清单没有文件")
    return {"version": version, "base_url": base_url, "files": clean}


def _effective_path(rel: str) -> Path | None:
    for root in static_roots():
        candidate = root / rel
        if candidate.is_file():
            return candidate
    return None


def _changed_files(manifest: dict[str, Any]) -> tuple[list[tuple[str, dict[str, Any]]], int]:
    changed: list[tuple[str, dict[str, Any]]] = []
    total = 0
    for rel, meta in manifest["files"].items():
        current = _effective_path(rel)
        if current is None or current.stat().st_size != meta["size"] or _sha256(current) != meta["sha256"]:
            changed.append((rel, meta))
            total += meta["size"]
    return changed, total


def _download_file(url: str, destination: Path, expected_sha: str, expected_size: int) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "GaoshuAI-UIUpdater/1"})
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(destination.suffix + ".part")
    total = 0
    with urllib.request.urlopen(request, timeout=120) as response, tmp.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > _MAX_BYTES:
                tmp.unlink(missing_ok=True)
                raise ValueError("界面文件过大")
            handle.write(chunk)
    if total != expected_size:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"界面文件大小不一致：{destination.name}")
    digest = _sha256(tmp)
    if digest != expected_sha:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"界面文件校验失败：{destination.name}")
    os.replace(tmp, destination)


def _validate_tree(root: Path, manifest: dict[str, Any]) -> None:
    for rel, meta in manifest["files"].items():
        candidate = root / rel
        if not candidate.is_file():
            candidate = config.STATIC_DIR / rel
        if not candidate.is_file():
            raise ValueError(f"界面文件缺失：{rel}")
        if candidate.stat().st_size != meta["size"] or _sha256(candidate) != meta["sha256"]:
            raise ValueError(f"界面文件校验失败：{rel}")
    if not (root / "index.html").is_file() and not (config.STATIC_DIR / "index.html").is_file():
        raise ValueError("界面缺少 index.html")


def _prune_versions(state: dict[str, Any]) -> None:
    keep: set[str] = set()
    if state.get("path"):
        keep.add(str(state["path"]))
    for item in state.get("history") or []:
        if isinstance(item, dict) and item.get("path"):
            keep.add(str(item["path"]))
    versions = _versions_dir()
    if not versions.is_dir():
        return
    for directory in versions.iterdir():
        if not directory.is_dir():
            continue
        rel = directory.relative_to(config.UI_ROOT).as_posix()
        if rel not in keep:
            shutil.rmtree(directory, ignore_errors=True)


def current_status() -> dict[str, Any]:
    overlay, version = _state_overlay()
    state = _state()
    history = state.get("history") if isinstance(state.get("history"), list) else []
    previous = history[0].get("version") if history and isinstance(history[0], dict) else ""
    return {
        "ok": True,
        "current_version": version,
        "packaged_version": packaged_version(),
        "active_overlay": str(overlay) if overlay is not None else "",
        "previous_version": previous or "",
        "skipped_versions": list(state.get("skip_versions") or []),
    }


def status() -> dict[str, Any]:
    try:
        manifest = _manifest()
    except Exception as exc:
        return {"ok": False, "error": str(exc), "current_version": active_version(), "up_to_date": True}
    current = active_version()
    changed, total = _changed_files(manifest)
    up_to_date = _version_key(manifest["version"]) <= _version_key(current)
    return {
        "ok": True,
        "current_version": current,
        "latest_version": manifest["version"],
        "changed_files": len(changed),
        "download_bytes": total,
        "up_to_date": up_to_date or not changed,
    }


def update(force: bool = False) -> dict[str, Any]:
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "error": "busy", "message": "界面更新正在进行，请稍后再试"}
    try:
        try:
            manifest = _manifest()
        except Exception as exc:
            return {"ok": False, "error": str(exc), "message": "检查界面更新失败"}
        current = active_version()
        latest = manifest["version"]
        if not force and _version_key(latest) <= _version_key(current):
            return {"ok": True, "updated": 0, "bytes": 0, "version": current, "message": "当前界面已是最新版本"}
        state = _state()
        skipped = state.get("skip_versions") if isinstance(state.get("skip_versions"), list) else []
        if not force and latest in skipped:
            return {"ok": False, "error": "skipped", "message": "该界面版本已回滚，已暂停自动更新"}
        changed, total = _changed_files(manifest)
        if not changed:
            return {"ok": True, "updated": 0, "bytes": 0, "version": current, "message": "当前界面已是最新版本"}
        config.UI_ROOT.mkdir(parents=True, exist_ok=True)
        _versions_dir().mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=".ui-", dir=str(_versions_dir())))
        try:
            overlay, _ = _state_overlay()
            if overlay is not None:
                shutil.copytree(overlay, temp, dirs_exist_ok=True)
            manifest_files = set(manifest["files"])
            for child in list(temp.rglob("*")):
                if child.is_file() and child.relative_to(temp).as_posix() not in manifest_files:
                    child.unlink(missing_ok=True)
            for rel, meta in changed:
                _download_file(
                    manifest["base_url"] + "/" + rel,
                    temp / rel,
                    meta["sha256"],
                    meta["size"],
                )
            _validate_tree(temp, manifest)
            target = _versions_dir() / _safe_version(latest)
            if target.exists():
                raise ValueError("目标界面版本目录已存在")
            os.replace(temp, target)
            previous = {
                "version": current,
                "path": overlay.relative_to(config.UI_ROOT).as_posix() if overlay is not None else None,
            }
            history = [previous]
            for item in state.get("history") or []:
                if isinstance(item, dict) and item != previous:
                    history.append(item)
            new_state = {
                "version": latest,
                "path": target.relative_to(config.UI_ROOT).as_posix(),
                "history": history[:3],
                "skip_versions": skipped,
                "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            _write_state(new_state)
            _prune_versions(new_state)
            return {
                "ok": True,
                "updated": len(changed),
                "bytes": total,
                "version": latest,
                "previous_version": current,
                "message": "界面更新完成，刷新页面或重新打开软件后生效",
            }
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
    except Exception as exc:
        return {"ok": False, "error": str(exc), "message": "界面更新失败"}
    finally:
        _LOCK.release()


def rollback() -> dict[str, Any]:
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "error": "busy", "message": "界面更新正在进行，请稍后再试"}
    try:
        state = _state()
        history = [item for item in (state.get("history") or []) if isinstance(item, dict)]
        if not history:
            return {"ok": False, "error": "no_previous", "message": "没有可回滚的界面版本"}
        previous = history[0]
        rest = history[1:]
        current = str(state.get("version") or "")
        skipped = list(state.get("skip_versions") or [])
        if current and current not in skipped:
            skipped.append(current)
        path_value = previous.get("path")
        new_state = {
            "version": str(previous.get("version") or packaged_version()),
            "path": path_value,
            "history": rest,
            "skip_versions": skipped,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        _write_state(new_state)
        return {
            "ok": True,
            "version": new_state["version"],
            "message": "界面已回滚，刷新页面或重新打开软件后生效",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "message": "回滚界面失败"}
    finally:
        _LOCK.release()


def _auto_update_worker() -> None:
    time.sleep(0.5)
    try:
        update()
    except Exception:
        pass


def start_auto_update() -> None:
    global _AUTO_STARTED
    if not config.UI_AUTO_UPDATE or _AUTO_STARTED:
        return
    _AUTO_STARTED = True
    threading.Thread(target=_auto_update_worker, name="gaoshu-ui-update", daemon=True).start()
