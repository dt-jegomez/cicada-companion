"""The panel's Registro tab: GPU, log tail, the checks of scripts/smoke-test.ps1, and the report to ask for help."""

from __future__ import annotations

import asyncio
import base64
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

from .. import __version__, audio
from .dotenv_edit import parse, read_text
from .settings_schema import is_secret

NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
CHECKS = ("models", "translate", "json", "hear")  # the steps of scripts/smoke-test.ps1, same names
WARNING_LINE = re.compile(r"\b(WARNING|ERROR|CRITICAL)\b|Traceback|Error:")
OMITTED = "[texto omitido]"


# --- GPU -------------------------------------------------------------------------------------------------

_gpu_cache: tuple[float, dict] | None = None


def gpu_info(run=subprocess.run) -> dict:
    """{found, name, driver, total_mb, used_mb} from nvidia-smi, cached 2 s; found=False without a driver."""
    global _gpu_cache
    now = time.monotonic()
    if _gpu_cache is not None and now - _gpu_cache[0] < 2 and run is subprocess.run:
        return _gpu_cache[1]
    info: dict = {"found": False}
    try:
        out = run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used",
                   "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                  creationflags=NO_WINDOW)
        if out.returncode == 0 and out.stdout.strip():
            name, driver, total, used = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")[:4]]
            info = {"found": True, "name": name, "driver": driver, "total_mb": int(float(total)),
                    "used_mb": int(float(used))}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    if run is subprocess.run:
        _gpu_cache = (now, info)
    return info


# --- log -------------------------------------------------------------------------------------------------

def tail(path: Path | None, lines: int = 500, only_problems: bool = False) -> list[str] | None:
    """The last `lines` lines of the log (None: there is no log file, the log is in a terminal)."""
    if path is None or not path.is_file():
        return None
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 512 * 1024))
        text = f.read().decode("utf-8", errors="replace")
    # tqdm redraws its bars with \r: keep only the last state of each line
    raw = text.replace("\r\n", "\n").split("\n")
    if raw and raw[-1] == "":
        raw.pop()
    out = [line.rsplit("\r", 1)[-1] for line in raw]
    if size > 512 * 1024:
        out = out[1:]  # the first line is probably cut
    if only_problems:
        out = [line for line in out if WARNING_LINE.search(line)]
    return out[-lines:]


# --- redaction -------------------------------------------------------------------------------------------

_USER_DIR = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+", re.IGNORECASE)


def redact(line: str, home: str | None = None) -> str:
    """Hide the user's folder, and the text heard in a meeting."""
    home = home or str(Path.home())
    for form in {home, home.replace("\\", "/")}:
        if form:
            line = re.sub(re.escape(form), "%USERPROFILE%", line, flags=re.IGNORECASE)
    line = _USER_DIR.sub("%USERPROFILE%", line)
    marker = line.find("companion: hear ")
    if marker >= 0:
        cut = line.find(": ", marker + len("companion: hear "))
        if cut >= 0 and not line[cut + 2:].startswith("nothing heard"):
            line = line[:cut + 2] + OMITTED
    return line


# --- the checks ------------------------------------------------------------------------------------------

def _silence_wav() -> str:
    return base64.b64encode(audio.wav_bytes(b"\x00\x00" * 8000, 16000)).decode()


