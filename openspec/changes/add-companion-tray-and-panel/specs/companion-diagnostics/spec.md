# Spec Delta

## Purpose

Helps the user find out why something does not work, from the panel: read the log, run the same checks Cicada's
"Save and check" does, and copy a report that is safe to paste when asking for help.

## ADDED Requirements

### Requirement: Log viewer
The panel SHALL show the last lines of the companion's log (500 by default), newest at the bottom, with warnings and
errors highlighted, a filter to show only them, and a refresh that follows new lines while the view is open.

#### Scenario: Errors only
- **WHEN** the user turns on "solo avisos y errores"
- **THEN** only `WARNING` and `ERROR` lines are shown

#### Scenario: No log yet
- **GIVEN** the companion was started from a terminal and writes no log file
- **THEN** the panel says the log is in that terminal

### Requirement: Check like Cicada
The panel SHALL run, on request, the same checks as `scripts\smoke-test.ps1` against the running companion — model
list, translation, JSON reply and listening to half a second of silence — using the configured translation and
listening models, and SHALL show each check as passed or failed with its time and message.

#### Scenario: All pass
- **WHEN** the user presses *Comprobar* with a ready companion
- **THEN** four checks show as passed, each with its time in ms

#### Scenario: The LLM model is missing
- **GIVEN** `TRANSLATE_MODEL` is not in Ollama
- **WHEN** the checks run
- **THEN** the models check fails saying which model is missing and how to get it, and the other checks still run

#### Scenario: Still loading
- **WHEN** the user presses *Comprobar* while the companion is loading
- **THEN** the panel says to wait until it is ready and runs nothing

### Requirement: Help report
The panel SHALL build a plain-text report with the companion version, Windows version, GPU and driver, the status of
each component, the settings, the last check results and the last 200 log lines, and SHALL copy it to the clipboard
with one button.

#### Scenario: Copy report
- **WHEN** the user presses *Copiar informe*
- **THEN** the clipboard holds the report and the panel confirms it

### Requirement: The report hides private data
The report SHALL leave out the values of secret-like settings, SHALL replace the user's profile folder with
`%USERPROFILE%` in every path and log line, and SHALL include no audio, transcript text or glossary entries.

#### Scenario: Paths and secrets
- **GIVEN** `.env` has `HF_TOKEN=hf_abc` and the log contains `C:\Users\gojua\AppData\Local\Programs\CicadaCompanion`
- **WHEN** the report is built
- **THEN** it contains neither `hf_abc` nor `gojua`, and shows `%USERPROFILE%\AppData\Local\Programs\CicadaCompanion`

#### Scenario: Meeting text in the log
- **GIVEN** the log has a line `hear 2.1s audio [es→en] ...: Mañana enviamos el reporte`
- **WHEN** the report is built
- **THEN** the heard text after the last `: ` of such lines is replaced by `[texto omitido]`
