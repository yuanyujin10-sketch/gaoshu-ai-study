"""下载并解压 Vosk 中文小模型（用于本地语音输入）。幂等：已存在就跳过。"""
from __future__ import annotations

import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("GAOSHU_DATA_DIR") or (BASE_DIR / "data"))
MODEL_DIR = DATA_DIR / "voice-model" / "vosk-model-small-cn-0.22"
URL = "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip"


def main() -> int:
    if MODEL_DIR.exists():
        print("语音模型已存在：", MODEL_DIR)
        return 0
    tmp = DATA_DIR / "voice-model" / "vosk-model-small-cn-0.22.zip"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not tmp.exists() or tmp.stat().st_size < 30 * 1024 * 1024:
            print("正在下载中文语音模型（约 42MB）…")
            urllib.request.urlretrieve(URL, tmp)
        print("正在解压…")
        with zipfile.ZipFile(tmp, "r") as z:
            z.extractall(tmp.parent)
        if not MODEL_DIR.exists():
            # 有些压缩包顶层目录名不同，兜底找一下
            found = next((p for p in tmp.parent.iterdir() if p.is_dir() and p.name.startswith("vosk-model")), None)
            if found and found != MODEL_DIR:
                shutil.move(str(found), str(MODEL_DIR))
        print("语音模型已就绪：", MODEL_DIR)
        try:
            tmp.unlink()
        except OSError:
            pass
        return 0
    except Exception as e:  # noqa: BLE001
        print("语音模型下载失败（不影响其他功能；可稍后重试）：", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
