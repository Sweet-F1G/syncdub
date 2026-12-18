# CLAUDE.md

Read [`AGENTS.md`](AGENTS.md) for the complete autonomous dubbing workflow.

## Quick Summary for Claude Code

1. Bootstrap once: `./scripts/agent_bootstrap.sh && source .venv/bin/activate`
2. Extract audio, keyframes, and speech windows: `syncdub extract <video> -o work/job`
3. Transcribe (via `pip install -e ".[asr]"` / `faster-whisper` or user-supplied transcript) and inspect `work/job/frames/*.jpg` for visual terminology context, then write `work/job/dub_script.json` matching `examples/sample_dub_script.json`.
4. Render synced video + `.srt`: `syncdub render <video> work/job/dub_script.json -o output.mp4 --tts edge` (add `--clean-dub` if Demucs is installed, or `--tts elevenlabs` if `ELEVENLABS_API_KEY` is provided).
5. You can also connect SyncDub natively via MCP (`syncdub mcp`) or install `skills/syncdub/SKILL.md`.
6. Run tests after any code edits: `pytest -v`.
