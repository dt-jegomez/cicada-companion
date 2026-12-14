"""The settings the panel's form shows, and how each value is checked before .env is written.

Everything else in .env stays editable by hand. Help texts live in the panel's i18n files as `set_<KEY>`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..config import HARDWARE, LLM_ENGINES, NOTES_MODES, TRANSLATE_ENGINES, cpu_defaults
from ..voice import VOICE_DTYPES, VOICE_ENGINES

SECRET = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)
TRUE = {"1", "true", "yes", "on"}
FALSE = {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class Field:
    key: str
    group: str
    kind: str  # choice, int, float, bool, text, path, readonly
    default: str
    choices: tuple[str, ...] = field(default=())
    low: float | None = None
    high: float | None = None


FIELDS: tuple[Field, ...] = (
    # COMPANION_HOST is shown, never written: opening the companion to the network stays a decision made by hand.
    Field("COMPANION_HOST", "connection", "readonly", "127.0.0.1"),
    Field("COMPANION_PORT", "connection", "int", "8765", low=1, high=65535),
    Field("HARDWARE", "hardware", "choice", "auto", HARDWARE),
    Field("WHISPER_MODEL", "listening", "choice", "large-v3-turbo",
          ("large-v3-turbo", "large-v3", "medium", "small", "base")),
    Field("WHISPER_DEVICE", "listening", "choice", "cuda", ("cuda", "cpu")),
    Field("WHISPER_COMPUTE_TYPE", "listening", "choice", "float16", ("float16", "int8_float16", "int8")),
    Field("WHISPER_LANGUAGES", "listening", "text", ""),
    Field("TRANSLATE_ENGINE", "translation", "choice", "ollama", TRANSLATE_ENGINES),
    Field("OPUS_MT_PAIRS", "translation", "text", "es-en,en-es"),
    Field("TRANSLATE_MODEL", "translation", "text", "qwen3.5:4b"),
    Field("GLOSSARY_PATH", "translation", "path", "glossary.txt"),
    Field("NOTES_MODE", "notes", "choice", "live", NOTES_MODES),
    Field("LLM_ENGINE", "notes", "choice", "ollama", LLM_ENGINES),
    Field("LLAMA_MODEL_PATH", "notes", "path", ""),
    Field("LLAMA_SERVER_PATH", "notes", "path", "llama-server.exe"),
    Field("VOICE_ENABLED", "voice", "bool", "false"),
    Field("VOICE_ENGINE", "voice", "choice", "multilingual", VOICE_ENGINES),
    Field("VOICE_DTYPE", "voice", "choice", "float32", VOICE_DTYPES),
    Field("VOICE_LANGUAGE", "voice", "text", ""),
    Field("VOICE_CFG_WEIGHT", "voice", "float", "0.5", low=0, high=2),
    Field("VOICE_EXAGGERATION", "voice", "float", "0.5", low=0, high=2),
)
BY_KEY = {f.key: f for f in FIELDS}
GROUPS = ("connection", "hardware", "listening", "translation", "notes", "voice")


def is_secret(key: str) -> bool:
    return bool(SECRET.search(key))


def check(f: Field, value: str) -> tuple[str | None, str]:
    """(error message or None, the value as it will be written)."""
    value = value.strip()
    if f.kind == "readonly":
        return f"{f.key} is changed by hand in .env, not from the panel", value
    if "\n" in value or "\r" in value:
        return "one line only", value
    if f.kind == "choice" and value not in f.choices:
        return f"must be one of {', '.join(f.choices)}", value
    if f.kind in ("int", "float"):
        try:
            number = int(value) if f.kind == "int" else float(value)
        except ValueError:
            return ("must be a whole number" if f.kind == "int" else "must be a number"), value
        if (f.low is not None and number < f.low) or (f.high is not None and number > f.high):
            return f"must be between {f.low:g} and {f.high:g}", value
    if f.kind == "bool":
        if value.lower() not in TRUE | FALSE:
            return "must be true or false", value
        value = "true" if value.lower() in TRUE else "false"
    return None, value


def form(values: dict[str, str], hardware: str = "gpu") -> list[dict]:
    """The form's fields with the values in effect (the file's, else the default for `hardware`: gpu or cpu)."""
    overrides = cpu_defaults() if hardware == "cpu" else {}
    out = []
    for f in FIELDS:
        default = overrides.get(f.key, f.default)
        value = values.get(f.key, default)
        choices = list(f.choices)
        if f.kind == "choice" and value and value not in choices:
            choices.append(value)  # a value typed by hand stays selectable
        out.append({"key": f.key, "group": f.group, "kind": f.kind, "value": value, "choices": choices,
                    "default": default})
    return out
