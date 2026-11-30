# Tasks

## 1. Glossary module and configuration

- [x] 1.1 Add `GLOSSARY_PATH` to `Settings`/`from_env` in `companion/config.py` (string, default `glossary.txt`, empty disables) and document it in `.env.example`; verify with a test that an empty value yields no glossary path and the default yields `glossary.txt`
- [x] 1.2 Create `companion/glossary.py` with `Glossary(path)` that parses `[source-target]` sections and `source = target` lines (comments, blank lines, malformed lines skipped and logged with line number, base language codes); verify with tests for the spec scenarios "Entries are loaded per direction", "No glossary file" and "A malformed line"
- [x] 1.3 Implement `Glossary.match(text, source, target)` returning terms with spans (case/accent-insensitive, whole words, longest first, `es-CO` → `es`); verify with tests for "Case and accents are ignored", "Only whole words match" and "Longest entry wins"
- [x] 1.4 Implement reload on file change (mtime/size, under a lock; deleted file → empty glossary); verify with a test that rewrites the file between two `match` calls ("A term added during a meeting")
- [x] 1.5 Add `glossary.example.txt` with common es↔en meeting terms (including the three from the proposal) and add `glossary.txt` to `.gitignore`; verify `Glossary("glossary.example.txt")` loads with zero skipped lines in a test

## 2. Encoding cleanup

- [x] 2.1 Rewrite the double-encoded strings in `companion/translation.py` as UTF-8 without BOM (`_SENTENCE_START` becomes `[.!?¿¡:]`); verify `grep` finds no `Ã`/`Â`/`â€` in `companion/` and `test_restore_names_puts_accents_back` still passes

## 3. OPUS-MT enforcement

- [x] 3.1 Write `scripts/glossary-check.py` that loads the real es-en and en-es OPUS-MT models and, for 10+ meeting sentences, tries each placeholder candidate from design.md decision 4 and prints how often each survives exactly once; run it and record the chosen form and its survival rate in the script's docstring
- [x] 3.2 Add `terms` to `OpusMT.translate`: protect matched spans with the chosen placeholder, restore target text after decoding, capitalize at sentence start, then `restore_names`; verify with unit tests using a fake CTranslate2/SentencePiece pair that copies placeholders ("Interpreting what the user says")
- [x] 3.3 Implement the exact-once check with fallback to a plain translation and a `glossary: lost <entry>` log line; verify with a test whose fake translator drops the placeholder ("The engine loses a protected term")
- [x] 3.4 Run `scripts/glossary-check.py` with the glossary on the proposal's three examples and verify the output contains "third quarter", "staging" and "let's leave it at that"

## 4. Ollama enforcement

- [x] 4.1 Add `terms` to `llm.translate` and append "Translate these terms exactly as given: …" with at most 20 matched entries; verify with a `fake_ollama` test that captures the system prompt ("Only matching entries reach the prompt")

## 5. Server wiring and status

- [x] 5.1 Build the `Glossary` in `companion/__main__.py` from settings and pass it to `create_app`; call `match` in `server._translate` and `server._answer_text` and pass terms to the engine; verify with `opus_client` tests for listening and for Cicada's subtitles ("Cicada's subtitles") that `FakeOpus.calls` receives the terms
- [x] 5.2 Report glossary entry counts per direction and skipped lines in `/health`; verify with a test ("Health shows the glossary")
- [x] 5.3 Add a "Glosario" section to `README.md` (format, example, live reload, the short-entry warning, what is not covered: Ollama subtitles) and verify the example in the README loads with zero skipped lines

## 6. Integration

- [x] 6.1 Run the full test suite (`.venv\Scripts\python.exe -m pytest`) and verify all tests pass, including the existing 49
- [x] 6.2 Run `openspec validate add-translation-glossary --strict` and verify it passes

## Workflow follow-up

- Try it in a real meeting (Google Meet) with the talk key and note any term that still comes out wrong.
- Archive the change with `/openspec-archive-change` once the user accepts it.
