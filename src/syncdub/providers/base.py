"""Abstract base interfaces for SyncDub LLM and TTS providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from syncdub.models import DubScript, VoiceInfo


class ProviderError(RuntimeError):
    """Raised when an LLM or TTS provider fails."""


class BaseLLMProvider(ABC):
    """Base interface for subscription-backed CLI translation/transcription engines."""

    name: str
    supports_audio_input: bool = False

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the CLI binary is installed on this machine."""

    @abstractmethod
    async def generate_dub_script(
        self,
        *,
        audio_path: Path,
        work_dir: Path,
        duration_sec: float,
        source_lang: str,
        target_lang: str,
        keyframes: list[Path] | None = None,
        speech_windows: list[tuple[float, float]] | None = None,
        asr_segments: list[dict] | None = None,
        model: str | None = None,
    ) -> DubScript:
        """Produce a time-aligned, translated DubScript."""


class BaseTTSProvider(ABC):
    """Base interface for speech synthesis backends."""

    name: str

    @abstractmethod
    async def synthesize(
        self,
        *,
        text: str,
        out_path: Path,
        lang_code: str,
        voice_id: str | None = None,
        speaker: str = "spk1",
        gender: str = "male",
        rate: str = "+0%",
    ) -> Path:
        """Synthesize a single utterance to an audio file and return its path."""

    @abstractmethod
    async def list_voices(self, lang_code: str | None = None) -> list[VoiceInfo]:
        """List available voices (optionally filtered by language code)."""
