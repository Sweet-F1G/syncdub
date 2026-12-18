"""Tests for FastAPI Web Studio endpoints."""

from fastapi.testclient import TestClient

from syncdub.web.app import app

client = TestClient(app)


def test_health_and_homepage():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    home = client.get("/")
    assert home.status_code == 200
    assert "SyncDub Studio" in home.text


def test_doctor_and_languages():
    doc = client.get("/api/doctor")
    assert doc.status_code == 200
    names = {p["name"] for p in doc.json()["providers"]}
    assert {"ffmpeg", "gemini", "claude", "codex", "demucs", "edge-tts", "elevenlabs"}.issubset(names)

    langs = client.get("/api/languages")
    assert langs.status_code == 200
    codes = {l["code"] for l in langs.json()["languages"]}
    assert {"ru", "en", "kk", "es", "de", "zh"}.issubset(codes)


def test_bridge_render_rejects_unknown_job():
    r = client.post("/api/bridge/missing123/render", json={"raw_json": "{}"})
    assert r.status_code == 404
