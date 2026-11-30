# Design

## Context

- `TRANSLATE_ENGINE=opus-mt` creates an `OpusMT` translator in `companion/__main__.py`; otherwise translation goes to
  Ollama through `llm.translate`. The server picks the engine implicitly (`translator is not None` and
  `translator.pair(...)`).
- Two code paths translate in the companion:
  - `server._translate` — what the user says (`_hear`), with either engine.
  - `server._answer_text` — Cicada's subtitles and settings check, OPUS-MT only.
  - Subtitles answered by Ollama are a passthrough (`llm.complete`) with Cicada's prompt; the companion does not
    build that prompt.
- `OpusMT.translate` encodes the whole text with SentencePiece and decodes with `beam_size=2`. It takes no
  instructions; the only post-processing is `restore_names` (accents on copied names, single tokens,
  case-sensitive).
- `llm.translate` builds an interpreter system prompt and can already append names ("Spell these names exactly").
- No new dependencies are allowed beyond what `requirements.txt` has (no YAML parser), and tests run without GPU,
  Whisper or Ollama (`FakeOpus`, `fake_ollama` in `tests/test_companion.py`).

## Goals / Non-Goals

**Goals:**
- One glossary module that knows the file format, matching and reload; engines only receive the matched entries.
- Enforce entries in OPUS-MT output without making a sentence worse than it is today (fall back, never drop text).
- Keep the per-sentence cost negligible next to OPUS-MT's 0.08–0.2 s.

**Non-Goals:**
- Subtitles answered by Ollama (passthrough with Cicada's prompt).
- Feeding glossary terms to Whisper (`initial_prompt` / `hotwords`); possible follow-up if recognition, not
  translation, turns out to be the problem.
- Inflection: an entry matches its exact words (modulo case/accents); "trimestres" does not match "trimestre".
  The user adds the forms they need.

## Decisions

### 1. File format: INI-like sections, `source = target`
```
# glossary.txt
[es-en]
tercer trimestre = third quarter
staging = staging
quedamos así = let's leave it at that

[en-es]
third quarter = tercer trimestre
```
Parsed by hand (a dozen lines). Readable and editable by non-developers in Notepad, supports both directions in one
file. *Alternatives:* CSV/TSV (awkward to edit, quoting), YAML/JSON (needs a dependency or strict syntax that breaks
mid-meeting on one missing comma). The section key uses base language codes, the same `languages.base` the OPUS
pairs use. Lines are split on the first `=`, both sides stripped; an empty side is a malformed line.

### 2. Module boundary: `companion/glossary.py`
`Glossary(path)` owns load, reload and `match(text, source, target) -> list[Term]`, where `Term` has the source
span (start, end), the source phrase and the target text. The server calls `match` once per translation and passes
the terms to the engine: `OpusMT.translate(..., terms=...)`, `llm.translate(..., terms=...)`. Engines never read
the file. *Alternative:* give each engine the `Glossary` object — rejected, it couples both engines to file I/O and
makes the fakes in tests heavier.

### 3. Matching: fold, then regex with word boundaries, longest first
Fold source text and entry phrases with the existing `translation.fold` (NFD, strip marks) plus `casefold()`.
Build one alternation regex per direction, entries sorted by length descending, each wrapped in `(?<!\w)…(?!\w)`;
`finditer` gives non-overlapping matches with the longest winning. Folding keeps string length for Latin text, so
spans map back to the original text; if a fold changes the length (rare characters), the entry is matched on the
original text casefolded instead. The compiled regex is cached and rebuilt only on reload.

### 4. OPUS-MT enforcement: placeholders, verified, with fallback
Before encoding, replace each matched span with a placeholder the model copies verbatim; after decoding, replace
each placeholder with the entry's target text. Then run `restore_names` as today.
- The placeholder form is picked by measurement in task 3.1 (`scripts/glossary-check.py`) with the real es-en/en-es
  models. Candidates: an uppercase nonsense token (`ZXQ0`, `ZXQ1`), a bare number, or a bracketed token. The
  default in code is the best measured one; it is a module constant, not a setting.
- After decoding, every placeholder must appear exactly once. If not, translate the original text again without
  placeholders and return that (the spec's fallback), logging `glossary: lost <entry>`. Worst case costs one extra
  translation (~0.1–0.2 s) on that sentence only.
- Capitalization: if the placeholder starts the output sentence and the target text starts with a lowercase
  letter, capitalize its first letter.
*Alternatives:* (a) translate the text in pieces around each term and splice — breaks grammar and word order;
(b) translate the term alone and search-and-replace the engine's rendering in the full output — works only when
the engine renders the term the same way in and out of context. (b) remains a possible second attempt before the
fallback if measurement shows many lost placeholders.

### 5. Ollama enforcement: matched entries in the system prompt
`llm.translate` appends `" Translate these terms exactly as given: <source> → <target>; …."` with at most 20
matched entries, next to the existing names line. Unmatched entries never reach the prompt, so a large glossary
does not grow the prompt or the latency.

### 6. Live reload by mtime
`match` calls `os.stat` on the file (microseconds) and reloads under a lock when `st_mtime_ns` or size changed. If
the file disappears, the glossary becomes empty. If a reload finds malformed lines, valid lines still apply
(spec). *Alternative:* a file watcher thread — more moving parts for no gain at one translation per sentence.

### 7. Configuration and status
`GLOSSARY_PATH` in `Settings` as a string; empty means "no glossary" (avoid `Path("")` → `.`). Default
`glossary.txt`, relative to the working directory like `MODELS_DIR`. `/health` gains
`"glossary": {"entries": {"es-en": 3, "en-es": 2}, "skipped": 1}`.

### 8. Encoding cleanup
`companion/translation.py` has double-encoded text (`LucÃ­a`, `Â¿Â¡` inside the `_SENTENCE_START` character class).
Rewrite those strings as proper UTF-8 and save without BOM. The character class keeps working today only because
`Â` is an extra harmless member; after the fix it is exactly `[.!?¿¡:]`.

## Risks / Trade-offs

- [OPUS-MT mangles or translates placeholders] → measured choice of placeholder form; exact-once check with
  fallback to today's output, so the glossary can never make a sentence worse.
- [Target text breaks grammar around it (gender, articles: "el third quarter")] → acceptable; the user controls
  entries and can write longer phrases ("el tercer trimestre = the third quarter").
- [Entries that are too generic ("es = is") rewrite many sentences] → user-owned file; the example file shows only
  multi-word or domain terms, and the README warns about short entries.
- [Ollama ignores the term instruction] → no enforcement possible on an LLM; acceptable because OPUS-MT is the
  recommended engine for meetings.

## Migration Plan

Additive. Without a `glossary.txt` the companion behaves exactly as today. Rollback: delete or rename the file.

## Open Questions

- Which placeholder form survives best in both directions — answered by task 3.1's measurement; it does not change
  the spec or the task breakdown.
