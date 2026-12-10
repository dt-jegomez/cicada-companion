"""The companion without a console: an icon in the notification area that runs the server as a hidden child.

    .venv\\Scripts\\pythonw.exe -m companion.tray        (what the Start-menu shortcut runs)

The icon is green when the server is ready, yellow while it loads or when a model with a fallback failed, and red
when Cicada cannot use it (the server stopped, the port is taken, a setting is invalid, Whisper failed). The server's
output goes to logs\\companion.log. When the server exits with RESTART_EXIT_CODE (the panel's Reiniciar) it is started
again with the current .env. Only one tray runs per Windows user: a second start opens the panel and exits.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from .config import Settings
from .panel.dotenv_edit import parse, read_text
from .status import RESTART_EXIT_CODE, TOKEN_ENV

log = logging.getLogger("companion.tray")

MUTEX_NAME = "CicadaCompanionTray"  # also installer\cicada-companion.iss AppMutex
LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR / "companion.log"
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_KEEP = 3
I18N = Path(__file__).parent / "panel" / "static" / "i18n"
COLORS = {"green": "#2e9e44", "yellow": "#e0a800", "red": "#d13438"}
PORT_IN_USE = re.compile(r"10048|address already in use|error while attempting to bind", re.IGNORECASE)
COMPONENT_NAMES = {"whisper": "Whisper", "voice": "voz/voice", "opus_mt": "OPUS-MT", "llm": "LLM"}
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


# --- pieces that tests can drive -----------------------------------------------------------------------

def rotate(path: Path, max_bytes: int = LOG_MAX_BYTES, keep: int = LOG_KEEP) -> None:
    """companion.log -> .1 -> .2 -> .3 (the oldest is deleted) when it is larger than max_bytes."""
    try:
        if path.stat().st_size <= max_bytes:
            return
    except FileNotFoundError:
        return
    oldest = path.with_name(f"{path.name}.{keep}")
    oldest.unlink(missing_ok=True)
    for n in range(keep - 1, 0, -1):
        older = path.with_name(f"{path.name}.{n}")
        if older.exists():
            older.replace(path.with_name(f"{path.name}.{n + 1}"))
    path.replace(path.with_name(f"{path.name}.1"))


def log_tail(path: Path, size: int = 8192) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - size))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


@dataclass
class Look:
    level: str  # green, yellow, red
    key: str  # i18n key of the tooltip
    vars: dict


def look_from(health: dict | None, alive: bool, exit_code: int | None, tail: str, port: int) -> Look:
    """What the icon shows, from /health (None: no answer), whether the server process runs, and how it ended."""
    if not alive:
        if PORT_IN_USE.search(tail):
            return Look("red", "tray_port", {"port": port})
        return Look("red", "tray_stopped", {})
    if health is None or health.get("state") in (None, "starting", "loading"):
        level = health.get("level") if health else None
        if level == "red":
            return Look("red", "tray_failed", {"component": COMPONENT_NAMES.get(health.get("problem_component"), "?")})
        return Look("yellow", "tray_loading", {})
    level = health.get("level", "green")
    if level == "green":
        return Look("green", "tray_green", {})
    component = COMPONENT_NAMES.get(health.get("problem_component"), "?")
    return Look(level, "tray_failed", {"component": component})


def strings_for(lang: str) -> dict:
    try:
        return json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads((I18N / "en.json").read_text(encoding="utf-8"))


def windows_language() -> str:
    if sys.platform != "win32":
        return "en"
    import ctypes

    lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return "es" if lang_id & 0x3FF == 0x0A else "en"


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("0.0.0.0" if host == "0.0.0.0" else "127.0.0.1", port))
        except OSError:
            return False
    return True


# --- single instance -----------------------------------------------------------------------------------

class SingleInstance:
    """A named Windows mutex. `first` is False when another tray already holds it."""

    def __init__(self, name: str = MUTEX_NAME):
        self.handle = None
        self.first = True
        if sys.platform != "win32":
            return
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        self.handle = kernel32.CreateMutexW(None, False, name)
        self.first = kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS

    def release(self) -> None:
        if self.handle:
            import ctypes

            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.handle))
            self.handle = None


# --- the supervisor ------------------------------------------------------------------------------------

class Supervisor:
    """Starts the server, restarts it on request, watches /health, and tells `on_look` what to show."""

    def __init__(self, home: Path, on_look: Callable[[Look], None], *, popen=subprocess.Popen,
                 get_health: Callable[[int], dict | None] | None = None, settings: Settings | None = None):
        self.home = home
        self.on_look = on_look
        self.popen = popen
        self.get_health = get_health or self._health
        self.settings = settings
        self.token = secrets.token_urlsafe(32)
        self.proc = None
        self.quitting = threading.Event()
        self.look: Look | None = None

    @property
    def port(self) -> int:
        return self.settings.port if self.settings else 8765

    def _show(self, look: Look) -> None:
        if look != self.look:
            self.look = look
            self.on_look(look)

    @staticmethod
    def _health(port: int) -> dict | None:
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=2)
            return r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    def _read_settings(self) -> Settings | None:
        """The .env as the server will read it; None (and red) when it is invalid."""
        environ = {**parse(read_text(self.home / ".env")), **os.environ}  # real variables win, as in the server
        try:
            settings = Settings.from_env(environ=environ)
        except ValueError:
            return None
        return None if settings.problems() else settings

    def python(self) -> str:
        exe = Path(sys.executable)
        console = exe.with_name("python.exe")
        return str(console if exe.name.lower() == "pythonw.exe" and console.exists() else exe)

    def start_child(self) -> bool:
        """Start the server; False (and red) when it cannot start at all."""
        settings = self._read_settings()
        if settings is None:
            self._show(Look("red", "tray_settings", {}))
            return False
        self.settings = settings
        if not port_free(settings.host, settings.port):
            self._show(Look("red", "tray_port", {"port": settings.port}))
            return False
        log_path = self.home / LOG_FILE
        log_path.parent.mkdir(parents=True, exist_ok=True)
        rotate(log_path)
        env = {**os.environ, TOKEN_ENV: self.token, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        out = open(log_path, "ab")  # noqa: SIM115 - the child writes to it; we close our copy below
        try:
            self.proc = self.popen([self.python(), "-m", "companion", "--supervised"], cwd=str(self.home),
                                   stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                   creationflags=NO_WINDOW)
        finally:
            out.close()
        try:
            from .llama_server import kill_with_this_process
            kill_with_this_process(self.proc)  # if the tray dies, the server (and its GPU memory) goes too
        except Exception:  # noqa: BLE001 - fakes in tests, or no job objects
            pass
        self._show(Look("yellow", "tray_loading", {}))
        return True

    def step(self) -> float:
        """One look at the server; returns how long to wait before the next one."""
        if self.proc is None:
            return 5.0
        code = self.proc.poll()
        if code is not None:
            self.proc = None
            if self.quitting.is_set():
                return 0.0
            if code == RESTART_EXIT_CODE:
                log.info("restarting the server")
                self.start_child()
                return 1.0
            tail = log_tail(self.home / LOG_FILE)
            self._show(look_from(None, False, code, tail, self.port))
            return 5.0
        health = self.get_health(self.port)
        look = look_from(health, True, None, "", self.port)
        self._show(look)
        return 5.0 if health and health.get("state") == "ready" else 1.0

    def run(self) -> None:
        if not self.start_child():
            return
        while not self.quitting.is_set():
            self.quitting.wait(self.step())

    def stop(self, wait: float = 10.0) -> None:
        """Ask the server to stop (it stops llama-server too), then make sure it is gone."""
        self.quitting.set()
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        try:
            httpx.post(f"http://127.0.0.1:{self.port}/panel/api/shutdown", timeout=3,
                       headers={"X-Companion-Token": self.token, "Host": f"127.0.0.1:{self.port}"})
        except httpx.HTTPError:
            pass
        try:
            proc.wait(wait)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


# --- icons and the tray --------------------------------------------------------------------------------

def draw_icon(size: int = 64, dot: str | None = None):
    """The companion's glyph (a speech bubble with sound waves); with `dot`, a status dot in that colour."""
    from PIL import Image, ImageDraw

    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = s * 0.06
    d.rounded_rectangle((pad, pad, s - pad, s * 0.78), radius=s * 0.18, fill="#2b5fd9")
    d.polygon([(s * 0.26, s * 0.74), (s * 0.26, s * 0.94), (s * 0.46, s * 0.74)], fill="#2b5fd9")
    cx, cy = s * 0.30, s * 0.42
    d.ellipse((cx - s * 0.07, cy - s * 0.07, cx + s * 0.07, cy + s * 0.07), fill="white")
    width = int(s * 0.055)
    for r in (0.17, 0.29):
        box = (cx - s * r, cy - s * r, cx + s * r, cy + s * r)
        d.arc(box, start=-50, end=50, fill="white", width=width)
    if dot:
        r = s * 0.2
        x, y = s - r - s * 0.02, s - r - s * 0.02
        d.ellipse((x - r - s * 0.04, y - r - s * 0.04, x + r + s * 0.04, y + r + s * 0.04), fill="white")
        d.ellipse((x - r, y - r, x + r, y + r), fill=COLORS[dot])
    return img.resize((size, size), Image.LANCZOS)


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - Explorer / the default .log viewer
    else:
        webbrowser.open(path.as_uri())


