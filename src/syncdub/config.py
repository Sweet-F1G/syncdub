"""Configuration and multilingual voice catalog for SyncDub."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    elevenlabs_api_key: str = ""
    syncdub_default_tts: str = "edge"
    syncdub_default_llm_provider: str = "auto"
    syncdub_gemini_bin: str = "gemini"
    syncdub_claude_bin: str = "claude"
    syncdub_codex_bin: str = "codex"
    syncdub_whisper_model: str = "small"
    syncdub_work_dir: Path = Path("work")
    syncdub_host: str = "127.0.0.1"
    syncdub_port: int = 8080


def get_settings() -> Settings:
    return Settings()


def resolve_binary(name: str) -> str | None:
    """Resolve a CLI binary including standard macOS Homebrew/local paths."""
    found = shutil.which(name)
    if found:
        return found
    extra_dirs = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        str(Path.home() / ".local" / "bin"),
        str(Path.home() / ".npm-global" / "bin"),
    ]
    for directory in extra_dirs:
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


# Curated multilingual catalog: code -> (English name, Native name, default male Edge voice, default female Edge voice)
LANGUAGES: dict[str, dict[str, str]] = {
    "ru": {"name": "Russian", "native": "Русский", "male": "ru-RU-DmitryNeural", "female": "ru-RU-SvetlanaNeural"},
    "en": {"name": "English", "native": "English", "male": "en-US-AndrewNeural", "female": "en-US-AvaNeural"},
    "kk": {"name": "Kazakh", "native": "Қазақша", "male": "kk-KZ-DauletNeural", "female": "kk-KZ-AigulNeural"},
    "uz": {"name": "Uzbek", "native": "Oʻzbekcha", "male": "uz-UZ-SardorNeural", "female": "uz-UZ-MadinaNeural"},
    "uk": {"name": "Ukrainian", "native": "Українська", "male": "uk-UA-OstapNeural", "female": "uk-UA-PolinaNeural"},
    "tr": {"name": "Turkish", "native": "Türkçe", "male": "tr-TR-AhmetNeural", "female": "tr-TR-EmelNeural"},
    "az": {"name": "Azerbaijani", "native": "Azərbaycanca", "male": "az-AZ-BabekNeural", "female": "az-AZ-BanuNeural"},
    "de": {"name": "German", "native": "Deutsch", "male": "de-DE-ConradNeural", "female": "de-DE-KatjaNeural"},
    "fr": {"name": "French", "native": "Français", "male": "fr-FR-HenriNeural", "female": "fr-FR-DeniseNeural"},
    "es": {"name": "Spanish", "native": "Español", "male": "es-ES-AlvaroNeural", "female": "es-ES-ElviraNeural"},
    "it": {"name": "Italian", "native": "Italiano", "male": "it-IT-DiegoNeural", "female": "it-IT-ElsaNeural"},
    "pt": {"name": "Portuguese", "native": "Português", "male": "pt-BR-AntonioNeural", "female": "pt-BR-FranciscaNeural"},
    "pl": {"name": "Polish", "native": "Polski", "male": "pl-PL-MarekNeural", "female": "pl-PL-ZofiaNeural"},
    "nl": {"name": "Dutch", "native": "Nederlands", "male": "nl-NL-MaartenNeural", "female": "nl-NL-ColetteNeural"},
    "cs": {"name": "Czech", "native": "Čeština", "male": "cs-CZ-AntoninNeural", "female": "cs-CZ-VlastaNeural"},
    "sv": {"name": "Swedish", "native": "Svenska", "male": "sv-SE-MattiasNeural", "female": "sv-SE-SofieNeural"},
    "zh": {"name": "Chinese (Mandarin)", "native": "中文", "male": "zh-CN-YunxiNeural", "female": "zh-CN-XiaoxiaoNeural"},
    "ja": {"name": "Japanese", "native": "日本語", "male": "ja-JP-KeitaNeural", "female": "ja-JP-NanamiNeural"},
    "ko": {"name": "Korean", "native": "한국어", "male": "ko-KR-InJoonNeural", "female": "ko-KR-SunHiNeural"},
    "ar": {"name": "Arabic", "native": "العربية", "male": "ar-SA-HamedNeural", "female": "ar-SA-ZariyahNeural"},
    "hi": {"name": "Hindi", "native": "हिन्दी", "male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"},
    "he": {"name": "Hebrew", "native": "עברית", "male": "he-IL-AvriNeural", "female": "he-IL-HilaNeural"},
    "vi": {"name": "Vietnamese", "native": "Tiếng Việt", "male": "vi-VN-NamMinhNeural", "female": "vi-VN-HoaiMyNeural"},
    "th": {"name": "Thai", "native": "ไทย", "male": "th-TH-NiwatNeural", "female": "th-TH-PremwadeeNeural"},
    "id": {"name": "Indonesian", "native": "Bahasa Indonesia", "male": "id-ID-ArdiNeural", "female": "id-ID-GadisNeural"},
    "ka": {"name": "Georgian", "native": "ქართული", "male": "ka-GE-GiorgiNeural", "female": "ka-GE-EkaNeural"},
    "el": {"name": "Greek", "native": "Ελληνικά", "male": "el-GR-NestorasNeural", "female": "el-GR-AthinaNeural"},
    "ro": {"name": "Romanian", "native": "Română", "male": "ro-RO-EmilNeural", "female": "ro-RO-AlinaNeural"},
    "hu": {"name": "Hungarian", "native": "Magyar", "male": "hu-HU-TamasNeural", "female": "hu-HU-NoemiNeural"},
    "fi": {"name": "Finnish", "native": "Suomi", "male": "fi-FI-HarriNeural", "female": "fi-FI-NooraNeural"},
    "da": {"name": "Danish", "native": "Dansk", "male": "da-DK-JeppeNeural", "female": "da-DK-ChristelNeural"},
    "no": {"name": "Norwegian", "native": "Norsk", "male": "nb-NO-FinnNeural", "female": "nb-NO-PernilleNeural"},
    "bg": {"name": "Bulgarian", "native": "Български", "male": "bg-BG-BorislavNeural", "female": "bg-BG-KalinaNeural"},
    "sr": {"name": "Serbian", "native": "Српски", "male": "sr-RS-NicholasNeural", "female": "sr-RS-SophieNeural"},
    "fa": {"name": "Persian", "native": "فارسی", "male": "fa-IR-FaridNeural", "female": "fa-IR-DilaraNeural"},
    "mn": {"name": "Mongolian", "native": "Монгол", "male": "mn-MN-BataaNeural", "female": "mn-MN-YesuiNeural"},
}


def get_default_edge_voice(lang_code: str, gender: str = "male") -> str:
    """Return a default Edge-TTS neural voice for the given language code."""
    base = lang_code.lower().split("-")[0]
    info = LANGUAGES.get(base)
    if info:
        return info["female"] if gender.lower().startswith("f") else info["male"]
    return "en-US-AndrewNeural" if not gender.lower().startswith("f") else "en-US-AvaNeural"


def get_language_name(lang_code: str) -> str:
    if lang_code.lower() == "auto":
        return "Auto-detect"
    base = lang_code.lower().split("-")[0]
    info = LANGUAGES.get(base)
    return info["name"] if info else lang_code
