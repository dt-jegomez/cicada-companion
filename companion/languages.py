"""Language names and codes.

Cicada names the target language in English inside its prompt ("its translation into Spanish>"),
Whisper reports ISO 639-1 codes ("es"), and Cicada expects BCP-47 back ("es", "zh-CN").
"""

from __future__ import annotations

import re

_NAMES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-CN": "Simplified Chinese",
    "zh-TW": "Traditional Chinese",
    "ru": "Russian",
    "ar": "Arabic",
    "nl": "Dutch",
    "hi": "Hindi",
    "tr": "Turkish",
    "pl": "Polish",
    "vi": "Vietnamese",
    "th": "Thai",
    "id": "Indonesian",
    "uk": "Ukrainian",
    "sv": "Swedish",
}
_CODES = {name.lower(): code for code, name in _NAMES.items()}
_CODES.update({"chinese": "zh-CN", "mandarin": "zh-CN", "castilian": "es"})


def code_for(name: str | None) -> str | None:
    """'Spanish' -> 'es', 'Spanish (Colombia)' -> 'es', 'es' -> 'es'. None when unknown."""
    if not name:
        return None
    n = re.sub(r"\s*\(.*\)\s*$", "", name.strip()).lower()
    if n in _CODES:
        return _CODES[n]
    if re.fullmatch(r"[a-z]{2,3}([-_][a-z0-9]{2,4})?", n):
        return normalize(n)
    return None


def name_for(code: str | None) -> str:
    if not code:
        return "the original language"
    return _NAMES.get(normalize(code), _NAMES.get(base(code), code))


def base(code: str) -> str:
    return code.replace("_", "-").split("-")[0].lower()


def normalize(code: str) -> str:
    """BCP-47 the way Cicada writes it: 'zh' -> 'zh-CN', 'zh-hant' -> 'zh-TW', 'EN-us' -> 'en'."""
    c = code.strip().replace("_", "-")
    head = base(c)
    if head in {"zh", "cmn", "yue"}:
        tail = c.lower()
        return "zh-TW" if ("tw" in tail or "hant" in tail or "hk" in tail) else "zh-CN"
    return head


def from_whisper(code: str) -> str:
    return normalize(code)


def to_whisper(code: str | None) -> str | None:
    """Whisper wants bare ISO codes ('zh', not 'zh-CN')."""
    if not code:
        return None
    return base(code)


def same(a: str | None, b: str | None) -> bool:
    """Same language for translation purposes. Simplified and Traditional Chinese differ."""
    if not a or not b:
        return False
    return normalize(a) == normalize(b)
