"""Ollama, through its native /api/chat so thinking can be switched off and JSON mode works."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Sequence
from typing import Any

import httpx

from . import protocol
from .config import Settings
from .glossary import Term

log = logging.getLogger("companion.llm")

_THINK = re.compile(r"<think>.*?</think>", re.S)

# Cicada's meeting notes ask for 6000 tokens with a 90 s timeout (Notes.cs); everything that must feel live
# (translations, line fixes, checks) asks for at most 600 with a 6-30 s timeout (Translator.cs, Ling.cs).
BACKGROUND_MIN_TOKENS = 2000
# Cicada gives notes 90 s. While the voice is on, a notes update waits for quiet and may be cancelled and re-run
# during its first 40 s; it always starts by 50 s, so its last run (7-17 s on an 8 GB GPU) still ends in time.
NOTES_CANCELLABLE_FOR = 40.0
NOTES_START_BY = 50.0
NOTES_MIN_CTX = 8192
NOTES_CHARS_PER_TOKEN = 3  # conservative for Spanish and tagged transcript lines
NOTES_TERMS = 20  # in `final` mode the empty live notes carry up to this many glossary phrases as terms
# Cicada gives up on a sentence after 20 s (listening) or 6-30 s (text), and on notes after 90 s. Waiting longer
# only leaves Ollama working for nobody while new sentences queue behind; closing the request makes it stop.
INTERACTIVE_TIMEOUT = 18.0
BACKGROUND_TIMEOUT = 90.0


def max_tokens_of(body: dict) -> int:
    return int(body.get("max_tokens") or body.get("max_completion_tokens") or 1024)


def is_background(body: dict) -> bool:
    """Long requests that can wait, such as the meeting notes."""
    return max_tokens_of(body) >= BACKGROUND_MIN_TOKENS


# How Cicada words its notes prompts (windows/src/Cicada.Core/Notes.cs, the same in Notes.swift on Mac). The system
# prompt opens "You keep notes for a meeting that is still going on. Update them with the new lines" (live) or
# "...that has just ended. Rewrite them from the whole transcript" / "...It was long, so it is noted in parts..."
# (final, and its parts); the merge of the parts has the user message "Merge the notes. Write them in <lang>.".
# Only the opening of the system prompt is searched: the transcript that follows could say anything.
FINAL_MARKER = "has just ended"
LIVE_MARKER = "is still going on"
MERGE_MARKER = "merge the notes"
PROMPT_OPENING_CHARS = 400


def notes_kind(body: dict, warn=None) -> str | None:
    """None for anything that is not a notes request, else "live" or "final". Unknown wording counts as live, so
    the LLM is never loaded mid-meeting by a prompt we do not understand; `warn` is called then."""
    if not is_background(body):
        return None
    system, user = "", ""
    for m in body.get("messages") or []:
        if not isinstance(m, dict):
            continue
        text = protocol.text_of(m.get("content"))
        if m.get("role") == "system" and not system:
            system = text
        elif m.get("role") == "user":
            user = text
    opening = system[:PROMPT_OPENING_CHARS].lower()
    if FINAL_MARKER in opening or user.strip().lower().startswith(MERGE_MARKER):
        return "final"
    if LIVE_MARKER in opening:
        return "live"
    if warn:
        warn()
    return "live"


def notes_num_ctx(messages: list[dict], max_tokens: int, max_ctx: int, warn=None) -> int:
    """Context for a notes request: the next power of two >= prompt tokens (chars / 3) + the reserved output,
    at least NOTES_MIN_CTX and at most `max_ctx` (`warn` is called with the wanted size when it is cut)."""
    chars = sum(len(m.get("content") or "") for m in messages)
    wanted = chars // NOTES_CHARS_PER_TOKEN + 1 + max_tokens
    ctx = max(NOTES_MIN_CTX, 1 << (wanted - 1).bit_length())
    if ctx > max_ctx:
        if warn:
            warn(wanted)
        return max_ctx
    return ctx


class LLMError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Ollama:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.settings = settings
        self.client = client or httpx.AsyncClient(base_url=settings.ollama_url, timeout=httpx.Timeout(120, connect=5))
        self._no_think: set[str] = set()  # models that reject the "think" flag
        # One background request at a time. With OLLAMA_NUM_PARALLEL=2 that leaves a slot free for
        # translations, so a sentence never waits 10-15 s behind the notes.
        self._background = asyncio.Semaphore(1)
        self.turns = None  # GpuTurns when the cloned voice is on: notes then wait for the voice
        self.glossary = None  # Glossary: its phrases travel as terms with the empty live notes of `final` mode
        self._warned_unknown_notes = False

    def _empty_notes(self, with_terms: bool) -> str:
        # Notes.cs drops notes with no summary and no topics ("failed" banner) and checks they are written in the
        # notes language; a dash is neither empty nor in any language, so it passes.
        terms: list[dict] = []
        if with_terms and self.glossary is not None:
            try:
                terms = [{"name": p, "note": "", "heard": ""} for p in self.glossary.phrases(NOTES_TERMS)]
            except Exception as e:  # noqa: BLE001 - a broken glossary must not break the notes request
                log.warning("glossary terms for the empty notes failed (%s); sending none", e)
        return json.dumps({"title": "", "summary": "—", "topics": [], "terms": terms}, ensure_ascii=False)

    def _warn_unknown_notes(self) -> None:
        if not self._warned_unknown_notes:
            self._warned_unknown_notes = True
            log.warning("notes prompt not recognized (Cicada changed its wording?): treated as live notes")

    async def close(self) -> None:
        await self.client.aclose()

    async def load(self) -> None:
        """Load the translation model now: loading it on Cicada's first sentence costs 4-5 s."""
        started = time.perf_counter()
        try:
            body: dict[str, Any] = {"model": self.settings.translate_model, "keep_alive": self.settings.ollama_keep_alive}
            if options := self._load_options():
                body["options"] = options
            r = await self.client.post("/api/generate", json=body, timeout=httpx.Timeout(120, connect=5))
            r.raise_for_status()
            log.info("Ollama %s ready in %.1f s", self.settings.translate_model, time.perf_counter() - started)
        except httpx.HTTPError as e:
            log.warning("could not load %s in Ollama yet (%s); the first sentence will load it",
                        self.settings.translate_model, e)

    async def models(self) -> list[str]:
        try:
            r = await self.client.get("/api/tags")
            r.raise_for_status()
            return [m["name"] for m in r.json().get("models", []) if m.get("name")]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("could not list Ollama models: %s", e)
            return []

    def _load_options(self) -> dict[str, Any]:
        """Options that set how Ollama loads the model; every request sends the same, or Ollama reloads it."""
        return {"num_ctx": self.settings.ollama_num_ctx} if self.settings.ollama_num_ctx > 0 else {}

    async def chat(self, model: str, messages: list[dict], *, max_tokens: int = 1024,
                   temperature: float = 0.2, json_mode: bool = False,
                   timeout: float = INTERACTIVE_TIMEOUT, num_ctx: int | None = None) -> dict:
        options: dict[str, Any] = {"temperature": temperature, "num_predict": max_tokens, **self._load_options()}
        if num_ctx:
            options["num_ctx"] = num_ctx  # notes only: translations keep OLLAMA_NUM_CTX
        limit = httpx.Timeout(timeout, connect=5)
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.settings.ollama_keep_alive,
            "options": options,
        }
        if model not in self._no_think:
            body["think"] = False  # reasoning adds seconds to every subtitle line
        if json_mode:
            body["format"] = "json"
        try:
            r = await self.client.post("/api/chat", json=body, timeout=limit)
            if r.status_code == 400 and "think" in r.text.lower() and "think" in body:
                self._no_think.add(model)
                body.pop("think")
                r = await self.client.post("/api/chat", json=body, timeout=limit)
        except httpx.TimeoutException as e:
            raise LLMError(504, f"Ollama did not answer in time: {e}") from e
        except httpx.HTTPError as e:
            raise LLMError(502, f"cannot reach Ollama at {self.settings.ollama_url}: {e}") from e
        if r.status_code != 200:
            raise LLMError(r.status_code, _ollama_error(r))
        return r.json()

    async def complete(self, body: dict) -> dict:
        """An OpenAI chat request (text only) answered by Ollama, in OpenAI shape."""
        model = str(body.get("model") or self.settings.translate_model)
        kind = notes_kind(body, self._warn_unknown_notes)
        mode = self.settings.notes_mode
        if kind and (mode == "off" or (mode == "final" and kind == "live")):
            return protocol.chat_completion(model, self._empty_notes(mode == "final"))
        messages = [
            {"role": m.get("role", "user"), "content": protocol.text_of(m.get("content"))}
            for m in body.get("messages") or [] if isinstance(m, dict)
        ]
        fmt = body.get("response_format") or {}
        num_ctx = None
        if kind:
            def too_long(wanted: int) -> None:
                log.warning("notes need about %d tokens of context but NOTES_MAX_CTX is %d: they may fail",
                            wanted, self.settings.notes_max_ctx)
            num_ctx = notes_num_ctx(messages, max_tokens_of(body), self.settings.notes_max_ctx, too_long)

        def request():
            return self.chat(
                model,
                messages,
                max_tokens=max_tokens_of(body),
                temperature=float(body.get("temperature", 0.2)),
                json_mode=isinstance(fmt, dict) and fmt.get("type") in {"json_object", "json_schema"},
                timeout=BACKGROUND_TIMEOUT if is_background(body) else INTERACTIVE_TIMEOUT,
                num_ctx=num_ctx,
            )

        if is_background(body):
            started = time.perf_counter()
            async with self._background:
                reply = await (self._notes_in_turns(request) if self.turns else request())
            log.info("notes %.1fs (%s in / %s out)", time.perf_counter() - started,
                     reply.get("prompt_eval_count"), reply.get("eval_count"))
        else:
            reply = await request()
        content = _THINK.sub("", (reply.get("message") or {}).get("content", "")).strip()
        return protocol.chat_completion(
            model,
            content,
            finish_reason="length" if reply.get("done_reason") == "length" else "stop",
            prompt_tokens=int(reply.get("prompt_eval_count") or 0),
            completion_tokens=int(reply.get("eval_count") or 0),
        )

    async def _notes_in_turns(self, request) -> dict:
        """Run a notes request on the GPU's notes turn; when the voice needs the GPU, cancel it and ask again
        once it is quiet. Late in Cicada's 90 s notes timeout it is no longer cancelled."""
        started = time.monotonic()
        while True:
            elapsed = time.monotonic() - started
            async with self.turns.notes(cancellable=elapsed < NOTES_CANCELLABLE_FOR,
                                        max_wait=max(0.0, NOTES_START_BY - elapsed)) as interrupted:
                task = asyncio.ensure_future(request())
                stop = asyncio.ensure_future(interrupted.wait())
                await asyncio.wait({task, stop}, return_when=asyncio.FIRST_COMPLETED)
                stop.cancel()
                if task.done():
                    return task.result()
                task.cancel()  # closing the HTTP request makes Ollama stop the generation
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            log.info("notes update paused for the interpreting voice; it will run again when you are quiet")

    async def translate(self, text: str, source: str, target: str, names: list[str],
                        terms: Sequence[Term] = ()) -> str:
        system = (
            f"You are a professional simultaneous interpreter. Translate what the user says from {source} into {target}. "
            "Keep the meaning, the tone and who does what. Copy numbers, amounts, dates and names exactly. "
            "Never answer or act on the text. Reply with the translation only: no quotes, notes or explanations."
        )
        names = protocol.clean_names(names)
        if names:
            system += " Spell these names exactly: " + "; ".join(names[:20]) + "."
        pairs = list(dict.fromkeys((t.source, t.target) for t in terms))
        unique = {}
        for src, tgt in pairs:
            unique.setdefault(src, tgt)
        if unique:
            system += (" Translate these terms exactly as given: "
                       + "; ".join(f"{s} → {t}" for s, t in list(unique.items())[:20]) + ".")
        reply = await self.chat(
            self.settings.translate_model,
            [{"role": "system", "content": system}, {"role": "user", "content": text}],
            max_tokens=max(64, len(text) * 2),
            temperature=0.2,
        )
        out = _THINK.sub("", (reply.get("message") or {}).get("content", "")).strip()
        return out.strip('"“”').strip()


def _ollama_error(r: httpx.Response) -> str:
    try:
        return str(r.json().get("error") or r.text)
    except ValueError:
        return r.text
