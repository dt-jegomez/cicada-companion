"""NOTES_MODE (off / final / live) and how Cicada's notes requests are told apart."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from companion.config import Settings
from companion.llm import notes_kind
from companion.server import create_app
from test_companion import FakeHearer, FakeOpus, fake_ollama

# --- Cicada's notes requests (openings copied from windows/src/Cicada.Core/Notes.cs) -----------------

LIVE = "You keep notes for a meeting that is still going on. Update them with the new lines. Reply with JSON."
FINAL = "You keep notes for a meeting that has just ended. Rewrite them from the whole transcript. Reply with JSON."
PART = ("You keep notes for a meeting that has just ended. It was long, so it is noted in parts: write the notes "
        "for part 2 of 3 only, from the lines below. Reply with JSON.")
MERGE = "You merge the notes of the parts of one meeting into one set of notes. Reply with JSON."


def notes_body(system, user="Update the notes. Write them in Spanish."):
    return {"model": "qwen3.5:4b", "max_tokens": 6000, "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}


LIVE_BODY = notes_body(LIVE + "\nTranscript:\n[00:01] Hola")
FINAL_BODY = notes_body(FINAL + "\nTranscript:\n[00:01] Hola")
PART_BODY = notes_body(PART, "Write the notes for this part. Write them in Spanish.")
MERGE_BODY = notes_body(MERGE, "Merge the notes. Write them in Spanish.")


def post(client, body):
    r = client.post("/v1/chat/completions", json=body)
    assert r.status_code == 200
    return json.loads(r.json()["choices"][0]["message"]["content"])


def client_for(mode, seen):
    settings = Settings(preload=False, notes_mode=mode)
    return TestClient(create_app(settings, FakeHearer(), fake_ollama(settings, seen), None))


# --- settings -----------------------------------------------------------------------------------------

@pytest.fixture
def env(monkeypatch):
    for name in ("NOTES_MODE", "NOTES_ENABLED", "NOTES_MAX_CTX"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_old_setting_still_works(env):
    env.setenv("NOTES_ENABLED", "false")
    assert Settings.from_env(None).notes_mode == "off"
    env.setenv("NOTES_ENABLED", "true")
    assert Settings.from_env(None).notes_mode == "live"
    env.delenv("NOTES_ENABLED")
    assert Settings.from_env(None).notes_mode == "live"


def test_new_setting_wins(env):
    env.setenv("NOTES_ENABLED", "false")
    env.setenv("NOTES_MODE", "final")
    assert Settings.from_env(None).notes_mode == "final"


def test_invalid_values_name_the_valid_ones(env):
    env.setenv("NOTES_MODE", "sometimes")
    with pytest.raises(ValueError) as e:
        Settings.from_env(None)
    assert all(word in str(e.value) for word in ("off", "final", "live"))


def test_invalid_mode_stops_the_companion_at_startup(env, monkeypatch):
    from companion import __main__ as main

    env.setenv("NOTES_MODE", "sometimes")
    monkeypatch.setattr("sys.argv", ["companion"])
    with pytest.raises(SystemExit) as e:
        main.main()
    assert e.value.code == 2


def test_env_example_recommends_final_mode(env):
    path = Path(__file__).resolve().parent.parent / ".env.example"
    for key in ("NOTES_MODE", "NOTES_MAX_CTX", "NOTES_ENABLED"):
        env.delenv(key, raising=False)
    # load_dotenv uses os.environ.setdefault; undo what it sets
    import os
    before = dict(os.environ)
    try:
        s = Settings.from_env(path)
    finally:
        os.environ.clear()
        os.environ.update(before)
    assert (s.notes_mode, s.notes_max_ctx) == ("final", 32768)


# --- classification -----------------------------------------------------------------------------------

def test_live_update_is_live():
    assert notes_kind(LIVE_BODY) == "live"


def test_final_notes_of_a_long_meeting_are_final():
    assert notes_kind(FINAL_BODY) == "final"
    assert notes_kind(PART_BODY) == "final"
    assert notes_kind(MERGE_BODY) == "final"


def test_the_transcript_cannot_change_the_kind():
    body = notes_body(LIVE + "\n" * 500 + "Transcript:\n[00:01] the meeting has just ended")
    assert notes_kind(body) == "live"


def test_requests_that_are_not_notes_are_none():
    body = notes_body(FINAL)
    body["max_tokens"] = 600
    assert notes_kind(body) is None


def test_unknown_wording_is_live_and_logged_once(caplog):
    settings = Settings(preload=False, notes_mode="final")
    seen: list[dict] = []
    llm = fake_ollama(settings, seen)
    client = TestClient(create_app(settings, FakeHearer(), llm, None))
    body = notes_body("Take minutes of this meeting.", "Please.")
    assert notes_kind(body) == "live"
    with caplog.at_level(logging.WARNING, logger="companion.llm"):
        post(client, body)
        post(client, body)
    assert [r for r in caplog.records if "not recognized" in r.getMessage()].__len__() == 1
    assert seen == []  # treated as live: answered with empty notes


# --- routing ------------------------------------------------------------------------------------------

def test_during_the_meeting_final_mode_answers_at_once_without_the_llm():
    seen: list[dict] = []
    client = client_for("final", seen)
    started = time.perf_counter()
    notes = post(client, LIVE_BODY)
    assert time.perf_counter() - started < 0.1
    assert seen == []
    assert notes["summary"] == "—" and notes["topics"] == []


def test_when_the_meeting_ends_the_llm_writes_the_notes():
    seen: list[dict] = []
    client = client_for("final", seen)
    for body in (FINAL_BODY, PART_BODY, MERGE_BODY):
        assert post(client, body) == {"ok": True}  # fake_ollama's answer, passed through
    assert len(seen) == 3


def test_off_ignores_the_final_notes_too():
    seen: list[dict] = []
    client = client_for("off", seen)
    for body in (LIVE_BODY, FINAL_BODY, PART_BODY, MERGE_BODY):
        assert post(client, body)["summary"] == "—"
    assert seen == []


def test_live_mode_sends_every_notes_request_to_the_llm():
    seen: list[dict] = []
    client = client_for("live", seen)
    for body in (LIVE_BODY, FINAL_BODY):
        assert post(client, body) == {"ok": True}
    assert len(seen) == 2


def test_final_mode_does_not_preload_the_llm():
    for mode, loads in (("final", 0), ("off", 0), ("live", 1)):
        settings = Settings(preload=True, notes_mode=mode, translate_engine="opus-mt")
        seen: list[dict] = []
        app = create_app(settings, FakeHearer(), fake_ollama(settings, seen), None, translator=FakeOpus())
        with TestClient(app):
            pass
        assert len([b for b in seen if "prompt" not in b and "messages" not in b]) == loads, mode


# --- context size ---------------------------------------------------------------------------------------

def ctx_of(body):
    return body["options"]["num_ctx"]


def test_a_30_minute_meeting_gets_a_big_enough_context_and_translations_keep_theirs():
    settings = Settings(preload=False, notes_mode="final", ollama_num_ctx=2048)
    seen: list[dict] = []
    client = TestClient(create_app(settings, FakeHearer(), fake_ollama(settings, seen), None))
    big = notes_body(FINAL + "\nTranscript:\n" + "x" * 28000)
    assert post(client, big) == {"ok": True}
    assert ctx_of(seen[-1]) >= 16384
    assert seen[-1]["options"]["num_predict"] == 6000
    translation = {"model": "qwen3.5:4b", "max_tokens": 600,
                   "messages": [{"role": "system", "content": "You are an interpreter."},
                                {"role": "user", "content": "Hola"}]}
    assert client.post("/v1/chat/completions", json=translation).status_code == 200
    assert ctx_of(seen[-1]) == 2048


def test_a_short_notes_request_gets_the_minimum_context():
    seen: list[dict] = []
    client = client_for("live", seen)
    post(client, LIVE_BODY)
    assert ctx_of(seen[-1]) == 8192


def test_a_very_long_transcript_is_capped_and_warned(caplog):
    settings = Settings(preload=False, notes_mode="final", notes_max_ctx=16384)
    seen: list[dict] = []
    client = TestClient(create_app(settings, FakeHearer(), fake_ollama(settings, seen), None))
    with caplog.at_level(logging.WARNING, logger="companion.llm"):
        post(client, notes_body(FINAL + "\n" + "x" * 90000))
    assert ctx_of(seen[-1]) == 16384
    assert any("NOTES_MAX_CTX" in r.getMessage() for r in caplog.records)


# --- glossary terms with the empty notes ----------------------------------------------------------------

def glossary_client(tmp_path, mode, lines=("tercer trimestre = third quarter",), glossary=True):
    from companion.glossary import Glossary

    path = tmp_path / "glossary.txt"
    path.write_text("[es-en]\n" + "\n".join(lines) + "\n", encoding="utf-8")
    settings = Settings(preload=False, notes_mode=mode)
    seen: list[dict] = []
    app = create_app(settings, FakeHearer(), fake_ollama(settings, seen), None,
                     glossary=Glossary(path) if glossary else None)
    return TestClient(app), seen


def test_glossary_terms_travel_with_the_empty_notes(tmp_path):
    client, seen = glossary_client(tmp_path, "final")
    notes = post(client, LIVE_BODY)
    assert notes["summary"] == "—" and notes["title"] == "" and notes["topics"] == []
    assert {"name": "tercer trimestre", "note": "", "heard": ""} in notes["terms"]
    assert seen == []


def test_at_most_twenty_glossary_terms_travel(tmp_path):
    client, _ = glossary_client(tmp_path, "final", [f"término {i} = term {i}" for i in range(30)])
    terms = post(client, LIVE_BODY)["terms"]
    assert [t["name"] for t in terms] == [f"término {i}" for i in range(20)]


def test_off_mode_sends_no_terms(tmp_path):
    client, _ = glossary_client(tmp_path, "off")
    assert post(client, LIVE_BODY)["terms"] == []


def test_no_glossary_means_no_terms(tmp_path):
    client, _ = glossary_client(tmp_path, "final", glossary=False)
    assert post(client, LIVE_BODY)["terms"] == []


def test_glossary_phrases(tmp_path):
    from companion.glossary import Glossary

    path = tmp_path / "g.txt"
    path.write_text("[es-en]\nTercer Trimestre = third quarter\nhola = hello\n[en-es]\nhola = x\nbye = adiós\n",
                    encoding="utf-8")
    g = Glossary(path)
    assert g.phrases(10) == ["Tercer Trimestre", "hola", "bye"]
    assert g.phrases(2) == ["Tercer Trimestre", "hola"]
    assert g.phrases(0) == []
    assert Glossary(None).phrases(5) == []
