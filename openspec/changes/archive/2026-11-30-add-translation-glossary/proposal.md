# Proposal

## Why

With `TRANSLATE_ENGINE=opus-mt` (the recommended setup for meetings on an 8 GB GPU) the companion translates
word for word and has no way to learn the user's vocabulary: "tercer trimestre" comes out as *third trimester*,
"staging" as *tagging*, "quedamos así" as *we'll be like this*. In a meeting these errors reach the room in the
user's own cloned voice, so they cost more than a wrong subtitle. OPUS-MT takes no instructions, so the fix has to
live in the companion.

## What Changes

- A user-editable glossary file (`glossary.txt` by default, path set by `GLOSSARY_PATH`) with entries per language
  direction, e.g. `[es-en]` `tercer trimestre = third quarter`. A `glossary.example.txt` ships with common meeting
  terms; the real file stays out of git, like `.env`.
- Every translation the companion makes itself applies the glossary: what you say (listening/interpreting) with
  either engine, and Cicada's subtitles and settings check when OPUS-MT answers them.
  - OPUS-MT: matched source terms are protected before translation and replaced by the glossary's target text after.
  - Ollama: only the entries that occur in the sentence are added to the interpreter prompt.
- Matching ignores case and accents and only takes whole words; the longest entry wins.
- The file is re-read when it changes, so terms can be added during a meeting without restarting.
- `/health` reports how many glossary entries are loaded and any lines it could not read.
- Fix the double-encoded (mojibake) text in `companion/translation.py` while touching it.

## Capabilities

### New Capabilities
- `translation-glossary`: user-defined term translations that the companion enforces on every translation it
  produces, independent of the translation engine.

### Modified Capabilities
<!-- None: there are no existing specs yet. -->

## Impact

- Code: new `companion/glossary.py`; changes in `companion/translation.py`, `companion/llm.py`,
  `companion/server.py`, `companion/config.py`, `companion/__main__.py`.
- Config: new `GLOSSARY_PATH` in `.env.example`; new `glossary.example.txt`; `glossary.txt` added to `.gitignore`.
- Docs: README section "Glosario"; new `scripts/glossary-check.py` that runs real OPUS-MT models on meeting phrases.
- No new dependencies. No change to the HTTP protocol Cicada speaks.
- Out of scope: Cicada's subtitles when Ollama answers them (they pass through with Cicada's own prompt), and
  feeding the glossary to Whisper.
