# meeting-notes Specification

## Purpose

Decides how the companion answers Cicada's meeting-notes requests, so the GPU serves the conversation during a
meeting and a full summary can still be written when the meeting ends.

## Requirements

### Requirement: Notes modes
The companion SHALL support `NOTES_MODE` with the values `off`, `final` and `live`. When `NOTES_MODE` is not set,
`NOTES_ENABLED=false` SHALL mean `off` and `NOTES_ENABLED=true` (or unset) SHALL mean `live`. An invalid value SHALL
stop the companion at startup with a message naming the valid values.

#### Scenario: Old setting still works
- **GIVEN** `.env` has `NOTES_ENABLED=false` and no `NOTES_MODE`
- **WHEN** the companion starts
- **THEN** it behaves as `NOTES_MODE=off`

#### Scenario: New setting wins
- **GIVEN** `.env` has `NOTES_ENABLED=false` and `NOTES_MODE=final`
- **WHEN** the companion starts
- **THEN** it behaves as `NOTES_MODE=final`

#### Scenario: Invalid value
- **WHEN** `NOTES_MODE=sometimes`
- **THEN** the companion exits at startup naming `off`, `final` and `live`

### Requirement: Recognizing live and final notes
The companion SHALL classify a notes request (one asking for at least 2000 output tokens) as final when Cicada's
prompt says the meeting "has just ended" or the user message asks to merge the notes, and as live when the prompt
says the meeting "is still going on". A notes request matching neither SHALL be treated as live and logged once.

#### Scenario: Live update
- **WHEN** Cicada sends a notes request whose system prompt contains "that is still going on"
- **THEN** it is classified as live

#### Scenario: Final notes of a long meeting
- **WHEN** Cicada sends a request containing "that has just ended. It was long, so it is noted in parts", or one
  whose user message starts with "Merge the notes"
- **THEN** it is classified as final

#### Scenario: Unknown wording
- **WHEN** a notes request contains neither marker
- **THEN** it is classified as live and the log says once that the notes prompt was not recognized

### Requirement: Final mode
With `NOTES_MODE=final`, live notes requests SHALL be answered at once with valid empty notes without calling the
LLM, and final notes requests SHALL be answered by the LLM. With `final` and OPUS-MT translation, the LLM SHALL NOT be
loaded at startup.

#### Scenario: During the meeting
- **GIVEN** `NOTES_MODE=final`
- **WHEN** Cicada asks for a live notes update
- **THEN** the companion answers within 100 ms with notes whose summary is "—", without any request to the LLM

#### Scenario: The meeting ends
- **GIVEN** `NOTES_MODE=final`
- **WHEN** Cicada asks for the final notes with the whole transcript
- **THEN** the LLM writes them and Cicada receives the LLM's JSON

#### Scenario: Nothing preloaded
- **GIVEN** `NOTES_MODE=final` and `TRANSLATE_ENGINE=opus-mt`
- **WHEN** the companion starts
- **THEN** it does not load the LLM

### Requirement: Off and live modes
With `NOTES_MODE=off` every notes request SHALL get empty notes without calling the LLM. With `NOTES_MODE=live`
every notes request SHALL go to the LLM, as `NOTES_ENABLED=true` did.

#### Scenario: Off ignores the final notes too
- **GIVEN** `NOTES_MODE=off`
- **WHEN** Cicada asks for the final notes
- **THEN** it receives empty notes and the LLM is not called

### Requirement: Glossary terms in empty live notes
In `final` mode, the empty notes answering a live request SHALL list up to 20 source phrases from the user's glossary
in `terms`, each as `{"name": <phrase>, "note": "", "heard": ""}`, so Cicada keeps passing them on as names. With no
glossary, `terms` SHALL be empty.

#### Scenario: Glossary terms travel with the empty notes
- **GIVEN** `NOTES_MODE=final` and a glossary with the es→en entry `tercer trimestre = third quarter`
- **WHEN** Cicada asks for a live notes update
- **THEN** the empty notes contain a term named "tercer trimestre"

### Requirement: Context size for notes
For every notes request it sends to the LLM, the companion SHALL ask for a context window large enough for the prompt
plus the reserved output, independent of `OLLAMA_NUM_CTX` (which keeps sizing translations), and SHALL NOT ask for
more than `NOTES_MAX_CTX` (default 32768).

#### Scenario: A 30-minute meeting
- **GIVEN** `OLLAMA_NUM_CTX=2048`
- **WHEN** Cicada asks for the final notes of a 30-minute meeting (a prompt of about 9300 tokens)
- **THEN** the request to the LLM asks for a context of at least 16384 tokens, and translations still use 2048

#### Scenario: Very long transcript
- **WHEN** the estimated prompt plus output exceeds `NOTES_MAX_CTX`
- **THEN** the request asks for `NOTES_MAX_CTX` and the log warns that the notes may fail
