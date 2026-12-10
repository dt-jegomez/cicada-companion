# Spec Delta

## Purpose

Lets the user manage the voice samples the companion clones from the panel: see which ones exist, add a new one by
recording or uploading it, listen to it, and hear how the cloned voice sounds before using it in a meeting.

## ADDED Requirements

### Requirement: List voices
The panel SHALL list every voice sample in `VOICES_DIR` (`.wav`, `.flac`, `.mp3`) with its name as Cicada expects it
(the file name without extension), its length in seconds and a warning when it is shorter than 10 s or longer than 30 s.

#### Scenario: Two samples
- **GIVEN** `voices/mi-voz.wav` (15 s) and `voices/corta.mp3` (6 s)
- **WHEN** the user opens *Voces*
- **THEN** both are listed by name, and `corta` shows the too-short warning

#### Scenario: Empty folder
- **WHEN** the folder has no samples
- **THEN** the panel says so and explains how to add one

### Requirement: Record a sample in the browser
The panel SHALL record from the microphone the browser chooses, show the elapsed time and the level, stop on its own at
30 s, and save the recording as a 16-bit mono WAV in `VOICES_DIR` under a name the user types.

#### Scenario: Record and save
- **WHEN** the user records 15 s and saves it as `mi-voz`
- **THEN** `voices/mi-voz.wav` exists and appears in the list

#### Scenario: Microphone refused
- **WHEN** the browser denies microphone access
- **THEN** the panel says recording needs microphone permission and that uploading a file still works

### Requirement: Upload a sample
The panel SHALL accept an uploaded `.wav`, `.flac` or `.mp3` file of at most 20 MB and save it in `VOICES_DIR`.

#### Scenario: Wrong type
- **WHEN** the user uploads `voz.m4a`
- **THEN** the upload is refused with a message listing the accepted types, and nothing is saved

#### Scenario: Too large
- **WHEN** the upload is larger than 20 MB
- **THEN** it is refused and nothing is saved

### Requirement: Safe voice names
A voice name SHALL contain only letters, digits, `-` and `_` (1–40 characters). Saving SHALL never write outside
`VOICES_DIR`, and SHALL ask before replacing an existing sample of the same name.

#### Scenario: Path in the name
- **WHEN** a save request names the voice `..\..\.env`
- **THEN** it is refused with 400 and no file is written

#### Scenario: Name taken
- **GIVEN** `voices/mi-voz.wav` exists
- **WHEN** the user saves another recording as `mi-voz`
- **THEN** the panel asks for confirmation, and replaces the file only when the request says to replace

### Requirement: Play and delete a sample
The panel SHALL play any listed sample, and SHALL delete one only after the user confirms.

#### Scenario: Play
- **WHEN** the user presses play next to `mi-voz`
- **THEN** the browser plays `voices/mi-voz.wav`

#### Scenario: Delete
- **WHEN** the user deletes `corta` and confirms
- **THEN** `voices/corta.mp3` is gone from the folder and the list

### Requirement: Try the cloned voice in English
When the voice is enabled and loaded, the panel SHALL let the user type a sentence (prefilled with an English example)
and hear it spoken with a chosen sample through `/v1/audio/speech`, in English whatever language Cicada last asked for.
A new or replaced sample SHALL be used without restarting.

#### Scenario: Try a new voice
- **WHEN** the user saves `mi-voz` and presses *Probar* with "We will ship the new version on Friday."
- **THEN** the browser plays that sentence in English with the cloned voice

#### Scenario: Voice off
- **GIVEN** `VOICE_ENABLED=false` or the voice model failed to load
- **THEN** *Probar* is disabled and the panel says why

### Requirement: Speech language from the request
`/v1/audio/speech` SHALL accept an optional `language` field. When present it SHALL be the language spoken; when absent
the endpoint SHALL behave as before (`VOICE_LANGUAGE`, else the language Cicada last translated into, else English).

#### Scenario: Panel asks for English after Spanish subtitles
- **GIVEN** Cicada last asked for translations into Spanish
- **WHEN** the panel calls `/v1/audio/speech` with `language: "en"`
- **THEN** the voice speaks English
