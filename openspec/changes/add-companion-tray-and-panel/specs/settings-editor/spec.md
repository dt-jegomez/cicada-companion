# Spec Delta

## Purpose

Lets the user change the glossary and the companion's main settings from the panel instead of editing files by hand,
without losing what they wrote in those files and without exposing secret values.

## ADDED Requirements

### Requirement: Edit the glossary
The panel SHALL show the glossary file's text in an editor and save it as UTF-8 to `GLOSSARY_PATH`, creating the file
from `glossary.example.txt` when it does not exist. After saving it SHALL show the entries per direction and every line
that was skipped, with its line number. The change SHALL apply without a restart.

#### Scenario: Add a term during a meeting
- **WHEN** the user adds `[es-en]` `hoja de ruta = roadmap` and saves
- **THEN** the next translation of "la hoja de ruta" uses "roadmap", with no restart

#### Scenario: A malformed line
- **WHEN** the saved text has a line without `=`
- **THEN** the file is saved, and the panel names that line number as skipped

#### Scenario: Glossary turned off
- **GIVEN** `GLOSSARY_PATH` is empty
- **THEN** the editor is read-only and says the glossary is off and which setting turns it on

### Requirement: Settings form
The panel SHALL show a form for the main settings, grouped (connection, listening, translation, notes, voice), each
with its current value from `.env`, a short explanation and the kind of input its values need (choice, number, on/off,
text, file path). Settings that are not in the form SHALL remain editable only by hand in `.env`.

#### Scenario: Choice values
- **WHEN** the user opens the notes group
- **THEN** `NOTES_MODE` is a choice of `off`, `final` and `live`, with the current value selected

### Requirement: Validate before saving
The companion SHALL validate every changed value with the same rules it uses at start-up and SHALL save nothing when any
value is invalid, answering which setting is wrong and why.

#### Scenario: Not a number
- **WHEN** the user sets `WHISPER_BEAM_SIZE` to `cinco`
- **THEN** nothing is saved and the panel marks that field with the error

#### Scenario: Missing GGUF file
- **WHEN** the user sets `LLM_ENGINE=llama-server` with a `LLAMA_MODEL_PATH` that is not a file
- **THEN** nothing is saved and the panel says the file does not exist

### Requirement: Keep the user's .env text
Saving settings SHALL change only the lines of the settings that changed. Comments, blank lines, line order and lines
the companion does not know SHALL stay as they were. A setting present only as a commented example (`# KEY=...`) SHALL
be set on a new line below that example; a setting absent from the file SHALL be appended. Before writing, the previous
file SHALL be copied to `.env.bak`, and the new file SHALL be written in one step so a crash never leaves it half written.

#### Scenario: Change one value
- **GIVEN** a `.env` with comments and an unknown line `MY_NOTE=1`
- **WHEN** the user changes `VOICE_DTYPE` to `bfloat16`
- **THEN** only that line differs from `.env.bak`, and `MY_NOTE=1` and the comments are still there

#### Scenario: No .env yet
- **WHEN** the user saves a setting and `.env` does not exist
- **THEN** `.env` is created from `.env.example` with that value set

### Requirement: Secrets never leave the companion
Any setting whose name contains `KEY`, `TOKEN`, `SECRET` or `PASSWORD` SHALL never be sent to the page; the panel SHALL
only show whether it is set. Such a value SHALL change only when the user types a new one, and an empty field SHALL
keep the stored value.

#### Scenario: Secret in .env
- **GIVEN** `.env` has `HF_TOKEN=hf_abc`
- **WHEN** the panel loads the settings
- **THEN** no response contains `hf_abc`, and the panel shows `HF_TOKEN` as set

#### Scenario: Saving other settings
- **WHEN** the user saves a change to `WHISPER_MODEL` without touching `HF_TOKEN`
- **THEN** `HF_TOKEN=hf_abc` is still in `.env`

### Requirement: Network exposure stays a manual decision
The panel SHALL show `COMPANION_HOST` read-only, with a line saying it is changed by hand in `.env`. A settings save
that includes `COMPANION_HOST` SHALL be refused and leave `.env` unchanged.

#### Scenario: Host shown read-only
- **WHEN** the user opens the connection group
- **THEN** `COMPANION_HOST` shows its current value with no input, and explains how to change it in `.env`

#### Scenario: A request tries to change the host
- **WHEN** a settings save sends `COMPANION_HOST=0.0.0.0`
- **THEN** it is refused with 400 naming the setting, and `.env` is unchanged

### Requirement: Restart to apply
After settings are saved the panel SHALL say that they apply after a restart and offer *Reiniciar*. While restarting
it SHALL show the progress and reconnect on its own when the server answers again.

#### Scenario: Restart
- **WHEN** the user presses *Reiniciar* after saving `WHISPER_MODEL=medium`
- **THEN** the companion restarts and the status view shows Whisper `medium` once ready

#### Scenario: Bad settings after restart
- **WHEN** the restarted server exits because a setting cannot work (for example a port already in use)
- **THEN** the tray icon is red, and the console shortcut and `.env.bak` let the user recover
