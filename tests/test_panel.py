"""The local panel: who may use it, and what each of its endpoints does. No GPU, Whisper or Ollama needed."""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from companion import audio
from companion.config import Settings
from companion.glossary import Glossary
from companion.panel import diagnostics, dotenv_edit
from companion.server import create_app
from tests.test_companion import FakeHearer, FakeVoice, fake_ollama, hear_body, wait_ready

PANEL = "http://127.0.0.1:8765"
LOCAL = ("127.0.0.1", 50123)
STATIC = Path(__file__).resolve().parent.parent / "companion" / "panel" / "static"


def wav(seconds: float, rate: int = 16000) -> bytes:
    return audio.wav_bytes(audio.to_pcm16(np.full(int(seconds * rate), 0.1, np.float32)), rate)


def make(tmp_path, *, voice=None, client=LOCAL, base_url=PANEL, supervised=False, log_file=None, glossary=None,
         preload=False, **settings):
    s = Settings(preload=preload, voices_dir=tmp_path / "voices", glossary_path=str(tmp_path / "glossary.txt"),
                 **settings)
    seen: list[dict] = []
    app = create_app(s, FakeHearer(), fake_ollama(s, seen), voice, supervised=supervised, token="tok",
                     log_file=log_file, home=tmp_path, glossary=glossary)
    return TestClient(app, base_url=base_url, client=client), app


CHANGE = {"X-Companion-Token": "tok"}


# --- the guard ------------------------------------------------------------------------------------------

def test_the_page_is_served_with_its_token_and_no_outside_requests(tmp_path):
    c, _ = make(tmp_path)
    r = c.get("/")
    assert r.status_code == 200 and 'content="tok"' in r.text
    for name in ("index.html", "app.js", "style.css"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert not re.search(r"https?://(?!127\.0\.0\.1)", text.replace("http://${", "")), name
    assert c.get("/panel/static/app.js").status_code == 200
    assert c.get("/panel/static/../../server.py").status_code == 404


@pytest.mark.parametrize("path", ["/", "/panel/api/status", "/panel/api/settings", "/panel/static/app.js"])
def test_another_machine_gets_403_even_when_the_companion_listens_on_the_network(tmp_path, path):
    c, _ = make(tmp_path, host="0.0.0.0", client=("192.168.1.20", 50000))
    assert c.get(path).status_code == 403


def test_cicada_on_another_machine_still_reaches_the_v1_endpoints(tmp_path):
    c, _ = make(tmp_path, host="0.0.0.0", client=("192.168.1.20", 50000))
    assert c.get("/v1/models").status_code == 200
    assert c.get("/health").status_code == 200


def test_dns_rebinding_host_is_refused(tmp_path):
    c, _ = make(tmp_path, base_url="http://evil.example:8765")
    assert c.get("/panel/api/status").status_code == 403


def test_changes_need_the_token_and_the_panel_origin(tmp_path):
    c, _ = make(tmp_path)
    body = {"values": {"WHISPER_MODEL": "medium"}}
    assert c.put("/panel/api/settings", json=body).status_code == 403
    assert c.put("/panel/api/settings", json=body, headers={**CHANGE, "Origin": "https://evil.example"}).status_code == 403
    assert not (tmp_path / ".env").exists()
    r = c.put("/panel/api/settings", json=body, headers={**CHANGE, "Origin": PANEL})
    assert r.status_code == 200, r.text
    assert "WHISPER_MODEL=medium" in (tmp_path / ".env").read_text()


def test_no_cors_headers_anywhere(tmp_path):
    c, _ = make(tmp_path)
    for r in (c.get("/", headers={"Origin": "https://evil.example"}),
              c.options("/panel/api/settings", headers={"Origin": "https://evil.example",
                                                         "Access-Control-Request-Method": "PUT"})):
        assert "access-control-allow-origin" not in r.headers


# --- background loading and status ----------------------------------------------------------------------

def test_cicada_gets_503_while_the_models_load_and_200_once_ready(tmp_path):
    import threading

    gate = threading.Event()
    hearer = FakeHearer()
    hearer.load = lambda: gate.wait(5)
    s = Settings(preload=True)
    app = create_app(s, hearer, fake_ollama(s, []), None)
    with TestClient(app) as c:
        r = c.post("/v1/chat/completions", json=hear_body())
        assert r.status_code == 503
        assert r.json()["error"]["message"] == "the companion is loading, try again in a moment"
        assert c.get("/health").json()["state"] == "loading"
        gate.set()
        wait_ready(c)
        assert c.post("/v1/chat/completions", json=hear_body()).status_code == 200
        assert c.get("/health").json()["level"] == "green"


def test_a_failed_voice_is_yellow_and_a_failed_whisper_is_red():
    class BrokenVoice(FakeVoice):
        def load(self):
            raise RuntimeError("CUDA out of memory")

    s = Settings(preload=True)
    with TestClient(create_app(s, FakeHearer(), fake_ollama(s, []), BrokenVoice())) as c:
        h = wait_ready(c).get("/health").json()
    assert h["level"] == "yellow" and h["problem_component"] == "voice"
    assert h["components"]["voice"] | {"seconds": None} == {
        "state": "failed", "model": "Chatterbox multilingual", "device": "cuda", "seconds": None,
        "error": "CUDA out of memory", "detail": None}
    assert h["components"]["whisper"]["state"] == "ready"

    hearer = FakeHearer()

    def broken():
        raise RuntimeError("no cuDNN")

    hearer.load = broken
    with TestClient(create_app(s, hearer, fake_ollama(s, []), None)) as c:
        h = wait_ready(c).get("/health").json()
    assert h["level"] == "red" and h["problem_component"] == "whisper"


def test_status_shows_components_gpu_and_cicada_values(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "gpu_info", lambda: {"found": True, "name": "NVIDIA GeForce RTX 4060",
                                                          "driver": "566.36", "total_mb": 8188, "used_mb": 2048})
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "mi-voz.wav").write_bytes(wav(12))
    c, _ = make(tmp_path, voice=FakeVoice())
    s = c.get("/panel/api/status").json()
    assert s["gpu"]["name"] == "NVIDIA GeForce RTX 4060"
    assert s["cicada"] == {"url": "http://127.0.0.1:8765/v1", "lan_url": None, "exposed": False, "host": "127.0.0.1",
                           "translate_model": "qwen3.5:4b", "hear_model": "local-hearing",
                           "voice_model": "chatterbox", "voices": ["mi-voz"]}
    assert set(s["components"]) == {"whisper", "voice", "opus_mt", "llm"}
    assert s["supervised"] is False


