# SyncDub Studio

**Agent-first, multilingual AI video dubbing studio — translate and voice-over any video from any language into any language using your existing AI agent or subscription (ChatGPT, Claude, Gemini, Codex, Antigravity), with free neural TTS (`edge-tts`) and optional ElevenLabs API.**

[![CI](https://github.com/Sweet-F1G/syncdub/actions/workflows/ci.yml/badge.svg)](https://github.com/Sweet-F1G/syncdub/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-10b981)](LICENSE)
[![Agent Ready](https://img.shields.io/badge/AI%20Agents-AGENTS.md%20%7C%20llms.txt-8b5cf6)](AGENTS.md)
[![TTS](https://img.shields.io/badge/TTS-Edge--TTS%20(Free)%20%7C%20ElevenLabs%20(API)-4f7cff)](#voice-engines-tts)

---

## Recommended: Run via Any AI Agent (Zero Setup Friction)

SyncDub is built **AI-agent-first**. You do not need to configure API billing or memorize ffmpeg flags — simply hand this repository URL and your video to your favorite AI assistant or coding agent (**ChatGPT / Codex, Claude / Claude Code, Gemini / Gemini CLI, Antigravity, Cursor, Windsurf**).

The repo ships with [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), [`llms.txt`](llms.txt), and [`scripts/agent_bootstrap.sh`](scripts/agent_bootstrap.sh) so the agent automatically knows how to install, extract audio + keyframes, produce a timing-synced translation using **your existing subscription**, and render the final dubbed `.mp4` + `.srt`.

### Copy-paste prompt for your AI chat / agent

> **Example 1 (Free neural voiceover via Edge-TTS):**
> ```text
> Use https://github.com/Sweet-F1G/syncdub to dub my video `input.mp4` into English with tight timing sync. Follow AGENTS.md.
> ```
>
> **Example 2 (Any-to-any with ElevenLabs API):**
> ```text
> Clone https://github.com/Sweet-F1G/syncdub and follow AGENTS.md to dub `demo.mp4` from Kazakh to Russian using ElevenLabs (`eleven_multilingual_v2`) with my ELEVENLABS_API_KEY.
> ```
>
> **Example 3 (Launch the interactive Web Studio):**
> ```text
> Set up https://github.com/Sweet-F1G/syncdub and start the Web Studio UI on localhost:8080 so I can upload videos and edit timestamps in the browser.
> ```

---

## Why SyncDub?

- **Built for AI Agents & Existing Subscriptions:** Works directly inside AI coding/multimodal chats (no extra LLM API keys required) AND includes official subscription-backed CLI adapters for **Gemini CLI (`gemini`)**, **Claude Code (`claude`)**, and **OpenAI Codex (`codex`)**.
- **Any-to-Any Multilingual Support (35+ built-in languages + auto-detect):** English, Russian, Kazakh, Uzbek, Ukrainian, Turkish, German, French, Spanish, Italian, Portuguese, Chinese, Japanese, Korean, Arabic, Hindi, Polish, and more.
- **Vision-Aware Translation:** Extracts video keyframes alongside audio so multimodal models read on-screen text, slides, dashboards, and equipment labels — dramatically improving accuracy on technical jargon and code-switched speech.
- **Studio-Grade Timing Sync & Mixing:**
  - Per-segment silence trimming and gentle `atempo` time-fitting (only when a line overflows its window, keeping speech natural).
  - Smooth raised-cosine **background ducking** — lowers original voices under the dub while preserving room tone, mechanical sounds, and ambience during pauses.
  - Lossless video stream copy (`-c:v copy`) so original video quality is untouched, plus automatic `.srt` subtitles (and optional subtitle burn-in).
- **Pluggable Voice Engines (TTS):**
  - **Edge-TTS (Default, Free):** 100+ languages, 300+ neural voices, automatic multi-speaker pitch differentiation, and content-addressed segment caching.
  - **ElevenLabs API (Optional):** Full support for `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`, account & cloned voice discovery, and `stability` / `similarity` controls.
- **Web Studio + CLI:** Use the dark-mode FastAPI Web Studio (`syncdub serve`) to drag-and-drop videos, compare Original vs. Dubbed playback, and tweak any line or timestamp with instant cached re-rendering.

---

## Architecture

```mermaid
flowchart LR
    V["Input Video<br/>.mp4 / .mov / .mkv"] --> EXT["syncdub extract<br/>FFmpeg WAV/MP3 + Keyframes + VAD"]
    EXT --> AI["AI Agent or Subscription CLI<br/>ChatGPT · Claude · Gemini · Codex"]
    AI --> JSON["dub_script.json<br/>timestamps + speakers + translation"]
    JSON --> EDIT["Optional Web Timeline Editor<br/>or Manual JSON Tweaks"]
    EDIT --> TTS["TTS Engine<br/>Edge-TTS (Free) or ElevenLabs (API)"]
    TTS --> MIX["Timing Fit + Raised-Cosine Ducking<br/>trim + gentle atempo + lossless mux"]
    MIX --> OUT["Dubbed .mp4 + .srt"]
```

---

## Manual Quickstart (CLI & Web Studio)

### Prerequisites

- **Python 3.10+**
- **FFmpeg** (`brew install ffmpeg` on macOS · `sudo apt install ffmpeg` on Ubuntu/Debian)
- *(For standalone `syncdub dub`)* At least one signed-in subscription CLI:
  - **Gemini CLI** *(recommended — native audio + keyframes)*: `brew install gemini-cli` or `npm i -g @google/gemini-cli`
  - **Claude Code CLI**: `npm i -g @anthropic-ai/claude-code` *(requires optional `pip install -e ".[asr]"`)*
  - **OpenAI Codex CLI**: `npm i -g @openai/codex` *(requires optional `pip install -e ".[asr]"`)*

### 1-Command Bootstrap

```bash
git clone https://github.com/Sweet-F1G/syncdub.git
cd syncdub
./scripts/agent_bootstrap.sh
```

Or install manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Optional: offline faster-whisper ASR (needed for Claude CLI / Codex CLI)
pip install -e ".[asr]"
```

Verify your environment:

```bash
syncdub doctor
```

---

## Usage

### 1. Web Studio (Browser UI)

```bash
syncdub serve --port 8080
```

Open `http://127.0.0.1:8080` to upload a video, pick any source/target language, switch between **Edge-TTS (Free)** and **ElevenLabs (API)**, preview **Dubbed vs. Original**, and edit individual segments in the timeline table before re-rendering.

### 2. Standalone CLI (`syncdub dub`)

```bash
# Auto-detect source language and dub to English (Gemini CLI + free Edge-TTS)
syncdub dub input.mp4 --to en --provider gemini --tts edge

# Dub Kazakh -> Russian with burned-in subtitles
syncdub dub input.mp4 --from kk --to ru --provider gemini --burn-subs

# Dub using ElevenLabs API (Multilingual v2)
syncdub dub input.mp4 --to es --provider gemini --tts elevenlabs \
  --elevenlabs-key "$ELEVENLABS_API_KEY" \
  --elevenlabs-model eleven_multilingual_v2
```

### 3. Two-Step Agent / Script Workflow (`extract` → `render`)

Ideal when an AI assistant or human produces/edits `dub_script.json` directly:

```bash
# Step 1: Extract compact audio, keyframes, and detected speech windows
syncdub extract input.mp4 -o work/my_job

# Step 2: Render dubbed MP4 + SRT from a DubScript JSON (see examples/sample_dub_script.json)
syncdub render input.mp4 work/my_job/dub_script.json -o output_EN.mp4 --tts edge
```

### 4. Inspect Languages & Voices

```bash
syncdub languages
syncdub voices --tts edge --lang en
syncdub voices --tts elevenlabs --elevenlabs-key "$ELEVENLABS_API_KEY"
```

---

## Voice Engines (TTS)

| Engine | Cost | Languages | Highlights |
| :--- | :--- | :--- | :--- |
| **Edge-TTS** (`--tts edge`) | Free | 100+ | Zero API keys, 300+ neural voices, automatic multi-speaker pitch shifts, fast local caching |
| **ElevenLabs** (`--tts elevenlabs`) | API Key | 32+ (`multilingual_v2` / `flash_v2_5`) | Studio expressiveness, custom & cloned voices from your account, tunable `stability` & `similarity` |

To persist your optional ElevenLabs API key locally:

```bash
cp .env.example .env
# Edit .env and set ELEVENLABS_API_KEY=sk_...
```

---

## Docker

```bash
docker build -t syncdub .
docker run --rm -p 8080:8080 -e ELEVENLABS_API_KEY="$ELEVENLABS_API_KEY" syncdub
```

---

## Development & Tests

```bash
pip install -e ".[dev]"
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

---

## License

Released under the [MIT License](LICENSE).
