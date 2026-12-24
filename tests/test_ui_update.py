"""UI-only overlay updates: changed files, package fallback, rollback."""
import hashlib
import json

from app import config, ui_update


def _meta(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def _setup(monkeypatch, tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "index.html").write_text("<html>old</html>", encoding="utf-8")
    (package / "app.js").write_text("console.log('old')", encoding="utf-8")
    (package / "ui-version.json").write_text('{"version":"1.1.7"}', encoding="utf-8")
    ui_root = tmp_path / "ui"
    monkeypatch.setattr(config, "STATIC_DIR", package)
    monkeypatch.setattr(config, "UI_ROOT", ui_root)
    ui_update.reset_cache()
    return package, ui_root


def test_ui_update_downloads_only_changed_files_and_rolls_back(monkeypatch, tmp_path):
    package, ui_root = _setup(monkeypatch, tmp_path)
    new_app = b"console.log('new')"
    new_version = b'{"version":"1.1.7.1"}'
    manifest = {
        "version": "1.1.7.1",
        "base_url": "https://example.invalid/ui/1.1.7.1",
        "files": {
            "index.html": _meta((package / "index.html").read_bytes()),
            "app.js": _meta(new_app),
            "ui-version.json": _meta(new_version),
        },
    }
    monkeypatch.setattr(ui_update, "_fetch_json", lambda url, timeout=20: manifest)
    downloads = {}

    def fake_download(url, destination, expected_sha, expected_size):
        data = new_app if destination.name == "app.js" else new_version
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        downloads[destination.name] = url

    monkeypatch.setattr(ui_update, "_download_file", fake_download)

    result = ui_update.update()
    assert result["ok"] is True
    assert result["updated"] == 2
    assert result["version"] == "1.1.7.1"
    assert set(downloads) == {"app.js", "ui-version.json"}
    assert ui_update.active_version() == "1.1.7.1"
    assert ui_update.find_static_file("app.js").read_text(encoding="utf-8") == "console.log('new')"
    assert ui_update.find_static_file("index.html").read_text(encoding="utf-8") == "<html>old</html>"
    assert ui_update.current_status()["previous_version"] == "1.1.7"

    rollback = ui_update.rollback()
    assert rollback["ok"] is True
    assert rollback["version"] == "1.1.7"
    assert ui_update.active_version() == "1.1.7"
    assert ui_update.find_static_file("app.js").read_text(encoding="utf-8") == "console.log('old')"

    again = ui_update.update()
    assert again["ok"] is False
    assert again["error"] == "skipped"


def test_ui_status_rejects_older_manifest(monkeypatch, tmp_path):
    package, _ = _setup(monkeypatch, tmp_path)
    manifest = {
        "version": "1.1.6",
        "base_url": "https://example.invalid/ui/1.1.6",
        "files": {"index.html": _meta((package / "index.html").read_bytes())},
    }
    monkeypatch.setattr(ui_update, "_fetch_json", lambda url, timeout=20: manifest)
    result = ui_update.update()
    assert result["ok"] is True
    assert result["updated"] == 0
    assert result["version"] == "1.1.7"