def main() -> None:
    home = Path.cwd()
    instance = SingleInstance()
    if not instance.first:
        try:
            port = Settings.from_env(environ={**parse(read_text(home / ".env")), **os.environ}).port
        except ValueError:
            port = 8765
        webbrowser.open(f"http://127.0.0.1:{port}/")
        return

    import pystray

    strings = strings_for(windows_language())
    images = {level: draw_icon(64, level) for level in COLORS}
    voices = home / "voices"

    icon = pystray.Icon("cicada-companion", images["yellow"], strings["tray_loading"])

    def show(look: Look) -> None:
        icon.icon = images[look.level]
        text = strings.get(look.key, look.key)
        for k, v in look.vars.items():
            text = text.replace("{" + k + "}", str(v))
        icon.title = text[:127]  # Windows cuts tooltips at 127 characters

    supervisor = Supervisor(home, show)

    def open_panel(*_):
        webbrowser.open(f"http://127.0.0.1:{supervisor.port}/")

    def open_voices(*_):
        try:
            settings_voices = supervisor.settings.voices_dir if supervisor.settings else voices
            folder = settings_voices if settings_voices.is_absolute() else home / settings_voices
            folder.mkdir(parents=True, exist_ok=True)
            open_path(folder)
        except OSError:
            pass

    def open_log(*_):
        path = home / LOG_FILE
        if path.exists():
            open_path(path)

    def quit_all(*_):
        icon.title = strings["tray_quit"] + "…"
        supervisor.stop()
        icon.stop()

    icon.menu = pystray.Menu(
        pystray.MenuItem(strings["tray_open_panel"], open_panel, default=True),
        pystray.MenuItem(strings["tray_voices"], open_voices),
        pystray.MenuItem(strings["tray_log"], open_log),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(strings["tray_quit"], quit_all),
    )

    def setup(ic) -> None:
        ic.visible = True
        threading.Thread(target=supervisor.run, name="supervisor", daemon=True).start()

    try:
        icon.run(setup=setup)
    finally:
        supervisor.stop()
        instance.release()


if __name__ == "__main__":
    main()
