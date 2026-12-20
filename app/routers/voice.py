"""本地语音转文字（Vosk 中文模型）。浏览器录制 WAV 后提交到这里。"""
from __future__ import annotations

import io
import json
import os
import wave
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..deps import active_user

router = APIRouter(prefix="/api/voice", tags=["voice"])

_MODEL = None
_MODEL_ERROR = ""


def _model_dir() -> Path:
    env = (os.environ.get("GAOSHU_VOSK_MODEL") or "").strip()
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "data" / "voice-model" / "vosk-model-small-cn-0.22"


def _get_model():
    global _MODEL, _MODEL_ERROR
    if _MODEL is not None:
        return _MODEL
    if _MODEL_ERROR:
        raise RuntimeError(_MODEL_ERROR)
    try:
        import vosk  # type: ignore
    except Exception as e:  # noqa: BLE001
        _MODEL_ERROR = "未安装 vosk"
        raise RuntimeError(_MODEL_ERROR) from e
    d = _model_dir()
    if not d.exists():
        _MODEL_ERROR = "尚未下载中文语音模型"
        raise RuntimeError(_MODEL_ERROR)
    try:
        vosk.SetLogLevel(-1)
        _MODEL = vosk.Model(str(d))
        return _MODEL
    except Exception as e:  # noqa: BLE001
        _MODEL_ERROR = "语音模型加载失败：" + str(e)
        raise RuntimeError(_MODEL_ERROR) from e


@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...), user: dict = Depends(active_user)):
    raw = await audio.read()
    if not raw:
        raise HTTPException(400, "没有收到音频")
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(400, "录音太长，请控制在 20MB 以内")
    try:
        import vosk  # type: ignore
    except Exception:
        raise HTTPException(503, detail={"code": "voice_unavailable", "message": "本地语音识别组件未安装"})
    try:
        model = _get_model()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, detail={"code": "voice_unavailable", "message": str(e)})
    try:
        with wave.open(io.BytesIO(raw), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() != 16000:
                raise HTTPException(400, "音频需要是 16kHz 单声道 16 位 WAV")
            frames = w.readframes(w.getnframes())
        rec = vosk.KaldiRecognizer(model, 16000)
        rec.AcceptWaveform(frames)
        out = json.loads(rec.FinalResult() or "{}")
        text = (out.get("text") or "").replace(" ", "").strip()
        return {"text": text}
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, "语音识别失败：" + str(e))
