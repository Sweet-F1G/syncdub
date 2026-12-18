#!/usr/bin/env bash
set -euo pipefail

# One-command idempotent bootstrap for SyncDub (humans & AI agents).
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[SyncDub] ERROR: ffmpeg is not installed."
  echo "  macOS:  brew install ffmpeg"
  echo "  Ubuntu: sudo apt-get update && sudo apt-get install -y ffmpeg"
  exit 1
fi

PYTHON_BIN=""
for candidate in python3.12 python3.11 python3.13 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "[SyncDub] ERROR: Python 3.10+ is required."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[SyncDub] Creating virtual environment with $PYTHON_BIN..."
  "$PYTHON_BIN" -m venv .venv
fi

echo "[SyncDub] Installing SyncDub in editable mode..."
.venv/bin/pip install -q -e .

if [ "${SYNCDUB_WITH_ASR:-0}" = "1" ]; then
  echo "[SyncDub] Installing optional faster-whisper ASR extra..."
  .venv/bin/pip install -q -e ".[asr]"
fi

echo "[SyncDub] Environment check:"
.venv/bin/syncdub doctor

echo ""
echo "[SyncDub] Ready! Activate with: source .venv/bin/activate"
