"""Tests for audio timing, silence trimming, ducking envelope, and SRT formatting."""

import numpy as np
import pytest

from syncdub.audio import (
    AudioProcessingError,
    PreparedSegmentAudio,
    build_ducking_envelope,
    format_srt_time,
    separate_background_stem,
    trim_silence,
    write_srt,
)


def test_format_srt_time():
    assert format_srt_time(0.0) == "00:00:00,000"
    assert format_srt_time(1.234) == "00:00:01,234"
    assert format_srt_time(65.5) == "00:01:05,500"
    assert format_srt_time(3661.02) == "01:01:01,020"


def test_trim_silence_strips_edges():
    sr = 1000
    silent = np.zeros(500, dtype=np.float32)
    tone = np.full(300, 0.5, dtype=np.float32)
    signal = np.concatenate([silent, tone, silent])
    trimmed = trim_silence(signal, sr=sr, thresh_db=-40.0, pad_ms=20)
    assert len(trimmed) < len(signal)
    assert 300 <= len(trimmed) <= 360


def test_ducking_envelope_ducks_during_speech():
    sr = 1000
    total = 5000
    seg = PreparedSegmentAudio(
        segment_id="01",
        start=1.5,
        orig_end=2.5,
        actual_end=2.6,
        text="Test",
        audio=np.zeros(100, dtype=np.float32),
    )
    env = build_ducking_envelope(total, sr, [seg], ambient_gain=0.5, duck_gain=0.1)
    assert env.shape == (total,)
    assert np.isclose(env[0], 0.5, atol=1e-3)
    assert np.isclose(env[2000], 0.1, atol=1e-3)
    assert np.isclose(env[4900], 0.5, atol=1e-3)


def test_write_srt(tmp_path):
    seg = PreparedSegmentAudio(
        segment_id="01",
        start=0.5,
        orig_end=2.0,
        actual_end=1.9,
        text="Привет, мир!",
        audio=np.zeros(10, dtype=np.float32),
    )
    out = write_srt([seg], tmp_path / "out.srt")
    text = out.read_text(encoding="utf-8")
    assert "00:00:00,500 --> 00:00:01,900" in text
    assert "Привет, мир!" in text


def test_separate_background_stem_raises_when_demucs_missing(monkeypatch, tmp_path):
    monkeypatch.setattr("syncdub.audio.has_demucs", lambda: False)
    with pytest.raises(AudioProcessingError, match="Demucs"):
        separate_background_stem(tmp_path / "in.wav", tmp_path / "out")
