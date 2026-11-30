"""Whisper's initial_prompt is built from Cicada's names without their "(note)"."""

from __future__ import annotations

import numpy as np

from companion import audio
from companion.hearing import prompt_names
from tests.test_hear_diagnostics import make_hearer


def test_empty_and_noted_parentheses_are_stripped():
    assert prompt_names(["tercer trimestre ()"]) == "tercer trimestre"
    assert prompt_names(["Marina (the protagonist)", "staging ()"]) == "Marina, staging"


def test_duplicates_and_empties_are_dropped():
    assert prompt_names(["Marina", " marina (x) ", "", "()", "  ", "Luis"]) == "Marina, Luis"


def test_cap_never_splits_a_name():
    names = [f"nombre{i:02d}" for i in range(40)]
    out = prompt_names(names)
    assert len(out) <= 200
    assert all(p in names for p in out.split(", "))
    assert out.split(", ")[-1] == names[len(out.split(", ")) - 1]


def test_nothing_left_is_none():
    assert prompt_names([]) is None
    assert prompt_names(["()", " (nota) "]) is None


def test_transcribe_passes_the_cleaned_prompt():
    h = make_hearer()
    seen = {}
    real = h._model.transcribe

    def spy(samples, **kw):
        seen.update(kw)
        return real(samples, **kw)

    h._model.transcribe = spy
    wav = audio.wav_bytes(audio.to_pcm16(np.full(16000, 0.1, np.float32)), 16000)
    h.transcribe(wav, "es", ["tercer trimestre ()", "Marina (la protagonista)"])
    assert seen["initial_prompt"] == "tercer trimestre, Marina"
