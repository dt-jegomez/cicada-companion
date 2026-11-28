"""What Cicada sends and what it expects back.

Taken from Cicada's Windows client (windows/src/Cicada.Core/Translator.cs, Ling.cs, AIProviders.cs):

* Listening and speaking both POST /chat/completions with
  system = "You transcribe and interpret meeting audio into <Target>. ..."
           (+ "The meeting has mostly been in <Hint>; ..." and a names line, when known)
  user   = [ {type: input_audio, input_audio: {data: <base64 wav>, format: wav}},
             {type: text, text: "Reply in exactly three lines: LANG: ... ORIGINAL: ... TRANSLATION: <its translation into <Target>>"} ]
  and reads back three lines: LANG / ORIGINAL / TRANSLATION. "ORIGINAL: NONE" means nothing was said.
* The settings check sends half a second of silence with "Reply with what is said, or NONE."
* The interpreting voice POSTs /audio/speech {model, input, voice, response_format: "pcm", stream}
  and plays the bytes as 24 kHz mono 16-bit PCM.
"""

from __future__ import annotations

import base64
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import languages

_TARGET = re.compile(r"translation into ([^>\n]+)>")
_INTERPRET = re.compile(r"interpret meeting audio into ([^.\n]+)\.")
_HINT = re.compile(r"mostly been in ([^;\n]+);")
_NAMES = re.compile(r"Names the notes guessed \([^)]*\):\s*(.+)")


@dataclass
class HearRequest:
    audio: bytes
    three_lines: bool  # False for the settings check ("Reply with what is said, or NONE.")
    target: str | None = None  # BCP-47, e.g. "en"
    target_name: str | None = None  # as Cicada wrote it, e.g. "English"
    hint: str | None = None  # BCP-47 of what the meeting has mostly been in
    names: list[str] = field(default_factory=list)
    model: str = ""


def text_of(content: Any) -> str:
    """OpenAI message content: a string, or a list of parts of which we keep the text ones."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
        )
    return ""


def _decode_audio(part: dict) -> bytes | None:
    kind = part.get("type")
    if kind == "input_audio":
        data = (part.get("input_audio") or {}).get("data", "")
    elif kind == "audio_url":
        data = (part.get("audio_url") or {}).get("url", "")
    else:
        return None
    if not isinstance(data, str) or not data:
        return None
    if data.startswith("data:"):
        data = data.split(",", 1)[-1]
    try:
        return base64.b64decode(data, validate=False)
    except (ValueError, TypeError):
        return None


def parse_hear_request(body: dict) -> HearRequest | None:
    """A HearRequest when the chat request carries audio, else None (plain text chat)."""
    messages = body.get("messages") or []
    audio: bytes | None = None
    system = ""
    instruction = ""
    for m in messages:
        if not isinstance(m, dict):
            continue
        content = m.get("content")
        if m.get("role") == "system":
            system += text_of(content) + "\n"
            continue
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and audio is None:
                    audio = _decode_audio(part)
            instruction += text_of(content) + "\n"
        elif isinstance(content, str):
            instruction += content + "\n"
    if audio is None:
        return None

    req = HearRequest(audio=audio, three_lines="TRANSLATION:" in instruction, model=str(body.get("model", "")))
    if (m := _TARGET.search(instruction)) or (m := _INTERPRET.search(system)):
        req.target_name = m.group(1).strip()
        req.target = languages.code_for(req.target_name)
    if m := _HINT.search(system):
        req.hint = languages.code_for(m.group(1))
    if m := _NAMES.search(system):
        req.names = [n.strip() for n in m.group(1).split(";") if n.strip()][:40]
    return req


def heard_reply(lang: str, original: str, translation: str | None) -> str:
    lines = [f"LANG: {lang}", f"ORIGINAL: {_one_line(original)}"]
    if translation:
        lines.append(f"TRANSLATION: {_one_line(translation)}")
    return "\n".join(lines)


def nothing_heard(req: HearRequest) -> str:
    if not req.three_lines:
        return "NONE"
    return f"LANG: {req.hint or 'en'}\nORIGINAL: NONE\nTRANSLATION: NONE"


def _one_line(text: str) -> str:
    # Cicada reads the reply line by line; a newline inside a field would cut it short.
    return " ".join(text.split())


def chat_completion(model: str, content: str, finish_reason: str = "stop",
                    prompt_tokens: int = 0, completion_tokens: int = 0) -> dict:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content},
            "finish_reason": finish_reason,
        }],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def error(message: str, kind: str = "server_error") -> dict:
    return {"error": {"message": message, "type": kind}}
