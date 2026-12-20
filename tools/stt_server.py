#!/usr/bin/env python3
"""Local OpenAI-compatible speech-to-text service for Jhow tenants.

The old ``local_command`` transcription loaded faster-whisper for every voice
clip (about 8 seconds of model startup on the 2-CPU VPS) before transcribing.
This service keeps one ``small`` int8 model warm and shares it across tenants
through ``http://127.0.0.1:8790/v1/audio/transcriptions``. Audio never leaves
the host.
"""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

logger = logging.getLogger("jhow-stt")

MODEL_NAME = os.environ.get("JHOW_STT_MODEL", "small")
MODELS_DIR = Path(os.environ.get("JHOW_STT_MODELS_DIR", "/opt/whisper-models"))
MAX_AUDIO_BYTES = 24 * 1024 * 1024
MODEL_LOCK = threading.Lock()
_MODEL: Any = None

_AUDIO_SUFFIXES = {".aac", ".aiff", ".flac", ".m4a", ".mp3", ".mp4", ".oga", ".ogg", ".opus", ".wav", ".webm"}


def _load_model() -> Any:
    global _MODEL
    with MODEL_LOCK:
        if _MODEL is None:
            from faster_whisper import WhisperModel

            _MODEL = WhisperModel(
                MODEL_NAME,
                device="cpu",
                compute_type="int8",
                download_root=str(MODELS_DIR),
                local_files_only=True,
            )
        return _MODEL


def _decode(path: Path, language: str, prompt: str) -> str:
    with MODEL_LOCK:
        model = _MODEL
        if model is None:
            raise RuntimeError("speech model is not loaded")
        segments, _info = model.transcribe(
            str(path),
            language=language or None,
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
        )
        return " ".join(str(segment.text).strip() for segment in segments if str(segment.text).strip()).strip()


async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"ok": True, "model": MODEL_NAME, "loaded": _MODEL is not None})


async def transcribe(request: Request) -> JSONResponse:
    tmp_path: Path | None = None
    try:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": {"message": "missing file"}}, status_code=400)
        data = await upload.read()
        if not data:
            return JSONResponse({"error": {"message": "empty file"}}, status_code=400)
        if len(data) > MAX_AUDIO_BYTES:
            return JSONResponse({"error": {"message": "file too large"}}, status_code=413)
        language = str(form.get("language") or "pt").strip().lower()
        prompt = str(form.get("prompt") or "").strip()
        suffix = Path(str(getattr(upload, "filename", "") or "voice")).suffix.lower()
        if suffix not in _AUDIO_SUFFIXES:
            suffix = ".audio"
        with tempfile.NamedTemporaryFile(prefix="jhow-stt-", suffix=suffix, delete=False) as handle:
            handle.write(data)
            tmp_path = Path(handle.name)
        text = await asyncio.to_thread(_decode, tmp_path, language, prompt)
        return JSONResponse({"text": text, "language": language})
    except Exception:
        logger.exception("speech-to-text failed")
        return JSONResponse({"error": {"message": "transcription failed"}}, status_code=500)
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


app = Starlette(routes=[
    Route("/v1/audio/transcriptions", transcribe, methods=["POST"]),
    Route("/health", health, methods=["GET"]),
])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logger.info("loading %s from %s", MODEL_NAME, MODELS_DIR)
    _load_model()
    logger.info("model ready; listening on 127.0.0.1:8790")
    uvicorn.run(app, host="127.0.0.1", port=8790, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
