"""Settings, read from environment variables or a `.env` file next to where you start the server."""

from __future__ import annotations

import ctypes
import functools
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments. Real environment variables win."""
    if not path.is_file():
        return
    # utf-8-sig: Windows PowerShell 5.1 writes a BOM with Set-Content -Encoding UTF8.
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _str(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name, "").strip()
    return value or default


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name, "").strip()
    return int(value) if value else default


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    value = env.get(name, "").strip()
    return float(value) if value else default


def _bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    value = env.get(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on"}


NOTES_MODES = ("off", "final", "live")
LLM_ENGINES = ("ollama", "llama-server")
TRANSLATE_ENGINES = ("ollama", "opus-mt")
HARDWARE = ("auto", "gpu", "cpu")


@functools.lru_cache(maxsize=1)
def nvidia_gpu() -> bool:
    """Whether the NVIDIA driver is installed and sees at least one GPU (asked of the driver itself, nvcuda.dll,
    so it needs neither PyTorch nor nvidia-smi). CUDA_VISIBLE_DEVICES=-1 makes it answer False."""
    try:
        lib = ctypes.WinDLL("nvcuda.dll") if sys.platform == "win32" else ctypes.CDLL("libcuda.so.1")
        count = ctypes.c_int(0)
        return lib.cuInit(0) == 0 and lib.cuDeviceGetCount(ctypes.byref(count)) == 0 and count.value > 0
    except (OSError, AttributeError):
        return False


def cpu_cores() -> int:
    """Physical cores, roughly: logical processors / 2 (a 6-core Ryzen 5 has 12). Used for the CPU threads."""
    return max(1, (os.cpu_count() or 2) // 2)


def cpu_defaults() -> dict[str, str]:
    """What changes without an NVIDIA GPU (HARDWARE=cpu, or auto on a PC without one). Values in .env still win.

    Measured on 6 cores: Whisper small transcribes about 2.5x faster than real time (large-v3-turbo is slower than
    real time), Qwen3.5 2B reads 160-175 tokens/s and writes 29 (4B: 55-60 and 13), and the cloned voice takes
    3x as long as the audio it makes, so it stays off and Cicada speaks with the Windows voice."""
    cores = str(cpu_cores())
    return {
        "WHISPER_MODEL": "small",
        "WHISPER_DEVICE": "cpu",
        "WHISPER_COMPUTE_TYPE": "int8",
        "WHISPER_THREADS": cores,
        "TRANSLATE_ENGINE": "opus-mt",
        "TRANSLATE_MODEL": "qwen3.5:2b",
        "OPUS_MT_THREADS": cores,
        # live notes every 45 s would take the cores Whisper needs while people talk
        "NOTES_MODE": "final",
        "LLAMA_GPU_LAYERS": "0",
        "VOICE_ENABLED": "false",
        "VOICE_DEVICE": "cpu",
    }


# Settings whose value can only run on a GPU, and those values.
GPU_ONLY = {
    "WHISPER_DEVICE": {"cuda", "auto"},
    "WHISPER_COMPUTE_TYPE": {"float16", "int8_float16", "bfloat16", "int8_bfloat16"},
    "VOICE_DEVICE": {"cuda"},
}


def resolve_hardware(requested: str, gpu: bool | None = None) -> str:
    """"gpu" or "cpu" for HARDWARE=auto|gpu|cpu; auto asks the driver (or takes `gpu`, for tests)."""
    if requested != "auto":
        return requested
    return "gpu" if (nvidia_gpu() if gpu is None else gpu) else "cpu"


def _choice(env: Mapping[str, str], name: str, default: str, valid: tuple[str, ...]) -> str:
    value = _str(env, name, default).lower()
    if value not in valid:
        raise ValueError(f"{name} must be one of {', '.join(valid)}, not {value!r}")
    return value


def _notes_mode(env: Mapping[str, str], default: str) -> str:
    """NOTES_MODE wins; without it the old NOTES_ENABLED means off (false) or live (true or unset)."""
    if env.get("NOTES_MODE", "").strip():
        return _choice(env, "NOTES_MODE", default, NOTES_MODES)
    return "live" if _bool(env, "NOTES_ENABLED", True) else "off"


@dataclass(frozen=True)
class Settings:
    # Where this server listens. Keep 127.0.0.1 unless Cicada runs on another machine.
    host: str = "127.0.0.1"
    port: int = 8765
    # "gpu" or "cpu": what HARDWARE (auto, gpu or cpu) came to. With "cpu" the defaults are cpu_defaults().
    hardware: str = "gpu"

    # Ollama: translation, notes and everything Cicada sends as text.
    ollama_url: str = "http://127.0.0.1:11434"
    translate_model: str = "qwen3.5:4b"
    ollama_keep_alive: str = "30m"
    ollama_num_ctx: int = 0  # 0 = Ollama's own setting
    # Which program runs the language model: "ollama" (above), or "llama-server" (llama.cpp: the companion starts it
    # with one GGUF file and stops it when idle; no Ollama needed). See companion/llama_server.py.
    llm_engine: str = "ollama"
    llama_server_path: str = "llama-server.exe"
    llama_model_path: str = ""
    llama_ctx: int = 16384  # tokens; a 30-minute meeting needs about 15000
    llama_gpu_layers: int = 99  # 0 = CPU only (about 4x slower)
    llama_threads: int = 0  # 0 = llama.cpp's choice
    llama_idle_seconds: float = 120.0  # stop the server after this long without requests; 0 = keep it running
    llama_startup_timeout: float = 180.0
    # Who translates: "ollama" (the LLM above) or "opus-mt" (a small dedicated model per language pair, on the CPU
    # by default, so it takes no GPU memory). Pairs it does not have still go to Ollama.
    translate_engine: str = "ollama"
    opus_mt_pairs: str = "es-en,en-es"
    opus_mt_device: str = "cpu"
    opus_mt_threads: int = 8
    models_dir: Path = Path("models")
    # Your term translations (see glossary.example.txt). Empty = no glossary. Relative to where you start the server.
    glossary_path: str = "glossary.txt"

    # Cicada asks for meeting notes every 45 s and cannot turn them off. "live" writes them with the LLM as Cicada
    # asks; "final" answers the live updates at once with empty notes and writes only the final ones when the
    # meeting ends; "off" answers every request with empty notes. The GPU then stays free for the conversation.
    notes_mode: str = "live"
    # Largest context (tokens) asked of Ollama for a notes request; see llm.notes_num_ctx.
    notes_max_ctx: int = 32768

    # Listening (speech to text) with faster-whisper.
    hear_model_id: str = "local-hearing"  # the name you type in Cicada's Listening > Model
    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "cuda"
    whisper_compute_type: str = "float16"
    whisper_beam_size: int = 1
    whisper_threads: int = 0  # CPU threads on the CPU; 0 = faster-whisper's default (4)
    # Languages spoken in your meetings (Whisper codes, e.g. "es,en"). Anything else Whisper thinks it heard is
    # taken as the likeliest of these. Empty = any language, or the OPUS-MT pairs' languages with opus-mt.
    whisper_languages: str = ""

    # Interpreting voice (text to speech, with voice cloning). Off until you install the extra.
    voice_enabled: bool = False
    voice_model_id: str = "chatterbox"
    voice_device: str = "cuda"
    voice_engine: str = "multilingual"  # or "turbo": English only, ~2.5x faster
    voice_dtype: str = "float32"  # bfloat16 saves ~1.1 GB of VRAM at the same speed
    voices_dir: Path = Path("voices")
    voice_language: str = ""  # empty = the language Cicada last translated into
    voice_cfg_weight: float = 0.5
    voice_exaggeration: float = 0.5
    voice_first_piece_chars: int = 40  # the first sentence is cut near here so the room hears you sooner; 0 = off

    # When set, each clip that comes back empty is saved there as a 16 kHz WAV, to find out why. Empty = off.
    hear_debug_dir: str = ""

    preload: bool = True  # load the models at start-up so the first request does not time out

    def meeting_languages(self) -> set[str]:
        """Whisper codes of the languages Whisper may report; empty = any."""
        listed = self.whisper_languages
        if not listed and self.translate_engine == "opus-mt":
            listed = self.opus_mt_pairs.replace("-", ",")
        return {code.strip().lower() for code in listed.split(",") if code.strip()}

    def problems(self) -> list[tuple[str, str]]:
        """Settings that parse but cannot work, as (setting, message). Start-up and the panel both refuse them."""
        found: list[tuple[str, str]] = []
        if self.translate_engine not in TRANSLATE_ENGINES:
            found.append(("TRANSLATE_ENGINE", f"TRANSLATE_ENGINE must be ollama or opus-mt, not {self.translate_engine!r}"))
        if not 0 < self.port < 65536:
            found.append(("COMPANION_PORT", f"COMPANION_PORT must be between 1 and 65535, not {self.port}"))
        if self.llm_engine == "llama-server":
            if not self.llama_model_path or not Path(self.llama_model_path).is_file():
                found.append(("LLAMA_MODEL_PATH", "LLM_ENGINE=llama-server needs LLAMA_MODEL_PATH to be a .gguf file "
                                                  f"(now {self.llama_model_path!r})"))
            if not shutil.which(self.llama_server_path):
                found.append(("LLAMA_SERVER_PATH",
                              f"LLAMA_SERVER_PATH {self.llama_server_path!r} is not a llama-server executable"))
        return found

    @classmethod
    def from_env(cls, env_file: Path | None = Path(".env"), environ: Mapping[str, str] | None = None,
                 gpu: bool | None = None) -> "Settings":
        """Settings from `environ` (default: the process environment, after reading `env_file` into it).
        `gpu` stands in for asking the driver whether there is an NVIDIA GPU (tests)."""
        if environ is None:
            if env_file is not None:
                load_dotenv(env_file)
            environ = os.environ
        hardware = resolve_hardware(_choice(environ, "HARDWARE", "auto", HARDWARE), gpu)
        e: Mapping[str, str] = environ
        if hardware == "cpu":
            # The CPU defaults, under every value .env or the environment sets (an empty value sets nothing).
            # The old NOTES_ENABLED still decides when NOTES_MODE is not set.
            merged = dict(environ)
            for key, value in cpu_defaults().items():
                if key == "NOTES_MODE" and environ.get("NOTES_ENABLED", "").strip():
                    continue
                if not merged.get(key, "").strip():
                    merged[key] = value
            # A value only a GPU can run (an .env from a PC with one) would fail here: use the CPU's instead.
            for key in GPU_ONLY:
                if merged.get(key, "").strip().lower() in GPU_ONLY[key]:
                    merged[key] = cpu_defaults()[key]
            e = merged
        d = cls()
        return cls(
            host=_str(e, "COMPANION_HOST", d.host),
            port=_int(e, "COMPANION_PORT", d.port),
            hardware=hardware,
            ollama_url=_str(e, "OLLAMA_URL", d.ollama_url).rstrip("/"),
            translate_model=_str(e, "TRANSLATE_MODEL", d.translate_model),
            ollama_keep_alive=_str(e, "OLLAMA_KEEP_ALIVE", d.ollama_keep_alive),
            ollama_num_ctx=_int(e, "OLLAMA_NUM_CTX", d.ollama_num_ctx),
            notes_mode=_notes_mode(e, d.notes_mode),
            notes_max_ctx=_int(e, "NOTES_MAX_CTX", d.notes_max_ctx),
            llm_engine=_choice(e, "LLM_ENGINE", d.llm_engine, LLM_ENGINES),
            llama_server_path=_str(e, "LLAMA_SERVER_PATH", d.llama_server_path),
            llama_model_path=_str(e, "LLAMA_MODEL_PATH", d.llama_model_path),
            llama_ctx=_int(e, "LLAMA_CTX", d.llama_ctx),
            llama_gpu_layers=_int(e, "LLAMA_GPU_LAYERS", d.llama_gpu_layers),
            llama_threads=_int(e, "LLAMA_THREADS", d.llama_threads),
            llama_idle_seconds=_float(e, "LLAMA_IDLE_SECONDS", d.llama_idle_seconds),
            llama_startup_timeout=_float(e, "LLAMA_STARTUP_TIMEOUT", d.llama_startup_timeout),
            translate_engine=_str(e, "TRANSLATE_ENGINE", d.translate_engine),
            opus_mt_pairs=_str(e, "OPUS_MT_PAIRS", d.opus_mt_pairs),
            opus_mt_device=_str(e, "OPUS_MT_DEVICE", d.opus_mt_device),
            opus_mt_threads=_int(e, "OPUS_MT_THREADS", d.opus_mt_threads),
            models_dir=Path(_str(e, "MODELS_DIR", str(d.models_dir))),
            # Unlike _str, an empty value is meaningful here: it turns the glossary off.
            glossary_path=e.get("GLOSSARY_PATH", d.glossary_path).strip(),
            hear_model_id=_str(e, "HEAR_MODEL_ID", d.hear_model_id),
            whisper_model=_str(e, "WHISPER_MODEL", d.whisper_model),
            whisper_device=_str(e, "WHISPER_DEVICE", d.whisper_device),
            whisper_compute_type=_str(e, "WHISPER_COMPUTE_TYPE", d.whisper_compute_type),
            whisper_beam_size=_int(e, "WHISPER_BEAM_SIZE", d.whisper_beam_size),
            whisper_threads=_int(e, "WHISPER_THREADS", d.whisper_threads),
            whisper_languages=_str(e, "WHISPER_LANGUAGES", d.whisper_languages),
            voice_enabled=_bool(e, "VOICE_ENABLED", d.voice_enabled),
            voice_model_id=_str(e, "VOICE_MODEL_ID", d.voice_model_id),
            voice_device=_str(e, "VOICE_DEVICE", d.voice_device),
            voice_engine=_str(e, "VOICE_ENGINE", d.voice_engine),
            voice_dtype=_str(e, "VOICE_DTYPE", d.voice_dtype),
            voices_dir=Path(_str(e, "VOICES_DIR", str(d.voices_dir))),
            voice_language=_str(e, "VOICE_LANGUAGE", d.voice_language),
            voice_cfg_weight=_float(e, "VOICE_CFG_WEIGHT", d.voice_cfg_weight),
            voice_exaggeration=_float(e, "VOICE_EXAGGERATION", d.voice_exaggeration),
            voice_first_piece_chars=_int(e, "VOICE_FIRST_PIECE_CHARS", d.voice_first_piece_chars),
            hear_debug_dir=e.get("HEAR_DEBUG_DIR", d.hear_debug_dir).strip(),
            preload=_bool(e, "PRELOAD", d.preload),
        )
