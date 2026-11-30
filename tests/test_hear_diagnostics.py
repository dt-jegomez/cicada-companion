"""Diagnostics for clips that come back empty: levels, segment counts, log line and debug WAV."""

from __future__ import annotations

import logging
import wave
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from companion import audio
from companion.config import Settings
from companion.hearing import WhisperHearer, levels_db
from companion.server import create_app
from tests.test_companion import fake_ollama, hear_body


def test_levels_db_of_a_known_signal():
    peak, rms = levels_db(np.full(1000, 0.1, np.float32))
    assert abs(peak - -20.0) < 0.01 and abs(rms - -20.0) < 0.01
    t = np.arange(16000) / 16000
    peak, rms = levels_db((0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32))
    assert abs(peak - -6.02) < 0.05 and abs(rms - -9.03) < 0.05
    assert levels_db(np.zeros(100, np.float32)) == (-120.0, -120.0)


class FakeModel:
    def transcribe(self, samples, **kwargs):
        seg = SimpleNamespace(text=" ruido ", no_speech_prob=0.9, avg_logprob=-2.0)
        info = SimpleNamespace(language="es", language_probability=0.9, all_language_probs=[])
        return iter([seg]), info


def make_hearer():
    h = WhisperHearer(Settings(preload=False))
    h._model = FakeModel()
    return h


def test_transcribe_reports_levels_and_dropped_segments():
    wav = audio.wav_bytes(audio.to_pcm16(np.full(16000, 0.1, np.float32)), 16000)
    t = make_hearer().transcribe(wav, "es", [])
    assert t.text == "" and t.segments == 1 and t.dropped == 1 and t.dropped_texts == ("ruido",)
    assert abs(t.peak_db - -20.0) < 0.1


def make_client(tmp_path, debug: bool):
    settings = Settings(preload=False, hear_debug_dir=str(tmp_path / "dbg") if debug else "")
    app = create_app(settings, make_hearer(), fake_ollama(settings, []), None)
    return TestClient(app)


def test_empty_result_is_logged(tmp_path, caplog):
    with caplog.at_level(logging.INFO, logger="companion"):
        make_client(tmp_path, False).post("/v1/chat/completions", json=hear_body())
    text = caplog.text
    assert "nothing heard (peak -20.0 dBFS, rms -20.0 dBFS, 1 segments, 1 dropped, " in text
    assert "ruido" in text


def test_debug_wav_saved_only_when_configured(tmp_path):
    make_client(tmp_path, False).post("/v1/chat/completions", json=hear_body())
    assert not (tmp_path / "dbg").exists()
    make_client(tmp_path, True).post("/v1/chat/completions", json=hear_body())
    files = list((tmp_path / "dbg").glob("*.wav"))
    assert len(files) == 1
    with wave.open(str(files[0])) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (1, 16000, 16000)
