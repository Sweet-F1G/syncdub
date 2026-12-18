"""Pydantic data models for SyncDub."""

from __future__ import annotations

from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class LLMProviderName(str, Enum):
    AUTO = "auto"
    GEMINI = "gemini"
    CLAUDE = "claude"
    CODEX = "codex"


class TTSProviderName(str, Enum):
    EDGE = "edge"
    ELEVENLABS = "elevenlabs"


class DubSegment(BaseModel):
    """A single timed speech segment in the dubbing script."""

    id: str = Field(..., description="Unique segment identifier (e.g. '01')")
    start: float = Field(..., ge=0.0, description="Start time in seconds")
    end: float = Field(..., gt=0.0, description="Original speech end time in seconds")
    speaker: str = Field(default="spk1", description="Speaker label (e.g. spk1, spk2)")
    gender: Literal["male", "female"] = Field(default="male", description="Estimated speaker gender")
    original_text: str = Field(default="", description="Original transcribed speech")
    translated_text: str = Field(..., min_length=1, description="Translated speech for subtitles/display")
    tts_text: str | None = Field(
        default=None,
        description="Optional phonetic/TTS-friendly override (e.g. spelled-out acronyms)",
    )
    rate: str = Field(default="+0%", description="Initial Edge-TTS rate hint (e.g. '+5%')")

    @field_validator("end")
    @classmethod
    def end_after_start(cls, v: float, info) -> float:
        start = info.data.get("start")
        if start is not None and v <= start:
            return round(start + 0.4, 3)
        return v

    @property
    def spoken_text(self) -> str:
        return (self.tts_text or self.translated_text).strip()


class DubScript(BaseModel):
    """Complete structured dubbing script."""

    source_lang: str = "auto"
    target_lang: str = "ru"
    detected_source_lang: str | None = None
    context_summary: str = ""
    segments: list[DubSegment] = Field(default_factory=list)


class MixConfig(BaseModel):
    """Audio mixing and timing synchronization controls."""

    ambient_gain: float = Field(default=0.45, ge=0.0, le=1.0, description="Original audio level during pauses")
    duck_gain: float = Field(default=0.10, ge=0.0, le=0.5, description="Original audio level under dubbed voice")
    max_speedup: float = Field(default=1.28, ge=1.0, le=1.6, description="Maximum atempo speedup factor")
    burn_subtitles: bool = Field(default=False, description="Hardcode translated subtitles into video")
    remove_original_vocals: bool = Field(
        default=False,
        description="Clean Dub mode: separate vocals with Demucs and mix dub onto the instrumental/SFX stem",
    )


class DubRequestConfig(BaseModel):
    """Configuration for a dubbing job."""

    source_lang: str = "auto"
    target_lang: str = "ru"
    llm_provider: LLMProviderName = LLMProviderName.AUTO
    llm_model: str | None = None
    tts_provider: TTSProviderName = TTSProviderName.EDGE
    voice_id: str | None = None
    elevenlabs_api_key: str | None = None
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = Field(default=0.5, ge=0.0, le=1.0)
    elevenlabs_similarity: float = Field(default=0.75, ge=0.0, le=1.0)
    use_vision_frames: bool = True
    mix: MixConfig = Field(default_factory=MixConfig)


class VoiceInfo(BaseModel):
    id: str
    name: str
    language: str
    gender: str = "unknown"
    provider: str
    preview_url: str | None = None


class ProviderStatus(BaseModel):
    name: str
    available: bool
    binary_or_source: str | None = None
    multimodal_audio: bool = False
    note: str = ""


class JobState(str, Enum):
    QUEUED = "queued"
    EXTRACTING = "extracting"
    TRANSCRIBING = "transcribing"
    SYNTHESIZING = "synthesizing"
    MIXING = "mixing"
    DONE = "done"
    ERROR = "error"


class JobProgress(BaseModel):
    job_id: str
    state: JobState
    progress: int = Field(default=0, ge=0, le=100)
    message: str = ""
    video_duration: float | None = None
    script: DubScript | None = None
    output_video_url: str | None = None
    output_srt_url: str | None = None
    original_video_url: str | None = None
    error: str | None = None
