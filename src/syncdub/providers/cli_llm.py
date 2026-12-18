"""Official subscription-backed AI CLI providers (Gemini CLI, Claude Code CLI, Codex CLI)."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from syncdub.config import get_language_name, get_settings, resolve_binary
from syncdub.models import DubScript, DubSegment, LLMProviderName, ProviderStatus
from syncdub.providers.asr import has_faster_whisper, transcribe_with_faster_whisper
from syncdub.providers.base import BaseLLMProvider, ProviderError


def extract_json_payload(raw_text: str) -> dict:
    """Robustly extract a JSON object from CLI stdout (handles markdown fences or chatter)."""
    text = raw_text.strip()
    if not text:
        raise ProviderError("CLI returned empty output.")

    # Direct parse first
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            # Handle Gemini `-o json` wrapper if present
            if "response" in parsed and isinstance(parsed["response"], str):
                return extract_json_payload(parsed["response"])
            return parsed
    except json.JSONDecodeError:
        pass

    # Look for ```json ... ``` fenced block
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    for block in reversed(fenced):
        try:
            parsed = json.loads(block)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    # Fallback: find outermost balanced braces
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise ProviderError(f"Failed to parse JSON from CLI output: {exc}") from exc

    raise ProviderError(f"No valid JSON object found in CLI output: {text[:400]}")


def parse_dub_script(payload: dict, source_lang: str, target_lang: str) -> DubScript:
    """Validate raw JSON dict into a normalized DubScript sorted by timestamp."""
    raw_segments = payload.get("segments", [])
    if not isinstance(raw_segments, list) or not raw_segments:
        raise ProviderError("CLI returned JSON without any speech segments.")

    normalized: list[DubSegment] = []
    for idx, item in enumerate(raw_segments, 1):
        if not isinstance(item, dict):
            continue
        translated = str(item.get("translated_text") or item.get("text") or "").strip()
        if not translated:
            continue
        start = max(0.0, float(item.get("start", 0.0)))
        end = float(item.get("end", start + 1.0))
        if end <= start:
            end = round(start + 0.5, 2)
        gender = str(item.get("gender", "male")).lower()
        if gender not in ("male", "female"):
            gender = "male"

        normalized.append(
            DubSegment(
                id=str(item.get("id") or f"{idx:02d}"),
                start=round(start, 2),
                end=round(end, 2),
                speaker=str(item.get("speaker") or "spk1"),
                gender=gender,  # type: ignore[arg-type]
                original_text=str(item.get("original_text") or ""),
                translated_text=translated,
                tts_text=str(item["tts_text"]).strip() if item.get("tts_text") else None,
                rate=str(item.get("rate") or "+0%"),
            )
        )

    normalized.sort(key=lambda s: s.start)
    return DubScript(
        source_lang=source_lang,
        target_lang=target_lang,
        detected_source_lang=payload.get("detected_source_lang"),
        context_summary=str(payload.get("context_summary") or ""),
        segments=normalized,
    )


def build_multimodal_dub_prompt(
    *,
    audio_filename: str,
    frame_filenames: list[str],
    duration_sec: float,
    source_lang: str,
    target_lang: str,
    speech_windows: list[tuple[float, float]] | None = None,
) -> str:
    src_label = get_language_name(source_lang)
    tgt_label = get_language_name(target_lang)

    windows_hint = ""
    if speech_windows:
        formatted = ", ".join(f"[{s:.2f}-{e:.2f}s]" for s, e in speech_windows[:60])
        windows_hint = f"\nDetected audio-energy speech windows (hints): {formatted}\n"

    frames_hint = ""
    if frame_filenames:
        frames_hint = (
            "Also inspect these video keyframes for on-screen labels, technical terms, and proper nouns: "
            + ", ".join(frame_filenames)
            + "\n"
        )

    return f"""You are a professional synchronized video dubbing translator and dialogue adapter.

