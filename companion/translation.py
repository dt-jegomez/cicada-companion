"""Translation with OPUS-MT (Helsinki-NLP, Apache-2.0) on CTranslate2: one small model per language pair.

A dedicated translation model is all the conversation needs once the meeting notes are off: ~76 MB per direction
(int8), 70-200 ms per sentence on the CPU, and no GPU memory, so Whisper and the cloned voice keep the whole card.
It translates and nothing else: it never answers a question instead of translating it.

Models are converted from Hugging Face on first use into MODELS_DIR (that step needs `transformers` and PyTorch,
which the voice extra installs); after that only `ctranslate2` and `sentencepiece` are used.
"""

from __future__ import annotations

import logging
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable, Sequence

from . import languages
from .config import Settings

log = logging.getLogger("companion.translation")

REPO = "Helsinki-NLP/opus-mt-{pair}"
TOKENIZERS = ("source.spm", "target.spm")

# What a glossary term is swapped for before translating. Measured with the real es-en/en-es models by
# scripts/glossary-check.py: an uppercase nonsense token, n counted from 0, is copied exactly once in 30/30 sentences.
PLACEHOLDER = "ZXQ{n}"


def fold(text: str) -> str:
    """Lucía -> Lucia, Andrés -> Andres."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


_WORD = re.compile(r"\w+", re.UNICODE)
_SENTENCE_START = re.compile(r"(?:^|[.!?¿¡:]\s*)$")


def capitalized_mid_sentence(text: str) -> list[str]:
    """Words that start with a capital where a sentence does not start: names, not 'Está' opening a sentence."""
    return [m.group(0) for m in _WORD.finditer(text)
            if m.group(0)[:1].isupper() and not _SENTENCE_START.search(text[:m.start()])]


def restore_names(source: str, translation: str, names: list[str] = ()) -> str:
    """OPUS-MT drops accents from names it copies (Lucía -> Lucia). Put back the spelling of Cicada's names and
    of capitalized words in the middle of a source sentence that came out without their accents."""
    wanted = {fold(w): w for w in [*names, *capitalized_mid_sentence(source)] if fold(w) != w}
    if not wanted:
        return translation
    return _WORD.sub(lambda m: wanted.get(m.group(0), m.group(0)), translation)


def convert(pair: str, folder: Path) -> None:
    """Hugging Face OPUS-MT -> CTranslate2 int8, plus its SentencePiece tokenizers."""
    try:
        from ctranslate2.converters import TransformersConverter
        from huggingface_hub import hf_hub_download
    except ImportError as e:  # pragma: no cover - depends on the install
        raise RuntimeError("converting OPUS-MT needs transformers and PyTorch: "
                           "scripts\\install.ps1 -Voice installs them") from e
    repo = REPO.format(pair=pair)
    started = time.perf_counter()
    tmp = folder.with_name(folder.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    TransformersConverter(repo).convert(str(tmp), quantization="int8", force=True)
    for name in TOKENIZERS:
        shutil.copy(hf_hub_download(repo, name), tmp / name)
    tmp.rename(folder)  # only a complete model ends up under its final name
    log.info("OPUS-MT %s converted in %.0f s", pair, time.perf_counter() - started)


class OpusMT:
    def __init__(self, settings: Settings, converter: Callable[[str, Path], None] = convert):
        self.settings = settings
        self.pairs = [p.strip() for p in settings.opus_mt_pairs.split(",") if p.strip()]
        self._convert = converter
        self._models: dict[str, tuple] = {}
        self._lock = threading.Lock()

    def pair(self, source: str | None, target: str | None) -> str | None:
        """The configured pair for these BCP-47 codes (es-CO -> es), or None."""
        a, b = languages.base(source or ""), languages.base(target or "")
        return f"{a}-{b}" if a and b and f"{a}-{b}" in self.pairs else None

    def load(self) -> None:
        for pair in self.pairs:
            self._model(pair)

    def _model(self, pair: str) -> tuple:
        with self._lock:
            if pair in self._models:
                return self._models[pair]
            import ctranslate2
            import sentencepiece

            folder = Path(self.settings.models_dir) / f"opus-mt-{pair}"
            if not (folder / "model.bin").is_file():
                log.info("converting OPUS-MT %s (first use, ~1 minute)…", pair)
                folder.parent.mkdir(parents=True, exist_ok=True)
                self._convert(pair, folder)
            device = self.settings.opus_mt_device
            started = time.perf_counter()
            translator = ctranslate2.Translator(str(folder), device=device,
                                                compute_type="int8" if device == "cpu" else "int8_float16",
                                                inter_threads=1, intra_threads=self.settings.opus_mt_threads)
            tokenizers = [sentencepiece.SentencePieceProcessor(model_file=str(folder / n)) for n in TOKENIZERS]
            self._models[pair] = (translator, *tokenizers)
            log.info("OPUS-MT %s ready on %s in %.1f s", pair, device, time.perf_counter() - started)
            return self._models[pair]

    def translate(self, text: str, source: str, target: str, names: list[str] = (), terms: Sequence = ()) -> str:
        pair = self.pair(source, target)
        if pair is None:
            raise KeyError(f"no OPUS-MT model for {source}->{target}")
        model = self._model(pair)
        out = self._with_terms(model, text, terms) if terms else None
        if out is None:
            out = self._run(model, text)
        return restore_names(text, out, list(names))

    @staticmethod
    def _run(model: tuple, text: str) -> str:
        translator, source_sp, target_sp = model
        tokens = source_sp.encode(text, out_type=str) + ["</s>"]
        result = translator.translate_batch([tokens], beam_size=2, max_decoding_length=512)[0]
        return target_sp.decode(result.hypotheses[0]).strip()

    def _with_terms(self, model: tuple, text: str, terms: Sequence) -> str | None:
        """Translate with each glossary term protected by a placeholder that is swapped for the entry's target
        afterwards. None when the engine lost or duplicated a placeholder: the caller then translates plainly."""
        ordered = sorted(terms, key=lambda t: t.start)
        marks = [PLACEHOLDER.format(n=i) for i in range(len(ordered))]
        protected = text
        for term, mark in reversed(list(zip(ordered, marks))):  # right to left keeps earlier spans valid
            protected = protected[:term.start] + mark + protected[term.end:]
        out = self._run(model, protected)
        found = [list(re.finditer(re.escape(mark) + r"(?!\d)", out)) for mark in marks]
        lost = [t.source for t, f in zip(ordered, found) if len(f) != 1]
        if lost:
            for source in lost:
                log.warning("glossary: lost %s", source)
            return None
        spans = sorted((f[0].start(), f[0].end(), t.target) for t, f in zip(ordered, found))
        for start, end, target in reversed(spans):
            if target[:1].islower() and _SENTENCE_START.search(out[:start]):
                target = target[:1].upper() + target[1:]
            out = out[:start] + target + out[end:]
        return out
