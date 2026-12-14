"""The local web panel at http://127.0.0.1:<port>/: status, voices, glossary and settings, log and checks.

Every route here is behind `Guard` (this machine only; changes need the page's token). Cicada's /v1/* and /health
are not touched. See openspec/changes/add-companion-tray-and-panel/design.md.
"""

from __future__ import annotations

import asyncio
import html
import logging
import secrets
import socket
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response

from ..config import Settings
from ..glossary import Glossary
from ..status import RESTART_EXIT_CODE, Status
from . import diagnostics, dotenv_edit, settings_schema, voices
from .guard import Guard

log = logging.getLogger("companion.panel")

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".ico": "image/x-icon",
         ".png": "image/png", ".svg": "image/svg+xml"}


def _error(status: int, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": message, **extra}, status_code=status)


def _lan_address() -> str | None:
    try:
        address = socket.gethostbyname(socket.gethostname())
    except OSError:
        return None
    return None if address.startswith("127.") else address


def mount_panel(app: FastAPI, *, settings: Settings, status: Status, hearer, llm, voice, glossary: Glossary | None,
                token: str | None, log_file: Path | None, home: Path) -> None:
    token = token or secrets.token_urlsafe(32)
    guard = Guard(settings.port, token)
    app.state.panel_token = token
    app.state.last_checks = None
    env_path = home / ".env"
    voices_dir = settings.voices_dir if settings.voices_dir.is_absolute() else home / settings.voices_dir
    api = APIRouter(prefix="/panel/api", dependencies=[Depends(guard)])

    # --- the page --------------------------------------------------------------------------------------

    @app.get("/", include_in_schema=False, dependencies=[Depends(guard)])
    async def page() -> HTMLResponse:
        text = (STATIC / "index.html").read_text(encoding="utf-8")
        text = text.replace("__TOKEN__", html.escape(token, quote=True))
        return HTMLResponse(text, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                           "X-Frame-Options": "DENY"})

    @app.get("/panel/static/{name:path}", include_in_schema=False, dependencies=[Depends(guard)])
    async def static(name: str) -> Response:
        path = (STATIC / name).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file() or path.suffix not in TYPES:
            return _error(404, "not found")
        return FileResponse(path, media_type=TYPES[path.suffix], headers={"Cache-Control": "no-cache"})

    # --- status ----------------------------------------------------------------------------------------

    @api.get("/status")
    async def get_status() -> dict:
        from ..server import _refresh_llm
        _refresh_llm(status, llm)
        data = status.to_dict()
        whisper = data["components"]["whisper"]
        whisper["cpu_fallback"] = (whisper["state"] == "ready" and whisper["device"] == "cpu"
                                   and settings.whisper_device != "cpu")
        url = f"http://127.0.0.1:{settings.port}/v1"
        exposed = settings.host not in ("127.0.0.1", "localhost", "::1")
        lan = _lan_address() if exposed else None
        data["gpu"] = await asyncio.to_thread(diagnostics.gpu_info)
        data["hardware"] = settings.hardware
        data["cicada"] = {
            "url": url, "lan_url": f"http://{lan}:{settings.port}/v1" if lan else None, "exposed": exposed,
            "host": settings.host, "translate_model": settings.translate_model,
            "hear_model": settings.hear_model_id, "voice_model": settings.voice_model_id if voice else None,
            "voices": [v["name"] for v in voices.listing(voices_dir)] if voice else [],
        }
        data["supervised"] = bool(app.state.supervised and app.state.stop)
        data["version"] = __import__("companion").__version__
        return data

    @api.post("/restart")
    async def restart() -> Response:
        stop = app.state.stop
        if not app.state.supervised or stop is None:
            return _error(409, "started from a terminal: restart it by hand (Ctrl+C, then start it again)")
        log.info("restart asked from the panel")
        asyncio.get_running_loop().call_later(0.3, stop, RESTART_EXIT_CODE)
        return JSONResponse({"ok": True})

    @api.post("/shutdown")
    async def shutdown() -> Response:
        stop = app.state.stop
        if not app.state.supervised or stop is None:
            return _error(409, "started from a terminal: stop it with Ctrl+C")
        log.info("stopping (asked by the tray)")
        asyncio.get_running_loop().call_later(0.1, stop, 0)
        return JSONResponse({"ok": True})

    # --- voices ----------------------------------------------------------------------------------------

    @api.get("/voices")
    async def list_voices() -> dict:
        state = status.components["voice"].state
        return {"folder": str(voices_dir), "voices": voices.listing(voices_dir), "enabled": voice is not None,
                "ready": voice is not None and state == "ready", "voice_state": state,
                "voice_error": status.components["voice"].error, "model": settings.voice_model_id}

    @api.get("/voices/{name}/audio")
    async def voice_audio(name: str) -> Response:
        try:
            path = voices.find(voices_dir, name)
        except voices.VoiceError as e:
            return _error(e.status, str(e))
        if path is None:
            return _error(404, f"no voice called {name}")
        return FileResponse(path, media_type=voices.MEDIA[path.suffix.lower()], headers={"Cache-Control": "no-store"})

    @api.put("/voices/{name}")
    async def save_voice(name: str, request: Request, replace: bool = False) -> Response:
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > voices.MAX_BYTES:
                return _error(413, "the file is larger than 20 MB")
        try:
            path = await asyncio.to_thread(voices.save, voices_dir, name, bytes(data),
                                           request.headers.get("X-Filename"), replace)
        except voices.VoiceError as e:
            return _error(e.status, str(e))
        log.info("voice %s saved from the panel (%d KB)", path.name, len(data) // 1024)
        return JSONResponse({"ok": True, "file": path.name})

    @api.delete("/voices/{name}")
    async def delete_voice(name: str) -> Response:
        try:
            path = voices.find(voices_dir, name)
        except voices.VoiceError as e:
            return _error(e.status, str(e))
        if path is None:
            return _error(404, f"no voice called {name}")
        path.unlink()
        log.info("voice %s deleted from the panel", path.name)
        return JSONResponse({"ok": True})

    # --- glossary --------------------------------------------------------------------------------------

    def glossary_path() -> Path | None:
        raw = settings.glossary_path
        if not raw:
            return None
        path = Path(raw)
        return path if path.is_absolute() else home / path

    def glossary_result(path: Path) -> dict:
        g = glossary if glossary is not None and glossary.path and glossary.path.resolve() == path.resolve() \
            else Glossary(path)
        return {"entries": g.status()["entries"], "skipped_lines": g.skipped_lines()}

    @api.get("/glossary")
    async def get_glossary() -> dict:
        path = glossary_path()
        if path is None:
            return {"enabled": False, "setting": "GLOSSARY_PATH"}
        exists = path.is_file()
        if exists:
            text = dotenv_edit.read_text(path)
        else:
            example = home / "glossary.example.txt"
            text = dotenv_edit.read_text(example)
        return {"enabled": True, "path": str(path), "exists": exists, "text": text,
                **(glossary_result(path) if exists else {"entries": {}, "skipped_lines": []})}

    @api.put("/glossary")
    async def put_glossary(request: Request) -> Response:
        path = glossary_path()
        if path is None:
            return _error(409, "the glossary is off: set GLOSSARY_PATH to turn it on")
        body = await request.json()
        text = body.get("text") if isinstance(body, dict) else None
        if not isinstance(text, str) or len(text) > 1024 * 1024:
            return _error(400, "text is missing or larger than 1 MB")
        path.parent.mkdir(parents=True, exist_ok=True)
        dotenv_edit.write(path, text.replace("\r\n", "\n"), backup=False)
        result = glossary_result(path)
        log.info("glossary saved from the panel: %s, %d line(s) skipped", result["entries"],
                 len(result["skipped_lines"]))
        return JSONResponse({"ok": True, **result})

    # --- settings --------------------------------------------------------------------------------------

    @api.get("/settings")
    async def get_settings() -> dict:
        values = dotenv_edit.parse(dotenv_edit.read_text(env_path))
        return {"fields": settings_schema.form(values, settings.hardware), "groups": list(settings_schema.GROUPS),
                "secrets": [{"key": k, "set": bool(v)} for k, v in values.items() if settings_schema.is_secret(k)],
                "mtime": dotenv_edit.mtime(env_path), "exists": env_path.is_file(),
                "restart_supported": bool(app.state.supervised and app.state.stop)}

    @api.put("/settings")
    async def put_settings(request: Request) -> Response:
        body = await request.json()
        if not isinstance(body, dict):
            return _error(400, "expected a JSON object")
        changes_in = body.get("values") or {}
        secrets_in = body.get("secrets") or {}
        if not isinstance(changes_in, dict) or not isinstance(secrets_in, dict):
            return _error(400, "values and secrets must be objects")
        if body.get("mtime") is not None and str(body["mtime"]) != dotenv_edit.mtime(env_path):
            return _error(409, ".env changed since the panel read it: reload and try again")
        text = dotenv_edit.read_text(env_path)
        if not text and not env_path.exists():
            text = dotenv_edit.read_text(home / ".env.example")
        current = dotenv_edit.parse(text)
        errors: dict[str, str] = {}
        changes: dict[str, str] = {}
        for key, raw in changes_in.items():
            f = settings_schema.BY_KEY.get(key)
            if f is None:
                errors[key] = "not a setting the panel can change"
                continue
            value = "" if raw is None else str(raw)
            if f.kind != "readonly" and value.strip() == current.get(key, f.default):
                continue  # unchanged, even if it is a value typed by hand that the form does not offer
            error, value = settings_schema.check(f, value)
            if error:
                errors[key] = error
            else:
                changes[key] = value
        for key, raw in secrets_in.items():
            if not settings_schema.is_secret(key) or not isinstance(raw, str):
                errors[key] = "not a secret setting"
            elif raw.strip():
                changes[key] = raw.strip()  # an empty field keeps the stored value
        if not errors:
            candidate = {**current, **changes}
            try:
                new = Settings.from_env(environ=candidate)
                errors.update({k: m for k, m in new.problems()})
            except ValueError as e:
                errors["_"] = str(e)
        if errors:
            return _error(400, "nothing was saved", fields=errors)
        if changes:
            dotenv_edit.write(env_path, dotenv_edit.merge(text, changes))
            log.info("settings saved from the panel: %s", ", ".join(sorted(changes)))
        return JSONResponse({"ok": True, "changed": sorted(changes), "mtime": dotenv_edit.mtime(env_path)})

    # --- log and checks --------------------------------------------------------------------------------

    @api.get("/log")
    async def get_log(lines: int = 500, problems: bool = False) -> dict:
        found = await asyncio.to_thread(diagnostics.tail, log_file, max(1, min(lines, 5000)), problems)
        return {"file": str(log_file) if log_file else None, "lines": found}

    @api.post("/check")
    async def check() -> Response:
        if status.state == "loading":
            return _error(409, "the companion is still loading: wait until it is ready")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=f"http://127.0.0.1:{settings.port}") as client:
            results = await diagnostics.run_checks(client, settings.translate_model, settings.hear_model_id)
        app.state.last_checks = results
        return JSONResponse({"checks": results})

    @api.get("/report")
    async def get_report() -> PlainTextResponse:
        gpu = await asyncio.to_thread(diagnostics.gpu_info)
        lines = await asyncio.to_thread(diagnostics.tail, log_file, 200, False)
        text = diagnostics.report(status={**status.to_dict(), "hardware": settings.hardware}, gpu=gpu,
                                  env_path=env_path, checks=app.state.last_checks, log_lines=lines)
        return PlainTextResponse(text, headers={"Cache-Control": "no-store"})

    app.include_router(api)
