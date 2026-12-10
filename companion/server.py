"""One local endpoint for all of Cicada's "Other (OpenAI-compatible)" settings.

    Cicada setting           URL                          Model
    Translation and notes    http://127.0.0.1:8765/v1     your Ollama model (e.g. qwen3.5:4b)
    Listening                same as above                local-hearing
    Interpreting voice       same as above                chatterbox   (Voice: the name of a file in voices/)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from typing import AsyncIterator, Iterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from . import audio, languages, protocol
from .config import Settings
from .glossary import Glossary
from .hearing import Hearer
from .llm import LLMError, Ollama
from .translation import OpusMT
from .status import Status, Timer
from .turns import GpuTurns
from .voice import Voice

log = logging.getLogger("companion")


class State:
    last_target: str | None = None  # the language Cicada last asked for; the voice speaks it


def create_app(settings: Settings, hearer: Hearer, llm: Ollama, voice: Voice | None,
               turns: GpuTurns | None = None, translator: OpusMT | None = None,
               glossary: Glossary | None = None, *, supervised: bool = False, token: str | None = None,
               log_file: Path | None = None, home: Path = Path(".")) -> FastAPI:
    """`supervised`: started by the tray, which restarts it on request. `token`: the panel's per-run token (made
    here when None). `log_file`: where the tray writes this server's output. `home`: the folder holding .env."""
    state = State()
    status = Status("starting" if settings.preload else "ready")
    _describe(status, settings, voice, translator, llm)
    llm.glossary = glossary  # its phrases go out as terms with the empty live notes
    # With OPUS-MT and no notes, nothing needs the LLM in a meeting: leave Ollama unloaded and its GPU memory free.
    needs_llm = translator is None or settings.notes_mode == "live"
    if voice is not None:
        turns = turns or GpuTurns()
        llm.turns = turns  # notes wait while you are being voiced

    def next_piece(chunks: Iterator[bytes]) -> bytes | None:
        return turns.voice(next, chunks, None) if turns else next(chunks, None)

    async def load_models() -> None:
        """Load every model in turn, recording each outcome; the server already answers meanwhile."""
        async def step(name: str, load, message: str, device=None) -> None:
            status.set(name, state="loading")
            timer = Timer()
            try:
                await load()
            except Exception as e:  # noqa: BLE001 - one failed model must not stop the others
                log.error(message, e)
                status.set(name, state="failed", error=str(e) or type(e).__name__, seconds=timer.seconds())
                return
            status.set(name, state="ready", seconds=timer.seconds(), **({"device": device()} if device else {}))

        log.info("loading Whisper (%s)…", settings.whisper_model)
        await step("whisper", lambda: asyncio.to_thread(hearer.load),
                   "Whisper failed to load: %s. Cicada cannot listen until this is fixed.",
                   lambda: getattr(hearer, "device", None) or settings.whisper_device)
        if voice is not None:
            log.info("loading the voice model…")
            await step("voice", lambda: asyncio.to_thread(voice.load),
                       "voice model failed to load: %s. Cicada will use the Windows voice.")
        if translator is not None:
            await step("opus_mt", lambda: asyncio.to_thread(translator.load),
                       "OPUS-MT failed to load: %s. Translations go to Ollama.")
        if needs_llm:
            await step("llm", llm.load, "the LLM failed to load: %s. The first request will try again.")
        status.state = "ready"
        base = f"http://{settings.host}:{settings.port}/v1"
        log.info("ready. In Cicada > Settings > AI Service > Other (OpenAI-compatible) use %s", base)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        loading = None
        if settings.preload:
            status.state = "loading"
            loading = asyncio.create_task(load_models())
        else:
            base = f"http://{settings.host}:{settings.port}/v1"
            log.info("ready. In Cicada > Settings > AI Service > Other (OpenAI-compatible) use %s", base)
        yield
        if loading is not None and not loading.done():
            # A model load runs in a thread that cannot be interrupted; give it a moment, then let go.
            await asyncio.wait({loading}, timeout=5)
            loading.cancel()
        await llm.close()

    app = FastAPI(title="Cicada local companion", lifespan=lifespan)
    app.state.status = status
    app.state.supervised = supervised
    app.state.stop = None  # set by __main__: stop(exit_code) ends the server

    @app.middleware("http")
    async def while_loading(request: Request, call_next):
        if status.state == "loading" and request.url.path.startswith("/v1/"):
            return JSONResponse(protocol.error("the companion is loading, try again in a moment",
                                               "service_unavailable"), status_code=503)
        return await call_next(request)

    @app.get("/health")
    async def health() -> dict:
        _refresh_llm(status, llm)
        return {"ok": True, "hear_model": settings.hear_model_id, "hear_device": getattr(hearer, "device", None),
                "translate_model": settings.translate_model,
                "voice": settings.voice_model_id if voice else None,
                "glossary": _glossary_status(glossary),
                **status.to_dict()}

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
            if translator is not None and (text := protocol.parse_text_request(body)) is not None:
                if (answer := await _answer_text(text)) is not None:
                    return JSONResponse(protocol.chat_completion(str(body.get("model", "")), answer))
            return JSONResponse(await llm.complete(body))
        except LLMError as e:
            log.warning("LLM: HTTP %s %s", e.status, e.message)
            return JSONResponse(protocol.error(e.message), status_code=e.status)

    def _report_empty(req: protocol.HearRequest, heard) -> None:
        log.info("hear %.1fs audio: nothing heard (peak %.1f dBFS, rms %.1f dBFS, %d segments, %d dropped, "
                 "hint %s, %d names)", heard.seconds, heard.peak_db, heard.rms_db, heard.segments, heard.dropped,
                 req.hint, len(req.names))
        if heard.dropped_texts:
            log.info("hear dropped by the no-speech filter: %s", " | ".join(heard.dropped_texts))
        if settings.hear_debug_dir:
            try:
                folder = Path(settings.hear_debug_dir)
                folder.mkdir(parents=True, exist_ok=True)
                name = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".wav"
                x = audio.for_whisper(req.audio)
                (folder / name).write_bytes(audio.wav_bytes(audio.to_pcm16(x), audio.HEAR_RATE))
                (folder / name).with_suffix(".json").write_text(json.dumps(
                    {"hint": req.hint, "target": req.target, "names": req.names, "wav_bytes": len(req.audio)},
                    ensure_ascii=False, indent=1), encoding="utf-8")
                log.info("hear saved the empty clip to %s", folder / name)
            except Exception as e:  # noqa: BLE001 - diagnostics must never break a request
                log.warning("could not save the empty clip: %s", e)

    async def _hear(req: protocol.HearRequest) -> tuple[dict, str]:
        model = req.model or settings.hear_model_id
        started = time.perf_counter()
        heard = await asyncio.to_thread(hearer.transcribe, req.audio, req.hint, req.names)
        heard_at = time.perf_counter()
        if not heard.text:
            if req.three_lines:
                _report_empty(req, heard)
            return protocol.chat_completion(model, protocol.nothing_heard(req)), _timing(heard_at - started, 0.0)
        if not req.three_lines:
            return protocol.chat_completion(model, heard.text), _timing(heard_at - started, 0.0)

        translation: str | None = None
        if req.target and languages.same(heard.language, req.target):
            translation = heard.text
        elif req.target_name:
            try:
                translation = await _translate(heard.text, heard.language, req.target, req.target_name, req.names)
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

    async def _translate(text: str, source: str | None, target: str | None, target_name: str,
                         names: list[str]) -> str:
        """OPUS-MT when it has the pair, else the LLM."""
        terms = await _terms(text, source, target)
        if translator is not None and translator.pair(source, target):
            return await asyncio.to_thread(translator.translate, text, source, target, names, terms)
        return await llm.translate(text, languages.name_for(source or "en"), target_name, names, terms)

    async def _terms(text: str, source: str | None, target: str | None) -> list:
        """Glossary entries in the text for this direction. A broken glossary never breaks a translation."""
        if glossary is None or not source or not target:
            return []
        try:
            return await asyncio.to_thread(glossary.match, text, source, target)
        except Exception as e:  # noqa: BLE001
            log.warning("glossary failed (%s); translating without it", e)
            return []

    async def _answer_text(req: protocol.TextRequest) -> str | None:
        """Cicada's subtitle translations and settings check, without the LLM. None: let the LLM answer."""
        if req.kind == "check-ok":
            return "OK"
        if req.kind == "check-json":
            return '{"ok": true}'
        target = languages.code_for(req.target_name)
        if req.kind == "check-translate":
            source = languages.code_for(req.source_name or "")
            if translator.pair(source, target):
                terms = await _terms(req.text, source, target)
                return await asyncio.to_thread(translator.translate, req.text, source, target, (), terms)
            return req.text  # the check only times this step; loading the LLM for it would take the GPU memory
        source = languages.code_for(req.source_name) if req.source_name else None
        if source is None:  # "the spoken language": the configured pair into this target
            source = next((p.split("-")[0] for p in translator.pairs if p.endswith(f"-{languages.base(target or '')}")),
                          None)
        if not translator.pair(source, target):
            return None
        terms = await _terms(req.text, source, target)
        translation = await asyncio.to_thread(translator.translate, req.text, source, target, req.names, terms)
        if req.with_fixes:
            return json.dumps({"translation": translation, "fixes": []}, ensure_ascii=False)
        return translation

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
        asked = body.get("language")  # not OpenAI's; the panel sends it to try a voice in English
        asked = asked.strip() if isinstance(asked, str) and 0 < len(asked.strip()) <= 16 else None
        language = asked or settings.voice_language or state.last_target or "en"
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

    from .panel import mount_panel
    mount_panel(app, settings=settings, status=status, hearer=hearer, llm=llm, voice=voice, glossary=glossary,
                token=token, log_file=log_file, home=home)
    return app


