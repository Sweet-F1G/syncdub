"""Tests for CLI JSON extraction, DubScript normalization, and ElevenLabs validation."""

import pytest

from syncdub.providers.base import ProviderError
from syncdub.providers.cli_llm import extract_json_payload, parse_dub_script
from syncdub.providers.elevenlabs_provider import ElevenLabsTTSProvider


def test_extract_json_from_markdown_fence():
    raw = """Here is the translation:
```json
{
  "detected_source_lang": "kk",
  "context_summary": "Railway inspection",
  "segments": [
    {"id": "01", "start": 0.5, "end": 2.0, "speaker": "spk1", "original_text": "Сәлем", "translated_text": "Привет"}
  ]
}
```
Done!"""
    payload = extract_json_payload(raw)
    assert payload["detected_source_lang"] == "kk"
    script = parse_dub_script(payload, source_lang="auto", target_lang="ru")
    assert len(script.segments) == 1
    assert script.segments[0].translated_text == "Привет"


def test_extract_json_from_gemini_wrapper():
    raw = '{"response": "{\\"segments\\": [{\\"id\\": \\"01\\", \\"start\\": 1.0, \\"end\\": 2.5, \\"translated_text\\": \\"Hello\\"}]}"}'
    payload = extract_json_payload(raw)
    script = parse_dub_script(payload, source_lang="ru", target_lang="en")
    assert script.segments[0].translated_text == "Hello"


def test_parse_dub_script_sorts_segments_and_fixes_inverted_bounds():
    payload = {
        "segments": [
            {"id": "02", "start": 5.0, "end": 4.0, "translated_text": "Second"},
            {"id": "01", "start": 1.0, "end": 2.0, "translated_text": "First", "tts_text": "First spoken"},
        ]
    }
    script = parse_dub_script(payload, "auto", "en")
    assert [s.id for s in script.segments] == ["01", "02"]
    assert script.segments[0].spoken_text == "First spoken"
    assert script.segments[1].end > script.segments[1].start


@pytest.mark.asyncio
async def test_elevenlabs_requires_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    provider = ElevenLabsTTSProvider(api_key="")
    with pytest.raises(ProviderError, match="API key"):
        await provider.synthesize(text="Hello", out_path=tmp_path / "a.mp3", lang_code="en")
