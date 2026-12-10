"""The tray supervisor: icon states, restart, log rotation, and no console windows. No real server or icon needed."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from companion import tray
from companion.config import Settings
from companion.tray import Look, Supervisor, look_from, rotate

ROOT = Path(__file__).resolve().parent.parent


class FakeProc:
    def __init__(self, codes):
        self.codes = list(codes)  # what poll() returns, one per call; the last repeats

    def poll(self):
        return self.codes.pop(0) if len(self.codes) > 1 else self.codes[0]

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def supervisor(tmp_path, procs, healths, env="COMPANION_PORT=8799\n"):
    (tmp_path / ".env").write_text(env, encoding="utf-8")
    looks: list[Look] = []
    started: list[list[str]] = []
    procs = list(procs)

    def popen(cmd, **kw):
        assert kw["creationflags"] == tray.NO_WINDOW and kw["stderr"] == subprocess.STDOUT
        assert kw["env"][tray.TOKEN_ENV]
        started.append(cmd)
        return procs.pop(0)

    healths = list(healths)
    sup = Supervisor(tmp_path, looks.append, popen=popen,
                     get_health=lambda port: healths.pop(0) if len(healths) > 1 else healths[0])
    return sup, looks, started


READY = {"state": "ready", "level": "green", "problem_component": None}
LOADING = {"state": "loading", "level": "yellow", "problem_component": None}


def test_yellow_while_loading_then_green(tmp_path):
    sup, looks, started = supervisor(tmp_path, [FakeProc([None])], [None, LOADING, READY])
    assert sup.start_child()
    for _ in range(3):
        sup.step()
    assert [l.level for l in looks] == ["yellow", "green"]
    assert started[0][-3:] == ["-m", "companion", "--supervised"]
    assert sup.port == 8799


def test_a_failed_voice_stays_yellow_and_a_failed_whisper_is_red():
    voice = {"state": "ready", "level": "yellow", "problem_component": "voice"}
    assert look_from(voice, True, None, "", 8765) == Look("yellow", "tray_failed", {"component": "voz/voice"})
    whisper = {"state": "loading", "level": "red", "problem_component": "whisper"}
    assert look_from(whisper, True, None, "", 8765) == Look("red", "tray_failed", {"component": "Whisper"})


def test_a_crash_is_red_and_a_taken_port_says_so(tmp_path):
    assert look_from(None, False, 1, "Traceback ...", 8765).key == "tray_stopped"
    tail = "ERROR:    [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8765)"
    assert look_from(None, False, 1, tail, 8765) == Look("red", "tray_port", {"port": 8765})

    sup, looks, _ = supervisor(tmp_path, [FakeProc([None, 1])], [READY])
    sup.start_child()
    sup.step()
    sup.step()
    assert looks[-1].level == "red" and looks[-1].key == "tray_stopped"


def test_exit_code_3_starts_the_server_again(tmp_path):
    sup, looks, started = supervisor(tmp_path, [FakeProc([3]), FakeProc([None])], [READY])
    sup.start_child()
    sup.step()  # the first exits with 3
    sup.step()
    assert len(started) == 2 and looks[-1].level == "green"


def test_an_invalid_env_is_red_without_starting_anything(tmp_path):
    sup, looks, started = supervisor(tmp_path, [], [None], env="COMPANION_PORT=nope\n")
    assert not sup.start_child()
    assert started == [] and looks == [Look("red", "tray_settings", {})]


def test_a_taken_port_is_red_before_starting(tmp_path, monkeypatch):
    monkeypatch.setattr(tray, "port_free", lambda host, port: False)
    sup, looks, started = supervisor(tmp_path, [], [None])
    assert not sup.start_child()
    assert started == [] and looks == [Look("red", "tray_port", {"port": 8799})]


def test_log_rotation_keeps_three_files(tmp_path):
    log = tmp_path / "companion.log"
    for n in (1, 2, 3):
        log.with_name(f"companion.log.{n}").write_text(f"old{n}")
    log.write_text("x" * 100)
    rotate(log, max_bytes=50)
    assert not log.exists()
    assert [log.with_name(f"companion.log.{n}").read_text() for n in (1, 2, 3)] == ["x" * 100, "old1", "old2"]
    log.write_text("small")
    rotate(log, max_bytes=50)
    assert log.read_text() == "small"


def test_tray_reads_settings_like_the_server_without_touching_the_environment(tmp_path, monkeypatch):
    import os

    monkeypatch.delenv("COMPANION_PORT", raising=False)
    (tmp_path / ".env").write_text("COMPANION_PORT=8800\n", encoding="utf-8")
    sup = Supervisor(tmp_path, lambda look: None)
    assert sup._read_settings().port == 8800
    assert "COMPANION_PORT" not in os.environ


def test_icons_are_drawn_for_every_state():
    for level in tray.COLORS:
        img = tray.draw_icon(64, level)
        assert img.size == (64, 64) and img.getpixel((56, 56))[3] == 255


def test_the_menu_strings_exist(tmp_path):
    for lang in ("es", "en"):
        strings = tray.strings_for(lang)
        assert {"tray_open_panel", "tray_voices", "tray_log", "tray_quit"} <= set(strings)
    assert tray.strings_for("es")["tray_open_panel"] == "Abrir panel"


def test_every_subprocess_in_the_companion_runs_without_a_window():
    """Started from the tray (pythonw), a console program would flash a window unless it gets CREATE_NO_WINDOW."""
    missing = []
    for path in (ROOT / "companion").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            if (owner == "subprocess" and name in {"Popen", "run", "call", "check_call", "check_output"}) or name == "popen":
                if not any(k.arg == "creationflags" for k in node.keywords):
                    missing.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not missing, missing


def test_shortcuts_and_mutex_in_the_installer():
    iss = (ROOT / "installer" / "cicada-companion.iss").read_text(encoding="utf-8")
    assert f"AppMutex={tray.MUTEX_NAME}" in iss
    assert iss.count('Filename: "{app}\\.venv\\Scripts\\pythonw.exe"; Parameters: "-m companion.tray"') >= 3
    assert "{#AppName} (consola)" in iss and 'start.ps1"" -Console' in iss


def test_settings_from_a_mapping_leave_the_process_environment_alone(monkeypatch):
    monkeypatch.delenv("WHISPER_MODEL", raising=False)
    assert Settings.from_env(environ={"WHISPER_MODEL": "small"}).whisper_model == "small"
    assert Settings.from_env(environ={}).whisper_model == "large-v3-turbo"


def test_settings_problems_name_the_setting(tmp_path):
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"GGUF")
    assert Settings().problems() == []
    assert [k for k, _ in Settings(translate_engine="deepl").problems()] == ["TRANSLATE_ENGINE"]
    assert [k for k, _ in Settings(port=70000).problems()] == ["COMPANION_PORT"]
    found = dict(Settings(llm_engine="llama-server", llama_model_path=str(tmp_path / "no.gguf"),
                          llama_server_path=str(tmp_path / "no.exe")).problems())
    assert set(found) == {"LLAMA_MODEL_PATH", "LLAMA_SERVER_PATH"} and ".gguf" in found["LLAMA_MODEL_PATH"]
    assert "LLAMA_MODEL_PATH" not in dict(Settings(llm_engine="llama-server", llama_model_path=str(gguf)).problems())