def _describe(status: Status, settings: Settings, voice, translator, llm) -> None:
    """What each component will be, before anything loads."""
    status.set("whisper", state="pending", model=settings.whisper_model, device=settings.whisper_device)
    if voice is not None:
        status.set("voice", state="pending", model=f"Chatterbox {settings.voice_engine}", device=settings.voice_device)
    if translator is not None:
        status.set("opus_mt", state="pending", model=f"OPUS-MT {settings.opus_mt_pairs}",
                   device=settings.opus_mt_device)
    if settings.llm_engine == "llama-server":
        status.set("llm", state="pending", model=Path(settings.llama_model_path).name or "llama-server",
                   device="cuda" if settings.llama_gpu_layers > 0 else "cpu")
    else:
        status.set("llm", state="pending", model=f"Ollama {settings.translate_model}")


def _glossary_status(glossary) -> dict:
    """A broken glossary never breaks /health either."""
    try:
        return glossary.status() if glossary else {"entries": {}, "skipped": 0}
    except Exception as e:  # noqa: BLE001
        return {"entries": {}, "skipped": 0, "error": str(e)}


def _refresh_llm(status: Status, llm) -> None:
    """llama-server comes and goes with use: say whether it is running now."""
    proc = getattr(llm, "_proc", None)
    if hasattr(llm, "_ensure_running"):
        status.set("llm", detail="running" if proc is not None and proc.poll() is None else "idle")


def _timing(whisper_s: float, translate_s: float) -> str:
    return f"whisper;dur={whisper_s * 1000:.0f}, translate;dur={translate_s * 1000:.0f}"
