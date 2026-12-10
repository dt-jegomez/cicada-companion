"""Change values in .env while keeping everything else the user wrote: comments, blank lines, order, unknown lines.

A change replaces the value on the setting's line; a setting that is only a commented example (`# KEY=...`) gets a new
line just below it; a setting not in the file is appended. The previous file is kept as .env.bak and the new one is
written to a temporary file and moved into place, so a crash never leaves half a file.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

ACTIVE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
EXAMPLE = re.compile(r"^\s*#\s*([A-Z_][A-Z0-9_]*)\s*=")


def read_text(path: Path) -> str:
    """The file's text without a BOM (PowerShell 5.1 writes one), or "" when it does not exist."""
    try:
        return path.read_bytes().decode("utf-8-sig", errors="replace")
    except FileNotFoundError:
        return ""


def unquote(raw: str) -> str:
    """The value as the companion reads it (config.load_dotenv)."""
    return raw.strip().strip('"').strip("'")


def parse(text: str) -> dict[str, str]:
    """KEY -> value; the first line of a key wins, as when the companion reads the file."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        m = ACTIVE.match(line)
        if m and m.group(1) not in values:
            values[m.group(1)] = unquote(m.group(2))
    return values


def format_value(value: str) -> str:
    if value != value.strip() or "#" in value:
        return f'"{value}"'
    return value


def merge(text: str, changes: dict[str, str]) -> str:
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    for key, value in changes.items():
        line = f"{key}={format_value(value)}"
        active = next((i for i, l in enumerate(lines)
                       if not l.lstrip().startswith("#") and (m := ACTIVE.match(l)) and m.group(1) == key), None)
        if active is not None:
            lines[active] = line
            continue
        example = next((i for i, l in enumerate(lines) if (m := EXAMPLE.match(l)) and m.group(1) == key), None)
        if example is not None:
            lines.insert(example + 1, line)
        else:
            lines.append(line)
    return newline.join(lines) + newline


def write(path: Path, text: str, backup: bool = True) -> None:
    """Write `text` as UTF-8 without BOM, atomically, keeping the old file as <name>.bak."""
    if backup and path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def mtime(path: Path) -> str:
    """The file's version for the panel: a string, because nanoseconds do not fit in a JavaScript number."""
    try:
        return str(path.stat().st_mtime_ns)
    except FileNotFoundError:
        return "0"
