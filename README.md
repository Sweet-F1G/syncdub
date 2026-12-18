# SyncDub Studio

**Мультиязычный ИИ-инструмент для синхронного перевода и озвучки видео с любого языка на любой — через ваши действующие подписки (Gemini CLI, Claude Code CLI, Codex CLI) без отдельного API-биллинга, с бесплатной озвучкой Edge-TTS и опциональной интеграцией ElevenLabs API.**

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![TTS: Edge-TTS & ElevenLabs](https://img.shields.io/badge/TTS-Edge--TTS%20%7C%20ElevenLabs-purple)

---

## Возможности

- **С любого языка на любой (35+ встроенных языков + автоопределение):** русский, английский, казахский, узбекский, турецкий, немецкий, французский, испанский, китайский, японский, корейский и другие.
- **Работа от действующих подписок (через официальные CLI):**
  - **Gemini CLI (`gemini`)** — мультимодальный режим: напрямую «слушает» аудио и «смотрит» ключевые кадры видео (отлично справляется со смешанной речью вроде *казахский + русский* и техническими терминами с экрана).
  - **Claude Code CLI (`claude`)** — перевод и адаптация таймингов через подписку Claude Pro/Max (в связке с локальным `faster-whisper`).
  - **OpenAI Codex CLI (`codex`)** — перевод через подписку ChatGPT Plus/Pro (в связке с локальным `faster-whisper`).
- **Два движка озвучки (TTS):**
  - **Edge-TTS (по умолчанию, бесплатно)** — 100+ языков, 300+ нейронных голосов, автоматическое разделение тембра между спикерами и кэширование реплик.
  - **ElevenLabs API (опционально)** — модели `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`, загрузка голосов из вашего аккаунта (включая клонированные), настройки `stability` / `similarity`.
- **Точная синхронизация и сведение:**
  - Автоматическая обрезка тишины и мягкая подгонка темпа (`atempo`) только при выходе за границу реплики.
  - Плавный **дакинг (raised-cosine)** оригинальной дорожки: исходный голос приглушается во время дубляжа, а живой фон и звуки окружения сохраняются.
  - Сборка видео без потери качества (`-c:v copy`) + экспорт субтитров `.srt` и опция вшивания субтитров в видео.
- **Web Studio + CLI:** современный браузерный интерфейс с плеером «Оригинал / Перевод» и **интерактивным редактором таймкодов и реплик** (изменил одну фразу → пересобрал за пару секунд за счёт кэша!).

---

## Архитектура

```mermaid
flowchart LR
    V["Видео (.mp4/.mov/.mkv)"] --> FF["FFmpeg<br/>Аудио WAV/MP3 + Ключевые кадры + VAD"]
    FF --> LLM["Подписочный CLI<br/>Gemini CLI / Claude CLI / Codex CLI"]
    LLM --> JSON["DubScript JSON<br/>таймкоды + спикеры + перевод"]
    JSON --> EDIT["Редактор в Web UI<br/>(опционально)"]
    EDIT --> TTS["TTS-бэкенд<br/>Edge-TTS (free) / ElevenLabs (API)"]
    TTS --> MIX["Сведение & Дакинг<br/>trim + atempo + raised-cosine ducking"]
    MIX --> OUT["Готовый .mp4 + .srt"]
```

---

## Быстрый старт

### 1. Требования
- **Python 3.10+**
- **FFmpeg** (`brew install ffmpeg` на macOS / `sudo apt install ffmpeg` на Linux)
- Минимум один установленный и авторизованный CLI по подписке:
  - **Gemini CLI (рекомендуется для видео/аудио):** `brew install gemini-cli` (или `npm i -g @google/gemini-cli`), затем один раз выполните `gemini` и войдите через Google-аккаунт.
  - **Claude Code CLI:** `npm i -g @anthropic-ai/claude-code` → `claude login` *(потребуется локальный ASR: `pip install -e '.[asr]'`)*.
  - **Codex CLI:** `npm i -g @openai/codex` → `codex login` *(потребуется локальный ASR: `pip install -e '.[asr]'`)*.

### 2. Установка

```bash
git clone <your-repo-url> syncdub
cd syncdub

python3 -m venv .venv
source .venv/bin/activate

# Базовая установка (Gemini CLI + Edge-TTS + ElevenLabs API + Web Studio)
pip install -e .

# Опционально: локальный faster-whisper (нужен для Claude CLI / Codex CLI)
pip install -e ".[asr]"
```

Скопируйте `.env.example` в `.env` (нужно только если хотите сохранить `ELEVENLABS_API_KEY` или поменять настройки по умолчанию):

```bash
cp .env.example .env
```

Проверьте готовность окружения:

```bash
syncdub doctor
```

---

## Использование

### Вариант 1: Web Studio (в браузере)

```bash
syncdub serve --port 8080
```

Откройте `http://127.0.0.1:8080`:
1. Перетащите видео в окно загрузки.
2. Выберите язык оригинала (или `Auto`) и целевой язык перевода.
3. Выберите подписочный CLI (`Gemini`, `Claude` или `Codex`) и движок озвучки (`Edge-TTS` или `ElevenLabs API`).
4. Нажмите **«Перевести и озвучить видео»**.
5. При необходимости поправьте любую реплику или таймкод в таблице справа и нажмите **«Пересобрать озвучку с правками»** — неизменённые сегменты возьмутся из кэша мгновенно.

### Вариант 2: Из терминала (CLI)

```bash
# Автоматический перевод и дубляж (например, с казахского на русский через Gemini CLI + Edge-TTS)
syncdub dub input.mp4 --from kk --to ru --provider gemini --tts edge

# Перевод на английский с озвучкой через ElevenLabs Multilingual v2
syncdub dub input.mp4 --to en --provider gemini --tts elevenlabs \
  --elevenlabs-key "$ELEVENLABS_API_KEY" \
  --elevenlabs-model eleven_multilingual_v2

# Посмотреть доступные голоса
syncdub voices --tts edge --lang ru
syncdub voices --tts elevenlabs --elevenlabs-key "$ELEVENLABS_API_KEY"

# Быстрая пересборка видео из отредактированного JSON-скрипта (без повторного вызова LLM)
syncdub render input.mp4 work/cli_input_ru/dub_script.json -o output_final.mp4
```

---

## Разработка и тесты

```bash
pip install -e ".[dev]"
pytest
```

---

## Лицензия

MIT — см. файл [LICENSE](LICENSE).