Task:
1. Read/listen to the audio file `{audio_filename}` (total duration: {duration_sec:.2f} seconds).
2. {frames_hint}Transcribe every spoken utterance with accurate start/end timestamps (in seconds) and translate naturally from {src_label} into {tgt_label}.
3. CRITICAL TIMING RULE: Each `translated_text` MUST be concise and natural so it can be spoken comfortably within its `[start, end]` window without rushing or overlapping the next line.
4. Preserve domain-specific terminology, proper nouns, numbers, and abbreviations accurately (use the keyframes to verify spelling).
5. If an acronym might be mispronounced by a TTS engine (e.g., technical abbreviations), provide a natural spoken form in `tts_text` while keeping clean written form in `translated_text`; otherwise set `tts_text` to null.
6. Label distinct speakers (`spk1`, `spk2`, ...) and estimate `gender` (`"male"` or `"female"`).
{windows_hint}
Return ONLY valid JSON matching this exact schema (no extra commentary):
{{
  "detected_source_lang": "<ISO-639-1 code>",
  "context_summary": "<1-sentence summary of the video context>",
  "segments": [
    {{
      "id": "01",
      "start": 0.45,
      "end": 2.10,
      "speaker": "spk1",
      "gender": "male",
      "original_text": "<original speech>",
      "translated_text": "<natural concise translation in {tgt_label}>",
      "tts_text": null
    }}
  ]
}}
"""


def build_text_translation_prompt(
    *,
    asr_segments: list[dict],
    source_lang: str,
    target_lang: str,
    duration_sec: float,
) -> str:
    src_label = get_language_name(source_lang)
    tgt_label = get_language_name(target_lang)
    transcript_json = json.dumps(asr_segments, ensure_ascii=False, indent=2)

    return f"""You are a professional synchronized video dubbing translator and dialogue adapter.

Source language: {src_label}
Target language: {tgt_label}
Video duration: {duration_sec:.2f} seconds

Below is the timecoded transcript extracted from the video:
{transcript_json}

Instructions:
1. Translate every segment accurately and naturally into {tgt_label}.
2. Keep the exact `start` and `end` timestamps (or split overly long multi-sentence segments cleanly if needed, never overlapping).
3. CRITICAL TIMING RULE: Adapt phrasing length so each translated line can be spoken comfortably within its `[start, end]` duration at normal speaking speed.
4. Fix minor ASR typos using surrounding context (especially technical terms and proper nouns).
5. If an abbreviation could be mispronounced by TTS, put a spoken spelling in `tts_text`, else `null`.