def test_status_warns_when_exposed_and_when_whisper_fell_back_to_the_cpu(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "gpu_info", lambda: {"found": False})
    monkeypatch.setattr("companion.panel._lan_address", lambda: "192.168.1.5")
    c, app = make(tmp_path, host="0.0.0.0")
    app.state.status.set("whisper", state="ready", device="cpu")
    s = c.get("/panel/api/status").json()
    assert s["cicada"]["exposed"] and s["cicada"]["lan_url"] == "http://192.168.1.5:8765/v1"
    assert s["components"]["whisper"]["cpu_fallback"] is True
    assert s["gpu"] == {"found": False}


def test_gpu_info_reads_nvidia_smi_and_survives_without_it():
    def fake(args, **kw):
        assert kw["creationflags"] == diagnostics.NO_WINDOW
        return subprocess.CompletedProcess(args, 0, "NVIDIA GeForce RTX 4060, 566.36, 8188, 1500\n", "")

    assert diagnostics.gpu_info(fake) == {"found": True, "name": "NVIDIA GeForce RTX 4060", "driver": "566.36",
                                          "total_mb": 8188, "used_mb": 1500}

    def missing(args, **kw):
        raise FileNotFoundError("nvidia-smi")

    assert diagnostics.gpu_info(missing) == {"found": False}


def test_restart_needs_the_tray(tmp_path):
    c, app = make(tmp_path)
    assert c.post("/panel/api/restart", headers=CHANGE).status_code == 409
    stopped = []
    c2, app2 = make(tmp_path, supervised=True)
    app2.state.stop = stopped.append
    with c2:  # one event loop for the whole block, so the scheduled stop runs
        assert c2.post("/panel/api/restart", headers=CHANGE).status_code == 200
        time.sleep(0.6)
    assert stopped == [3]


# --- voices ---------------------------------------------------------------------------------------------

def test_voices_list_with_lengths_and_warnings(tmp_path):
    folder = tmp_path / "voices"
    folder.mkdir()
    (folder / "mi-voz.wav").write_bytes(wav(15))
    (folder / "corta.wav").write_bytes(wav(6))
    (folder / "README.md").write_text("x")
    c, _ = make(tmp_path)
    v = c.get("/panel/api/voices").json()
    assert [(x["name"], x["seconds"], x["warning"]) for x in v["voices"]] == [("corta", 6.0, "short"),
                                                                              ("mi-voz", 15.0, None)]
    assert v["enabled"] is False and v["ready"] is False


