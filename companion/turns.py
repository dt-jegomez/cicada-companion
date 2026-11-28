"""The interpreting voice and the meeting notes take turns on the GPU.

On an 8 GB card, Whisper, the Ollama model and Chatterbox fit together, but not while Ollama reads a notes prompt
(~2000 tokens) at the same time as the voice speaks: Windows then pages GPU memory and both stall (measured: the
voice stopped at its 32nd token and Ollama gave the notes up after 110 s). Each one alone is fine. So:

* a notes update waits while you are being voiced, and for a few quiet seconds after, so it does not start
  between two pieces of the same sentence;
* when you speak during a notes update, the update is cancelled (closing the request stops Ollama at once) and
  started again once you are quiet. Cicada never sees it, it only gets the notes a little later;
* near the end of Cicada's 90 s notes timeout the update is no longer cancelled; the voice waits for it instead.

Translations and Whisper are not affected.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable, TypeVar

log = logging.getLogger("companion.turns")

T = TypeVar("T")


class GpuTurns:
    def __init__(self, quiet: float = 8.0, max_wait: float = 45.0, clock: Callable[[], float] = time.monotonic):
        self.quiet = quiet
        self.max_wait = max_wait  # longest a notes update waits for its turn
        self._clock = clock
        self._cond = threading.Condition()
        self._voicing = 0
        self._notes = False
        self._quiet_until = 0.0
        self._interrupt: Callable[[], None] | None = None  # set while a cancellable notes update runs

    def voice(self, fn: Callable[..., T], *args) -> T:
        """Run one piece of speech (blocking; call it from a worker thread)."""
        started = self._clock()
        with self._cond:
            while self._notes:
                if self._interrupt:  # checked on every wake-up, not only once
                    self._interrupt()
                    self._interrupt = None
                self._cond.wait()
            self._voicing += 1
        waited = self._clock() - started
        if waited > 0.5:
            log.info("voice waited %.1f s for a notes update to finish", waited)
        try:
            return fn(*args)
        finally:
            with self._cond:
                self._voicing -= 1
                self._quiet_until = self._clock() + self.quiet
                self._cond.notify_all()

    def _take_notes_turn(self, max_wait: float, interrupt: Callable[[], None] | None) -> float:
        started = self._clock()
        with self._cond:
            while self._voicing or self._clock() < self._quiet_until:
                left = max_wait - (self._clock() - started)
                if left <= 0:
                    break
                self._cond.wait(timeout=min(left, max(0.05, self._quiet_until - self._clock())))
            # Both under the same lock: a voice arriving now must find the notes already interruptible.
            self._notes = True
            self._interrupt = interrupt
            self._cond.notify_all()
        return self._clock() - started

    def _end_notes_turn(self) -> None:
        with self._cond:
            self._notes = False
            self._interrupt = None
            self._cond.notify_all()

    @asynccontextmanager
    async def notes(self, cancellable: bool = True, max_wait: float | None = None) -> AsyncIterator[asyncio.Event]:
        """Hold the GPU for one notes request, after waiting at most `max_wait` for the voice. The event is set
        when the voice needs the GPU back: cancel the request and ask again."""
        interrupted = asyncio.Event()
        loop = asyncio.get_running_loop()
        interrupt = (lambda: loop.call_soon_threadsafe(interrupted.set)) if cancellable else None
        waited = await asyncio.to_thread(self._take_notes_turn, self.max_wait if max_wait is None else max_wait,
                                         interrupt)
        if waited > 0.5:
            log.info("notes waited %.1f s for the interpreting voice", waited)
        try:
            yield interrupted
        finally:
            self._end_notes_turn()
