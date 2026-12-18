"""Tests for CLI commands and sample DubScript validation."""

import json
from pathlib import Path

from typer.testing import CliRunner

from syncdub.cli import app
from syncdub.models import DubScript

runner = CliRunner()


def test_cli_doctor_and_languages():
    res = runner.invoke(app, ["doctor"])
    assert res.exit_code == 0
    assert "edge-tts" in res.output

    res2 = runner.invoke(app, ["languages"])
    assert res2.exit_code == 0
    assert "Russian" in res2.output
    assert "English" in res2.output


def test_sample_dub_script_is_valid():
    sample_path = Path(__file__).resolve().parents[1] / "examples" / "sample_dub_script.json"
    data = json.loads(sample_path.read_text(encoding="utf-8"))
    script = DubScript.model_validate(data)
    assert len(script.segments) == 3
    assert script.segments[1].spoken_text == "All metrics update in real time via the A P I."
