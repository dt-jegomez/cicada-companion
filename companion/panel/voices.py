"""The voice samples in VOICES_DIR, as the panel lists, saves and deletes them."""

from __future__ import annotations

import os
import re
import wave
from pathlib import Path

from ..voice import REFERENCE_TYPES

NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_BYTES = 20 * 1024 * 1024
SHORT, LONG = 10.0, 30.0
MEDIA = {".wav": "audio/wav", ".flac": "audio/flac", ".mp3": "audio/mpeg"}


class VoiceError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def valid_name(name: str) -> bool:
    return bool(NAME.match(name))


def kind_of(data: bytes) -> str | None:
    """The sample's type from its first bytes: .wav, .flac, .mp3, or None."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"fLaC":
        return ".flac"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return ".mp3"
    return None


def seconds(path: Path) -> float | None:
    try:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as w:
                return round(w.getnframes() / w.getframerate(), 1)
        import soundfile  # comes with the voice extra

        return round(soundfile.info(str(path)).duration, 1)
    except Exception:  # noqa: BLE001 - an unreadable length is shown as unknown
        return None


def find(folder: Path, name: str) -> Path | None:
    if not valid_name(name):
        raise VoiceError(400, "a voice name has only letters, digits, - and _ (up to 40)")
    for suffix in REFERENCE_TYPES:
        path = folder / f"{name}{suffix}"
        if path.is_file():
            return path
    return None


def listing(folder: Path) -> list[dict]:
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.iterdir(), key=lambda p: p.stem.lower()):
        if path.suffix.lower() not in REFERENCE_TYPES or not path.is_file():
            continue
        length = seconds(path)
        warning = None
        if length is not None and length < SHORT:
            warning = "short"
        elif length is not None and length > LONG:
            warning = "long"
        out.append({"name": path.stem, "file": path.name, "seconds": length, "warning": warning,
                    "valid_name": valid_name(path.stem)})
    return out


def save(folder: Path, name: str, data: bytes, filename: str | None, replace: bool) -> Path:
    """Write a sample atomically. Refuses bad names, other types, more than 20 MB and, unless `replace`, a taken name."""
    if not valid_name(name):
        raise VoiceError(400, "a voice name has only letters, digits, - and _ (up to 40)")
    if len(data) > MAX_BYTES:
        raise VoiceError(413, "the file is larger than 20 MB")
    suffix = kind_of(data)
    declared = Path(filename).suffix.lower() if filename else None
    if suffix is None or (declared and declared not in REFERENCE_TYPES):
        raise VoiceError(415, "accepted types: WAV, FLAC, MP3")
    folder.mkdir(parents=True, exist_ok=True)
    existing = find(folder, name)
    if existing is not None and not replace:
        raise VoiceError(409, f"there is already a voice called {name}")
    target = (folder / f"{name}{suffix}").resolve()
    if target.parent != folder.resolve():
        raise VoiceError(400, "a voice is saved only in the voices folder")
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)
    if existing is not None and existing.resolve() != target:
        existing.unlink()  # mi-voz.mp3 replaced by mi-voz.wav: one sample per name
    return target
