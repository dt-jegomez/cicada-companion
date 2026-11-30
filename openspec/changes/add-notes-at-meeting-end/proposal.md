# Proposal

## Why

Live meeting notes do little for the people talking: Cicada asks for them every 45 s and each one holds Ollama and the
GPU for 7–17 s, competing with what matters during a meeting — hearing, translating and speaking. A summary is
useful after the meeting, when the GPU is free and nobody is waiting. Today the companion only has all or nothing:
`NOTES_ENABLED=false` frees the GPU but also answers Cicada's final notes with an empty dash, so the meeting ends
without a summary. Cicada has no setting to turn live notes off.

## What Changes

- New setting `NOTES_MODE=off|final|live`, replacing the boolean `NOTES_ENABLED` (still read for compatibility:
  `false` → `off`, `true` → `live`; `NOTES_MODE` wins when both are set).
  - `off`: every notes request gets empty notes at once (today's `NOTES_ENABLED=false`).
  - `final` (new): live updates get empty notes at once; the final notes Cicada asks for when the meeting ends —
    including the parts and the merge of a long meeting — are written by the LLM.
  - `live`: every notes request goes to the LLM (today's `NOTES_ENABLED=true`).
- The companion tells live updates from final notes by the wording of Cicada's notes prompt, with the request size as
  the fallback. An unrecognized notes request is treated as a live update (never loads the LLM mid-meeting) and
  logged once.
- In `final` mode the empty live notes carry the user's glossary terms in `terms`, so Cicada keeps passing them to
  speech recognition as names/vocabulary during the meeting.
- Notes requests sent to the LLM carry their own context size, computed from the prompt (Ollama rejects a 30-minute
  transcript with today's `OLLAMA_NUM_CTX=2048`), capped by `NOTES_MAX_CTX`. Measured on the 8 GB laptop
  (`docs/notes-device.md`): final notes run on the GPU (30 min in ~76 s); the CPU did not finish 15 min in 120 s, so
  the `NOTES_DEVICE` setting first proposed was dropped.
- `docs/upstream-issues.md` gains an entry proposing a notes setting in Cicada itself, as the contribution path.

## Capabilities

### New Capabilities
- `meeting-notes`: how the companion answers Cicada's meeting-notes requests — which ones reach the LLM, which get
  empty notes, and on which device the LLM writes them.

### Modified Capabilities
<!-- None: no existing specs cover meeting notes. -->

## Impact

- Code: `companion/llm.py` (notes classification and routing, CPU option), `companion/config.py`,
  `companion/server.py` (`needs_llm`), `companion/__main__.py` if it reads `notes_enabled`.
- Config: `.env.example` (`NOTES_MODE`, `NOTES_DEVICE`; `NOTES_ENABLED` documented as deprecated).
- Docs: README sections "Si las actas no te interesan" / "Con actas" rewritten around the three modes;
  `docs/upstream-issues.md`.
- Depends on the glossary change (`add-translation-glossary`) for the `terms` in empty live notes.
- No change to the HTTP protocol. Relies on Cicada's prompt wording (`Notes.cs` / `Notes.swift`), accepted as a risk:
  if Cicada changes it, the fallback keeps today's behavior and the companion logs it.
