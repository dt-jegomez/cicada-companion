"""The JSON schema of Cicada's meeting notes, with limits.

A small model asked for JSON can run on: it lists dozens of evidence ids per point and fills the 6000 tokens
Cicada allows before the JSON closes. llama.cpp turns a schema into a grammar, so with these limits the JSON
always closes, in the keys Cicada reads (a small model may even translate the keys, "título" for "title").
The shape is the one in Cicada's notes prompt (windows/src/Cicada.Core/Notes.cs).
"""

from __future__ import annotations

# Words that only Cicada's notes prompt has together; any other JSON request gets plain JSON mode.
FORMAT_MARKERS = ('"fishbone"', '"todos"', '"conclusions"', '"terms"')


def _s(n: int) -> dict:
    return {"type": "string", "maxLength": n}


def _evidence() -> dict:
    return {"type": "array", "maxItems": 4, "items": _s(6)}  # "L123"


def _obj(**props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


NOTES_SCHEMA: dict = _obj(
    title=_s(80), summary=_s(400),
    topics={"type": "array", "maxItems": 8, "items": _obj(
        start={"type": "number"}, title=_s(80), summary=_s(300),
        points={"type": "array", "maxItems": 4, "items": _obj(text=_s(200), evidence=_evidence())},
        evidence=_evidence(),
        fishbone={"anyOf": [{"type": "null"}, _obj(
            question=_s(120),
            branches={"type": "array", "maxItems": 5, "items": _obj(
                label=_s(60), detail=_s(120), t={"type": "number"}, evidence=_evidence())})]})},
    conclusions={"type": "array", "maxItems": 5, "items": _obj(text=_s(200), evidence=_evidence())},
    todos={"type": "array", "maxItems": 5, "items": _obj(
        text=_s(200), owner={"anyOf": [{"type": "null"}, _s(40)]}, evidence=_evidence())},
    terms={"type": "array", "maxItems": 10, "items": _obj(
        name=_s(60), note=_s(100), heard={"type": "array", "maxItems": 3, "items": _s(60)})},
)


def is_notes_format(messages: list[dict]) -> bool:
    """True when a system prompt describes Cicada's notes JSON. If Cicada changes the format, this stops matching
    and the request goes out in plain JSON mode instead of being forced into a shape that is no longer right."""
    system = next((str(m.get("content") or "") for m in messages if m.get("role") == "system"), "")
    return all(marker in system for marker in FORMAT_MARKERS)
