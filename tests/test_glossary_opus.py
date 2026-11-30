"""Glossary terms in OpusMT.translate, with a fake translator/SentencePiece pair (no models)."""

import logging
import re

import pytest

from companion.config import Settings
from companion.glossary import Term
from companion.translation import OpusMT


class FakeSP:
    def encode(self, text, out_type=str):
        return text.split(" ")

    def decode(self, tokens):
        return " ".join(tokens)


class Result:
    def __init__(self, tokens):
        self.hypotheses = [tokens]


class FakeTranslator:
    """Copies the tokens it gets ("translating" into upper-case words, except placeholders), or drops them."""

    def __init__(self, mode="copy"):
        self.mode = mode
        self.seen = []

    def translate_batch(self, batch, **options):
        tokens = batch[0][:-1]
        self.seen.append(" ".join(tokens))
        out = []
        for t in tokens:
            bare = re.sub(r"\W", "", t)
            if re.fullmatch(r"ZXQ\d+", bare):
                if self.mode == "drop":
                    continue
                out += [t, t] if self.mode == "double" else [t]
            else:
                out.append(t.upper())
        return [Result(out)]


@pytest.fixture
def opus(monkeypatch):
    engine = OpusMT(Settings())
    translator = FakeTranslator()
    monkeypatch.setattr(engine, "_model", lambda pair: (translator, FakeSP(), FakeSP()))
    return engine


def terms_of(text, *pairs):
    out = []
    for source, target in pairs:
        start = text.index(source)
        out.append(Term(start, start + len(source), source, target))
    return out


def test_terms_are_protected_and_restored(opus):
    text = "hoy cerramos tercer trimestre con staging"
    terms = terms_of(text, ("tercer trimestre", "third quarter"), ("staging", "staging"))
    assert opus.translate(text, "es", "en", terms=terms) == "HOY CERRAMOS third quarter CON staging"


def test_the_engine_sees_placeholders_not_the_source_phrase(opus, monkeypatch):
    translator = FakeTranslator()
    monkeypatch.setattr(opus, "_model", lambda pair: (translator, FakeSP(), FakeSP()))
    text = "hoy cerramos tercer trimestre con staging"
    opus.translate(text, "es", "en", terms=terms_of(text, ("tercer trimestre", "x"), ("staging", "y")))
    assert translator.seen == ["hoy cerramos ZXQ0 con ZXQ1"]


def test_target_is_capitalized_when_the_placeholder_opens_the_sentence(opus):
    text = "quedamos así hoy"
    assert opus.translate(text, "es", "en", terms=terms_of(text, ("quedamos así", "let's leave it at that"))) \
        == "Let's leave it at that HOY"


def test_lost_placeholder_falls_back_to_a_plain_translation(opus, monkeypatch, caplog):
    translator = FakeTranslator("drop")
    monkeypatch.setattr(opus, "_model", lambda pair: (translator, FakeSP(), FakeSP()))
    text = "hoy cerramos tercer trimestre"
    with caplog.at_level(logging.WARNING, logger="companion.translation"):
        out = opus.translate(text, "es", "en", terms=terms_of(text, ("tercer trimestre", "third quarter")))
    assert out == "HOY CERRAMOS TERCER TRIMESTRE"
    assert translator.seen == ["hoy cerramos ZXQ0", text]
    assert "glossary: lost tercer trimestre" in caplog.text


def test_duplicated_placeholder_falls_back_too(opus, monkeypatch):
    monkeypatch.setattr(opus, "_model", lambda pair: (FakeTranslator("double"), FakeSP(), FakeSP()))
    text = "hoy cerramos staging"
    assert opus.translate(text, "es", "en", terms=terms_of(text, ("staging", "staging"))) == "HOY CERRAMOS STAGING"


def test_without_terms_nothing_changes(opus, monkeypatch):
    translator = FakeTranslator()
    monkeypatch.setattr(opus, "_model", lambda pair: (translator, FakeSP(), FakeSP()))
    assert opus.translate("hoy staging", "es", "en") == "HOY STAGING"
    assert opus.translate("hoy staging", "es", "en", terms=[]) == "HOY STAGING"
    assert translator.seen == ["hoy staging", "hoy staging"]


def test_names_are_still_restored_after_terms(opus, monkeypatch):
    monkeypatch.setattr(opus, "_model", lambda pair: (FakeTranslator(), FakeSP(), FakeSP()))
    text = "hola Lucía staging"
    out = opus.translate(text, "es", "en", names=["Lucía"], terms=terms_of(text, ("staging", "staging")))
    assert out == "HOLA LUCÍA staging"
