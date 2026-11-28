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

import numpy as np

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

    They come with the nvidia-cublas-cu12 / nvidia-cudnn-cu12 wheels or, once the voice is installed, with PyTorch.
    """
    if os.name != "nt":
        return
    if importlib.util.find_spec("torch"):
        # On import, PyTorch loads every DLL in torch/lib, its own cuDNN included; CTranslate2 then reuses them.
        # Letting CTranslate2 load the nvidia-cudnn-cu12 build first and PyTorch its own afterwards mixes two
        # cuDNN versions in one process, which kills it with "Could not load symbol cudnnGetLibConfig".
        import torch  # noqa: F401

        return
    candidates: list[Path] = []
    if (spec := importlib.util.find_spec("nvidia")) and spec.submodule_search_locations:
        for root in spec.submodule_search_locations:
            for sub in ("cublas", "cudnn", "cuda_runtime"):
                candidates.append(Path(root) / sub / "bin")
    for folder in candidates:
        if folder.is_dir():
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


def _warm_up(model) -> None:
    noise = (np.random.default_rng(0).standard_normal(audio.HEAR_RATE) * 0.01).astype(np.float32)
    segments, _ = model.transcribe(noise, language="en", beam_size=1, vad_filter=False)
    list(segments)  # transcription is lazy: consume it so the GPU really runs


class WhisperHearer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.device: str | None = None  # where Whisper actually runs, once loaded
        self._model = None
        self._lock = threading.Lock()  # one transcription at a time keeps VRAM predictable

    def load(self) -> None:
        if self._model is not None:
            return
        add_cuda_dll_dirs()
        from faster_whisper import WhisperModel

        s = self.settings
        started = time.perf_counter()
        device, compute_type = s.whisper_device, s.whisper_compute_type
        try:
            model = WhisperModel(s.whisper_model, device=device, compute_type=compute_type)
            # cuBLAS/cuDNN load on the first inference, not with the model: run one now so a missing DLL
            # shows up here (and falls back) instead of failing Cicada's first sentence. It also warms up.
            _warm_up(model)
        except Exception as e:  # noqa: BLE001 - CUDA set-up problems surface as many exception types
            if device == "cpu":
                raise
            log.warning("Whisper could not start on %s (%s). Falling back to CPU, which is much slower. "
                        "See README > Troubleshooting.", device, e)
            device, compute_type = "cpu", "int8"
            model = WhisperModel(s.whisper_model, device=device, compute_type=compute_type)
        self._model = model
        log.info("Whisper %s ready on %s (%s) in %.1f s", s.whisper_model, device, compute_type,
                 time.perf_counter() - started)
        self.device = device

    def transcribe(self, wav: bytes, hint: str | None, names: list[str]) -> Transcript:
        self.load()
        samples = audio.for_whisper(wav)
        seconds = len(samples) / audio.HEAR_RATE
        if seconds < MIN_SECONDS or float(abs(samples).max(initial=0.0)) < 1e-4:
            return Transcript("", hint or "en", 0.0, seconds)

        prompt = ", ".join(names)[:200] or None
        allowed = self.settings.meeting_languages()
        with self._lock:
            text, lang, confidence, ranked = self._run(samples, None, prompt)
            hinted = languages.to_whisper(hint)
            if allowed and lang not in allowed:
                # Whisper heard "gracias" as Italian "grazie": take the likeliest language the meeting is in.
                best = next((code for code, _ in ranked if code in allowed), hinted or sorted(allowed)[0])
                log.info("Whisper heard %s; taking %s, a language of this meeting", lang, best)
                text, lang, confidence, _ = self._run(samples, best, prompt)
            elif hinted and confidence < LOW_CONFIDENCE and languages.base(lang) != hinted:
                # Short clips fool Whisper's language detection; Cicada knows what the meeting is in.
                text, lang, confidence, _ = self._run(samples, hinted, prompt)
        return Transcript(text, languages.from_whisper(lang), confidence, seconds)

    def _run(self, samples, language: str | None, prompt: str | None) -> tuple[str, str, float, list]:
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
        ranked = sorted(getattr(info, "all_language_probs", None) or [], key=lambda p: -p[1])
        return " ".join(t for t in kept if t).strip(), info.language, confidence, ranked
