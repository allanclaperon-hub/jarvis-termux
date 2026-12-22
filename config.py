"""Configuration de J.A.R.V.I.S. pour Termux (100 % bibliothèque standard)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"


def _load_dotenv(path: Path) -> None:
    """Charge un fichier .env simple sans dépendance externe."""
    if not path.exists():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if (value.startswith('"') and value.endswith('"')) or (
                value.startswith("'") and value.endswith("'")
            ):
                value = value[1:-1]
            os.environ.setdefault(key, value)
    except OSError:
        pass


def _as_bool(value: str | None, default: bool = True) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "oui", "on"}


def _as_float(value: str | None, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _as_int(value: str | None, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


@dataclass
class Config:
    user_name: str
    assistant_name: str
    city: str
    ai_provider: str  # none | gemini | groq | openai | ollama
    api_key: str
    model: str
    ollama_url: str
    tts_enabled: bool
    tts_lang: str
    tts_rate: float
    tts_pitch: float
    tts_stream: str
    server_host: str
    server_port: int
    wake_words: tuple[str, ...]
    history_limit: int


DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2:3b",
    "none": "",
}


def load_config() -> Config:
    """Charge la configuration depuis .env puis les variables d'environnement."""
    _load_dotenv(ENV_FILE)
    provider = os.getenv("AI_PROVIDER", "none").strip().lower()
    if provider not in DEFAULT_MODELS:
        provider = "none"

    model = os.getenv("AI_MODEL", "").strip() or DEFAULT_MODELS[provider]
    wake_raw = os.getenv("WAKE_WORDS", "jarvis,hey jarvis,ok jarvis")
    wake_words = tuple(w.strip().lower() for w in wake_raw.split(",") if w.strip())

    return Config(
        user_name=os.getenv("USER_NAME", "Monsieur").strip() or "Monsieur",
        assistant_name=os.getenv("ASSISTANT_NAME", "JARVIS").strip() or "JARVIS",
        city=os.getenv("CITY", "Paris").strip() or "Paris",
        ai_provider=provider,
        api_key=os.getenv("AI_API_KEY", "").strip(),
        model=model,
        ollama_url=os.getenv("OLLAMA_URL", "http://192.168.1.100:11434").strip().rstrip("/"),
        tts_enabled=_as_bool(os.getenv("TTS_ENABLED"), True),
        tts_lang=os.getenv("TTS_LANG", "fr-FR").strip() or "fr-FR",
        tts_rate=_as_float(os.getenv("TTS_RATE"), 1.05),
        tts_pitch=_as_float(os.getenv("TTS_PITCH"), 0.92),
        tts_stream=os.getenv("TTS_STREAM", "MUSIC").strip().upper() or "MUSIC",
        server_host=os.getenv("SERVER_HOST", "127.0.0.1").strip() or "127.0.0.1",
        server_port=_as_int(os.getenv("SERVER_PORT"), 8080),
        wake_words=wake_words,
        history_limit=max(2, _as_int(os.getenv("HISTORY_LIMIT"), 10)),
    )
