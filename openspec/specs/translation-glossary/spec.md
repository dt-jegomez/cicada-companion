# translation-glossary Specification

## Purpose

Lets the user fix how specific words and phrases are translated in meetings, so domain terms and idioms come out
right in subtitles and in the user's interpreted voice, whatever translation engine the companion uses.

## Requirements

### Requirement: Glossary file
The companion SHALL read term translations from a UTF-8 text file whose path is set by `GLOSSARY_PATH` (default
`glossary.txt` in the working directory). Entries sit under a `[source-target]` header (e.g. `[es-en]`), one
`source = target` per line; blank lines and lines starting with `#` are ignored.

#### Scenario: Entries are loaded per direction
- **GIVEN** a glossary with `[es-en]` `tercer trimestre = third quarter` and `[en-es]` `third quarter = tercer trimestre`
- **WHEN** the companion starts
- **THEN** it holds one entry for es→en and one for en→es

#### Scenario: No glossary file
- **WHEN** the file at `GLOSSARY_PATH` does not exist
- **THEN** the companion starts normally and translates exactly as it did without a glossary

#### Scenario: A malformed line
- **GIVEN** a line without `=` or outside any `[source-target]` header
- **WHEN** the glossary is loaded
- **THEN** that line is skipped, logged with its line number, and every valid entry still applies

### Requirement: Term matching
A glossary entry SHALL match a source text when its source phrase occurs as whole words, ignoring case and
accents. When entries overlap, the longest match SHALL win. Language codes SHALL match by base language
(`es-CO` uses `[es-en]`).

#### Scenario: Case and accents are ignored
- **GIVEN** the entry `quedamos asi = let's leave it at that`
- **WHEN** the source text is "Bueno, Quedamos así."
- **THEN** the entry matches

#### Scenario: Only whole words match
- **GIVEN** the entry `stage = stage`
- **WHEN** the source text is "El staging está caído"
- **THEN** the entry does not match

#### Scenario: Longest entry wins
- **GIVEN** entries `trimestre = quarter` and `tercer trimestre = third quarter`
- **WHEN** the source text contains "tercer trimestre"
- **THEN** only `tercer trimestre` applies to that span

### Requirement: Glossary enforced with OPUS-MT
When OPUS-MT translates a text with matching entries, the translation SHALL contain each matched entry's target
text exactly as written in the glossary, in place of the engine's own translation of that phrase. If the engine
loses a protected term, the companion SHALL fall back to its plain translation and log it, never drop text.

#### Scenario: Interpreting what the user says
- **GIVEN** `TRANSLATE_ENGINE=opus-mt` and the entry `tercer trimestre = third quarter`
- **WHEN** the user says "Cerramos el tercer trimestre con ventas altas" with the talk key
- **THEN** the translation Cicada receives contains "third quarter" and not "trimester"

#### Scenario: Cicada's subtitles
- **GIVEN** `TRANSLATE_ENGINE=opus-mt` and the entry `[en-es]` `staging = staging`
- **WHEN** Cicada asks for the subtitle of "Staging is down again"
- **THEN** the subtitle contains "staging"

#### Scenario: The engine loses a protected term
- **WHEN** OPUS-MT's output does not contain a protected term exactly once
- **THEN** the companion returns the translation made without the glossary and logs which entry failed

### Requirement: Glossary enforced with Ollama
When the companion translates with Ollama, it SHALL tell the model the matched entries' translations and SHALL
NOT send entries that do not occur in the text.

#### Scenario: Only matching entries reach the prompt
- **GIVEN** a glossary with 50 es→en entries, one of which is `quedamos así = let's leave it at that`
- **WHEN** the user says "Perfecto, quedamos así" and Ollama translates it
- **THEN** the interpreter prompt includes "quedamos así" → "let's leave it at that" and no other entry

### Requirement: Live reload
The companion SHALL pick up changes to the glossary file on the next translation after the file is saved,
without a restart.

#### Scenario: A term added during a meeting
- **GIVEN** the companion is running
- **WHEN** the user adds `[es-en]` `QA = QA` to the file and saves it
- **THEN** the next translation of a sentence with "QA" applies the new entry

### Requirement: Glossary status
`/health` SHALL report the number of loaded entries per direction and the number of skipped lines.

#### Scenario: Health shows the glossary
- **GIVEN** a glossary with 3 es→en entries, 2 en→es entries and 1 malformed line
- **WHEN** a client calls `GET /health`
- **THEN** the response includes the entry counts per direction (es-en: 3, en-es: 2) and 1 skipped line
