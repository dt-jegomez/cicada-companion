"""What the companion has loaded, for /health, the panel and the tray icon.

    state     starting -> loading -> ready     (starting: created, models not asked for yet)
    level     green: ready, every model that was asked for loaded
              yellow: loading, or ready while a model with a fallback failed (voice, OPUS-MT, notes LLM)
              red: Cicada cannot use the companion (Whisper failed)
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass

# How the tray (companion/tray.py) and the server it starts talk to each other.
RESTART_EXIT_CODE = 3  # the server exits with this to be started again (the panel's Reiniciar)
TOKEN_ENV = "COMPANION_PANEL_TOKEN"  # the tray hands the server the panel token, so Salir can ask it to stop

COMPONENTS = ("whisper", "voice", "opus_mt", "llm")
ESSENTIAL = ("whisper",)  # without it Cicada cannot listen: the icon goes red


@dataclass
class Component:
    state: str = "off"  # off, pending (loads when first used), loading, ready, failed
    model: str | None = None
    device: str | None = None
    seconds: float | None = None
    error: str | None = None
    detail: str | None = None  # e.g. llama-server: running / idle


class Status:
    def __init__(self, state: str = "starting"):
        self.state = state
        self.components: dict[str, Component] = {name: Component() for name in COMPONENTS}

    def set(self, name: str, **fields) -> Component:
        part = self.components[name]
        for key, value in fields.items():
            setattr(part, key, value)
        return part

    def level(self) -> tuple[str, str | None, str | None]:
        """(green|yellow|red, problem key, failed component). The problem key is a panel/tray string id."""
        failed = [n for n, c in self.components.items() if c.state == "failed"]
        for name in failed:
            if name in ESSENTIAL:
                return "red", "problem_failed", name
        if self.state != "ready":
            return "yellow", "problem_loading", None
        if failed:
            return "yellow", "problem_failed", failed[0]
        return "green", None, None

    def to_dict(self) -> dict:
        level, problem, component = self.level()
        return {"state": self.state, "level": level, "problem": problem, "problem_component": component,
                "components": {n: asdict(c) for n, c in self.components.items()}}


class Timer:
    def __init__(self):
        self.started = time.perf_counter()

    def seconds(self) -> float:
        return round(time.perf_counter() - self.started, 1)
