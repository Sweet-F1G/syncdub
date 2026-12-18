# Contributing to SyncDub

Contributions are welcome — new TTS providers, ASR backends, UI improvements, language defaults, and timing-sync enhancements!

## Local Setup

```bash
git clone https://github.com/Sweet-F1G/syncdub.git
cd syncdub
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

## Guidelines

1. Keep provider integrations modular under `src/syncdub/providers/` implementing `BaseLLMProvider` or `BaseTTSProvider`.
2. Add or update unit tests in `tests/` for any new behavior.
3. Keep `AGENTS.md` and `README.md` in sync when adding CLI flags or changing the `DubScript` JSON schema.
4. Open a pull request against `main` with a clear summary of your changes.
