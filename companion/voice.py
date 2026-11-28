"""Text to speech in your own voice, for Cicada's interpreting.

Backend: Chatterbox Multilingual (Resemble AI, MIT). It clones a voice from a short reference
recording and speaks 20+ languages, so a Spanish sample can speak English.
Install it separately (it brings PyTorch): pip install -r requirements-voice.txt
"""

from __future__ import annotations

import logging
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterator, Protocol

import numpy as np

from . import audio, languages
from .config import Settings
from .translation import capitalized_mid_sentence

log = logging.getLogger("companion.voice")

_SENTENCE = re.compile(r"(?<=[.!?…;。！？])\s+")
MAX_CHARS = 280  # long inputs are split so the first sentence plays while the rest is made
REFERENCE_TYPES = (".wav", ".flac", ".mp3")
# Chatterbox only reads the first 10 s of a reference (6 s for its speech tokens), so give it the best 10 s.
REFERENCE_SECONDS = 10.0
WARM_UP_TEXT = "Hello, can you hear me?"
VOICE_DTYPES = ("float32", "bfloat16", "float16")
# multilingual: 23 languages, about real time. turbo: English only, ~2.5x faster (RTF ~0.45 on an RTX 4060).
VOICE_ENGINES = ("multilingual", "turbo")


class Voice(Protocol):
    def load(self) -> None: ...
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


# Chatterbox speaks at about real time and only starts once a whole piece is made, so the room waits for the
# entire first piece. Cutting the first sentence after a short clause lets it start ~2.5 s in; the rest is
# made while that plays.
_CLAUSE_END = re.compile(r"[,;:—–]$")
_CLAUSE_START = re.compile(r"^(and|but|so|because|which|that|then|or|while|when|y|pero|que|porque|cuando)$", re.I)
MIN_WORDS = 4  # shorter pieces come out rushed or clipped


def first_piece_split(sentence: str, target: int) -> tuple[str, str] | None:
    """Cut a sentence into a short head of about `target` characters and the rest, at a clause boundary if
    there is one near the start, else at the word nearest `target`. None when it is short enough already."""
    words = sentence.split(" ")
    if target <= 0 or len(sentence) < target * 1.6 or len(words) < 2 * MIN_WORDS:
        return None
    cuts = range(MIN_WORDS, len(words) - MIN_WORDS + 1)  # head = words[:i], both sides >= MIN_WORDS words
    length = {i: len(" ".join(words[:i])) for i in cuts}
    clauses = [i for i in cuts if target / 2 <= length[i] <= target * 1.75
               and (_CLAUSE_END.search(words[i - 1]) or _CLAUSE_START.match(words[i]))]
    i = clauses[0] if clauses else min(cuts, key=lambda i: abs(length[i] - target))
    return " ".join(words[:i]), " ".join(words[i:])


def pieces(text: str, first_chars: int) -> list[str]:
    """What the voice says, one piece at a time: sentences, with a short first piece."""
    out = sentences(text)
    if out and (split := first_piece_split(out[0], first_chars)):
        out[:1] = list(split)
    return out


def looks_english(text: str) -> bool:
    """English is written in plain ASCII letters; Spanish, French, German... mark theirs (ñ, á, ü, ¿, ¡) and other
    scripts are not Latin. A rough test, but enough to keep Turbo from reading Spanish with an English accent."""
    if "¿" in text or "¡" in text:
        return False
    # Names keep their accents in English ("My name is Juan Gómez"), so capitalized words in the middle of a
    # sentence do not count; the first word of a sentence ("Mañana ...") does.
    names = set(capitalized_mid_sentence(text))
    letters = [c for w in re.findall(r"\w+", text) if w not in names for c in w if c.isalpha()]
    return not letters or sum(not c.isascii() for c in letters) <= len(letters) * 0.02


def best_window(x: np.ndarray, rate: int, seconds: float = REFERENCE_SECONDS) -> np.ndarray:
    """The `seconds` of `x` with the most speech, without silence at either edge."""
    hop = max(1, rate // 50)  # 20 ms frames
    n = len(x) // hop
    if n == 0:
        return x
    level = 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9)
    voiced = level > level.max() - 35.0
    first, last = int(np.argmax(voiced)), n - 1 - int(np.argmax(voiced[::-1]))
    voiced = voiced[first:last + 1]
    width = int(seconds * rate / hop)
    if len(voiced) <= width:
        start = first
    else:
        counts = np.convolve(voiced.astype(np.int32), np.ones(width, np.int32), mode="valid")
        start = first + int(np.argmax(counts))
        last = start + width - 1
    return x[start * hop:(last + 1) * hop]


def prepared_reference(path: Path, folder: Path | None = None) -> Path:
    """A WAV copy of the reference cut to its best 10 s of speech. FLAC and MP3 are used as they are."""
    if path.suffix.lower() != ".wav":
        return path
    folder = folder or Path(tempfile.gettempdir()) / "cicada-companion-voices"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{path.stem}-{int(path.stat().st_mtime)}.wav"
    if not out.is_file():
        x, rate = audio.read_wav(path.read_bytes())
        out.write_bytes(audio.wav_bytes(audio.to_pcm16(best_window(x, rate)), rate))
    return out