def test_save_play_replace_and_delete_a_voice(tmp_path):
    c, _ = make(tmp_path)
    put = lambda name, data, **kw: c.put(f"/panel/api/voices/{name}", content=data, headers=CHANGE, **kw)
    assert put("mi-voz", wav(15)).status_code == 200
    assert (tmp_path / "voices" / "mi-voz.wav").is_file()
    assert c.get("/panel/api/voices/mi-voz/audio").content == wav(15)
    assert put("mi-voz", wav(12)).status_code == 409
    assert put("mi-voz", wav(12), params={"replace": 1}).status_code == 200
    assert c.get("/panel/api/voices/mi-voz/audio").content == wav(12)
    assert c.delete("/panel/api/voices/mi-voz").status_code == 403  # no token
    assert c.delete("/panel/api/voices/mi-voz", headers=CHANGE).status_code == 200
    assert not (tmp_path / "voices" / "mi-voz.wav").exists()


def test_bad_names_types_and_sizes_are_refused_and_nothing_is_written(tmp_path):
    c, _ = make(tmp_path)
    put = lambda name, data, **h: c.put(f"/panel/api/voices/{name}", content=data, headers={**CHANGE, **h})
    assert put("..%5C..%5C.env", wav(12)).status_code in (400, 404)
    assert put("con espacio", wav(12)).status_code == 400
    assert put("voz", b"\x00\x00\x00\x18ftypM4A ").status_code == 415
    assert put("voz", wav(12), **{"X-Filename": "voz.m4a"}).status_code == 415
    assert put("voz", b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * (20 * 1024 * 1024)).status_code == 413
    assert not (tmp_path / ".env").exists()
    assert list((tmp_path / "voices").glob("*")) == [] if (tmp_path / "voices").exists() else True


def test_speech_language_from_the_request_wins_over_cicadas_last_target(tmp_path):
    voice = FakeVoice()
    c, _ = make(tmp_path, voice=voice)
    body = hear_body(target="Spanish")
    c.post("/v1/chat/completions", json=body)  # Cicada last asked for Spanish
    c.post("/v1/audio/speech", json={"input": "Hello there.", "voice": "juan", "response_format": "wav"})
    c.post("/v1/audio/speech", json={"input": "Hello there.", "voice": "juan", "language": "en",
                                     "response_format": "wav"})
    assert [call[2] for call in voice.calls] == ["es", "en"]


# --- glossary -------------------------------------------------------------------------------------------

def test_glossary_is_created_from_the_example_and_applies_without_restart(tmp_path):
    (tmp_path / "glossary.example.txt").write_text("[es-en]\n# ejemplo\n", encoding="utf-8")
    g = Glossary(tmp_path / "glossary.txt")
    c, _ = make(tmp_path, glossary=g)
    first = c.get("/panel/api/glossary").json()
    assert first["exists"] is False and first["text"].startswith("[es-en]")
    r = c.put("/panel/api/glossary", json={"text": "[es-en]\nhoja de ruta = roadmap\nsin igual\n"}, headers=CHANGE)
    assert r.json() == {"ok": True, "entries": {"es-en": 1}, "skipped_lines": [3]}
    assert [t.target for t in g.match("la hoja de ruta", "es", "en")] == ["roadmap"]


def test_glossary_off_is_read_only(tmp_path):
    s = Settings(preload=False, glossary_path="")
    app = create_app(s, FakeHearer(), fake_ollama(s, []), None, token="tok", home=tmp_path)
    c = TestClient(app, base_url=PANEL, client=LOCAL)
    assert c.get("/panel/api/glossary").json() == {"enabled": False, "setting": "GLOSSARY_PATH"}
    assert c.put("/panel/api/glossary", json={"text": "x"}, headers=CHANGE).status_code == 409


# --- settings -------------------------------------------------------------------------------------------

ENV = """\ufeff# My settings
COMPANION_HOST=127.0.0.1
WHISPER_MODEL=large-v3-turbo
MY_NOTE=1

# Voice
VOICE_DTYPE=float32
# LLAMA_CTX=16384
HF_TOKEN=hf_abc
"""


def test_saving_changes_only_the_changed_lines_and_keeps_a_backup(tmp_path):
    (tmp_path / ".env").write_text(ENV, encoding="utf-8")
    c, _ = make(tmp_path)
    form = c.get("/panel/api/settings").json()
    assert isinstance(form["mtime"], str)  # JavaScript numbers cannot hold nanoseconds exactly
    r = c.put("/panel/api/settings", headers=CHANGE,
              json={"values": {"VOICE_DTYPE": "bfloat16", "WHISPER_MODEL": "large-v3-turbo"}, "mtime": form["mtime"]})
    assert r.json()["changed"] == ["VOICE_DTYPE"]
    before = (tmp_path / ".env.bak").read_text(encoding="utf-8-sig").splitlines()
    after = (tmp_path / ".env").read_text(encoding="utf-8").splitlines()
    assert [(a, b) for a, b in zip(before, after) if a != b] == [("VOICE_DTYPE=float32", "VOICE_DTYPE=bfloat16")]
    assert len(before) == len(after)


