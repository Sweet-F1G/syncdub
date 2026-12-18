"""FastAPI Web Studio backend for SyncDub."""

from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from syncdub import __version__
from syncdub.audio import compute_speech_activity_windows, extract_audio_tracks, probe_media
from syncdub.config import LANGUAGES, get_language_name, get_settings
from syncdub.models import (
    DubRequestConfig,
    DubScript,
    JobProgress,
    JobState,
    LLMProviderName,
    MixConfig,
    TTSProviderName,
)
from syncdub.pipeline import dub_video_pipeline, synthesize_and_render
from syncdub.providers import EdgeTTSProvider, ElevenLabsTTSProvider, diagnose_providers
from syncdub.providers.base import ProviderError
from syncdub.providers.cli_llm import (
    build_multimodal_dub_prompt,
    extract_json_payload,
    parse_dub_script,
)

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="SyncDub Studio API",
    version=__version__,
    description="Multilingual AI video dubbing via subscription CLIs + Edge-TTS / ElevenLabs",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# In-memory job tracker backed by per-job folders in `work/jobs/<job_id>`
JOBS: dict[str, JobProgress] = {}
JOB_CONFIGS: dict[str, DubRequestConfig] = {}
JOB_FILES: dict[str, dict[str, Path]] = {}
_edge_provider = EdgeTTSProvider()


def _jobs_root() -> Path:
    root = get_settings().syncdub_work_dir / "jobs"
    root.mkdir(parents=True, exist_ok=True)
    return root


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/doctor")
async def api_doctor() -> dict:
    return {"providers": [p.model_dump() for p in diagnose_providers()]}


@app.get("/api/languages")
async def api_languages() -> dict:
    items = [
        {"code": code, **info}
        for code, info in LANGUAGES.items()
    ]
    return {"languages": items}


