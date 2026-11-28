"""Text to speech in your own voice, for Cicada's interpreting.

Backend: Chatterbox Multilingual (Resemble AI, MIT). It clones a voice from a short reference
recording and speaks 20+ languages, so a Spanish sample can speak English.
Install it separately (it brings PyTorch): pip install -r requirements-voice.txt
"""

from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path
from typing import Iterator, Protocol

from . import audio, languages
from .config import Settings

log = logging.getLogger("companion.voice")

_SENTENCE = re.compile(r"(?<=[.!?…;。！？])\s+")
MAX_CHARS = 280
REFERENCE_TYPES = (".wav", ".flac", ".mp3")  # long inputs are split so the first sentence plays while the rest is made


class Voice(Protocol):
    def load(self) -> None: ...
    @staticmethod
    def _supported() -> set[str]:
        from chatterbox.mtl_tts import SUPPORTED_LANGUAGES

        return set(SUPPORTED_LANGUAGES)

    def names(self) -> list[str]: ...
    def speak(self, text: str, voice: str | None, language: str) -> Iterator[bytes]: ...


def sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE.split(text.strip()) if p.strip()]
    out: list[str] = []
    for p in parts:
        # Glue very short pieces ("Yes." "OK.") to the next so the voice keeps its rhythm.
        if out and len(out[-1]) < 25 and len(out[-1]) + len(p) < MAX_CHARS:
            out[-1] = f"{out[-1]} {p}"
        else:
            out.append(p)
    final: list[str] = []
    for p in out:
        while len(p) > MAX_CHARS:
            cut = p.rfind(" ", 0, MAX_CHARS)
            cut = cut if cut > 0 else MAX_CHARS
            final.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            final.append(p)
    return final


class ChatterboxVoice:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        if self._model is not None:
            return
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        started = time.perf_counter()
        self._model = ChatterboxMultilingualTTS.from_pretrained(device=self.settings.voice_device)
        log.info("Chatterbox ready in %.1f s", time.perf_counter() - started)

    def names(self) -> list[str]:
        folder = self.settings.voices_dir
        if not folder.is_dir():
            return []
        return sorted({p.stem for p in folder.iterdir() if p.suffix.lower() in REFERENCE_TYPES})

    def reference(self, voice: str | None) -> Path | None:
        if not voice:
            return None
        for suffix in REFERENCE_TYPES:
            path = self.settings.voices_dir / f"{Path(voice).name}{suffix}"
            if path.is_file():
                return path
        return None

    def speak(self, text: str, voice: str | None, language: str) -> Iterator[bytes]:
        """Yield 24 kHz mono 16-bit PCM, one sentence at a time."""
        self.load()
        ref = self.reference(voice)
        if voice and ref is None:
            log.warning("no voices/%s.wav; using Chatterbox's default voice", voice)
        lang = languages.base(language) or "en"
        if lang not in self._supported():
            log.warning("Chatterbox does not speak %r; using English", lang)
            lang = "en"
        for piece in sentences(text):
            started = time.perf_counter()
            with self._lock:
                wav = self._model.generate(
                    piece,
                    language_id=lang,
                    audio_prompt_path=str(ref) if ref else None,
                    exaggeration=self.settings.voice_exaggeration,
                    cfg_weight=self.settings.voice_cfg_weight,
                )
            samples = wav.squeeze().detach().cpu().float().numpy()
            log.info("voice: %d chars in %.2f s", len(piece), time.perf_counter() - started)
            yield audio.to_pcm16(audio.resample(samples, int(self._model.sr), audio.SPEAK_RATE))
