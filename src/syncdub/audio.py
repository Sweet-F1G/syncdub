"""FFmpeg audio/video processing, timing alignment, ducking, and SRT export."""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from syncdub.config import resolve_binary
from syncdub.models import DubScript, MixConfig


class AudioProcessingError(RuntimeError):
    """Raised when ffmpeg/ffprobe or audio processing fails."""


def _ffmpeg() -> str:
    path = resolve_binary("ffmpeg")
    if not path:
        raise AudioProcessingError("ffmpeg not found on PATH. Install it (e.g. `brew install ffmpeg`).")
    return path


def _ffprobe() -> str:
    path = resolve_binary("ffprobe")
    if not path:
        raise AudioProcessingError("ffprobe not found on PATH. Install ffmpeg.")
    return path


def run_cmd(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AudioProcessingError(f"Command failed ({' '.join(cmd[:4])}): {proc.stderr[-600:]}")
    return proc.stdout


def probe_media(video_path: Path) -> dict:
    """Return duration, resolution, and audio/video stream metadata."""
    out = run_cmd([
        _ffprobe(), "-v", "error",
        "-show_format", "-show_streams",
        "-of", "json",
        str(video_path),
    ])
    data = json.loads(out)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "duration": float(fmt.get("duration", 0.0)),
        "size_bytes": int(fmt.get("size", 0)),
        "width": int(v_stream["width"]) if v_stream and "width" in v_stream else None,
        "height": int(v_stream["height"]) if v_stream and "height" in v_stream else None,
        "has_audio": a_stream is not None,
        "has_video": v_stream is not None,
    }