async def run_checks(client: httpx.AsyncClient, model: str, hear_model: str) -> list[dict]:
    """The four steps of scripts/smoke-test.ps1 through Cicada's own endpoints; every step runs even if one fails."""
    async def chat(body: dict, timeout: float) -> tuple[int, str]:
        started = time.perf_counter()
        r = await asyncio.wait_for(client.post("/v1/chat/completions", json=body), timeout)
        ms = int((time.perf_counter() - started) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        return ms, str(r.json()["choices"][0]["message"]["content"])

    async def models() -> str:
        r = await asyncio.wait_for(client.get("/v1/models"), 10)
        data = r.json()["data"]
        hear = [m["id"] for m in data if "audio" in m.get("input_modalities", [])]
        if model not in [m["id"] for m in data]:
            raise RuntimeError(f"{model} is not in Ollama. Run: ollama pull {model}")
        if hear_model not in hear:
            raise RuntimeError(f"{hear_model} is not listed as able to hear")
        return f"{len(data)} models, hearing: {', '.join(hear)}"

    async def translate() -> str:
        ms, content = await chat({"model": model, "stream": False, "max_tokens": 120, "messages": [
            {"role": "system", "content": "Translate the text into Simplified Chinese. Reply with the translation "
                                          "only.\n\nWe will ship the new version on Friday after the design review."},
            {"role": "user", "content": "Translate."}]}, 30)
        if "<think>" in content:
            raise RuntimeError(f"the model is thinking first ({ms} ms)")
        return f"{ms} ms"

    async def json_reply() -> str:
        ms, content = await chat({"model": model, "stream": False, "max_tokens": 20,
                                  "response_format": {"type": "json_object"}, "messages": [
                                      {"role": "system", "content": 'Reply with the JSON object {"ok": true}.'},
                                      {"role": "user", "content": "Reply."}]}, 30)
        import json
        json.loads(content)
        return f"{ms} ms: {content}"

    async def hear() -> str:
        ms, content = await chat({"model": hear_model, "stream": False, "max_tokens": 10, "messages": [
            {"role": "system", "content": "Transcribe the audio."},
            {"role": "user", "content": [
                {"type": "input_audio", "input_audio": {"data": _silence_wav(), "format": "wav"}},
                {"type": "text", "text": "Reply with what is said, or NONE."}]}]}, 20)
        return f"{ms} ms: {content}"

    results = []
    for name, step in zip(CHECKS, (models, translate, json_reply, hear)):
        started = time.perf_counter()
        try:
            detail, ok = await step(), True
        except asyncio.TimeoutError:
            detail, ok = "no answer in time", False
        except Exception as e:  # noqa: BLE001 - report every step
            detail, ok = str(e) or type(e).__name__, False
        results.append({"name": name, "ok": ok, "detail": detail,
                        "ms": int((time.perf_counter() - started) * 1000)})
    return results


# --- the report ------------------------------------------------------------------------------------------

def report(*, status: dict, gpu: dict, env_path: Path, checks: list[dict] | None, log_lines: list[str] | None,
           home: str | None = None) -> str:
    """Plain text to paste when asking for help. No secrets, no user folder, no meeting text, no glossary."""
    out = [f"Cicada Companion {__version__}", f"Windows: {platform.platform()}",
           f"Python: {platform.python_version()}"]
    if gpu.get("found"):
        out.append(f"GPU: {gpu['name']} (driver {gpu['driver']}), VRAM {gpu['used_mb']} / {gpu['total_mb']} MB")
    else:
        out.append("GPU: no NVIDIA GPU or driver found")
    if status.get("hardware"):
        out.append(f"Runs on: {status['hardware']}")
    out += ["", f"State: {status['state']} ({status['level']})"]
    for name, c in status["components"].items():
        line = f"  {name}: {c['state']}"
        if c.get("model"):
            line += f" | {c['model']}"
        if c.get("device"):
            line += f" | {c['device']}"
        if c.get("error"):
            line += f" | error: {c['error']}"
        out.append(line)
    out += ["", "Settings (.env):"]
    values = parse(read_text(env_path))
    out += [f"  {k}={'***' if is_secret(k) else v}" for k, v in values.items()] or ["  (no .env: defaults)"]
    out += ["", "Checks:"]
    if checks:
        out += [f"  {'ok  ' if c['ok'] else 'FAIL'} {c['name']:<10} {c['detail']}" for c in checks]
    else:
        out.append("  (not run)")
    out += ["", "Last log lines:"]
    out += log_lines if log_lines is not None else ["  (no log file: the companion runs in a terminal)"]
    secrets = [v for k, v in values.items() if is_secret(k) and len(v) >= 4]
    text = "\n".join(redact(line, home) for line in out)
    for secret in secrets:
        text = text.replace(secret, "***")
    return text + "\n"