@app.get("/api/voices/edge")
async def api_edge_voices(lang: str | None = None) -> dict:
    try:
        voices = await _edge_provider.list_voices(lang_code=lang)
        return {"voices": [v.model_dump() for v in voices]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/voices/elevenlabs")
async def api_elevenlabs_voices(
    x_elevenlabs_key: str | None = Header(default=None, alias="X-ElevenLabs-Key"),
) -> dict:
    try:
        provider = ElevenLabsTTSProvider(api_key=x_elevenlabs_key)
        voices = await provider.list_voices()
        return {"voices": [v.model_dump() for v in voices]}
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/jobs", response_model=JobProgress)
async def create_dub_job(
    video: UploadFile = File(...),
    source_lang: str = Form("auto"),
    target_lang: str = Form("ru"),
    llm_provider: str = Form("auto"),
    llm_model: str = Form(""),
    tts_provider: str = Form("edge"),
    voice_id: str = Form(""),
    elevenlabs_api_key: str = Form(""),
    elevenlabs_model: str = Form("eleven_multilingual_v2"),
    elevenlabs_stability: float = Form(0.5),
    elevenlabs_similarity: float = Form(0.75),
    ambient_gain: float = Form(0.45),
    duck_gain: float = Form(0.10),
    burn_subtitles: bool = Form(False),
    clean_dub: bool = Form(False),
    use_vision_frames: bool = Form(True),
) -> JobProgress:
    job_id = uuid.uuid4().hex[:10]
    job_dir = _jobs_root() / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(video.filename or "input.mp4").suffix or ".mp4"
    input_path = job_dir / f"input{ext}"
    output_path = job_dir / f"dubbed_{target_lang}.mp4"
    srt_path = output_path.with_suffix(".srt")

    with input_path.open("wb") as out_f:
        shutil.copyfileobj(video.file, out_f)

    cfg = DubRequestConfig(
        source_lang=source_lang,
        target_lang=target_lang,
        llm_provider=LLMProviderName(llm_provider),
        llm_model=llm_model.strip() or None,
        tts_provider=TTSProviderName(tts_provider),
        voice_id=voice_id.strip() or None,
        elevenlabs_api_key=elevenlabs_api_key.strip() or None,
        elevenlabs_model=elevenlabs_model.strip() or "eleven_multilingual_v2",
        elevenlabs_stability=elevenlabs_stability,
        elevenlabs_similarity=elevenlabs_similarity,
        use_vision_frames=use_vision_frames,
        mix=MixConfig(
            ambient_gain=ambient_gain,
            duck_gain=duck_gain,
            burn_subtitles=burn_subtitles,
            remove_original_vocals=clean_dub,
        ),
    )

    progress = JobProgress(
        job_id=job_id,
        state=JobState.QUEUED,
        progress=2,
        message="Job queued...",
        original_video_url=f"/api/jobs/{job_id}/original",
    )
    JOBS[job_id] = progress
    JOB_CONFIGS[job_id] = cfg
    JOB_FILES[job_id] = {"dir": job_dir, "input": input_path, "output": output_path, "srt": srt_path}

    asyncio.create_task(_run_full_job(job_id))
    return progress


async def _run_full_job(job_id: str) -> None:
    progress = JOBS[job_id]
    cfg = JOB_CONFIGS[job_id]
    files = JOB_FILES[job_id]

    def on_progress(state: JobState, pct: int, msg: str) -> None:
        progress.state = state
        progress.progress = pct
        progress.message = msg

    try:
        result = await dub_video_pipeline(
            input_video=files["input"],
            output_video=files["output"],
            config=cfg,
            work_dir=files["dir"],
            progress_cb=on_progress,
        )
        progress.script = result.script
        progress.video_duration = result.duration
        progress.output_video_url = f"/api/jobs/{job_id}/video"
        progress.output_srt_url = f"/api/jobs/{job_id}/srt"
        progress.state = JobState.DONE
        progress.progress = 100
        progress.message = f"Ready ({len(result.script.segments)} segments synced)."
    except Exception as exc:
        progress.state = JobState.ERROR
        progress.error = str(exc)
        progress.message = f"Error: {exc}"


class RerenderRequest(BaseModel):
    script: DubScript
    tts_provider: TTSProviderName | None = None
    voice_id: str | None = None
    elevenlabs_api_key: str | None = None
    elevenlabs_model: str | None = None
    ambient_gain: float | None = None
    duck_gain: float | None = None
    burn_subtitles: bool | None = None
    clean_dub: bool | None = None


class BridgeRenderRequest(BaseModel):
    raw_json: str
    source_lang: str = "auto"
    target_lang: str = "en"
    tts_provider: TTSProviderName = TTSProviderName.EDGE
    voice_id: str | None = None
    elevenlabs_api_key: str | None = None
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = 0.5
    elevenlabs_similarity: float = 0.75
    ambient_gain: float = 0.45
    duck_gain: float = 0.10
    burn_subtitles: bool = False
    clean_dub: bool = False


@app.post("/api/bridge/extract")
async def bridge_extract(
    video: UploadFile = File(...),
    source_lang: str = Form("auto"),
    target_lang: str = Form("en"),
) -> dict:
    """Browser Chat Bridge step 1: extract MP3 + speech windows + ready-to-paste prompt."""
    job_id = uuid.uuid4().hex[:10]
    job_dir = _jobs_root() / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(video.filename or "input.mp4").suffix or ".mp4"
    input_path = job_dir / f"input{ext}"
    output_path = job_dir / f"dubbed_{target_lang}.mp4"
    srt_path = output_path.with_suffix(".srt")

    with input_path.open("wb") as out_f:
        shutil.copyfileobj(video.file, out_f)

    try:
        media = await asyncio.to_thread(probe_media, input_path)
        if not media["has_audio"]:
            raise HTTPException(status_code=400, detail="Uploaded video does not have an audio track.")
        orig_wav, compact_mp3 = await asyncio.to_thread(extract_audio_tracks, input_path, job_dir)
        windows = await asyncio.to_thread(compute_speech_activity_windows, orig_wav)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    prompt = build_multimodal_dub_prompt(
        audio_filename="original_audio.mp3 (attached)",
        frame_filenames=[],
        duration_sec=media["duration"],
        source_lang=source_lang,
        target_lang=target_lang,
        speech_windows=windows,
    )

    progress = JobProgress(
        job_id=job_id,
        state=JobState.QUEUED,
        progress=25,
        message=f"Extracted audio ({media['duration']:.1f}s). Paste JSON from ChatGPT/Claude/Gemini to render.",
        video_duration=media["duration"],
        original_video_url=f"/api/jobs/{job_id}/original",
    )
    JOBS[job_id] = progress
    JOB_CONFIGS[job_id] = DubRequestConfig(source_lang=source_lang, target_lang=target_lang)
    JOB_FILES[job_id] = {
        "dir": job_dir,
        "input": input_path,
        "output": output_path,
        "srt": srt_path,
        "mp3": compact_mp3,
    }

    return {
        "job_id": job_id,
        "duration_sec": round(media["duration"], 2),
        "speech_windows_count": len(windows),
        "audio_url": f"/api/bridge/{job_id}/audio",
        "prompt": prompt,
        "target_language_name": get_language_name(target_lang),
    }


@app.get("/api/bridge/{job_id}/audio")
async def bridge_download_audio(job_id: str) -> FileResponse:
    files = JOB_FILES.get(job_id)
    mp3 = files.get("mp3") if files else None
    if not mp3 or not mp3.exists():
        raise HTTPException(status_code=404, detail="Extracted MP3 not found")
    return FileResponse(mp3, media_type="audio/mpeg", filename=f"syncdub_{job_id}_audio.mp3")


@app.post("/api/bridge/{job_id}/render", response_model=JobProgress)
async def bridge_render(job_id: str, payload: BridgeRenderRequest) -> JobProgress:
    """Browser Chat Bridge step 2: parse pasted LLM JSON and render dubbed video."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Bridge job not found")

    try:
        parsed = extract_json_payload(payload.raw_json)
        script = parse_dub_script(parsed, source_lang=payload.source_lang, target_lang=payload.target_lang)
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cfg = DubRequestConfig(
        source_lang=payload.source_lang,
        target_lang=payload.target_lang,
        tts_provider=payload.tts_provider,
        voice_id=(payload.voice_id or "").strip() or None,
        elevenlabs_api_key=(payload.elevenlabs_api_key or "").strip() or None,
        elevenlabs_model=payload.elevenlabs_model.strip() or "eleven_multilingual_v2",
        elevenlabs_stability=payload.elevenlabs_stability,
        elevenlabs_similarity=payload.elevenlabs_similarity,
        mix=MixConfig(
            ambient_gain=payload.ambient_gain,
            duck_gain=payload.duck_gain,
            burn_subtitles=payload.burn_subtitles,
            remove_original_vocals=payload.clean_dub,
        ),
    )
    JOB_CONFIGS[job_id] = cfg
    JOB_FILES[job_id]["output"] = JOB_FILES[job_id]["dir"] / f"dubbed_{payload.target_lang}.mp4"
    JOB_FILES[job_id]["srt"] = JOB_FILES[job_id]["output"].with_suffix(".srt")

    progress = JOBS[job_id]
    progress.state = JobState.SYNTHESIZING
    progress.progress = 50
    progress.error = None
    progress.message = f"Parsed {len(script.segments)} segments. Synthesizing voiceover..."

    asyncio.create_task(_run_rerender_job(job_id, script))
    return progress


@app.post("/api/jobs/{job_id}/rerender", response_model=JobProgress)
async def rerender_job(job_id: str, payload: RerenderRequest) -> JobProgress:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")

    progress = JOBS[job_id]
    cfg = JOB_CONFIGS[job_id].model_copy(deep=True)
    if payload.tts_provider is not None:
        cfg.tts_provider = payload.tts_provider
    if payload.voice_id is not None:
        cfg.voice_id = payload.voice_id.strip() or None
    if payload.elevenlabs_api_key:
        cfg.elevenlabs_api_key = payload.elevenlabs_api_key.strip()
    if payload.elevenlabs_model:
        cfg.elevenlabs_model = payload.elevenlabs_model.strip()
    if payload.ambient_gain is not None:
        cfg.mix.ambient_gain = payload.ambient_gain
    if payload.duck_gain is not None:
        cfg.mix.duck_gain = payload.duck_gain
    if payload.burn_subtitles is not None:
        cfg.mix.burn_subtitles = payload.burn_subtitles
    if payload.clean_dub is not None:
        cfg.mix.remove_original_vocals = payload.clean_dub

    JOB_CONFIGS[job_id] = cfg
    progress.state = JobState.SYNTHESIZING
    progress.progress = 50
    progress.error = None
    progress.message = "Re-rendering with updated script..."

    asyncio.create_task(_run_rerender_job(job_id, payload.script))
    return progress


async def _run_rerender_job(job_id: str, script: DubScript) -> None:
    progress = JOBS[job_id]
    cfg = JOB_CONFIGS[job_id]
    files = JOB_FILES[job_id]

    def on_progress(state: JobState, pct: int, msg: str) -> None:
        progress.state = state
        progress.progress = pct
        progress.message = msg

    try:
        orig_wav = files["dir"] / "original_audio.wav"
        result = await synthesize_and_render(
            input_video=files["input"],
            script=script,
            config=cfg,
            work_dir=files["dir"],
            output_video=files["output"],
            output_srt=files["srt"],
            orig_wav=orig_wav if orig_wav.exists() else None,
            progress_cb=on_progress,
        )
        progress.script = result.script
        progress.video_duration = result.duration
        progress.output_video_url = f"/api/jobs/{job_id}/video?v={uuid.uuid4().hex[:6]}"
        progress.output_srt_url = f"/api/jobs/{job_id}/srt"
        progress.state = JobState.DONE
        progress.progress = 100
        progress.message = "Re-rendered successfully!"
    except Exception as exc:
        progress.state = JobState.ERROR
        progress.error = str(exc)
        progress.message = f"Error: {exc}"


@app.get("/api/jobs/{job_id}", response_model=JobProgress)
async def get_job(job_id: str) -> JobProgress:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]


@app.get("/api/jobs/{job_id}/original")
async def get_original_video(job_id: str) -> FileResponse:
    files = JOB_FILES.get(job_id)
    if not files or not files["input"].exists():
        raise HTTPException(status_code=404, detail="Original video not found")
    return FileResponse(files["input"], media_type="video/mp4")


@app.get("/api/jobs/{job_id}/video")
async def get_output_video(job_id: str) -> FileResponse:
    files = JOB_FILES.get(job_id)
    if not files or not files["output"].exists():
        raise HTTPException(status_code=404, detail="Dubbed video not ready")
    return FileResponse(
        files["output"],
        media_type="video/mp4",
        filename=files["output"].name,
    )


@app.get("/api/jobs/{job_id}/srt")
async def get_output_srt(job_id: str) -> FileResponse:
    files = JOB_FILES.get(job_id)
    if not files or not files["srt"].exists():
        raise HTTPException(status_code=404, detail="Subtitles not ready")
    return FileResponse(
        files["srt"],
        media_type="text/plain; charset=utf-8",
        filename=files["srt"].name,
    )
