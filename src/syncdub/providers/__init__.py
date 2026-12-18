"""Pluggable LLM (subscription CLIs) and TTS (Edge-TTS, ElevenLabs) providers."""

from syncdub.providers.cli_llm import (
    ClaudeCLIProvider,
    CodexCLIProvider,
    GeminiCLIProvider,
    diagnose_providers,
    get_llm_provider,
)
from syncdub.providers.edge_tts_provider import EdgeTTSProvider
from syncdub.providers.elevenlabs_provider import ElevenLabsTTSProvider

__all__ = [
    "GeminiCLIProvider",
    "ClaudeCLIProvider",
    "CodexCLIProvider",
    "EdgeTTSProvider",
    "ElevenLabsTTSProvider",
    "diagnose_providers",
    "get_llm_provider",
]
