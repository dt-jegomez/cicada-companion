"""Start the server: python -m companion"""

from __future__ import annotations

import argparse
import logging
import os
import shutil

import uvicorn

from .config import Settings
from .glossary import Glossary
from .hearing import WhisperHearer
from .llm import Ollama
from .server import create_app


NOISY_LOGGERS = ("httpx", "httpx2", "httpcore", "httpcore2", "huggingface_hub", "filelock", "faster_whisper")


def quiet_libraries(debug: bool) -> None:
    """Keep the window readable: one line per request from us, not one per HTTP call from libraries."""
    # Windows without Developer Mode cannot symlink; the Hugging Face cache still works, so skip the warning.
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    if not debug:
        for name in NOISY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)


def prefetch(hearer, voice, translator) -> int:
    """Download and load every model once, then exit: the installer runs this so the first start is not a wait
    of several GB, and so a broken GPU or driver shows up at install time. Exit code 0 only if all of them load."""
    log = logging.getLogger("companion")
    failed = 0
    steps = [("Whisper", hearer.load)]
    if voice is not None:
        steps.append(("the cloned voice", voice.load))
    if translator is not None:
        steps.append(("OPUS-MT", translator.load))
    for name, load in steps:
        log.info("loading %s (the first time it is downloaded)…", name)
        try:
            load()
            log.info("%s is ready", name)
        except Exception as e:  # noqa: BLE001 - report every model, not just the first that fails
            failed += 1
            log.error("%s failed to load: %s", name, e)
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m companion", description=__doc__)
    parser.add_argument("--host", help="overrides COMPANION_HOST")
    parser.add_argument("--port", type=int, help="overrides COMPANION_PORT")
    parser.add_argument("--voice", action="store_true", help="turn on the cloned voice (same as VOICE_ENABLED=true)")
    parser.add_argument("--debug", action="store_true", help="more logging")
    parser.add_argument("--prefetch", action="store_true",
                        help="download and load the models once, then exit (the installer uses it)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    quiet_libraries(args.debug)

    try:
        settings = Settings.from_env()
    except ValueError as e:
        parser.error(str(e))
    overrides = {}
    if args.host:
        overrides["host"] = args.host
    if args.port:
        overrides["port"] = args.port
    if args.voice:
        overrides["voice_enabled"] = True
    if overrides:
        from dataclasses import replace
        settings = replace(settings, **overrides)

    voice = None
    if settings.voice_enabled:
        from .voice import ChatterboxVoice
        voice = ChatterboxVoice(settings)

    translator = None
    if settings.translate_engine == "opus-mt":
        from .translation import OpusMT
        translator = OpusMT(settings)
    elif settings.translate_engine != "ollama":
        parser.error(f"TRANSLATE_ENGINE must be ollama or opus-mt, not {settings.translate_engine!r}")

    if settings.llm_engine == "llama-server":
        from pathlib import Path
        from .llama_server import LlamaServer
        if not settings.llama_model_path or not Path(settings.llama_model_path).is_file():
            parser.error("LLM_ENGINE=llama-server needs LLAMA_MODEL_PATH to be a .gguf file "
                         f"(now {settings.llama_model_path!r})")
        if not shutil.which(settings.llama_server_path):
            parser.error(f"LLAMA_SERVER_PATH {settings.llama_server_path!r} is not a llama-server executable")
        llm = LlamaServer(settings)
    else:
        llm = Ollama(settings)

    hearer = WhisperHearer(settings)
    if args.prefetch:
        raise SystemExit(prefetch(hearer, voice, translator))

    app = create_app(settings, hearer, llm, voice, translator=translator,
                     glossary=Glossary(settings.glossary_path))
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
