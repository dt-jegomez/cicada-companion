"""HARDWARE: on a PC without an NVIDIA GPU everything runs on the CPU, with defaults it can keep up with."""

from __future__ import annotations

import pytest

from companion import config
from companion.config import Settings, cpu_defaults
from companion.panel import settings_schema
from tests.test_companion import fake_faster_whisper


def test_auto_with_a_gpu_keeps_the_gpu_defaults():
    s = Settings.from_env(environ={}, gpu=True)
    assert s.hardware == "gpu"
    assert (s.whisper_model, s.whisper_device, s.whisper_compute_type) == ("large-v3-turbo", "cuda", "float16")
    assert s.llama_gpu_layers == 99 and s.voice_device == "cuda"


def test_auto_without_a_gpu_runs_everything_on_the_cpu(monkeypatch):
    monkeypatch.setattr(config, "cpu_cores", lambda: 6)
    s = Settings.from_env(environ={}, gpu=False)
    assert s.hardware == "cpu"
    assert (s.whisper_model, s.whisper_device, s.whisper_compute_type) == ("small", "cpu", "int8")
    assert s.whisper_threads == 6 and s.opus_mt_threads == 6
    assert s.translate_engine == "opus-mt" and s.translate_model == "qwen3.5:2b"
    assert s.notes_mode == "final" and s.llama_gpu_layers == 0
    assert not s.voice_enabled and s.voice_device == "cpu"


def test_auto_asks_the_driver_when_not_told():
    # conftest.py makes the driver answer "yes"
    assert Settings.from_env(environ={}).hardware == "gpu"


@pytest.mark.parametrize("requested, gpu, expected", [("cpu", True, "cpu"), ("gpu", False, "gpu"),
                                                      ("CPU", True, "cpu"), ("auto", False, "cpu")])
def test_hardware_can_be_forced(requested, gpu, expected):
    assert Settings.from_env(environ={"HARDWARE": requested}, gpu=gpu).hardware == expected


def test_an_unknown_hardware_value_is_refused():
    with pytest.raises(ValueError, match="HARDWARE"):
        Settings.from_env(environ={"HARDWARE": "tpu"}, gpu=True)


def test_values_set_by_hand_win_over_the_cpu_defaults():
    env = {"WHISPER_MODEL": "base", "NOTES_MODE": "live", "VOICE_ENABLED": "true", "TRANSLATE_MODEL": ""}
    s = Settings.from_env(environ=env, gpu=False)
    assert s.whisper_model == "base" and s.notes_mode == "live" and s.voice_enabled
    assert s.translate_model == "qwen3.5:2b"  # an empty value sets nothing


def test_an_empty_glossary_path_still_turns_the_glossary_off_on_the_cpu():
    assert Settings.from_env(environ={"GLOSSARY_PATH": ""}, gpu=False).glossary_path == ""


def test_the_old_notes_enabled_still_decides_without_notes_mode():
    assert Settings.from_env(environ={"NOTES_ENABLED": "true"}, gpu=False).notes_mode == "live"


def test_gpu_only_values_from_an_old_env_fall_back_to_the_cpu():
    env = {"WHISPER_DEVICE": "cuda", "WHISPER_COMPUTE_TYPE": "int8_float16", "VOICE_DEVICE": "cuda"}
    s = Settings.from_env(environ=env, gpu=False)
    assert (s.whisper_device, s.whisper_compute_type, s.voice_device) == ("cpu", "int8", "cpu")


def test_whisper_gets_the_cpu_threads(monkeypatch):
    import sys

    from companion.hearing import WhisperHearer

    fake_faster_whisper(monkeypatch)
    threads = []
    original = sys.modules["faster_whisper"].WhisperModel.__init__

    def init(self, name, device, compute_type, cpu_threads=0):
        threads.append(cpu_threads)
        original(self, name, device, compute_type, cpu_threads)

    monkeypatch.setattr(sys.modules["faster_whisper"].WhisperModel, "__init__", init)
    monkeypatch.setattr(config, "cpu_cores", lambda: 6)
    WhisperHearer(Settings.from_env(environ={}, gpu=False)).load()
    assert threads == [6]


def test_the_panel_shows_the_cpu_defaults():
    fields = {f["key"]: f for f in settings_schema.form({}, "cpu")}
    assert fields["HARDWARE"]["value"] == "auto"
    assert fields["WHISPER_MODEL"]["value"] == "small" and fields["WHISPER_MODEL"]["default"] == "small"
    assert fields["VOICE_ENABLED"]["value"] == "false"
    gpu_fields = {f["key"]: f for f in settings_schema.form({}, "gpu")}
    assert gpu_fields["WHISPER_MODEL"]["value"] == "large-v3-turbo"


def test_every_cpu_default_is_a_setting_the_companion_reads():
    import inspect

    source = inspect.getsource(Settings.from_env)
    for key in cpu_defaults():
        assert f'"{key}"' in source, key

