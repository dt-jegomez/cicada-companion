"""LLM_ENGINE=llama-server: the notes go to llama.cpp's server with the notes schema, no Ollama involved."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from companion import llama_server
from companion.config import Settings
from companion.llama_server import LlamaServer
from companion.llm import LLMError
from companion.notes_schema import NOTES_SCHEMA, is_notes_format
from companion.server import create_app
from test_companion import FakeHearer
from test_notes_mode import FINAL, LIVE, notes_body

# The part of Cicada's notes prompt that describes the JSON (see scripts/notes-bench.py FORMAT).
FORMAT = ('Return the full notes as one JSON object: {"title": "", "summary": "", "topics": [{"fishbone": null}], '
          '"conclusions": [], "todos": [], "terms": []}')
NOTES_JSON = json.dumps({"title": "Reunión", "summary": "Resumen.", "topics": [], "conclusions": [], "todos": [],
                         "terms": []})


def fake_llama(settings, seen, status=200, finish="stop", content=NOTES_JSON):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        body = json.loads(request.content)
        seen.append((request.url.path, body))
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "the prompt exceeds the context size"}})
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 300}})
    client = httpx.AsyncClient(base_url="http://127.0.0.1:1", transport=httpx.MockTransport(handler))
    return LlamaServer(settings, client)


def final_notes_body():
    return notes_body(FINAL + "\n" + FORMAT + "\nTranscript:\n[L1 00:01 你] Hola")


def client_for(mode="final", **kwargs):
    settings = Settings(preload=False, notes_mode=mode, llm_engine="llama-server")
    seen: list = []
    llm = fake_llama(settings, seen, **kwargs)
    return TestClient(create_app(settings, FakeHearer(), llm, None)), seen


def test_final_notes_go_to_llama_server_with_the_schema():
    client, seen = client_for()
    r = client.post("/v1/chat/completions", json=final_notes_body())
    assert r.status_code == 200
    assert json.loads(r.json()["choices"][0]["message"]["content"])["title"] == "Reunión"
    path, body = seen[0]
    assert path == "/v1/chat/completions"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == NOTES_SCHEMA
    assert body["max_tokens"] == 6000
    assert "think" not in body and "options" not in body  # Ollama's fields are not sent to llama.cpp


def test_the_schema_caps_what_made_small_models_run_on():
    evidence = NOTES_SCHEMA["properties"]["topics"]["items"]["properties"]["evidence"]
    assert evidence["maxItems"] == 4
    assert NOTES_SCHEMA["properties"]["topics"]["maxItems"] == 8
    assert set(NOTES_SCHEMA["required"]) == {"title", "summary", "topics", "conclusions", "todos", "terms"}


def test_other_json_requests_stay_in_plain_json_mode():
    client, seen = client_for()
    body = {"model": "qwen3.5:4b", "max_tokens": 600, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "Answer with JSON."}, {"role": "user", "content": "hi"}]}
    assert client.post("/v1/chat/completions", json=body).status_code == 200
    assert seen[0][1]["response_format"] == {"type": "json_object"}


def test_a_notes_prompt_in_a_format_we_do_not_know_is_not_forced_into_the_schema():
    assert is_notes_format([{"role": "system", "content": FINAL + "\n" + FORMAT}])
    assert not is_notes_format([{"role": "system", "content": FINAL + " Reply with JSON."}])
    assert not is_notes_format([])


def test_live_notes_in_final_mode_never_reach_the_server():
    client, seen = client_for("final")
    body = notes_body(LIVE + "\n" + FORMAT + "\nTranscript:\n[00:01] Hola")
    r = client.post("/v1/chat/completions", json=body)
    assert json.loads(r.json()["choices"][0]["message"]["content"])["summary"] == "—"
    assert seen == []


def test_a_cut_off_answer_is_reported_as_length():
    client, _ = client_for(finish="length")
    r = client.post("/v1/chat/completions", json=final_notes_body())
    assert r.json()["choices"][0]["finish_reason"] == "length"


def test_an_error_from_the_server_reaches_cicada_with_its_message():
    client, _ = client_for(status=400)
    r = client.post("/v1/chat/completions", json=final_notes_body())
    assert r.status_code == 400
    assert "exceeds the context size" in json.dumps(r.json())


def test_models_lists_the_configured_name_without_asking_anyone():
    settings = Settings(preload=False, llm_engine="llama-server", translate_model="qwen3.5:4b")
    llm = fake_llama(settings, [])
    assert asyncio.run(llm.models()) == ["qwen3.5:4b"]


def test_translation_through_llama_server():
    settings = Settings(preload=False, llm_engine="llama-server")
    seen: list = []
    llm = fake_llama(settings, seen, content="Tomorrow we send the report.")
    out = asyncio.run(llm.translate("Mañana enviamos el reporte.", "Spanish", "English", []))
    assert out == "Tomorrow we send the report."
    assert seen[0][1]["messages"][1]["content"] == "Mañana enviamos el reporte."


# --- the process --------------------------------------------------------------------------------------------

class FakeProc:
    def __init__(self):
        self.returncode, self.stopped = None, False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.stopped, self.returncode = True, 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.terminate()


def process_settings(**kw):
    kw.setdefault("llama_ctx", 16384)
    return Settings(preload=False, llm_engine="llama-server", llama_server_path="llama-server.exe",
                    llama_model_path="Qwen3.5-4B-Q4_K_M.gguf", **kw)


def test_the_command_turns_thinking_off_and_uses_the_configured_context():
    llm = LlamaServer(process_settings(llama_gpu_layers=0, llama_threads=6))
    cmd = llm._command(9000)
    assert cmd[0] == "llama-server.exe" and cmd[cmd.index("-m") + 1] == "Qwen3.5-4B-Q4_K_M.gguf"
    assert cmd[cmd.index("-c") + 1] == "16384" and cmd[cmd.index("-ngl") + 1] == "0"
    assert cmd[cmd.index("--chat-template-kwargs") + 1] == '{"enable_thinking":false}'
    assert "--jinja" in cmd and cmd[cmd.index("-t") + 1] == "6"
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"


def test_notes_are_sized_to_the_server_context():
    assert LlamaServer(process_settings(llama_ctx=12288)).settings.notes_max_ctx == 12288


def patch_process(monkeypatch, procs):
    def popen(cmd, **kwargs):
        procs.append(FakeProc())
        return procs[-1]
    monkeypatch.setattr(llama_server.subprocess, "Popen", popen)

    async def health(self, url, **kwargs):
        return httpx.Response(200, json={"status": "ok"})
    monkeypatch.setattr(httpx.AsyncClient, "get", health)

    async def post(self, url, **kwargs):
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)


def test_the_server_starts_on_the_first_request_only_and_stops_when_idle(monkeypatch):
    procs: list[FakeProc] = []
    patch_process(monkeypatch, procs)
    monkeypatch.setattr(llama_server, "REAPER_EVERY", 0.05)

    async def scenario():
        llm = LlamaServer(process_settings(llama_idle_seconds=0.1))
        assert procs == []  # nothing is started by creating it
        await llm.chat("m", [{"role": "user", "content": "a"}])
        await llm.chat("m", [{"role": "user", "content": "b"}])
        assert len(procs) == 1 and not procs[0].stopped
        await asyncio.sleep(0.5)
        assert procs[0].stopped  # idle: its GPU memory is free again
        await llm.chat("m", [{"role": "user", "content": "c"}])
        assert len(procs) == 2  # and the next request starts it again
        await llm.close()
        assert procs[1].stopped

    asyncio.run(scenario())


def test_a_server_that_dies_while_starting_is_reported(monkeypatch):
    def popen(cmd, **kwargs):
        p = FakeProc()
        p.returncode = 3
        return p
    monkeypatch.setattr(llama_server.subprocess, "Popen", popen)

    async def refuse(self, url, **kwargs):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(httpx.AsyncClient, "get", refuse)

    async def scenario():
        with pytest.raises(LLMError) as e:
            await LlamaServer(process_settings()).chat("m", [{"role": "user", "content": "a"}])
        assert e.value.status == 502 and "exit code 3" in e.value.message

    asyncio.run(scenario())


# --- settings -----------------------------------------------------------------------------------------------

def test_settings_read_the_llama_server_options(monkeypatch):
    for name, value in {"LLM_ENGINE": "llama-server", "LLAMA_SERVER_PATH": "C:/llama/llama-server.exe",
                        "LLAMA_MODEL_PATH": "C:/m/q.gguf", "LLAMA_CTX": "8192", "LLAMA_GPU_LAYERS": "0",
                        "LLAMA_IDLE_SECONDS": "30"}.items():
        monkeypatch.setenv(name, value)
    s = Settings.from_env(None)
    assert (s.llm_engine, s.llama_ctx, s.llama_gpu_layers, s.llama_idle_seconds) == ("llama-server", 8192, 0, 30.0)
    assert s.llama_model_path == "C:/m/q.gguf"


def test_unknown_engine_names_the_valid_ones(monkeypatch):
    monkeypatch.setenv("LLM_ENGINE", "gpt")
    with pytest.raises(ValueError) as e:
        Settings.from_env(None)
    assert "ollama" in str(e.value) and "llama-server" in str(e.value)


def test_ollama_stays_the_default(monkeypatch):
    monkeypatch.delenv("LLM_ENGINE", raising=False)
    assert Settings.from_env(None).llm_engine == "ollama"


# --- what the installer relies on ---------------------------------------------------------------------------

class Loadable:
    def __init__(self, fail=False):
        self.fail, self.loaded = fail, False

    def load(self):
        if self.fail:
            raise RuntimeError("no GPU")
        self.loaded = True


def test_prefetch_loads_every_model_and_succeeds():
    from companion.__main__ import prefetch

    hearer, voice, opus = Loadable(), Loadable(), Loadable()
    assert prefetch(hearer, voice, opus) == 0
    assert hearer.loaded and voice.loaded and opus.loaded


def test_prefetch_tries_every_model_and_fails_if_one_does():
    from companion.__main__ import prefetch

    hearer, opus = Loadable(fail=True), Loadable()
    assert prefetch(hearer, None, opus) == 1
    assert opus.loaded  # the failure of Whisper does not hide whether OPUS-MT works


def test_the_env_the_installer_writes_is_read_back(tmp_path, monkeypatch):
    """The installer copies .env.example and sets these keys (installer/install-deps.ps1, step 6)."""
    import os
    from pathlib import Path

    example = Path(__file__).resolve().parent.parent / ".env.example"
    lines = example.read_text(encoding="utf-8").splitlines()
    wanted = {"LLM_ENGINE": "llama-server", "LLAMA_SERVER_PATH": r"C:\App\llama\llama-server.exe",
              "LLAMA_MODEL_PATH": r"C:\App\models-llm\Qwen3.5-4B-Q4_K_M.gguf", "NOTES_MODE": "final",
              "TRANSLATE_ENGINE": "opus-mt", "VOICE_ENABLED": "true", "VOICE_ENGINE": "turbo"}
    out = []
    for line in lines:
        key = line.lstrip("# ").split("=", 1)[0]
        out.append(f"{key}={wanted.pop(key)}" if key in wanted else line)
    out += [f"{k}={v}" for k, v in wanted.items()]
    env = tmp_path / ".env"
    env.write_text("\n".join(out), encoding="utf-8")
    before = dict(os.environ)
    try:
        for name in [k for k in os.environ if k.startswith(("LLM_", "LLAMA_", "NOTES_", "TRANSLATE_", "VOICE_"))]:
            monkeypatch.delenv(name)
        s = Settings.from_env(env)
    finally:
        os.environ.clear()
        os.environ.update(before)
    assert (s.llm_engine, s.notes_mode, s.translate_engine, s.voice_enabled, s.voice_engine) == (
        "llama-server", "final", "opus-mt", True, "turbo")
    assert s.llama_server_path.endswith("llama-server.exe") and s.llama_model_path.endswith(".gguf")
