"""Lightweight MCP (Model Context Protocol) stdio server for SyncDub.

Exposes SyncDub tools directly to Claude Desktop, Cursor, Antigravity, and any
MCP-compatible AI client with zero extra dependencies.

Run via: `syncdub mcp`
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from syncdub import __version__
from syncdub.audio import (
    compute_speech_activity_windows,
    extract_audio_tracks,
    extract_keyframes,
    probe_media,
)
from syncdub.models import DubRequestConfig, DubScript, MixConfig, TTSProviderName
from syncdub.pipeline import synthesize_and_render
from syncdub.providers import EdgeTTSProvider, ElevenLabsTTSProvider, diagnose_providers
from syncdub.providers.cli_llm import extract_json_payload, parse_dub_script

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "syncdub_doctor",
        "description": "Check installed tools (ffmpeg, gemini/claude/codex CLIs, faster-whisper, demucs, edge-tts, elevenlabs).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "syncdub_list_voices",
        "description": "List available TTS voices for free Edge-TTS or ElevenLabs API, optionally filtered by language code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tts_provider": {"type": "string", "enum": ["edge", "elevenlabs"], "default": "edge"},
                "lang_code": {"type": "string", "description": "Optional ISO language code (e.g. en, ru, zh, es, kk)"},
                "elevenlabs_api_key": {"type": "string", "description": "Optional ElevenLabs API key"},
            },
        },
    },
    {
        "name": "syncdub_extract",
        "description": "Extract compact MP3 audio, lossless WAV, keyframes, and speech-activity timestamps from a video so an AI agent can transcribe and translate it accurately.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_path": {"type": "string", "description": "Absolute path to the input video file"},
                "out_dir": {"type": "string", "description": "Directory for extracted artifacts"},
                "max_frames": {"type": "integer", "default": 8, "minimum": 1, "maximum": 20},
            },
            "required": ["video_path", "out_dir"],
        },
    },
    {
        "name": "syncdub_render",
        "description": "Synthesize translated segments, align timings, mix with ducked background (or Demucs clean dub), and mux into a dubbed MP4 + SRT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_path": {"type": "string", "description": "Absolute path to original input video"},
                "output_video_path": {"type": "string", "description": "Absolute path to output dubbed MP4"},
                "script_json": {
                    "type": "string",
                    "description": "Path to a DubScript JSON file OR inline JSON string containing segments",
                },
                "target_lang": {"type": "string", "default": "en"},
                "tts_provider": {"type": "string", "enum": ["edge", "elevenlabs"], "default": "edge"},
                "voice_id": {"type": "string"},
                "elevenlabs_api_key": {"type": "string"},
                "elevenlabs_model": {"type": "string", "default": "eleven_multilingual_v2"},
                "ambient_gain": {"type": "number", "default": 0.45},
                "duck_gain": {"type": "number", "default": 0.10},
                "burn_subtitles": {"type": "boolean", "default": False},
                "clean_dub": {"type": "boolean", "default": False, "description": "Use Demucs to remove original vocals"},
            },
            "required": ["video_path", "output_video_path", "script_json"],
        },
    },
]


async def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one MCP tool and return a structured JSON-serializable result."""
    if name == "syncdub_doctor":
        return {"providers": [p.model_dump() for p in diagnose_providers()]}

    if name == "syncdub_list_voices":
        tts_name = args.get("tts_provider", "edge")
        lang = args.get("lang_code")
        if tts_name == "elevenlabs":
            provider = ElevenLabsTTSProvider(api_key=args.get("elevenlabs_api_key"))
        else:
            provider = EdgeTTSProvider()
        voices = await provider.list_voices(lang_code=lang)
        return {"count": len(voices), "voices": [v.model_dump() for v in voices[:60]]}

    if name == "syncdub_extract":
        video = Path(args["video_path"]).expanduser().resolve()
        out_dir = Path(args["out_dir"]).expanduser().resolve()
        max_frames = int(args.get("max_frames", 8))

        media = await asyncio.to_thread(probe_media, video)
        if not media["has_audio"]:
            raise RuntimeError("Input video has no audio track.")
        wav_path, mp3_path = await asyncio.to_thread(extract_audio_tracks, video, out_dir)
        windows = await asyncio.to_thread(compute_speech_activity_windows, wav_path)
        frames = (
            await asyncio.to_thread(extract_keyframes, video, out_dir / "frames", max_frames)
            if media["has_video"]
            else []
        )
        manifest = {
            "input_video": str(video),
            "duration_sec": round(media["duration"], 3),
            "audio_mp3": str(mp3_path),
            "audio_wav": str(wav_path),
            "keyframes": [str(f) for f in frames],
            "speech_windows": [{"start": s, "end": e} for s, e in windows],
        }
        manifest_path = out_dir / "extract_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return {"manifest_path": str(manifest_path), **manifest}

    if name == "syncdub_render":
        video = Path(args["video_path"]).expanduser().resolve()
        out_video = Path(args["output_video_path"]).expanduser().resolve()
        raw_script = str(args["script_json"]).strip()

        maybe_path = Path(raw_script).expanduser()
        if maybe_path.exists() and maybe_path.is_file():
            raw_text = maybe_path.read_text(encoding="utf-8")
        else:
            raw_text = raw_script

        payload = extract_json_payload(raw_text)
        target_lang = args.get("target_lang") or payload.get("target_lang") or "en"
        script = parse_dub_script(payload, source_lang=payload.get("source_lang", "auto"), target_lang=target_lang)

        work_dir = out_video.parent / f".syncdub_work_{out_video.stem}"
        cfg = DubRequestConfig(
            source_lang=script.source_lang,
            target_lang=target_lang,
            tts_provider=TTSProviderName(args.get("tts_provider", "edge")),
            voice_id=args.get("voice_id") or None,
            elevenlabs_api_key=args.get("elevenlabs_api_key") or None,
            elevenlabs_model=args.get("elevenlabs_model", "eleven_multilingual_v2"),
            mix=MixConfig(
                ambient_gain=float(args.get("ambient_gain", 0.45)),
                duck_gain=float(args.get("duck_gain", 0.10)),
                burn_subtitles=bool(args.get("burn_subtitles", False)),
                remove_original_vocals=bool(args.get("clean_dub", False)),
            ),
        )
        result = await synthesize_and_render(
            input_video=video,
            script=script,
            config=cfg,
            work_dir=work_dir,
            output_video=out_video,
        )
        return {
            "output_video": str(result.output_video),
            "output_srt": str(result.output_srt),
            "script_json": str(result.script_json),
            "segments_count": len(result.script.segments),
            "duration_sec": round(result.duration, 3),
        }

    raise ValueError(f"Unknown MCP tool: {name}")


async def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single MCP JSON-RPC 2.0 request and return a response (or None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "syncdub", "version": __version__},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            data = await call_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


async def run_stdio_server() -> None:
    """Serve MCP over line-delimited JSON-RPC on stdin/stdout."""
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, sys.stdin)

    while True:
        line = await reader.readline()
        if not line:
            break
        raw = line.decode("utf-8", errors="replace").strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue
        resp = await handle_jsonrpc_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