Return ONLY valid JSON matching this exact schema (no markdown explanation outside JSON):
{{
  "detected_source_lang": "<ISO-639-1 code>",
  "context_summary": "<1-sentence summary>",
  "segments": [
    {{
      "id": "01",
      "start": 0.45,
      "end": 2.10,
      "speaker": "spk1",
      "gender": "male",
      "original_text": "<original text>",
      "translated_text": "<translation in {tgt_label}>",
      "tts_text": null
    }}
  ]
}}
"""


async def _run_cli_subprocess(
    cmd: list[str],
    cwd: Path,
    stdin_text: str | None = None,
    timeout_sec: int = 300,
) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(stdin_text.encode("utf-8") if stdin_text is not None else None),
            timeout=timeout_sec,
        )
    except asyncio.TimeoutError as exc:
        proc.kill()
        raise ProviderError(f"CLI command timed out after {timeout_sec}s: {cmd[0]}") from exc

    stdout = stdout_b.decode("utf-8", errors="replace")
    stderr = stderr_b.decode("utf-8", errors="replace")

    if proc.returncode != 0:
        detail = (stderr or stdout).strip()[-800:]
        raise ProviderError(
            f"CLI `{Path(cmd[0]).name}` exited with code {proc.returncode}. "
            f"Make sure you are signed in to your subscription in `{Path(cmd[0]).name}`.\nDetails: {detail}"
        )
    return stdout


class GeminiCLIProvider(BaseLLMProvider):
    """Uses official Gemini CLI (`gemini`) authenticated via Google account / AI subscription."""

    name = "gemini"
    supports_audio_input = True

    def __init__(self, binary: str | None = None) -> None:
        settings = get_settings()
        self._bin_name = binary or settings.syncdub_gemini_bin

    def binary_path(self) -> str | None:
        return resolve_binary(self._bin_name)

    def is_available(self) -> bool:
        return self.binary_path() is not None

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
        binary = self.binary_path()
        if not binary:
            raise ProviderError("Gemini CLI (`gemini`) is not installed. Install via `brew install gemini-cli` or `npm i -g @google/gemini-cli`.")

        if asr_segments:
            prompt = build_text_translation_prompt(
                asr_segments=asr_segments,
                source_lang=source_lang,
                target_lang=target_lang,
                duration_sec=duration_sec,
            )
            cmd = [binary, "-p", prompt, "-o", "text", "--approval-mode", "plan"]
        else:
            frame_rel = [str(f.relative_to(work_dir)) for f in (keyframes or []) if f.exists()]
            audio_rel = str(audio_path.relative_to(work_dir))
            prompt = build_multimodal_dub_prompt(
                audio_filename=audio_rel,
                frame_filenames=frame_rel,
                duration_sec=duration_sec,
                source_lang=source_lang,
                target_lang=target_lang,
                speech_windows=speech_windows,
            )
            cmd = [
                binary,
                "-p", prompt,
                "--include-directories", str(work_dir),
                "--approval-mode", "plan",
                "-o", "text",
            ]

        if model:
            cmd.extend(["-m", model])

        raw = await _run_cli_subprocess(cmd, cwd=work_dir)
        payload = extract_json_payload(raw)
        return parse_dub_script(payload, source_lang=source_lang, target_lang=target_lang)


class ClaudeCLIProvider(BaseLLMProvider):
    """Uses official Claude Code CLI (`claude`) authenticated via Claude Pro/Max subscription."""

    name = "claude"
    supports_audio_input = False

    def __init__(self, binary: str | None = None) -> None:
        settings = get_settings()
        self._bin_name = binary or settings.syncdub_claude_bin
        self._whisper_model = settings.syncdub_whisper_model

    def binary_path(self) -> str | None:
        return resolve_binary(self._bin_name)

    def is_available(self) -> bool:
        return self.binary_path() is not None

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
        binary = self.binary_path()
        if not binary:
            raise ProviderError("Claude Code CLI (`claude`) is not installed. Install via `npm i -g @anthropic-ai/claude-code` and run `claude login`.")

        detected = source_lang
        if not asr_segments:
            detected, asr_segments = await asyncio.to_thread(
                transcribe_with_faster_whisper, audio_path, source_lang, self._whisper_model
            )

        prompt = build_text_translation_prompt(
            asr_segments=asr_segments,
            source_lang=detected,
            target_lang=target_lang,
            duration_sec=duration_sec,
        )
        cmd = [binary, "-p", prompt, "--output-format", "text"]
        if model:
            cmd.extend(["--model", model])

        raw = await _run_cli_subprocess(cmd, cwd=work_dir)
        payload = extract_json_payload(raw)
        if not payload.get("detected_source_lang") and detected != "auto":
            payload["detected_source_lang"] = detected
        return parse_dub_script(payload, source_lang=source_lang, target_lang=target_lang)


class CodexCLIProvider(BaseLLMProvider):
    """Uses official OpenAI Codex CLI (`codex`) authenticated via ChatGPT Plus/Pro subscription."""

    name = "codex"
    supports_audio_input = False

    def __init__(self, binary: str | None = None) -> None:
        settings = get_settings()
        self._bin_name = binary or settings.syncdub_codex_bin
        self._whisper_model = settings.syncdub_whisper_model

    def binary_path(self) -> str | None:
        return resolve_binary(self._bin_name)

    def is_available(self) -> bool:
        return self.binary_path() is not None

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
        binary = self.binary_path()
        if not binary:
            raise ProviderError("OpenAI Codex CLI (`codex`) is not installed. Install via `npm i -g @openai/codex` and sign in with ChatGPT.")

        detected = source_lang
        if not asr_segments:
            detected, asr_segments = await asyncio.to_thread(
                transcribe_with_faster_whisper, audio_path, source_lang, self._whisper_model
            )

        prompt = build_text_translation_prompt(
            asr_segments=asr_segments,
            source_lang=detected,
            target_lang=target_lang,
            duration_sec=duration_sec,
        )
        cmd = [binary, "exec", "--sandbox", "read-only"]
        if model:
            cmd.extend(["-m", model])
        cmd.append(prompt)

        raw = await _run_cli_subprocess(cmd, cwd=work_dir)
        payload = extract_json_payload(raw)
        if not payload.get("detected_source_lang") and detected != "auto":
            payload["detected_source_lang"] = detected
        return parse_dub_script(payload, source_lang=source_lang, target_lang=target_lang)


def get_llm_provider(name: LLMProviderName | str) -> BaseLLMProvider:
    """Resolve requested subscription CLI provider (or auto-pick the best installed one)."""
    key = name.value if isinstance(name, LLMProviderName) else str(name).lower()
    providers: dict[str, BaseLLMProvider] = {
        "gemini": GeminiCLIProvider(),
        "claude": ClaudeCLIProvider(),
        "codex": CodexCLIProvider(),
    }
    if key == "auto":
        for candidate_key in ("gemini", "claude", "codex"):
            if providers[candidate_key].is_available():
                return providers[candidate_key]
        raise ProviderError(
            "No supported subscription CLI found (`gemini`, `claude`, or `codex`). "
            "Install at least one and sign in with your subscription."
        )
    if key not in providers:
        raise ProviderError(f"Unknown LLM provider: {key}")
    provider = providers[key]
    if not provider.is_available():
        raise ProviderError(f"Selected provider `{key}` is not installed on PATH.")
    return provider


def diagnose_providers() -> list[ProviderStatus]:
    """Return environment readiness diagnostics for CLI, Web UI, and `syncdub doctor`."""
    from syncdub.audio import has_demucs

    settings = get_settings()
    ffmpeg_bin = resolve_binary("ffmpeg")
    gemini = GeminiCLIProvider()
    claude = ClaudeCLIProvider()
    codex = CodexCLIProvider()
    whisper_ok = has_faster_whisper()
    demucs_ok = has_demucs()
    el_ok = bool(settings.elevenlabs_api_key.strip())

    return [
        ProviderStatus(
            name="ffmpeg",
            available=ffmpeg_bin is not None,
            binary_or_source=ffmpeg_bin,
            note="Required for audio/video extraction, timing alignment, and muxing",
        ),
        ProviderStatus(
            name="gemini",
            available=gemini.is_available(),
            binary_or_source=gemini.binary_path(),
            multimodal_audio=True,
            note="Google AI / Gemini CLI (direct audio + keyframes, no local Whisper needed)",
        ),
        ProviderStatus(
            name="claude",
            available=claude.is_available(),
            binary_or_source=claude.binary_path(),
            multimodal_audio=False,
            note="Claude Code CLI (Claude Pro/Max subscription; pairs with faster-whisper ASR)",
        ),
        ProviderStatus(
            name="codex",
            available=codex.is_available(),
            binary_or_source=codex.binary_path(),
            multimodal_audio=False,
            note="OpenAI Codex CLI (ChatGPT Plus/Pro subscription; pairs with faster-whisper ASR)",
        ),
        ProviderStatus(
            name="faster-whisper",
            available=whisper_ok,
            binary_or_source="python package" if whisper_ok else None,
            multimodal_audio=True,
            note="Optional offline ASR (`pip install 'syncdub[asr]'`) for Claude/Codex CLIs",
        ),
        ProviderStatus(
            name="demucs",
            available=demucs_ok,
            binary_or_source="python package" if demucs_ok else None,
            note="Optional Clean Dub vocal removal (`pip install 'syncdub[demucs]'`)",
        ),
        ProviderStatus(
            name="edge-tts",
            available=True,
            binary_or_source="built-in",
            note="Free multilingual neural TTS (100+ languages, 300+ voices)",
        ),
        ProviderStatus(
            name="elevenlabs",
            available=el_ok,
            binary_or_source="ELEVENLABS_API_KEY env" if el_ok else "optional (pass via UI/CLI)",
            note="Optional ElevenLabs API (eleven_multilingual_v2 / cloned voices)",
        ),
    ]
