"""Start the server: python -m companion"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import uvicorn

from .config import Settings
from .glossary import Glossary
from .hearing import WhisperHearer
from .llm import Ollama
from .server import create_app

from .status import TOKEN_ENV

LOG_FILE = Path("logs") / "companion.log"  # where the tray sends the server's output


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
    parser.add_argument("--supervised", action="store_true",
                        help="started by the tray (python -m companion.tray): the panel may restart it")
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
    if settings.hardware == "cpu":
        logging.getLogger("companion").info(
            "No NVIDIA GPU in use (HARDWARE=%s): everything runs on the CPU. Whisper %s, notes when the meeting "
            "ends, voice %s.", os.environ.get("HARDWARE", "auto") or "auto", settings.whisper_model,
            "on (on the CPU it takes about 3x as long as it speaks)" if settings.voice_enabled
            else "off (Cicada uses the Windows voice)")

    voice = None
    if settings.voice_enabled:
        from .voice import ChatterboxVoice
        voice = ChatterboxVoice(settings)

    if problems := settings.problems():
        parser.error(problems[0][1])

    translator = None
    if settings.translate_engine == "opus-mt":
        from .translation import OpusMT
        translator = OpusMT(settings)

    if settings.llm_engine == "llama-server":
        from .llama_server import LlamaServer
        llm = LlamaServer(settings)
    else:
        llm = Ollama(settings)

    hearer = WhisperHearer(settings)
    if args.prefetch:
        raise SystemExit(prefetch(hearer, voice, translator))

    app = create_app(settings, hearer, llm, voice, translator=translator,
                     glossary=Glossary(settings.glossary_path), supervised=args.supervised,
                     token=os.environ.get(TOKEN_ENV) or None, log_file=LOG_FILE if args.supervised else None)
    server = uvicorn.Server(uvicorn.Config(app, host=settings.host, port=settings.port, log_level="warning"))
    exit_code = 0

    def stop(code: int) -> None:
        nonlocal exit_code
        exit_code = code
        server.should_exit = True

    app.state.stop = stop  # the panel's Reiniciar, and the tray's Salir
    server.run()
    if not server.started:  # e.g. the port is taken: uvicorn has logged why
        raise SystemExit(1)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
