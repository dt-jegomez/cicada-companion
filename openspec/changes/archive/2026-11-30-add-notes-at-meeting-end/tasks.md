# Tasks

## 1. Settings

- [x] 1.1 Add `notes_mode` (`off|final|live`, default `live`) and `notes_device` (`auto|gpu|cpu`, default `auto`) to `Settings`/`from_env` in `companion/config.py`, mapping `NOTES_ENABLED` when `NOTES_MODE` is unset and rejecting invalid values; replace every read of `notes_enabled`; verify with tests for "Old setting still works", "New setting wins" and "Invalid value"
- [x] 1.2 Update `.env.example`: replace `NOTES_ENABLED=true` with `NOTES_MODE=final` (the recommended setup) and add `NOTES_DEVICE=auto`, each with a comment, and mention `NOTES_ENABLED` as deprecated; verify `Settings.from_env` on the example file yields `notes_mode="final"` and `notes_device="auto"`

## 2. Classification and routing

- [x] 2.1 Add `notes_kind(body)` in `companion/llm.py` with the markers from design.md decision 1 and a one-time warning for unknown wording; verify with tests built from Cicada's real prompt openings for live, final, part and merge ("Live update", "Final notes of a long meeting", "Unknown wording")
- [x] 2.2 Route in `Ollama.complete` per mode (design decision 3) and stop preloading the LLM in `final` mode (`server.py` `needs_llm`); verify with `fake_ollama` tests that live requests in `final` mode never reach Ollama and answer immediately, final requests do, `off` never calls it, `live` always does ("During the meeting", "The meeting ends", "Nothing preloaded", "Off ignores the final notes too")

## 3. Glossary terms in empty notes

- [x] 3.1 Add a read-only `phrases(limit)` to `Glossary` and pass the glossary to `Ollama`; build empty notes with up to 20 terms in `final` mode only; verify with a test that the JSON is valid, `summary` is "—" and contains the term "tercer trimestre" ("Glossary terms travel with the empty notes"), and that `off` mode still returns no terms

## 4. Device for notes

- [x] 4.1 Measure on this laptop a final-notes request built from a ~30-minute transcript with `qwen3.5:4b` via Ollama on CPU (`num_gpu: 0`) and on GPU with Whisper and the voice loaded; record times and peak VRAM in `docs/notes-device.md`; if CPU exceeds 80 s, switch the `auto` default to `gpu` and update the spec scenario before continuing
- [x] 4.2 Remove `notes_device`/`NOTES_DEVICE` (Settings, validation, `.env.example`, tests) per design decision 5; add `NOTES_MAX_CTX` (default 32768) and set `options.num_ctx` on every notes request sent to Ollama per design decision 6, leaving translations on `OLLAMA_NUM_CTX`; verify with tests that capture the Ollama body ("A 30-minute meeting", "Very long transcript")

## 5. Docs and upstream

- [x] 5.1 Rewrite README "Si las actas no te interesan" / "Con actas" around the three modes, `NOTES_MAX_CTX` and the measurement from 4.1 (GPU times, CPU too slow, the 90 s limit for meetings over ~35 min, `VOICE_DTYPE=bfloat16` if VRAM runs out); retitle `docs/notes-device.md` as the measurement it is; verify the documented `.env` lines load with `Settings.from_env`
- [x] 5.2 Add a fourth entry to `docs/upstream-issues.md`: final notes from a local service get 90 s per attempt (`Notes.cs` timeout 90, `SplitMinutes` 100), too short for meetings over ~35 min on an 8 GB laptop (measured in `docs/notes-device.md`); propose a longer timeout for final notes or smaller parts; verify file references against `cicada-es-local`
- [x] 5.3 Add a third entry to `docs/upstream-issues.md`: Cicada has no setting to turn live notes off or change their interval (`Notes.cs` `Interval = 45`, `Notes.swift`), with a proposal (a "notes: live / at the end / off" setting), written as an issue for the maintainers: their AGENTS.md makes the Mac client the reference, and we have no Mac to build or test it; note that a Windows-only patch could live in our fork if upstream declines; verify file references against `cicada-es-local`

## 6. Integration

- [x] 6.1 Run the full test suite and verify everything passes
- [x] 6.2 Run `openspec validate add-notes-at-meeting-end --strict` and verify it passes

## Workflow follow-up

- Try a real meeting with `NOTES_MODE=final`: no `notes …s` lines in the log while talking, and a summary in Cicada after pressing Final.
- Archive the change once accepted.