def test_merge_puts_a_new_value_under_its_commented_example_or_at_the_end():
    text = "A=1\n# LLAMA_CTX=16384\nB=2\n"
    out = dotenv_edit.merge(text, {"LLAMA_CTX": "8192", "NEW": "a # b"})
    assert out == 'A=1\n# LLAMA_CTX=16384\nLLAMA_CTX=8192\nB=2\nNEW="a # b"\n'
    assert dotenv_edit.parse(out)["NEW"] == "a # b"
    assert dotenv_edit.merge("A=1\r\nB=2\r\n", {"A": "3"}) == "A=3\r\nB=2\r\n"


def test_secrets_never_leave_and_survive_a_save(tmp_path):
    (tmp_path / ".env").write_text(ENV, encoding="utf-8")
    c, _ = make(tmp_path)
    got = c.get("/panel/api/settings")
    assert "hf_abc" not in got.text and {"key": "HF_TOKEN", "set": True} in got.json()["secrets"]
    c.put("/panel/api/settings", headers=CHANGE, json={"values": {"WHISPER_MODEL": "medium"}, "secrets": {"HF_TOKEN": ""}})
    assert "HF_TOKEN=hf_abc" in (tmp_path / ".env").read_text()
    c.put("/panel/api/settings", headers=CHANGE, json={"secrets": {"HF_TOKEN": "hf_new"}})
    assert "HF_TOKEN=hf_new" in (tmp_path / ".env").read_text()
    assert "hf_new" not in c.get("/panel/api/settings").text


def test_an_invalid_value_saves_nothing_and_names_the_field(tmp_path):
    (tmp_path / ".env").write_text(ENV, encoding="utf-8")
    c, _ = make(tmp_path)
    r = c.put("/panel/api/settings", headers=CHANGE,
              json={"values": {"WHISPER_BEAM_SIZE": "5", "VOICE_DTYPE": "bfloat16"}})
    assert r.status_code == 400 and "WHISPER_BEAM_SIZE" in r.json()["fields"]
    r = c.put("/panel/api/settings", headers=CHANGE, json={"values": {"COMPANION_PORT": "cinco", "VOICE_DTYPE": "bfloat16"}})
    assert r.status_code == 400 and r.json()["fields"] == {"COMPANION_PORT": "must be a whole number"}
    r = c.put("/panel/api/settings", headers=CHANGE,
              json={"values": {"LLM_ENGINE": "llama-server", "LLAMA_MODEL_PATH": str(tmp_path / "nope.gguf")}})
    assert r.status_code == 400 and "LLAMA_MODEL_PATH" in r.json()["fields"]
    assert (tmp_path / ".env").read_text(encoding="utf-8") == ENV
    assert not (tmp_path / ".env.bak").exists()


def test_companion_host_is_read_only(tmp_path):
    (tmp_path / ".env").write_text(ENV, encoding="utf-8")
    c, _ = make(tmp_path)
    field = next(f for f in c.get("/panel/api/settings").json()["fields"] if f["key"] == "COMPANION_HOST")
    assert field["kind"] == "readonly" and field["value"] == "127.0.0.1"
    r = c.put("/panel/api/settings", headers=CHANGE, json={"values": {"COMPANION_HOST": "0.0.0.0"}})
    assert r.status_code == 400 and "COMPANION_HOST" in r.json()["fields"]
    assert (tmp_path / ".env").read_text(encoding="utf-8") == ENV


def test_a_stale_form_is_refused(tmp_path):
    (tmp_path / ".env").write_text(ENV, encoding="utf-8")
    c, _ = make(tmp_path)
    r = c.put("/panel/api/settings", headers=CHANGE, json={"values": {"VOICE_DTYPE": "bfloat16"}, "mtime": "1"})
    assert r.status_code == 409


def test_without_an_env_the_example_is_used(tmp_path):
    (tmp_path / ".env.example").write_text("# example\nWHISPER_MODEL=large-v3-turbo\n", encoding="utf-8")
    c, _ = make(tmp_path)
    c.put("/panel/api/settings", headers=CHANGE, json={"values": {"WHISPER_MODEL": "small"}})
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "# example\nWHISPER_MODEL=small\n"


