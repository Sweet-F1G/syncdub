"""End-to-end multilingual video dubbing pipeline."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from syncdub.audio import (
    PreparedSegmentAudio,
    compute_speech_activity_windows,
    convert_to_wav_44k_mono,
    extract_audio_tracks,
    extract_keyframes,
    fit_audio_to_window,
    mix_and_mux_video,
    probe_media,
)
from syncdub.models import (
    DubRequestConfig,
    DubScript,
    JobState,
    TTSProviderName,
)
from syncdub.providers import (
    EdgeTTSProvider,
    ElevenLabsTTSProvider,
    get_llm_provider,
)
from syncdub.providers.base import BaseTTSProvider

ProgressCallback = Callable[[JobState, int, str], None]


@dataclass
class DubResult:
    script: DubScript
    output_video: Path
    output_srt: Path
    script_json: Path
    duration: float


def build_tts_provider(config: DubRequestConfig) -> BaseTTSProvider:
    if config.tts_provider == TTSProviderName.ELEVENLABS:
        return ElevenLabsTTSProvider(
            api_key=config.elevenlabs_api_key,
            model_id=config.elevenlabs_model,
            stability=config.elevenlabs_stability,
            similarity_boost=config.elevenlabs_similarity,
        )
    return EdgeTTSProvider()


async def synthesize_and_render(
    *,
    input_video: Path,
    script: DubScript,
    config: DubRequestConfig,
    work_dir: Path,
    output_video: Path,
    output_srt: Path | None = None,
    orig_wav: Path | None = None,
    progress_cb: ProgressCallback | None = None,
) -> DubResult:
    """Synthesize TTS clips for a DubScript, fit timings, mix with ducking, and mux MP4."""
    work_dir.mkdir(parents=True, exist_ok=True)
    if orig_wav is None or not orig_wav.exists():
        if progress_cb:
            progress_cb(JobState.EXTRACTING, 12, "Extracting audio track from video...")
        orig_wav, _ = await asyncio.to_thread(extract_audio_tracks, input_video, work_dir)

    media_info = await asyncio.to_thread(probe_media, input_video)
    duration = media_info["duration"]
    if output_srt is None:
        output_srt = output_video.with_suffix(".srt")

    tts = build_tts_provider(config)
    seg_dir = work_dir / "tts_segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    segments = sorted(script.segments, key=lambda s: s.start)
    total = max(1, len(segments))

    # Synthesize with bounded concurrency (polite to TTS servers, fast overall)
    sem = asyncio.Semaphore(3)
    completed = 0

    async def _synth_one(idx: int, seg) -> tuple[int, Path]:
        nonlocal completed
        async with sem:
            out_stub = seg_dir / f"seg_{idx + 1:03d}_{seg.id}"
            mp3_path = await tts.synthesize(
                text=seg.spoken_text,
                out_path=out_stub,
                lang_code=config.target_lang,
                voice_id=config.voice_id,
                speaker=seg.speaker,
                gender=seg.gender,
                rate=seg.rate,
            )
            wav_path = mp3_path.with_suffix(".wav")
            if not wav_path.exists():
                await asyncio.to_thread(convert_to_wav_44k_mono, mp3_path, wav_path)
            completed += 1
            if progress_cb:
                pct = 55 + int((completed / total) * 30)
                progress_cb(
                    JobState.SYNTHESIZING,
                    pct,
                    f"Synthesizing voice ({tts.name}): {completed}/{total}",
                )
            return idx, wav_path

    if progress_cb:
        progress_cb(JobState.SYNTHESIZING, 55, f"Synthesizing {total} segments via {tts.name}...")

    synth_results = await asyncio.gather(*(_synth_one(i, s) for i, s in enumerate(segments)))
    wav_by_idx = dict(synth_results)

    if progress_cb:
        progress_cb(JobState.MIXING, 88, "Aligning timings, ducking background audio, and muxing MP4...")

    prepared: list[PreparedSegmentAudio] = []
    for idx, seg in enumerate(segments):
        next_start = segments[idx + 1].start if idx + 1 < len(segments) else duration
        max_avail = max(0.35, next_start - seg.start - 0.04)
        target_dur = max(0.35, seg.end - seg.start)

        audio_arr, sr, tempo = await asyncio.to_thread(
            fit_audio_to_window,
            wav_by_idx[idx],
            target_dur,
            max_avail,
            config.mix.max_speedup,
        )
        actual_end = min(duration, seg.start + (len(audio_arr) / sr))
        prepared.append(
            PreparedSegmentAudio(
                segment_id=seg.id,
                start=seg.start,
                orig_end=seg.end,
                actual_end=round(actual_end, 3),
                text=seg.translated_text,
                audio=audio_arr,
                gain=1.0,
                tempo=tempo,
            )
        )

    await asyncio.to_thread(
        mix_and_mux_video,
        input_video,
        orig_wav,
        prepared,
        output_video,
        output_srt,
        config.mix,
    )

    script_json = work_dir / "dub_script.json"
    script_json.write_text(script.model_dump_json(indent=2), encoding="utf-8")

    if progress_cb:
        progress_cb(JobState.DONE, 100, "Dubbed video ready!")

    return DubResult(
        script=script,
        output_video=output_video,
        output_srt=output_srt,
        script_json=script_json,
        duration=duration,
    )


async def dub_video_pipeline(
    *,
    input_video: Path,
    output_video: Path,
    config: DubRequestConfig,
    work_dir: Path,
    progress_cb: ProgressCallback | None = None,
) -> DubResult:
    """Run full pipeline: extract audio/frames -> subscription CLI translation -> TTS -> mix/mux."""
    work_dir.mkdir(parents=True, exist_ok=True)
    if progress_cb:
        progress_cb(JobState.EXTRACTING, 10, "Inspecting video & extracting audio tracks...")

    media = await asyncio.to_thread(probe_media, input_video)
    if not media["has_audio"]:
        raise RuntimeError("Input video does not contain an audio track.")
    duration = media["duration"]

    orig_wav, compact_mp3 = await asyncio.to_thread(extract_audio_tracks, input_video, work_dir)
    speech_windows = await asyncio.to_thread(compute_speech_activity_windows, orig_wav)

    keyframes: list[Path] = []
    if config.use_vision_frames and media["has_video"]:
        if progress_cb:
            progress_cb(JobState.EXTRACTING, 22, "Extracting keyframes for visual terminology context...")
        keyframes = await asyncio.to_thread(extract_keyframes, input_video, work_dir / "frames", 8)

    llm = get_llm_provider(config.llm_provider)
    if progress_cb:
        progress_cb(
            JobState.TRANSCRIBING,
            32,
            f"Transcribing & translating ({config.source_lang} -> {config.target_lang}) via {llm.name} CLI...",
        )

    script = await llm.generate_dub_script(
        audio_path=compact_mp3,
        work_dir=work_dir,
        duration_sec=duration,
        source_lang=config.source_lang,
        target_lang=config.target_lang,
        keyframes=keyframes,
        speech_windows=speech_windows,
        model=config.llm_model,
    )

    script_json = work_dir / "dub_script.json"
    script_json.write_text(script.model_dump_json(indent=2), encoding="utf-8")

    return await synthesize_and_render(
        input_video=input_video,
        script=script,
        config=config,
        work_dir=work_dir,
        output_video=output_video,
        output_srt=output_video.with_suffix(".srt"),
        orig_wav=orig_wav,
        progress_cb=progress_cb,
    )
