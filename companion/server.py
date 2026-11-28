"""One local endpoint for all of Cicada's "Other (OpenAI-compatible)" settings.

    Cicada setting           URL                          Model
    Translation and notes    http://127.0.0.1:8765/v1     your Ollama model (e.g. qwen3.5:4b)
    Listening                same as above                local-hearing
    Interpreting voice       same as above                chatterbox   (Voice: the name of a file in voices/)
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator, Iterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from . import audio, languages, protocol
from .config import Settings
from .hearing import Hearer
from .llm import LLMError, Ollama
from .turns import GpuTurns
from .voice import Voice

log = logging.getLogger("companion")


class State:
    last_target: str | None = None  # the language Cicada last asked for; the voice speaks it


def create_app(settings: Settings, hearer: Hearer, llm: Ollama, voice: Voice | None,
               turns: GpuTurns | None = None) -> FastAPI:
    state = State()
    if voice is not None:
        turns = turns or GpuTurns()
        llm.turns = turns  # notes wait while you are being voiced

    def next_piece(chunks: Iterator[bytes]) -> bytes | None:
        return turns.voice(next, chunks, None) if turns else next(chunks, None)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.preload:
            log.info("loading Whisper (%s)…", settings.whisper_model)
            await asyncio.to_thread(hearer.load)
            if voice is not None:
                log.info("loading the voice model…")
                try:
                    await asyncio.to_thread(voice.load)
                except Exception as e:  # noqa: BLE001
                    log.error("voice model failed to load: %s. Cicada will use the Windows voice.", e)
            await llm.load()
        base = f"http://{settings.host}:{settings.port}/v1"
        log.info("ready. In Cicada > Settings > AI Service > Other (OpenAI-compatible) use %s", base)
        yield
        await llm.close()

    app = FastAPI(title="Cicada local companion", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True, "hear_model": settings.hear_model_id, "hear_device": getattr(hearer, "device", None),
                "translate_model": settings.translate_model,
                "voice": settings.voice_model_id if voice else None}

    @app.get("/v1/models")
    async def models() -> dict:
        # input/output_modalities tell Cicada which model can hear (AICheck.ListedHearing).
        data = [{"id": name, "object": "model", "owned_by": "ollama",
                 "input_modalities": ["text"], "output_modalities": ["text"]}
                for name in await llm.models()]
        data.append({"id": settings.hear_model_id, "object": "model", "owned_by": "companion",
                     "input_modalities": ["audio", "text"], "output_modalities": ["text"]})
        if voice is not None:
            data.append({"id": settings.voice_model_id, "object": "model", "owned_by": "companion",
                         "input_modalities": ["text"], "output_modalities": ["audio"]})
        return {"object": "list", "data": data}

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse(protocol.error("body is not JSON", "invalid_request_error"), status_code=400)
        hear = protocol.parse_hear_request(body)
        try:
            if hear is not None:
                reply, timing = await _hear(hear)
                # Standard header, ignored by Cicada; scripts/e2e-hear.ps1 reads it to time each stage.
                return JSONResponse(reply, headers={"Server-Timing": timing})
            return JSONResponse(await llm.complete(body))
        except LLMError as e:
            log.warning("Ollama: HTTP %s %s", e.status, e.message)
            return JSONResponse(protocol.error(e.message), status_code=e.status)

    async def _hear(req: protocol.HearRequest) -> tuple[dict, str]:
        model = req.model or settings.hear_model_id
        started = time.perf_counter()
        heard = await asyncio.to_thread(hearer.transcribe, req.audio, req.hint, req.names)
        heard_at = time.perf_counter()
        if not heard.text:
            return protocol.chat_completion(model, protocol.nothing_heard(req)), _timing(heard_at - started, 0.0)
        if not req.three_lines:
            return protocol.chat_completion(model, heard.text), _timing(heard_at - started, 0.0)

        translation: str | None = None
        if req.target and languages.same(heard.language, req.target):
            translation = heard.text
        elif req.target_name:
            try:
                translation = await llm.translate(heard.text, languages.name_for(heard.language), req.target_name, req.names)
            except LLMError as e:
                # Without a TRANSLATION line Cicada still shows the original and translates it another way.
                log.warning("translation failed (%s); sending the transcript alone", e.message)
        if req.target:
            state.last_target = req.target
        done = time.perf_counter()
        log.info("hear %.1fs audio [%s→%s] whisper %.2fs + translate %.2fs: %s",
                 heard.seconds, heard.language, req.target or "-", heard_at - started, done - heard_at,
                 heard.text[:80])
        reply = protocol.chat_completion(model, protocol.heard_reply(heard.language, heard.text, translation))
        return reply, _timing(heard_at - started, done - heard_at)

    @app.post("/v1/audio/speech")
    async def speech(request: Request) -> Response:
        if voice is None:
            return JSONResponse(protocol.error("voice is off: set VOICE_ENABLED=true", "not_found"), status_code=404)
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse(protocol.error("body is not JSON", "invalid_request_error"), status_code=400)
        text = str(body.get("input") or "").strip()
        if not text:
            return JSONResponse(protocol.error("input is empty", "invalid_request_error"), status_code=400)
        language = settings.voice_language or state.last_target or "en"
        chunks = voice.speak(text, body.get("voice"), language)
        try:
            first = await asyncio.to_thread(next_piece, chunks)  # fail with an HTTP error, not a silent 200
        except Exception as e:  # noqa: BLE001
            log.exception("voice failed")
            return JSONResponse(protocol.error(f"voice failed: {e}"), status_code=500)
        if first is None:
            return JSONResponse(protocol.error("voice produced no audio"), status_code=500)

        async def stream() -> AsyncIterator[bytes]:
            yield first
            while (chunk := await asyncio.to_thread(next_piece, chunks)) is not None:
                yield chunk

        if body.get("response_format") == "wav":
            pcm = b"".join([piece async for piece in stream()])
            return Response(audio.wav_bytes(pcm, audio.SPEAK_RATE), media_type="audio/wav")
        return StreamingResponse(stream(), media_type="audio/pcm", headers={"X-Sample-Rate": str(audio.SPEAK_RATE)})

    return app


def _timing(whisper_s: float, translate_s: float) -> str:
    return f"whisper;dur={whisper_s * 1000:.0f}, translate;dur={translate_s * 1000:.0f}"
