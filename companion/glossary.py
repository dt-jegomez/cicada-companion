"""User glossary: fixed translations for terms and phrases, read from a plain text file.

    [es-en]
    tercer trimestre = third quarter

The file is re-read when it changes (checked on every use), so entries can be added during a meeting. Engines never
touch the file: the server calls `match` and hands the resulting terms to the engine.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from . import languages
from .translation import fold

log = logging.getLogger("companion.glossary")


@dataclass(frozen=True)
class Term:
    start: int  # span in the original text
    end: int
    source: str  # the glossary's source phrase
    target: str


def _fold_mapped(text: str) -> tuple[str, list[int]]:
    """Case- and accent-insensitive form of `text`, plus for every folded character the index it came from, so a
    match found in the folded text maps back to a span of the original (also when casefold changes the length)."""
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        piece = fold(ch).casefold()
        out.append(piece)
        index.extend([i] * len(piece))
    return "".join(out), index


def _key(phrase: str) -> str:
    return " ".join(_fold_mapped(phrase)[0].split())


class _Direction:
    """The entries of one direction, with their compiled regex."""

    def __init__(self, entries: dict[str, tuple[str, str]]):
        self.entries = entries  # folded phrase -> (source as written, target)
        phrases = sorted(entries, key=len, reverse=True)  # longest first, so it wins at the same start
        self.regex = None
        if phrases:
            body = "|".join(r"\s+".join(re.escape(w) for w in p.split(" ")) for p in phrases)
            self.regex = re.compile(rf"(?<!\w)(?:{body})(?!\w)")

    def match(self, text: str) -> list[Term]:
        if self.regex is None:
            return []
        folded, index = _fold_mapped(text)
        terms = []
        for m in self.regex.finditer(folded):
            source, target = self.entries[" ".join(m.group(0).split())]
            start, end = index[m.start()], index[m.end() - 1] + 1
            while end < len(text) and fold(text[end]) == "":  # a combining mark belongs to the letter before it
                end += 1
            terms.append(Term(start, end, source, target))
        return terms


class Glossary:
    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path and str(path).strip() else None
        self._lock = threading.Lock()
        self._signature: tuple[int, int] | None = None
        self._directions: dict[str, _Direction] = {}
        self._skipped: list[int] = []  # line numbers
        self._refresh()

    # -- loading --------------------------------------------------------------------------------

    def _stat(self) -> tuple[int, int] | None:
        if self.path is None:
            return None
        try:
            st = os.stat(self.path)
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def _refresh(self) -> dict[str, _Direction]:
        """Reload if the file changed, and return the current entries."""
        with self._lock:
            signature = self._stat()
            if signature != self._signature or (signature is None and self._directions):
                self._signature = signature
                self._directions, self._skipped = self._load() if signature else ({}, [])
            return self._directions

    def _load(self) -> tuple[dict[str, _Direction], list[int]]:
        try:
            lines = self.path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError as e:
            log.warning("glossary %s unreadable: %s", self.path, e)
            return {}, []
        entries: dict[str, dict[str, tuple[str, str]]] = {}
        direction: dict[str, tuple[str, str]] | None = None
        skipped: list[int] = []
        for number, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                name = self._section(line)
                if name is None:
                    log.warning("glossary line %d skipped (bad header): %s", number, line)
                    skipped.append(number)
                    direction = None
                else:
                    direction = entries.setdefault(name, {})
                continue
            source, sep, target = line.partition("=")
            source, target = source.strip(), target.strip()
            if direction is None:
                log.warning("glossary line %d skipped (outside a [source-target] section): %s", number, line)
                skipped.append(number)
            elif not sep or not source or not target:
                log.warning("glossary line %d skipped (expected 'source = target'): %s", number, line)
                skipped.append(number)
            else:
                direction[_key(source)] = (source, target)  # a repeated phrase: the last one wins
        directions = {name: _Direction(found) for name, found in entries.items() if found}
        log.info("glossary %s loaded: %s, %d line(s) skipped", self.path,
                 {n: len(d.entries) for n, d in directions.items()} or "no entries", len(skipped))
        return directions, skipped

    @staticmethod
    def _section(line: str) -> str | None:
        if not line.endswith("]"):
            return None
        source, _, target = line[1:-1].strip().partition("-")
        source, target = languages.base(source.strip()), languages.base(target.strip())
        return f"{source}-{target}" if source and target else None

    # -- use ------------------------------------------------------------------------------------

    def match(self, text: str, source: str, target: str) -> list[Term]:
        """Entries of the source->target direction that occur in `text`, by position, without overlaps."""
        directions = self._refresh()
        if not directions:
            return []
        found = directions.get(f"{languages.base(source or '')}-{languages.base(target or '')}")
        return found.match(text) if found else []

    def phrases(self, limit: int) -> list[str]:
        """At most `limit` distinct source phrases, as written, in file order (directions in order of appearance)."""
        directions = self._refresh()
        out: list[str] = []
        seen: set[str] = set()
        for direction in list(directions.values()):
            for source, _ in list(direction.entries.values()):
                if len(out) >= limit:
                    return out
                if source not in seen:
                    seen.add(source)
                    out.append(source)
        return out

    def status(self) -> dict:
        directions = self._refresh()
        with self._lock:
            skipped = len(self._skipped)
        return {"entries": {name: len(d.entries) for name, d in sorted(directions.items())}, "skipped": skipped}

    def skipped_lines(self) -> list[int]:
        self._refresh()
        with self._lock:
            return list(self._skipped)
