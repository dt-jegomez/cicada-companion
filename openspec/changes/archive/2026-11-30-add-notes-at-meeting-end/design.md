# Design

## Context

- Cicada (Windows `windows/src/Cicada.Core/Notes.cs`, a word-for-word port of Mac `Notes.swift`) asks for notes with
  `max_tokens: 6000`, `temperature 0.2`, `response_format: json_object` and a 90 s timeout:
  - live: every 45 s while there are new lines (first one after 20 s or 3 lines); system prompt starts
    "You keep notes for a meeting that is still going on. Update them with the new lines."; user
    "Update the notes. Write them in <lang>."; one try, a failure keeps the previous notes.
  - final: once when the meeting ends (`ListenEngine.cs` → `notes.Finish()`); "…that has just ended. Rewrite them
    from the whole transcript."; the whole transcript, no previous notes; patient retries (1, 2, 4, 8, 16, 30 s).
  - long meetings (>100 min): parts "…that has just ended. It was long, so it is noted in parts: write the notes for
    part i of n only…" in parallel, then a merge whose user message is "Merge the notes. Write them in <lang>."
  - There is no setting to turn live notes off or change the interval.
- Cicada takes the `terms` of the notes shown (`NotesEngine.Glossary()`, first 30) as "Names the notes guessed",
  which the companion feeds to Whisper's `initial_prompt` and to name spelling.
- The companion (`companion/llm.py`) treats any request with `max_tokens >= 2000` as notes (`is_background`); with
  `notes_enabled=False` it answers `NO_NOTES` (`{"title": "", "summary": "—", "topics": [], "terms": []}`), which
  Cicada accepts. Notes run one at a time (`_background` semaphore) and, with the voice on, take turns with it on the
  GPU (`_notes_in_turns`, `turns.py`). `server.py` preloads the LLM when `translator is None or notes_enabled`.
- Ollama accepts per-request `options`; `num_gpu: 0` runs a model with no GPU layers.

## Goals / Non-Goals

**Goals:**
- Zero LLM work during a meeting in `final` mode; a real summary when it ends.
- Keep today's behaviors reachable (`off`, `live`) and today's `.env` files working.
- Fail safe: if Cicada's wording changes, never load the LLM mid-meeting.

**Non-Goals:**
- Changing Cicada. The cleaner fix (a notes setting in Cicada) is written up in `docs/upstream-issues.md` as a
  contribution; the companion works without it.
- Regenerating notes of past meetings (Cicada only offers it when a meeting has no notes).
- Replacing Ollama with an embedded engine (see the separate research in `docs/research/embedded-llm.md` on its own
  branch).

## Decisions

### 1. Classify by prompt wording, size as the gate
`notes_kind(body) -> "live" | "final" | None`: `None` when `is_background(body)` is false (not notes). Otherwise
search the system and user text: "has just ended" or a user message starting "Merge the notes" → `final`; "is still
going on" → `live`; else `live` plus a one-time warning. Markers are module constants with a comment pointing to
`Notes.cs`/`Notes.swift`. *Alternative:* telling final notes by the absence of "Current notes (JSON" or by timing
(no live request for N seconds) — weaker; the wording is explicit and identical on Mac and Windows.

### 2. `NOTES_MODE` replaces `notes_enabled` in `Settings`
`notes_mode: str = "live"`. `from_env`: if `NOTES_MODE` is set, validate it; else map `NOTES_ENABLED`. Keep
`notes_enabled` only as a derived read-only property if other code needs it, so there is one source of truth.
`server.py`: `needs_llm = translator is None or settings.notes_mode == "live"` — in `final` mode the LLM loads on the
first final request, not at startup.

### 3. Routing in `Ollama.complete`
```
kind = notes_kind(body)
if kind and (mode == "off" or (mode == "final" and kind == "live")):
    return empty_notes()          # glossary terms only in final mode
```
Everything else follows today's path (semaphore, timeouts).

### 4. Glossary terms in empty notes
`create_app` already receives the `Glossary`; pass it to `Ollama` (constructor or attribute). `empty_notes()` takes up
to 20 distinct source phrases across directions, in file order. Needs a small read-only method on `Glossary`
(e.g. `phrases(limit)`), since `status()` only gives counts. In `off` mode terms stay empty (today's behavior).

### 5. Final notes on the GPU, taking turns with the voice (measured)
Task 4.1 (`docs/notes-device.md`, `scripts/notes-bench.py`) measured `qwen3.5:4b` with Whisper and the voice loaded:
GPU 30 min in 75.8 s, 15 min in 52.8 s, peak 7.77 of 8.19 GB, whole model in VRAM; CPU (`num_gpu: 0`) did not finish
15 min in 120 s. So the notes stay on the GPU and keep taking turns with the voice (`_notes_in_turns`), and the
`NOTES_DEVICE` setting is dropped (removed from `Settings` and `.env.example`). A machine without an NVIDIA GPU gets
Ollama's CPU path anyway.

### 6. Context size per notes request
Ollama rejects (HTTP 400) a prompt longer than the context, and `OLLAMA_NUM_CTX=2048` is sized for translations.
Every notes request sent to Ollama sets `options.num_ctx` to the next power of two ≥ estimated prompt tokens
(characters / 3, conservative for Spanish/Chinese-tagged lines) + `max_tokens` (6000 from Cicada), minimum 8192, capped
at `NOTES_MAX_CTX` (default 32768, with a warning when capped). The translation path keeps `OLLAMA_NUM_CTX`. Ollama
reloads the model when the context changes (~3.6 s measured), acceptable at meeting end.

## Risks / Trade-offs

- [Cicada changes the notes wording] → unknown requests count as live: no LLM mid-meeting, but no final summary
  until the markers are updated; the warning in the log says so. Accepted by the user; the upstream entry proposes a
  stable switch in Cicada.
- [Final notes of meetings between ~35 and 100 min exceed Cicada's 90 s per attempt on an 8 GB laptop] → 30 min took
  76 s, dominated by ~4300 output tokens; Cicada only splits meetings over 100 min, and each retry hits the same
  90 s. Not solvable in the companion without degrading the notes; filed in `docs/upstream-issues.md` as a Cicada
  change for the fork (a longer timeout or smaller parts for final notes from local services).
- [VRAM margin of ~0.4 GB during final notes] → measured with the voice in float32; if Ollama reports out-of-memory,
  the README tells the user to switch `VOICE_DTYPE=bfloat16` (−0.4 GB, same speed).
- [Glossary phrases shown as "terms" in Cicada's notes window] → visible but harmless; they are the user's own words.

## Migration Plan

`.env` files with `NOTES_ENABLED` keep working. README and `.env.example` switch to `NOTES_MODE`. Rollback: set
`NOTES_MODE=off` or `live`.
