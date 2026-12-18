---
name: syncdub
description: Synchronously translate and dub any video from any language into any language using SyncDub Studio (free Edge-TTS or optional ElevenLabs API, with timing alignment, smooth ducking, optional Demucs clean dub, and SRT subtitles). Use whenever a user asks to translate, voice-over, or dub a video file.
---

# SyncDub Agent Skill

Follow this workflow to produce tightly synchronized, natural multilingual video dubs using your own multimodal reasoning (no extra LLM API keys required).

## 1. Ensure SyncDub is Installed

```bash
# Inside a SyncDub clone:
./scripts/agent_bootstrap.sh && source .venv/bin/activate
# Or check if already installed globally:
syncdub doctor
```

Verify `ffmpeg` and `edge-tts` are `READY`.

## 2. Extract Audio, Keyframes, and Speech Windows

```bash
syncdub extract "<VIDEO_PATH>" -o work/dub_job
```

Inspect:
- `work/dub_job/extract_manifest.json` — duration and detected speech activity windows
- `work/dub_job/original_audio.mp3` — listen directly (or split long clips into 20–30s chunks with `ffmpeg`)
- `work/dub_job/frames/frame_*.jpg` — inspect on-screen text, slides, product names, and technical labels

## 3. Author `work/dub_job/dub_script.json`

Write a JSON file following `examples/sample_dub_script.json`:

```json
{
  "source_lang": "auto",
  "target_lang": "<ISO_CODE>",
  "detected_source_lang": "<ISO_CODE>",
  "context_summary": "<1-sentence domain summary>",
  "segments": [
    {
      "id": "01",
      "start": 0.45,
      "end": 2.10,
      "speaker": "spk1",
      "gender": "male",
      "original_text": "<original line>",
      "translated_text": "<concise translation matching the [start, end] window>",
      "tts_text": null,
      "rate": "+0%"
    }
  ]
}
```

### Timing & Quality Rules
- Split long pauses into separate segments so every phrase lands on the original beat.
- Keep each `translated_text` concise enough to speak naturally inside `[start, end]`.
- Use `tts_text` only when acronyms or technical abbreviations need phonetic spelling for TTS (keep clean spelling in `translated_text` for `.srt` subtitles).
- Tag distinct speakers (`spk1`, `spk2`, ...) with accurate `gender` (`male` / `female`).

## 4. Render Dubbed Video + SRT

**Free Edge-TTS (100+ languages):**
```bash
syncdub render "<VIDEO_PATH>" work/dub_job/dub_script.json -o "<OUTPUT_MP4>" --tts edge
```

**Optional ElevenLabs API:**
```bash
syncdub render "<VIDEO_PATH>" work/dub_job/dub_script.json -o "<OUTPUT_MP4>" \
  --tts elevenlabs --elevenlabs-key "$ELEVENLABS_API_KEY" --elevenlabs-model eleven_multilingual_v2
```

**Optional Clean Dub (removes original vocals via Demucs while keeping music/SFX):**
Add `--clean-dub` (requires `pip install -e ".[demucs]"`).

**Optional Burned-in Subtitles:**
Add `--burn-subs`.

## 5. Verify Result

Listen to `<OUTPUT_MP4>` if your environment supports media playback. Because SyncDub caches TTS clips by content hash, fixing any line or timestamp in `dub_script.json` and re-running `syncdub render` takes only seconds.
