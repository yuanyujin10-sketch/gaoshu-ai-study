"""Android Android offline runtime bootstrap for the GaoshuAI FastAPI app."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import uvicorn

_HOME = Path(os.environ.get("HOME") or os.environ.get("TMPDIR") or ".")
_data_value = os.environ.get("GAOSHU_DATA_DIR")
DATA_DIR = Path(_data_value) if _data_value else (_HOME / "gaoshu-data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ["GAOSHU_DATA_DIR"] = str(DATA_DIR)

# Offline independent-account build: no share/survey gate and no 8100 dependency.
os.environ.setdefault("GAOSHU_ACCESS_GATE", "0")


def _seed_data() -> None:
    """Copy bundled seed JSON into writable app data on first run."""
    seed = Path(__file__).resolve().parent / "seed" / "data"
    if not seed.exists():
        return
    for item in seed.iterdir():
        target = DATA_DIR / item.name
        if item.is_dir():
            if not target.exists():
                shutil.copytree(item, target)
        elif item.is_file() and not target.exists():
            shutil.copy2(item, target)


_seed_data()

# Import after GAOSHU_DATA_DIR / access-gate env are set; app.config reads them at import.
from app.main import app  # noqa: E402


def start_server(port: int = 8765) -> None:
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(port),
        log_level="warning",
        access_log=False,
    )