def extract_audio_tracks(video_path: Path, work_dir: Path) -> tuple[Path, Path]:
    """Extract lossless stereo WAV (for mixing) and compact MP3 (for LLM/ASR)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    wav_path = work_dir / "original_audio.wav"
    mp3_path = work_dir / "original_audio.mp3"

    run_cmd([
        _ffmpeg(), "-y", "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
        str(wav_path),
    ])
    run_cmd([
        _ffmpeg(), "-y", "-i", str(wav_path),
        "-c:a", "libmp3lame", "-q:a", "3", "-ac", "1", "-ar", "16000",
        str(mp3_path),
    ])
    return wav_path, mp3_path


def extract_keyframes(video_path: Path, frames_dir: Path, max_frames: int = 8) -> list[Path]:
    """Extract evenly spaced JPEG keyframes for visual context (screens, slides, labels)."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    info = probe_media(video_path)
    duration = max(info["duration"], 1.0)
    count = min(max_frames, max(2, int(duration // 10) + 1))

    frames: list[Path] = []
    for idx in range(count):
        ts = min(duration - 0.2, (idx + 0.5) * (duration / count))
        ts = max(0.0, ts)
        out_jpg = frames_dir / f"frame_{idx + 1:02d}_{int(ts):03d}s.jpg"
        run_cmd([
            _ffmpeg(), "-y", "-ss", f"{ts:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale='min(720,iw)':-2", "-q:v", "4",
            str(out_jpg),
        ])
        if out_jpg.exists():
            frames.append(out_jpg)
    return frames


def compute_speech_activity_windows(
    wav_path: Path,
    frame_sec: float = 0.25,
    min_silence_sec: float = 0.45,
) -> list[tuple[float, float]]:
    """Estimate rough speech-active time windows using adaptive RMS thresholding."""
    sr, mono = load_wav_mono_float(wav_path)
    step = max(1, int(sr * frame_sec))
    dbs: list[float] = []
    for i in range(0, len(mono), step):
        chunk = mono[i : i + step]
        if len(chunk) == 0:
            break
        rms = float(np.sqrt(np.mean(chunk * chunk)) + 1e-9)
        dbs.append(20.0 * math.log10(rms))

    if not dbs:
        return []

    arr = np.array(dbs)
    noise_floor = float(np.percentile(arr, 20))
    peak_level = float(np.percentile(arr, 95))
    thresh = noise_floor + max(6.0, (peak_level - noise_floor) * 0.35)

    active = arr > thresh
    windows: list[tuple[float, float]] = []
    start_idx: int | None = None
    silence_frames = 0
    max_gap = max(1, int(round(min_silence_sec / frame_sec)))

    for idx, is_act in enumerate(active):
        if is_act:
            if start_idx is None:
                start_idx = idx
            silence_frames = 0
        elif start_idx is not None:
            silence_frames += 1
            if silence_frames >= max_gap:
                end_idx = idx - silence_frames + 1
                windows.append((round(start_idx * frame_sec, 2), round(end_idx * frame_sec, 2)))
                start_idx = None
                silence_frames = 0

    if start_idx is not None:
        windows.append((round(start_idx * frame_sec, 2), round(len(active) * frame_sec, 2)))

    return windows


def load_wav_mono_float(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        nc = w.getnchannels()
        n = w.getnframes()
        raw = w.readframes(n)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if nc == 2:
        arr = arr.reshape(-1, 2).mean(axis=1)
    return sr, arr


def write_wav_mono_float(path: Path, sr: int, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())


def convert_to_wav_44k_mono(src_audio: Path, dst_wav: Path) -> None:
    run_cmd([
        _ffmpeg(), "-y", "-i", str(src_audio),
        "-ar", "44100", "-ac", "1", "-acodec", "pcm_s16le",
        str(dst_wav),
    ])


def trim_silence(audio: np.ndarray, sr: int, thresh_db: float = -42.0, pad_ms: int = 20) -> np.ndarray:
    """Trim leading and trailing silence from a synthesized clip."""
    if len(audio) == 0:
        return audio
    thresh = 10.0 ** (thresh_db / 20.0)
    mask = np.abs(audio) > thresh
    if not np.any(mask):
        return audio
    idx = np.where(mask)[0]
    pad = int(sr * pad_ms / 1000.0)
    start = max(0, int(idx[0]) - pad)
    end = min(len(audio), int(idx[-1]) + pad)
    return audio[start:end]


def fit_audio_to_window(
    wav_path: Path,
    target_duration: float,
    max_available: float,
    max_speedup: float = 1.28,
) -> tuple[np.ndarray, int, float]:
    """Trim silence and gently time-stretch only when a clip overflows its slot."""
    sr, audio = load_wav_mono_float(wav_path)
    audio = trim_silence(audio, sr, pad_ms=22)
    dur = len(audio) / sr

    tempo = 1.0
    if dur > max_available and max_available > 0.15:
        tempo = min(max_speedup, (dur / max_available) * 1.02)
    elif dur > target_duration * 1.15 and dur > 1.2 and target_duration > 0.3:
        tempo = min(min(1.16, max_speedup), dur / (target_duration * 1.08))

    if tempo > 1.015:
        trim_path = wav_path.with_name(f"{wav_path.stem}_trim.wav")
        fit_path = wav_path.with_name(f"{wav_path.stem}_fit.wav")
        write_wav_mono_float(trim_path, sr, audio)
        run_cmd([
            _ffmpeg(), "-y", "-i", str(trim_path),
            "-af", f"atempo={tempo:.4f}",
            "-ar", str(sr), "-ac", "1",
            str(fit_path),
        ])
        sr, audio = load_wav_mono_float(fit_path)
        audio = trim_silence(audio, sr, pad_ms=15)

    return audio, sr, tempo


@dataclass
class PreparedSegmentAudio:
    segment_id: str
    start: float
    orig_end: float
    actual_end: float
    text: str
    audio: np.ndarray
    gain: float = 1.0
    tempo: float = 1.0


def format_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1_000
    ms %= 1_000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(segments: list[PreparedSegmentAudio], out_srt: Path) -> Path:
    lines: list[str] = []
    for idx, seg in enumerate(segments, 1):
        lines.append(str(idx))
        lines.append(f"{format_srt_time(seg.start)} --> {format_srt_time(seg.actual_end)}")
        lines.append(seg.text)
        lines.append("")
    out_srt.write_text("\n".join(lines), encoding="utf-8")
    return out_srt


def build_ducking_envelope(
    total_samples: int,
    sr: int,
    segments: list[PreparedSegmentAudio],
    ambient_gain: float = 0.45,
    duck_gain: float = 0.10,
) -> np.ndarray:
    """Create a smooth raised-cosine ducking envelope for the original soundtrack."""
    duck = np.full(total_samples, float(ambient_gain), dtype=np.float32)
    ramp = int(0.090 * sr)
    pad = int(0.110 * sr)

    for seg in segments:
        d_start = max(0, int(round(seg.start * sr)) - pad)
        d_end = min(total_samples, int(round(max(seg.actual_end, seg.orig_end) * sr)) + pad)

        r_in_start = max(0, d_start - ramp)
        r_out_end = min(total_samples, d_end + ramp)

        if d_start > r_in_start:
            t = np.linspace(0.0, math.pi, d_start - r_in_start, dtype=np.float32)
            curve = duck_gain + (duck[r_in_start:d_start] - duck_gain) * 0.5 * (1.0 + np.cos(t))
            duck[r_in_start:d_start] = np.minimum(duck[r_in_start:d_start], curve)

        duck[d_start:d_end] = np.minimum(duck[d_start:d_end], duck_gain)

        if r_out_end > d_end:
            t = np.linspace(0.0, math.pi, r_out_end - d_end, dtype=np.float32)
            curve = duck_gain + (duck[d_end:r_out_end] - duck_gain) * 0.5 * (1.0 - np.cos(t))
            duck[d_end:r_out_end] = np.minimum(duck[d_end:r_out_end], curve)

    return duck


def has_demucs() -> bool:
    """Return True if optional Demucs vocal separation is installed."""
    return resolve_binary("demucs") is not None or importlib.util.find_spec("demucs") is not None


def separate_background_stem(orig_wav: Path, work_dir: Path) -> Path:
    """Use Demucs (`--two-stems=vocals`) to extract a vocal-free background/SFX track."""
    cached = work_dir / "background_no_vocals.wav"
    if cached.exists() and cached.stat().st_size > 1024:
        return cached

    if not has_demucs():
        raise AudioProcessingError(
            "Clean Dub mode requires Demucs. Install it with `pip install 'syncdub[demucs]'` "
            "(or disable `--clean-dub` / Clean Dub to use standard voiceover ducking)."
        )

    demucs_out = work_dir / "demucs_out"
    demucs_bin = resolve_binary("demucs")
    cmd = (
        [demucs_bin, "--two-stems=vocals", "-n", "htdemucs", "-o", str(demucs_out), str(orig_wav)]
        if demucs_bin
        else [sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-o", str(demucs_out), str(orig_wav)]
    )
    run_cmd(cmd)

    no_vocals_candidates = list(demucs_out.rglob("no_vocals.wav"))
    if not no_vocals_candidates:
        raise AudioProcessingError("Demucs finished but `no_vocals.wav` stem was not found.")

    run_cmd([
        _ffmpeg(), "-y", "-i", str(no_vocals_candidates[0]),
        "-ar", "44100", "-ac", "2", "-acodec", "pcm_s16le",
        str(cached),
    ])
    return cached


def mix_and_mux_video(
    input_video: Path,
    orig_wav: Path,
    prepared_segments: list[PreparedSegmentAudio],
    output_video: Path,
    output_srt: Path,
    mix_config: MixConfig,
) -> tuple[Path, Path]:
    """Mix dubbed segments with ducked original audio (or Demucs no-vocals stem) and mux into MP4."""
    bg_wav = orig_wav
    ambient_gain = mix_config.ambient_gain
    duck_gain = mix_config.duck_gain
    if mix_config.remove_original_vocals:
        bg_wav = separate_background_stem(orig_wav, orig_wav.parent)
        # Keep music/SFX richer when original speech is already stripped
        ambient_gain = max(ambient_gain, 0.85)
        duck_gain = max(duck_gain, 0.45)

    with wave.open(str(bg_wav), "rb") as w:
        sr = w.getframerate()
        nc = w.getnchannels()
        n = w.getnframes()
        raw = w.readframes(n)

    orig = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    orig = orig.reshape(-1, nc)
    total_len = orig.shape[0]

    duck = build_ducking_envelope(
        total_samples=total_len,
        sr=sr,
        segments=prepared_segments,
        ambient_gain=ambient_gain,
        duck_gain=duck_gain,
    )

    dub_mono = np.zeros(total_len, dtype=np.float32)
    fade_samples = int(0.012 * sr)

    for seg in prepared_segments:
        clip = seg.audio.copy()
        if len(clip) == 0:
            continue
        rms = float(np.sqrt(np.mean(clip * clip)) + 1e-8)
        target_rms = 0.165 * seg.gain
        clip = clip * (target_rms / rms)
        clip = np.tanh(clip * 1.15) / 1.15

        if len(clip) > 2 * fade_samples:
            edge = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
            clip[:fade_samples] *= edge
            clip[-fade_samples:] *= edge[::-1]

        s_idx = int(round(seg.start * sr))
        e_idx = min(total_len, s_idx + len(clip))
        seg_len = e_idx - s_idx
        if seg_len > 0:
            dub_mono[s_idx:e_idx] += clip[:seg_len]

    mixed = orig * duck[:, None] + dub_mono[:, None]
    peak = float(np.max(np.abs(mixed))) if mixed.size else 0.0
    if peak > 0.89:
        mixed = mixed * (0.89 / peak)

    mix_wav = orig_wav.with_name("dubbed_mix.wav")
    with wave.open(str(mix_wav), "wb") as wf:
        wf.setnchannels(nc)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(mixed, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    write_srt(prepared_segments, output_srt)
    output_video.parent.mkdir(parents=True, exist_ok=True)

    if mix_config.burn_subtitles:
        escaped_srt = str(output_srt).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        run_cmd([
            _ffmpeg(), "-y",
            "-i", str(input_video),
            "-i", str(mix_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", f"subtitles='{escaped_srt}':force_style='FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest",
            str(output_video),
        ])
    else:
        run_cmd([
            _ffmpeg(), "-y",
            "-i", str(input_video),
            "-i", str(mix_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest",
            str(output_video),
        ])

    return output_video, output_srt