# --- log, checks and report -----------------------------------------------------------------------------

def test_log_tail_and_problems_filter(tmp_path):
    log = tmp_path / "companion.log"
    log.write_text("13:00:00 INFO    companion: a\n13:00:01 WARNING companion: b\n 4%|##  \r100%|#####\n"
                   "13:00:02 ERROR   companion: c\n", encoding="utf-8")
    c, _ = make(tmp_path, log_file=log)
    assert c.get("/panel/api/log").json()["lines"] == [
        "13:00:00 INFO    companion: a", "13:00:01 WARNING companion: b", "100%|#####", "13:00:02 ERROR   companion: c"]
    assert c.get("/panel/api/log?problems=true").json()["lines"] == [
        "13:00:01 WARNING companion: b", "13:00:02 ERROR   companion: c"]
    c2, _ = make(tmp_path)
    assert c2.get("/panel/api/log").json()["lines"] is None


def test_the_checks_are_those_of_the_smoke_test_script():
    script = (Path(__file__).resolve().parent.parent / "scripts" / "smoke-test.ps1").read_text(encoding="utf-8")
    assert tuple(re.findall(r'Test-Step "(\w+)"', script)) == diagnostics.CHECKS


def test_checks_pass_against_a_ready_companion_and_report_each_failure(tmp_path):
    c, _ = make(tmp_path)
    r = c.post("/panel/api/check", headers=CHANGE).json()["checks"]
    assert [(x["name"], x["ok"]) for x in r] == [("models", True), ("translate", True), ("json", True), ("hear", True)]
    c2, _ = make(tmp_path, translate_model="missing")
    r = c2.post("/panel/api/check", headers=CHANGE).json()["checks"]
    assert r[0]["ok"] is False and "ollama pull missing" in r[0]["detail"]
    assert len(r) == 4  # the others still ran


def test_checks_wait_for_loading(tmp_path):
    c, app = make(tmp_path)
    app.state.status.state = "loading"
    assert c.post("/panel/api/check", headers=CHANGE).status_code == 409


def test_report_hides_secrets_user_folders_and_meeting_text(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "gpu_info", lambda: {"found": False})
    (tmp_path / ".env").write_text(ENV + "LLAMA_MODEL_PATH=C:\\Users\\gojua\\models\\q.gguf\n", encoding="utf-8")
    log = tmp_path / "companion.log"
    log.write_text(
        "13:00:00 INFO    companion: loading C:\\Users\\gojua\\AppData\\Local\\Programs\\CicadaCompanion\n"
        "13:00:01 INFO    companion: hear 2.1s audio [es→en] whisper 0.20s + translate 0.10s: Mañana enviamos el reporte\n"
        "13:00:02 INFO    companion: hear dropped by the no-speech filter: gracias | adiós\n"
        "13:00:03 INFO    companion: hear 1.0s audio: nothing heard (peak -40.0 dBFS)\n"
        "13:00:04 INFO    companion: token was hf_abc\n", encoding="utf-8")
    c, _ = make(tmp_path, log_file=log)
    text = c.get("/panel/api/report").text
    assert "hf_abc" not in text and "gojua" not in text and "Mañana" not in text and "gracias" not in text
    assert "%USERPROFILE%\\AppData\\Local\\Programs\\CicadaCompanion" in text
    assert "HF_TOKEN=***" in text and "nothing heard" in text
    assert text.count(diagnostics.OMITTED) == 2


# --- strings --------------------------------------------------------------------------------------------

def test_every_panel_string_exists_in_spanish_and_english():
    files = {lang: json.loads((STATIC / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("es", "en")}
    for lang, other in (("es", "en"), ("en", "es")):
        missing = set(files[other]) - set(files[lang])
        assert not missing, f"{lang}.json lacks {sorted(missing)}"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-placeholder)?="(\w+)"', html)) | set(re.findall(r'\bt\("(\w+)"', js))
    from companion.panel.settings_schema import FIELDS, GROUPS
    from companion.status import COMPONENTS
    from companion.tray import COLORS  # noqa: F401 - the tray reads the same files
    used |= {f"set_{f.key}" for f in FIELDS} | {f"group_{g}" for g in GROUPS}
    used |= {f"problem_{c}" for c in COMPONENTS} | {f"check_{c}" for c in diagnostics.CHECKS}
    used |= {"tray_open_panel", "tray_voices", "tray_log", "tray_quit", "tray_green", "tray_loading", "tray_failed",
             "tray_stopped", "tray_port", "tray_settings"}
    for lang, strings in files.items():
        assert not used - set(strings), f"{lang}.json lacks {sorted(used - set(strings))}"