class ChatterboxVoice:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        self._lock = threading.Lock()
        self._default = None  # Chatterbox's built-in voice
        self._conds: dict[tuple[str, float], object] = {}  # prepared references, one per voice file

    def load(self) -> None:
        if self._model is not None:
            return
        if self.settings.voice_dtype not in VOICE_DTYPES:
            raise ValueError(f"VOICE_DTYPE must be one of {', '.join(VOICE_DTYPES)}, not {self.settings.voice_dtype!r}")
        if self.settings.voice_engine not in VOICE_ENGINES:
            raise ValueError(f"VOICE_ENGINE must be one of {', '.join(VOICE_ENGINES)}, not {self.settings.voice_engine!r}")
        if self._turbo:
            from chatterbox.tts_turbo import ChatterboxTurboTTS as Model
        else:
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS as Model
        started = time.perf_counter()
        model = Model.from_pretrained(device=self.settings.voice_device)
        if self.settings.voice_dtype != "float32":
            import torch

            # T3, the 0.5B model that writes the speech tokens, is most of Chatterbox's memory.
            model.t3.to(dtype=getattr(torch, self.settings.voice_dtype))
            if torch.cuda.is_available():
                torch.cuda.empty_cache()  # hand the float32 copy back to the GPU, or the saving never shows
        self._default = self._cast(model.conds)
        self._model = model  # only once it is complete: a half-loaded model would fail every sentence
        log.info("Chatterbox %s ready in %.1f s", self.settings.voice_engine, time.perf_counter() - started)
        self._warm_up()

    @property
    def _turbo(self) -> bool:
        return self.settings.voice_engine == "turbo"

    def _generate(self, text: str, language: str):
        """One piece of speech. Call with the lock held and the voice chosen (_use)."""
        before = self._attention_hooks()
        try:
            if self._turbo:  # English only; no CFG or exaggeration
                return self._model.generate(text)
            return self._model.generate(text, language_id=language, exaggeration=self.settings.voice_exaggeration,
                                        cfg_weight=self.settings.voice_cfg_weight)
        finally:
            self._drop_hooks_since(before)

    def _warm_up(self) -> None:
        """Prepare every voice in voices/ and speak once, so Cicada's first sentence is not the slow one."""
        started = time.perf_counter()
        names = self.names()
        with self._lock:
            for name in names:
                self._use(self.reference(name))
            self._generate(WARM_UP_TEXT, "en")
        log.info("voice warmed up in %.1f s (voices: %s)", time.perf_counter() - started, ", ".join(names) or "none")

    def _attention_modules(self) -> list:
        layers = getattr(getattr(getattr(self._model, "t3", None), "tfmr", None), "layers", None) or []
        return [layer.self_attn for layer in layers if hasattr(getattr(layer, "self_attn", None), "_forward_hooks")]

    def _attention_hooks(self) -> list[set]:
        return [set(m._forward_hooks) for m in self._attention_modules()]

    def _drop_hooks_since(self, before: list[set]) -> None:
        """Chatterbox 0.1.7 adds forward hooks to three attention layers on every generate() and never removes
        them; each copies attention to the CPU on every token, so they pile up and slow a long meeting down."""
        for module, kept in zip(self._attention_modules(), before):
            for key in set(module._forward_hooks) - kept:
                del module._forward_hooks[key]

    def _cast(self, conds):
        """T3's conditioning must match T3's dtype once it runs in bfloat16 or float16."""
        if self.settings.voice_dtype == "float32" or not hasattr(conds, "t3"):
            return conds
        import torch

        dtype = getattr(torch, self.settings.voice_dtype)
        for name, value in vars(conds.t3).items():
            if torch.is_tensor(value) and value.is_floating_point():
                setattr(conds.t3, name, value.to(dtype))
        return conds

    def _supported(self) -> set[str]:
        if self._turbo:
            return {"en"}
        from chatterbox.mtl_tts import SUPPORTED_LANGUAGES

        return set(SUPPORTED_LANGUAGES)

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

    def _use(self, ref: Path | None) -> None:
        """Point the model at a voice. Chatterbox re-reads the reference on every call that passes it,
        so each file is prepared once and kept (a re-recorded file has a new mtime and is prepared again)."""
        if ref is None:
            self._model.conds = self._default
            return
        key = (str(ref), ref.stat().st_mtime)
        if key not in self._conds:
            started = time.perf_counter()
            self._model.prepare_conditionals(str(prepared_reference(ref)), exaggeration=self.settings.voice_exaggeration)
            self._conds[key] = self._cast(self._model.conds)
            log.info("voice %s prepared in %.2f s", ref.stem, time.perf_counter() - started)
        self._model.conds = self._conds[key]

    def speak(self, text: str, voice: str | None, language: str) -> Iterator[bytes]:
        """Yield 24 kHz mono 16-bit PCM, one sentence at a time."""
        self.load()
        ref = self.reference(voice)
        if voice and ref is None:
            log.warning("no voices/%s.wav; using Chatterbox's default voice", voice)
        lang = languages.base(language) or "en"
        if self._turbo:
            # `language` is the last target Cicada asked for, which the subtitles of the others also set, so it can
            # say Spanish while you are being interpreted into English. Turbo speaks English only: judge the text.
            if not looks_english(text):
                # Failing before any audio makes the server answer with an error, and Cicada speaks with the
                # Windows voice instead of reading another language with an English accent.
                raise ValueError("Chatterbox Turbo speaks English only, and this text is not English")
            lang = "en"
        elif lang not in self._supported():
            log.warning("Chatterbox does not speak %r; using English", lang)
            lang = "en"
        for piece in pieces(text, self.settings.voice_first_piece_chars):
            started = time.perf_counter()
            with self._lock:
                self._use(ref)
                wav = self._generate(piece, lang)
            samples = wav.squeeze().detach().cpu().float().numpy()
            log.info("voice: %d chars in %.2f s", len(piece), time.perf_counter() - started)
            yield audio.to_pcm16(audio.resample(samples, int(self._model.sr), audio.SPEAK_RATE))
