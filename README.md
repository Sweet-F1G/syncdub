# SyncDub Studio

**Agent-first, multilingual AI video dubbing studio — translate and voice-over any video from any language into any language using your existing AI agent or subscription (ChatGPT, Claude, Gemini, Codex, Antigravity), with free neural TTS (`edge-tts`), optional ElevenLabs API, Browser Chat Bridge, optional Demucs vocal removal, and a built-in MCP server.**

[![CI](https://github.com/Sweet-F1G/syncdub/actions/workflows/ci.yml/badge.svg)](https://github.com/Sweet-F1G/syncdub/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-10b981)](LICENSE)
[![Agent Ready](https://img.shields.io/badge/AI%20Agents-AGENTS.md%20%7C%20SKILL.md%20%7C%20MCP-8b5cf6)](AGENTS.md)
[![TTS](https://img.shields.io/badge/TTS-Edge--TTS%20(Free)%20%7C%20ElevenLabs%20(API)-4f7cff)](#voice-engines-tts)

---

![SyncDub Web Studio](docs/screenshots/web_studio.png)

---

## Live Demo: English → Mandarin Chinese

A 16-second clip from NASA's public-domain series *"We Asked a NASA Scientist: What is a Black Hole?"* (Dr. Alina Kiessling) dubbed from **English → Mandarin Chinese** using SyncDub + free Edge-TTS (`zh-CN-XiaoxiaoNeural`):

| Version | File | Description |
| :--- | :--- | :--- |
| **Before (Original EN)** | [`docs/demo/demo_before_en.mp4`](docs/demo/demo_before_en.mp4) | Original English narration + intro music (NASA Public Domain, 803 KB) |
| **After (Dubbed ZH)** | [`docs/demo/demo_after_zh.mp4`](docs/demo/demo_after_zh.mp4) | Timing-synced Mandarin Chinese voiceover with raised-cosine music ducking (936 KB) |
| **Subtitles (SRT)** | [`docs/demo/demo_after_zh.srt`](docs/demo/demo_after_zh.srt) | Auto-generated Mandarin `.srt` subtitles |
| **DubScript JSON** | [`docs/demo/demo_en_to_zh_script.json`](docs/demo/demo_en_to_zh_script.json) | Exact timed translation JSON used for rendering |

Reproduce this exact result locally in ~3 seconds:

```bash
syncdub render docs/demo/demo_before_en.mp4 docs/demo/demo_en_to_zh_script.json \
  -o demo_ZH.mp4 --tts edge --voice zh-CN-XiaoxiaoNeural \
  --ambient-gain 0.55 --duck-gain 0.08
```

*Video credit: NASA / JPL-Caltech (Public Domain).*

---

## Recommended: Run via Any AI Agent (Zero Setup Friction)

SyncDub is built **AI-agent-first**. You do not need to configure LLM API billing or memorize ffmpeg flags — simply hand this repository URL and your video to your favorite AI assistant or coding agent (**ChatGPT / Codex, Claude / Claude Code, Gemini / Gemini CLI, Antigravity, Cursor, Windsurf**).

The repo ships with:
- [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), [`llms.txt`](llms.txt) — autonomous agent playbooks
- [`skills/syncdub/SKILL.md`](skills/syncdub/SKILL.md) — portable Agent Skill (drop into `~/.claude/skills/syncdub/`, Cursor, or Antigravity)
- **`syncdub mcp`** — built-in stdio MCP server (`syncdub_doctor`, `syncdub_list_voices`, `syncdub_extract`, `syncdub_render`)
- [`scripts/agent_bootstrap.sh`](scripts/agent_bootstrap.sh) — 1-command idempotent setup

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

- **Built for Existing Subscriptions (3 Ways to Translate, Zero Extra LLM APIs):**
  1. **AI Agent Playbook / Skill / MCP:** Hand the repo to your AI assistant or plug in `syncdub mcp`.
  2. **Browser Chat Bridge (`Copy Prompt / Paste JSON`):** Inside the Web Studio, extract a compact MP3 + copy a ready-made prompt, paste it into browser **ChatGPT / Claude / Gemini**, and paste the JSON response back to render MP4 + SRT — **no CLI tools needed**.
  3. **Subscription CLI Adapters:** Automated end-to-end dubbing via official signed-in CLIs: **Gemini CLI (`gemini`)**, **Claude Code (`claude`)**, and **OpenAI Codex (`codex`)**.
- **Any-to-Any Multilingual Support (35+ built-in languages + auto-detect):** English, Russian, Kazakh, Uzbek, Ukrainian, Turkish, German, French, Spanish, Italian, Portuguese, Chinese, Japanese, Korean, Arabic, Hindi, Polish, and more.
- **Vision-Aware Translation:** Extracts video keyframes alongside audio so multimodal models read on-screen text, slides, dashboards, and equipment labels — dramatically improving accuracy on technical jargon and code-switched speech.
- **Studio-Grade Timing Sync & Mixing:**
  - Per-segment silence trimming and gentle `atempo` time-fitting (only when a line overflows its window, keeping speech natural).
  - Smooth raised-cosine **background ducking** — lowers original voices under the dub while preserving room tone, music, and ambience during pauses.
  - **Optional Clean Dub (`--clean-dub` / Demucs):** Separates and removes original vocals before mixing so background music and SFX remain crisp while original voices vanish completely.
  - Lossless video stream copy (`-c:v copy`) so original video quality is untouched, plus automatic `.srt` subtitles (and optional subtitle burn-in).
- **Pluggable Voice Engines (TTS):**
  - **Edge-TTS (Default, Free):** 100+ languages, 300+ neural voices, automatic multi-speaker pitch differentiation, and content-addressed segment caching.
  - **ElevenLabs API (Optional):** Full support for `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`, account & cloned voice discovery, and `stability` / `similarity` controls.
- **Web Studio + CLI + MCP:** Dark-mode FastAPI Web Studio (`syncdub serve`) with Original vs. Dubbed preview and timeline editor, Typer CLI (`syncdub`), and stdio MCP server (`syncdub mcp`).

---

## Architecture

```mermaid
flowchart LR
    V["Input Video<br/>.mp4 / .mov / .mkv"] --> EXT["syncdub extract<br/>FFmpeg WAV/MP3 + Keyframes + VAD"]
    EXT --> AI["AI Agent · Browser Chat Bridge<br/>or Subscription CLI (Gemini · Claude · Codex)"]
    AI --> JSON["dub_script.json<br/>timestamps + speakers + translation"]
    JSON --> EDIT["Optional Web Timeline Editor<br/>or Manual JSON Tweaks"]
    EDIT --> TTS["TTS Engine<br/>Edge-TTS (Free) or ElevenLabs (API)"]
    TTS --> MIX["Timing Fit + Ducking<br/>(or Optional Demucs Clean Dub)"]
    MIX --> OUT["Dubbed .mp4 + .srt"]
```

---

## Manual Quickstart (CLI & Web Studio)

### Prerequisites

- **Python 3.10+**
- **FFmpeg** (`brew install ffmpeg` on macOS · `sudo apt install ffmpeg` on Ubuntu/Debian)
- *(Optional — only needed for standalone `syncdub dub` CLI automation; NOT needed for Browser Chat Bridge or AI-agent mode)*:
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

# Optional extras:
pip install -e ".[asr]"     # Offline faster-whisper ASR (for Claude/Codex CLIs)
pip install -e ".[demucs]"  # Clean Dub vocal removal (keeps music & SFX, removes original voices)
```

Verify your environment:

```bash
syncdub doctor
```

---

## Usage

### 1. Web Studio (Browser UI + Browser Chat Bridge)

```bash
syncdub serve --port 8080
```

Open `http://127.0.0.1:8080`. Choose between two translation modes right in the sidebar:

- **Auto (Subscription CLI):** Drag & drop a video and let SyncDub call your signed-in `gemini`, `claude`, or `codex` CLI end-to-end.
- **Browser Chat Bridge (No CLI Required):** Upload a video → click **Extract Audio & Generate Prompt** → download the compact MP3 & click **Copy Prompt** → upload MP3 + paste prompt into your browser **ChatGPT / Claude / Gemini** chat → paste the JSON reply back and click **Render Dubbed Video**.

In both modes you can toggle **Clean Dub (Demucs)**, compare **Dubbed vs. Original** side-by-side, edit any segment's text or timestamps in the timeline table, and re-render in seconds using cached TTS clips.

### 2. Standalone CLI (`syncdub dub`)

```bash
# Auto-detect source language and dub to English (Gemini CLI + free Edge-TTS)
syncdub dub input.mp4 --to en --provider gemini --tts edge

# Dub Kazakh -> Russian with Clean Dub (Demucs vocal removal) & burned-in subtitles
syncdub dub input.mp4 --from kk --to ru --provider gemini --clean-dub --burn-subs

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

Add `--clean-dub` to strip original vocals via Demucs before mixing.

### 4. MCP Server & Agent Skill Integration

SyncDub ships with a lightweight, zero-extra-dependency stdio **Model Context Protocol (MCP)** server (`syncdub mcp`) exposing:
- `syncdub_doctor` — inspect installed dependencies & TTS/CLI availability
- `syncdub_list_voices` — list Edge-TTS or ElevenLabs voices for any language
- `syncdub_extract` — extract audio MP3/WAV, keyframes, and VAD speech windows
- `syncdub_render` — render a timing-synced dubbed `.mp4` + `.srt` from a `DubScript` JSON (supports `clean_dub`, Edge-TTS, and ElevenLabs)

Add SyncDub to **Claude Desktop**, **Cursor**, **Antigravity**, or any MCP-compatible client:

```json
{
  "mcpServers": {
    "syncdub": {
      "command": "/absolute/path/to/syncdub/.venv/bin/syncdub",
      "args": ["mcp"]
    }
  }
}
```

Or install the portable Agent Skill directly from [`skills/syncdub/SKILL.md`](skills/syncdub/SKILL.md):

```bash
mkdir -p ~/.claude/skills/syncdub
cp skills/syncdub/SKILL.md ~/.claude/skills/syncdub/SKILL.md
```

### 5. Inspect Languages & Voices

```bash
syncdub languages
syncdub voices --tts edge --lang zh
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

Maintainers can publish releases to PyPI using the included OIDC Trusted Publishing workflow (`.github/workflows/publish.yml`). See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

---

## License

Released under the [MIT License](LICENSE).
