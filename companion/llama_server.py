"""llama.cpp's `llama-server` as the companion's language model, in place of Ollama (LLM_ENGINE=llama-server).

The companion starts `llama-server` itself with one GGUF file (Qwen3.5 4B Q4_K_M: 2.7 GB) and stops it when it has
been idle, so its GPU memory is free for the conversation. It is a subclass of `Ollama`: the notes modes, the
turns with the cloned voice, the translation prompt and the empty live notes are all inherited; only how a chat
request is sent changes (OpenAI's /v1/chat/completions, with the notes JSON schema).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx

from .config import Settings
from .llm import INTERACTIVE_TIMEOUT, LLMError, Ollama
from .notes_schema import NOTES_SCHEMA, is_notes_format

log = logging.getLogger("companion.llama")

REAPER_EVERY = 10.0  # seconds between looks at whether the server has been idle long enough


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _error_text(r: httpx.Response) -> str:
    try:
        err = r.json().get("error")
        return str(err.get("message") if isinstance(err, dict) else err or r.text)
    except ValueError:
        return r.text


_jobs: list = []  # the Windows job objects; closing one (when this process ends, however it ends) kills its members


def kill_with_this_process(proc: subprocess.Popen) -> bool:
    """Make `proc` die when this process does, even if this one is killed or its window is closed, so a
    llama-server never stays behind holding 3 GB of GPU memory. Windows only; True when it was set up."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = k32.CreateJobObjectW(None, None)
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))  # 9 = extended limits
        ok = ok and k32.AssignProcessToJobObject(job, int(proc._handle))  # noqa: SLF001 - Popen's process handle
        if ok:
            _jobs.append(job)  # kept open for the life of this process
        return bool(ok)
    except Exception as e:  # noqa: BLE001 - a missing safety net must not stop the notes
        log.warning("could not tie llama-server to this process (%s); close it from Task Manager if it stays", e)
        return False


class LlamaServer(Ollama):
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        # Notes are sized to the context the server was started with, not to Ollama's.
        settings = replace(settings, notes_max_ctx=settings.llama_ctx)
        super().__init__(settings, client or httpx.AsyncClient(timeout=httpx.Timeout(120, connect=5)))
        self._external = client is not None  # a client given in: the server is somebody else's (tests)
        self._proc: subprocess.Popen | None = None
        self._start_lock = asyncio.Lock()
        self._inflight = 0
        self._last_used = time.monotonic()
        self._reaper: asyncio.Task | None = None

    # --- the process ------------------------------------------------------------------------------------

    def _command(self, port: int) -> list[str]:
        s = self.settings
        cmd = [s.llama_server_path, "-m", s.llama_model_path, "--host", "127.0.0.1", "--port", str(port),
               "-c", str(s.llama_ctx), "-ngl", str(s.llama_gpu_layers), "--parallel", "1",
               "--jinja", "--no-webui",
               # Qwen3.5 reasons before it answers unless told not to; that adds seconds to every reply.
               "--chat-template-kwargs", '{"enable_thinking":false}']
        if s.llama_threads > 0:
            cmd += ["-t", str(s.llama_threads)]
        return cmd

    async def _ensure_running(self) -> None:
        if self._external:
            return
        async with self._start_lock:
            if self._proc is not None and self._proc.poll() is None:
                return
            port = _free_port()
            started = time.perf_counter()
            log.info("starting llama-server (%s) on port %d…", Path(self.settings.llama_model_path).name, port)
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            try:
                self._proc = subprocess.Popen(self._command(port), stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL, creationflags=flags)
            except OSError as e:
                raise LLMError(502, f"cannot start llama-server ({self.settings.llama_server_path}): {e}") from e
            kill_with_this_process(self._proc)
            self.client.base_url = httpx.URL(f"http://127.0.0.1:{port}")
            deadline = time.monotonic() + self.settings.llama_startup_timeout
            while True:
                if self._proc.poll() is not None:
                    code = self._proc.returncode
                    self._proc = None
                    raise LLMError(502, f"llama-server stopped while starting (exit code {code}); check "
                                        "LLAMA_SERVER_PATH, LLAMA_MODEL_PATH and the free GPU memory")
                if time.monotonic() > deadline:
                    await self._stop()
                    raise LLMError(504, "llama-server did not become ready in time")
                with contextlib.suppress(httpx.HTTPError):
                    if (await self.client.get("/health", timeout=2)).status_code == 200:
                        break
                await asyncio.sleep(0.5)
            log.info("llama-server ready in %.1f s", time.perf_counter() - started)
            if self._reaper is None or self._reaper.done():
                self._reaper = asyncio.ensure_future(self._reap())

    async def _stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            await asyncio.to_thread(proc.wait, 20)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.info("llama-server stopped; its GPU memory is free again")

    async def _reap(self) -> None:
        """Stop the server once it has been idle for LLAMA_IDLE_SECONDS, so the voice has the whole GPU."""
        idle = self.settings.llama_idle_seconds
        if idle <= 0:
            return
        while self._proc is not None:
            await asyncio.sleep(REAPER_EVERY)
            if self._inflight == 0 and time.monotonic() - self._last_used > idle:
                async with self._start_lock:
                    if self._inflight == 0 and time.monotonic() - self._last_used > idle:
                        await self._stop()
                        return

    # --- what the companion asks of an LLM ----------------------------------------------------------------

    async def load(self) -> None:
        try:
            await self._ensure_running()
        except LLMError as e:
            log.warning("could not start llama-server yet (%s); the first request will try again", e.message)

    async def models(self) -> list[str]:
        # One model; Cicada's Model field is whatever you type there (TRANSLATE_MODEL), and every name gets it.
        return [self.settings.translate_model]

    async def close(self) -> None:
        if self._reaper is not None:
            self._reaper.cancel()
        await self._stop()
        await self.client.aclose()

    async def chat(self, model: str, messages: list[dict], *, max_tokens: int = 1024,
                   temperature: float = 0.2, json_mode: bool = False,
                   timeout: float = INTERACTIVE_TIMEOUT, num_ctx: int | None = None) -> dict:
        """One chat request; the answer is shaped like Ollama's /api/chat, which the parent class reads."""
        self._inflight += 1
        try:
            await self._ensure_running()
            body: dict[str, Any] = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                                    "stream": False}
            if json_mode:
                body["response_format"] = (
                    {"type": "json_schema", "json_schema": {"name": "notes", "strict": True, "schema": NOTES_SCHEMA}}
                    if is_notes_format(messages) else {"type": "json_object"})
            try:
                r = await self.client.post("/v1/chat/completions", json=body, timeout=httpx.Timeout(timeout, connect=5))
            except httpx.TimeoutException as e:
                raise LLMError(504, f"llama-server did not answer in time: {e}") from e
            except httpx.HTTPError as e:
                raise LLMError(502, f"cannot reach llama-server: {e}") from e
            if r.status_code != 200:
                raise LLMError(r.status_code, _error_text(r))
            data = r.json()
            choice = (data.get("choices") or [{}])[0]
            usage = data.get("usage") or {}
            return {"message": {"role": "assistant", "content": (choice.get("message") or {}).get("content") or ""},
                    "done_reason": "length" if choice.get("finish_reason") == "length" else "stop",
                    "prompt_eval_count": usage.get("prompt_tokens"), "eval_count": usage.get("completion_tokens")}
        finally:
            self._inflight -= 1
            self._last_used = time.monotonic()
