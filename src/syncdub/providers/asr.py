"""Optional offline ASR via faster-whisper for text-only subscription CLIs (Claude/Codex)."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def has_faster_whisper() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def transcribe_with_faster_whisper(
    audio_path: Path,
    source_lang: str = "auto",
    model_size: str = "small",
) -> tuple[str, list[dict]]:
    """Transcribe audio locally using faster-whisper, returning (detected_lang, segments)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Local ASR requires faster-whisper. Install with `pip install 'syncdub[asr]'`, "
            "or use `--provider gemini` which transcribes audio natively."
        ) from exc

    model = WhisperModel(model_size, device="auto", compute_type="int8")
    lang_arg = None if source_lang.lower() == "auto" else source_lang.lower().split("-")[0]
    seg_iter, info = model.transcribe(
        str(audio_path),
        language=lang_arg,
        vad_filter=True,
        beam_size=5,
    )
    segments: list[dict] = []
    for idx, seg in enumerate(seg_iter, 1):
        text = seg.text.strip()
        if not text:
            continue
        segments.append({
            "id": f"{idx:02d}",
            "start": round(float(seg.start), 2),
            "end": round(float(seg.end), 2),
            "text": text,
        })
    detected = getattr(info, "language", source_lang) or source_lang
    return detected, segments
