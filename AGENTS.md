# AGENTS.md — Autonomous Playbook for AI Agents

This file tells any AI coding agent or multimodal assistant (**ChatGPT / Codex, Claude Code, Gemini CLI, Antigravity, Cursor, Windsurf, Copilot**) how to install and use **SyncDub** end-to-end when a user shares this repository URL and asks to dub a video.

---

## Recommended Workflow (Zero Extra LLM API Keys)

When the user gives you a video file (e.g. `input.mp4`) and asks to dub it into `<target_lang>`, **you** (the AI agent running on the user's existing subscription) perform the transcription & timing-aware translation directly, and use `syncdub` for extraction, TTS synthesis, timing alignment, ducking, and lossless video muxing.

### Step 1 — Bootstrap SyncDub (idempotent, ~10 seconds)

```bash
./scripts/agent_bootstrap.sh
source .venv/bin/activate
```

Verify `ffmpeg` and `edge-tts` are ready via `syncdub doctor`. If `ffmpeg` is missing, install it (`brew install ffmpeg` on macOS or `sudo apt-get install -y ffmpeg` on Linux).

### Step 2 — Extract Audio, Keyframes, and Speech Windows

```bash
syncdub extract "<INPUT_VIDEO>" -o work/job
```

This creates:
- `work/job/original_audio.mp3` — compact mono MP3 for listening or ASR
- `work/job/original_audio.wav` — full-quality stereo WAV used during final mixing
- `work/job/frames/frame_*.jpg` — evenly spaced keyframes (inspect these for on-screen text, proper nouns, slides, and technical terminology!)
- `work/job/extract_manifest.json` — video duration and energy-detected speech windows (`start`/`end` in seconds)

### Step 3 — Transcribe & Translate into `work/job/dub_script.json`

- If you have native multimodal audio/video reading tools (e.g. Antigravity, Gemini, multimodal ChatGPT): listen directly to `work/job/original_audio.mp3` (split into 20–30s chunks with `ffmpeg` if long or noisy) and view `work/job/frames/*.jpg`.
- If you do not have native audio input: install local Whisper (`pip install -e ".[asr]"`) or run `syncdub dub "<INPUT_VIDEO>" --to <LANG> --provider gemini` if `gemini` CLI is available.

Write `work/job/dub_script.json` matching [`examples/sample_dub_script.json`](examples/sample_dub_script.json):

```json
{
  "source_lang": "auto",
  "target_lang": "en",
  "detected_source_lang": "kk",
  "context_summary": "Short description of the video domain",
  "segments": [
    {
      "id": "01",
      "start": 0.45,
      "end": 2.15,
      "speaker": "spk1",
      "gender": "male",
      "original_text": "Original spoken words",
      "translated_text": "Natural concise translation for subtitles",
      "tts_text": null,
      "rate": "+0%"
    }
  ]
}
```

**Critical Quality Rules for `dub_script.json`:**
1. **Tight Timing:** Split long pauses into separate segments so dubbed phrases align with original beats rather than drifting ahead or trailing behind.
2. **Speakable Length:** Keep `translated_text` concise enough to be spoken naturally inside `[start, end]` without exceeding ~1.15x speed.
3. **Acronyms & Pronunciations:** Put clean written form in `translated_text` (used for `.srt` subtitles) and phonetic/spelled-out form in `tts_text` when an abbreviation could confuse TTS.
4. **Multiple Speakers:** Use `spk1`, `spk2`, `spk3` and accurate `gender` (`"male"` or `"female"`) so SyncDub differentiates speakers cleanly.

### Step 4 — Render the Dubbed Video + Subtitles

**Free neural voices (default, 100+ languages):**
```bash
syncdub render "<INPUT_VIDEO>" work/job/dub_script.json -o "<OUTPUT_VIDEO>.mp4" --tts edge
```

Add `--clean-dub` if Demucs is installed (`pip install -e ".[demucs]"`) and the user wants original vocals removed while preserving background music/SFX.

**Optional ElevenLabs API (if the user provides `ELEVENLABS_API_KEY`):**
```bash
syncdub render "<INPUT_VIDEO>" work/job/dub_script.json -o "<OUTPUT_VIDEO>.mp4" \
  --tts elevenlabs \
  --elevenlabs-key "$ELEVENLABS_API_KEY" \
  --elevenlabs-model eleven_multilingual_v2
```

Use `syncdub voices --tts edge --lang <LANG>` or `syncdub voices --tts elevenlabs` to pick a specific `--voice <ID>`.

### Step 5 — Audio QA (When Possible)

If you can inspect audio/video files, listen to the rendered `.mp4` to verify:
- No mispronounced proper nouns or technical abbreviations
- No rushed lines or leftover original speech leaking after a shortened segment
- Smooth ducking and clean timing sync

Because SyncDub caches every TTS segment by content hash, editing 1–2 lines in `work/job/dub_script.json` and re-running `syncdub render` takes only a few seconds.

---

## Alternative: Fully Automated Subscription CLI Mode

If the user wants SyncDub itself to invoke an installed subscription CLI (`gemini`, `claude`, or `codex`):

```bash
syncdub dub "<INPUT_VIDEO>" --to <LANG> --provider auto --tts edge
```

Or start the browser UI:

```bash
syncdub serve --host 127.0.0.1 --port 8080
```

---

## Repository Map

- `src/syncdub/cli.py` — Typer CLI (`doctor`, `languages`, `voices`, `extract`, `render`, `dub`, `serve`, `mcp`)
- `src/syncdub/mcp_server.py` — Zero-dependency stdio MCP server (`syncdub mcp`)
- `src/syncdub/audio.py` — FFmpeg extraction, VAD speech windows, optional Demucs vocal separation (`--clean-dub`), silence trimming, `atempo` fit, raised-cosine ducking, muxing, SRT export
- `src/syncdub/pipeline.py` — Orchestrator with bounded-concurrency TTS synthesis and caching
- `src/syncdub/providers/cli_llm.py` — Official subscription CLI adapters (`gemini`, `claude`, `codex`)
- `src/syncdub/providers/edge_tts_provider.py` — Free multilingual Edge-TTS
- `src/syncdub/providers/elevenlabs_provider.py` — Optional ElevenLabs REST API TTS
- `src/syncdub/web/app.py` — FastAPI Web Studio backend + Browser Chat Bridge endpoints + static UI
- `skills/syncdub/SKILL.md` — Portable Agent Skill definition
- `docs/demo/` — Reproducible English → Mandarin Chinese demo clip & DubScript JSON
- `tests/` — Pytest suite (`pytest -v`)
