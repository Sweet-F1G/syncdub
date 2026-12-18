"""Rich Typer CLI for SyncDub."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Optional

import typer
import uvicorn
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from syncdub import __version__
from syncdub.config import LANGUAGES, get_settings
from syncdub.models import (
    DubRequestConfig,
    DubScript,
    LLMProviderName,
    MixConfig,
    TTSProviderName,
)
from syncdub.pipeline import dub_video_pipeline, synthesize_and_render
from syncdub.providers import EdgeTTSProvider, ElevenLabsTTSProvider, diagnose_providers

app = typer.Typer(
    name="syncdub",
    help="SyncDub — Multilingual AI video dubbing using your existing AI subscriptions (Gemini/Claude/Codex CLI) + Edge-TTS / ElevenLabs.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def doctor() -> None:
    """Check installed tools, subscription CLIs (Gemini/Claude/Codex), and TTS backends."""
    table = Table(title=f"SyncDub v{__version__} — Environment Diagnostics", show_lines=True)
    table.add_column("Component", style="bold cyan")
    table.add_column("Status", justify="center")
    table.add_column("Source / Path", style="dim")
    table.add_column("Notes")

    from rich.markup import escape
    for st in diagnose_providers():
        badge = "[bold green]READY[/bold green]" if st.available else "[yellow]NOT FOUND[/yellow]"
        table.add_row(st.name, badge, escape(st.binary_or_source or "-"), escape(st.note))

    console.print(table)


@app.command()
def languages() -> None:
    """List built-in language codes and default free Edge-TTS voices."""
    table = Table(title="Supported Languages (Any-to-Any)")
    table.add_column("Code", style="bold cyan")
    table.add_column("Language")
    table.add_column("Native")
    table.add_column("Default Male Voice", style="dim")
    table.add_column("Default Female Voice", style="dim")

    for code, info in LANGUAGES.items():
        table.add_row(code, info["name"], info["native"], info["male"], info["female"])
    console.print(table)


@app.command()
def voices(
    tts: TTSProviderName = typer.Option(TTSProviderName.EDGE, "--tts", help="TTS provider: edge or elevenlabs"),
    lang: Optional[str] = typer.Option(None, "--lang", help="Filter voices by language code (e.g. ru, en, kk, es)"),
    elevenlabs_key: Optional[str] = typer.Option(None, "--elevenlabs-key", envvar="ELEVENLABS_API_KEY"),
) -> None:
    """List available TTS voices for Edge-TTS or your ElevenLabs account."""
    async def _run():
        if tts == TTSProviderName.ELEVENLABS:
            provider = ElevenLabsTTSProvider(api_key=elevenlabs_key)
        else:
            provider = EdgeTTSProvider()
        return await provider.list_voices(lang_code=lang)

    items = asyncio.run(_run())
    table = Table(title=f"{tts.value.upper()} Voices" + (f" ({lang})" if lang else ""))
    table.add_column("Voice ID", style="bold cyan")
    table.add_column("Name")
    table.add_column("Locale / Accent")
    table.add_column("Gender")
    for v in items[:80]:
        table.add_row(v.id, v.name, v.language, v.gender)
    console.print(table)
    if len(items) > 80:
        console.print(f"[dim]Showing 80 of {len(items)} voices. Pass --lang <code> to filter.[/dim]")


@app.command()
def dub(
    video: Path = typer.Argument(..., exists=True, readable=True, help="Input video file (.mp4, .mov, .mkv)"),
    to: str = typer.Option("ru", "--to", "-t", help="Target language ISO code (e.g. ru, en, es, kk, de, zh)"),
    source: str = typer.Option("auto", "--from", "-f", help="Source language ISO code or 'auto'"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output dubbed video path"),
    provider: LLMProviderName = typer.Option(LLMProviderName.AUTO, "--provider", "-p", help="Subscription CLI: auto, gemini, claude, codex"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Optional model override for the CLI"),
    tts: TTSProviderName = typer.Option(TTSProviderName.EDGE, "--tts", help="TTS engine: edge (free) or elevenlabs (API)"),
    voice: Optional[str] = typer.Option(None, "--voice", "-v", help="Explicit voice ID (Edge ShortName or ElevenLabs voice_id)"),
    elevenlabs_key: Optional[str] = typer.Option(None, "--elevenlabs-key", envvar="ELEVENLABS_API_KEY"),
    elevenlabs_model: str = typer.Option("eleven_multilingual_v2", "--elevenlabs-model"),
    ambient_gain: float = typer.Option(0.45, "--ambient-gain", help="Original background volume in pauses (0.0-1.0)"),
    duck_gain: float = typer.Option(0.10, "--duck-gain", help="Original volume under dubbed speech (0.0-0.5)"),
    burn_subs: bool = typer.Option(False, "--burn-subs", help="Burn translated subtitles directly into video"),
    clean_dub: bool = typer.Option(False, "--clean-dub", help="Remove original vocals with Demucs (requires the optional demucs extra)"),
    no_vision: bool = typer.Option(False, "--no-vision", help="Skip keyframe extraction"),
) -> None:
    """Translate and synchronously dub a video from any language into any language."""
    out_path = output or video.with_name(f"{video.stem}_{to.upper()}.mp4")
    work_dir = get_settings().syncdub_work_dir / f"cli_{video.stem}_{to}"

    cfg = DubRequestConfig(
        source_lang=source,
        target_lang=to,
        llm_provider=provider,
        llm_model=model,
        tts_provider=tts,
        voice_id=voice,
        elevenlabs_api_key=elevenlabs_key,
        elevenlabs_model=elevenlabs_model,
        use_vision_frames=not no_vision,
        mix=MixConfig(
            ambient_gain=ambient_gain,
            duck_gain=duck_gain,
            burn_subtitles=burn_subs,
            remove_original_vocals=clean_dub,
        ),
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TextColumn("{task.percentage:>3.0f}%"),
        console=console,
    ) as prog:
        task_id = prog.add_task("Starting SyncDub...", total=100)

        def on_progress(_state, pct, msg):
            prog.update(task_id, completed=pct, description=msg)

        result = asyncio.run(
            dub_video_pipeline(
                input_video=video,
                output_video=out_path,
                config=cfg,
                work_dir=work_dir,
                progress_cb=on_progress,
            )
        )

    console.print(f"\n[bold green]Done![/bold green]")
    console.print(f"  Video:     [cyan]{result.output_video}[/cyan]")
    console.print(f"  Subtitles: [cyan]{result.output_srt}[/cyan]")
    console.print(f"  Script:    [cyan]{result.script_json}[/cyan]")
    console.print(f"  Segments:  {len(result.script.segments)} ({result.duration:.1f}s)")


@app.command()
def extract(
    video: Path = typer.Argument(..., exists=True, readable=True, help="Input video file"),
    out_dir: Path = typer.Option(Path("work/agent_job"), "--out-dir", "-o", help="Directory for extracted audio, keyframes, and speech timeline"),
    max_frames: int = typer.Option(8, "--max-frames", help="Number of evenly spaced keyframes to extract"),
) -> None:
    """Extract audio, keyframes, and speech-activity timestamps for AI-agent dubbing workflows."""
    from syncdub.audio import (
        compute_speech_activity_windows,
        extract_audio_tracks,
        extract_keyframes,
        probe_media,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    media = probe_media(video)
    if not media["has_audio"]:
        raise typer.BadParameter("Input video does not contain an audio stream.")

    wav_path, mp3_path = extract_audio_tracks(video, out_dir)
    windows = compute_speech_activity_windows(wav_path)
    frames = extract_keyframes(video, out_dir / "frames", max_frames=max_frames) if media["has_video"] else []

    manifest = {
        "input_video": str(video.resolve()),
        "duration_sec": round(media["duration"], 3),
        "width": media["width"],
        "height": media["height"],
        "audio_wav": str(wav_path),
        "audio_mp3": str(mp3_path),
        "keyframes": [str(f) for f in frames],
        "speech_windows": [{"start": s, "end": e} for s, e in windows],
    }
    manifest_path = out_dir / "extract_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    console.print(f"[bold green]Extracted workspace ready:[/bold green] [cyan]{out_dir}[/cyan]")
    console.print(f"  Audio (MP3): [cyan]{mp3_path}[/cyan]")
    console.print(f"  Keyframes:   {len(frames)} saved in [cyan]{out_dir / 'frames'}[/cyan]")
    console.print(f"  Windows:     {len(windows)} detected speech windows")
    console.print(f"  Manifest:    [cyan]{manifest_path}[/cyan]")


@app.command()
def render(
    video: Path = typer.Argument(..., exists=True, readable=True, help="Original video file"),
    script_file: Path = typer.Argument(..., exists=True, readable=True, help="DubScript JSON file"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output MP4 path"),
    tts: TTSProviderName = typer.Option(TTSProviderName.EDGE, "--tts", help="TTS engine: edge or elevenlabs"),
    voice: Optional[str] = typer.Option(None, "--voice", "-v", help="Explicit voice ID"),
    elevenlabs_key: Optional[str] = typer.Option(None, "--elevenlabs-key", envvar="ELEVENLABS_API_KEY"),
    elevenlabs_model: str = typer.Option("eleven_multilingual_v2", "--elevenlabs-model"),
    ambient_gain: float = typer.Option(0.45, "--ambient-gain"),
    duck_gain: float = typer.Option(0.10, "--duck-gain"),
    burn_subs: bool = typer.Option(False, "--burn-subs"),
    clean_dub: bool = typer.Option(False, "--clean-dub", help="Remove original vocals with Demucs (requires the optional demucs extra)"),
) -> None:
    """Re-render a dubbed video directly from a saved/edited DubScript JSON (no LLM call)."""
    script = DubScript.model_validate(json.loads(script_file.read_text(encoding="utf-8")))
    out_path = output or video.with_name(f"{video.stem}_{script.target_lang.upper()}.mp4")
    work_dir = get_settings().syncdub_work_dir / f"render_{video.stem}_{script.target_lang}"

    cfg = DubRequestConfig(
        source_lang=script.source_lang,
        target_lang=script.target_lang,
        tts_provider=tts,
        voice_id=voice,
        elevenlabs_api_key=elevenlabs_key,
        elevenlabs_model=elevenlabs_model,
        mix=MixConfig(
            ambient_gain=ambient_gain,
            duck_gain=duck_gain,
            burn_subtitles=burn_subs,
            remove_original_vocals=clean_dub,
        ),
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TextColumn("{task.percentage:>3.0f}%"),
        console=console,
    ) as prog:
        task_id = prog.add_task("Rendering...", total=100)

        def on_progress(_state, pct, msg):
            prog.update(task_id, completed=pct, description=msg)

        result = asyncio.run(
            synthesize_and_render(
                input_video=video,
                script=script,
                config=cfg,
                work_dir=work_dir,
                output_video=out_path,
                progress_cb=on_progress,
            )
        )

    console.print(f"\n[bold green]Rendered![/bold green] -> [cyan]{result.output_video}[/cyan]")


@app.command()
def mcp() -> None:
    """Run SyncDub as an MCP (Model Context Protocol) stdio server for AI clients."""
    from syncdub.mcp_server import run_stdio_server

    asyncio.run(run_stdio_server())


@app.command()
def serve(
    host: Optional[str] = typer.Option(None, "--host", help="Bind host"),
    port: Optional[int] = typer.Option(None, "--port", help="Bind port"),
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes"),
) -> None:
    """Launch the SyncDub Web Studio UI in your browser."""
    settings = get_settings()
    h = host or settings.syncdub_host
    p = port or settings.syncdub_port
    console.print(f"[bold green]SyncDub Web Studio[/bold green] -> [cyan]http://{h}:{p}[/cyan]")
    uvicorn.run("syncdub.web.app:app", host=h, port=p, reload=reload)


if __name__ == "__main__":
    app()
