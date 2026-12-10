"""Writes companion/panel/static/icon.ico (shortcuts and the panel's favicon) from the tray's own drawing.

    python scripts/make-icon.py

Run it again only when companion/tray.py draw_icon changes; the .ico is committed so builds need no Pillow step.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from companion.tray import draw_icon  # noqa: E402

OUT = ROOT / "companion" / "panel" / "static" / "icon.ico"

if __name__ == "__main__":
    sizes = [16, 24, 32, 48, 64, 128, 256]
    draw_icon(256).save(OUT, format="ICO", sizes=[(s, s) for s in sizes])
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")
