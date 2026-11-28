"""Start the server: python -m companion"""

from __future__ import annotations

import argparse
import logging

import uvicorn

from .config import Settings
from .hearing import WhisperHearer
from .llm import Ollama
from .server import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m companion", description=__doc__)
    parser.add_argument("--host", help="overrides COMPANION_HOST")
    parser.add_argument("--port", type=int, help="overrides COMPANION_PORT")
    parser.add_argument("--voice", action="store_true", help="turn on the cloned voice (same as VOICE_ENABLED=true)")
    parser.add_argument("--debug", action="store_true", help="more logging")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")

    settings = Settings.from_env()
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

    app = create_app(settings, WhisperHearer(settings), Ollama(settings), voice)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
