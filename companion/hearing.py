"""Speech to text with faster-whisper (CTranslate2 on CUDA)."""

from __future__ import annotations

import importlib.util
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from . import audio, languages
from .config import Settings

log = logging.getLogger("companion.hearing")

MIN_SECONDS = 0.3
LOW_CONFIDENCE = 0.6  # below this, trust Cicada's hint about the meeting language


@dataclass
class Transcript:
    text: str
    language: str  # BCP-47
    confidence: float
    seconds: float


class Hearer(Protocol):
    def load(self) -> None: ...
    def transcribe(self, wav: bytes, hint: str | None, names: list[str]) -> Transcript: ...


def add_cuda_dll_dirs() -> None:
    """On Windows, CTranslate2 needs cuBLAS and cuDNN DLLs on the search path.

    They usually come with PyTorch (torch/lib) or with the nvidia-cublas-cu12 / nvidia-cudnn-cu12 wheels.
    """
    if os.name != "nt":
        return
    candidates: list[Path] = []
    if (spec := importlib.util.find_spec("torch")) and spec.origin:
        candidates.append(Path(spec.origin).parent / "lib")
    if (spec := importlib.util.find_spec("nvidia")) and spec.submodule_search_locations:
        for root in spec.submodule_search_locations:
            for sub in ("cublas", "cudnn", "cuda_runtime"):
                candidates.append(Path(root) / sub / "bin")
    for folder in candidates:
        if folder.is_dir():
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


class WhisperHearer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        self._lock = threading.Lock()  # one transcription at a time keeps VRAM predictable

    def load(self) -> None:
        if self._model is not None:
            return
        add_cuda_dll_dirs()
        from faster_whisper import WhisperModel

        s = self.settings
        started = time.perf_counter()
        try:
            self._model = WhisperModel(s.whisper_model, device=s.whisper_device, compute_type=s.whisper_compute_type)
        except Exception as e:  # noqa: BLE001 - CUDA set-up problems surface as many exception types
            if s.whisper_device == "cpu":
                raise
            log.warning("Whisper could not start on %s (%s). Falling back to CPU, which is much slower. "
                        "See README > Troubleshooting.", s.whisper_device, e)
            self._model = WhisperModel(s.whisper_model, device="cpu", compute_type="int8")
        log.info("Whisper %s ready in %.1f s", s.whisper_model, time.perf_counter() - started)

    def transcribe(self, wav: bytes, hint: str | None, names: list[str]) -> Transcript:
        self.load()
        samples = audio.for_whisper(wav)
        seconds = len(samples) / audio.HEAR_RATE
        if seconds < MIN_SECONDS or float(abs(samples).max(initial=0.0)) < 1e-4:
            return Transcript("", hint or "en", 0.0, seconds)

        prompt = ", ".join(names)[:200] or None
        with self._lock:
            text, lang, confidence = self._run(samples, None, prompt)
            hinted = languages.to_whisper(hint)
            if hinted and confidence < LOW_CONFIDENCE and languages.base(lang) != hinted:
                # Short clips fool Whisper's language detection; Cicada knows what the meeting is in.
                text, lang, confidence = self._run(samples, hinted, prompt)
        return Transcript(text, languages.from_whisper(lang), confidence, seconds)

    def _run(self, samples, language: str | None, prompt: str | None) -> tuple[str, str, float]:
        s = self.settings
        segments, info = self._model.transcribe(
            samples,
            language=language,
            beam_size=s.whisper_beam_size,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=prompt,
        )
        kept = [
            seg.text.strip()
            for seg in segments
            # Whisper invents words in near-silence; drop segments it is unsure contain speech.
            if not (seg.no_speech_prob > 0.6 and seg.avg_logprob < -1.0)
        ]
        confidence = 1.0 if language else float(info.language_probability)
        return " ".join(t for t in kept if t).strip(), info.language, confidence
