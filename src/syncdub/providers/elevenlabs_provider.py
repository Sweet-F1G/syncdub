"""Optional ElevenLabs REST API TTS provider (multilingual v2 / flash v2.5 / cloned voices)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from syncdub.config import get_settings
from syncdub.models import VoiceInfo
from syncdub.providers.base import BaseTTSProvider, ProviderError

ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1"
DEFAULT_ELEVENLABS_VOICE_ID = "pNInz6obpgDQGcFmaJgB"  # Adam (multilingual default)


class ElevenLabsTTSProvider(BaseTTSProvider):
    """Premium optional TTS backend powered by ElevenLabs API."""

    name = "elevenlabs"

    def __init__(
        self,
        api_key: str | None = None,
        model_id: str = "eleven_multilingual_v2",
        stability: float = 0.5,
        similarity_boost: float = 0.75,
    ) -> None:
        settings = get_settings()
        self.api_key = (api_key or settings.elevenlabs_api_key or "").strip()
        self.model_id = model_id
        self.stability = stability
        self.similarity_boost = similarity_boost

    def _require_key(self) -> str:
        if not self.api_key:
            raise ProviderError(
                "ElevenLabs API key is not configured. Set `ELEVENLABS_API_KEY` in `.env` "
                "or pass it in the Web UI / `--elevenlabs-key` flag."
            )
        return self.api_key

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
        api_key = self._require_key()
        chosen_voice = (voice_id or DEFAULT_ELEVENLABS_VOICE_ID).strip()

        cache_key = hashlib.sha256(
            f"el|{chosen_voice}|{self.model_id}|{self.stability:.2f}|{self.similarity_boost:.2f}|{text}".encode("utf-8")
        ).hexdigest()[:12]
        cached_mp3 = out_path.with_name(f"{out_path.stem}_{cache_key}.mp3")
        if cached_mp3.exists() and cached_mp3.stat().st_size > 200:
            return cached_mp3

        url = f"{ELEVENLABS_BASE_URL}/text-to-speech/{chosen_voice}"
        headers = {
            "xi-api-key": api_key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
        }
        body: dict = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {
                "stability": self.stability,
                "similarity_boost": self.similarity_boost,
            },
        }
        # Flash v2.5 supports explicit language_code hint
        if "v2_5" in self.model_id and lang_code and lang_code != "auto":
            body["language_code"] = lang_code.lower().split("-")[0]

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, headers=headers, json=body)
            if resp.status_code == 401:
                raise ProviderError("ElevenLabs rejected the API key (401 Unauthorized).")
            if resp.status_code == 429:
                raise ProviderError("ElevenLabs rate limit or quota exceeded (429).")
            if resp.status_code >= 400:
                raise ProviderError(f"ElevenLabs API error ({resp.status_code}): {resp.text[:300]}")

        cached_mp3.parent.mkdir(parents=True, exist_ok=True)
        cached_mp3.write_bytes(resp.content)
        return cached_mp3

    async def list_voices(self, lang_code: str | None = None) -> list[VoiceInfo]:
        api_key = self._require_key()
        url = f"{ELEVENLABS_BASE_URL}/voices"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers={"xi-api-key": api_key})
            if resp.status_code == 401:
                raise ProviderError("ElevenLabs API key is invalid (401 Unauthorized).")
            if resp.status_code >= 400:
                raise ProviderError(f"Failed to load ElevenLabs voices ({resp.status_code}): {resp.text[:250]}")
            data = resp.json()

        voices: list[VoiceInfo] = []
        for item in data.get("voices", []):
            labels = item.get("labels") or {}
            category = item.get("category", "")
            tag = f" [{category}]" if category else ""
            voices.append(
                VoiceInfo(
                    id=item["voice_id"],
                    name=f"{item['name']}{tag}",
                    language=labels.get("accent") or "multilingual",
                    gender=labels.get("gender", "unknown"),
                    provider=self.name,
                    preview_url=item.get("preview_url"),
                )
            )
        return voices
