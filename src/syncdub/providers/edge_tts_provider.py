"""Free multilingual Edge-TTS provider with caching and speaker pitch profiles."""

from __future__ import annotations

import hashlib
from pathlib import Path

import edge_tts

from syncdub.config import get_default_edge_voice
from syncdub.models import VoiceInfo
from syncdub.providers.base import BaseTTSProvider, ProviderError

# Subtle pitch shifts so multi-speaker videos stay distinguishable without sounding unnatural
SPEAKER_PITCH_MAP = {
    "spk1": "-2Hz",
    "spk2": "+2Hz",
    "spk3": "-5Hz",
    "spk4": "+5Hz",
}


class EdgeTTSProvider(BaseTTSProvider):
    """Free Microsoft Edge neural TTS backend supporting 100+ languages."""

    name = "edge"

    def __init__(self) -> None:
        self._cached_voices: list[VoiceInfo] | None = None

    def _pitch_for_speaker(self, speaker: str) -> str:
        key = speaker.lower().strip()
        if key in SPEAKER_PITCH_MAP:
            return SPEAKER_PITCH_MAP[key]
        h = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:4], 16) % 4
        return list(SPEAKER_PITCH_MAP.values())[h]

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
        voice = voice_id or get_default_edge_voice(lang_code, gender=gender)
        pitch = self._pitch_for_speaker(speaker)

        # Content-addressed cache key so unchanged lines skip re-synthesis
        cache_key = hashlib.sha256(f"edge|{voice}|{pitch}|{rate}|{text}".encode("utf-8")).hexdigest()[:12]
        cached_mp3 = out_path.with_name(f"{out_path.stem}_{cache_key}.mp3")
        if cached_mp3.exists() and cached_mp3.stat().st_size > 200:
            return cached_mp3

        cached_mp3.parent.mkdir(parents=True, exist_ok=True)
        try:
            comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
            await comm.save(str(cached_mp3))
        except Exception as exc:
            raise ProviderError(f"Edge-TTS synthesis failed for voice `{voice}`: {exc}") from exc

        return cached_mp3

    async def list_voices(self, lang_code: str | None = None) -> list[VoiceInfo]:
        if self._cached_voices is None:
            raw = await edge_tts.list_voices()
            voices: list[VoiceInfo] = []
            for v in raw:
                locale = v.get("Locale", "")
                short_name = v.get("ShortName", "")
                friendly = v.get("FriendlyName", short_name)
                gender = str(v.get("Gender", "unknown")).lower()
                voices.append(
                    VoiceInfo(
                        id=short_name,
                        name=f"{short_name} ({gender})",
                        language=locale,
                        gender=gender,
                        provider=self.name,
                    )
                )
            self._cached_voices = voices

        if not lang_code:
            return self._cached_voices

        prefix = lang_code.lower().split("-")[0]
        return [
            v for v in self._cached_voices
            if v.language.lower().startswith(f"{prefix}-") or v.language.lower() == prefix
        ]
