# Spec Delta

## Purpose

Lets the companion run on Windows without a visible console, showing its state through an icon in the notification
area and giving the user a menu to reach the panel, the voices folder and the log, or to quit.

## ADDED Requirements

### Requirement: Start without a console
Starting the companion from the Start menu, the desktop shortcut or the Windows start-up folder SHALL show no console
window at any moment. The server and every program it starts (such as `llama-server` or `nvidia-smi`) SHALL run
without a window.

#### Scenario: Start from the Start menu
- **WHEN** the user clicks the *Cicada Companion* shortcut
- **THEN** no console window appears, and the tray icon appears within 5 seconds

#### Scenario: The notes model starts during a meeting
- **GIVEN** the companion runs with `LLM_ENGINE=llama-server` and was started from the tray
- **WHEN** a request starts `llama-server`
- **THEN** no console window appears

### Requirement: Tray icon shows the state
The tray icon SHALL be green when the server is ready with every configured model loaded; yellow while it starts or
loads, or when it is ready but a model with a fallback failed (voice, OPUS-MT, notes LLM); red when Cicada cannot use
it: the server stopped or could not start, or Whisper failed. The tooltip SHALL name the state and, unless green, the
reason in one line.

#### Scenario: Normal start
- **WHEN** the companion starts and every configured model loads
- **THEN** the icon is yellow until the server reports ready, then green

#### Scenario: A model with a fallback fails
- **GIVEN** `VOICE_ENABLED=true`
- **WHEN** the voice model fails to load and the rest loads
- **THEN** the icon stays yellow after loading, its tooltip says the voice failed and Cicada uses the Windows voice,
  and Cicada's endpoints keep answering as today

#### Scenario: Whisper fails
- **WHEN** Whisper fails to load on both the GPU and the CPU
- **THEN** the icon is red and its tooltip says listening does not work

#### Scenario: The port is taken
- **WHEN** another program already listens on `COMPANION_PORT`
- **THEN** the icon turns red and its tooltip says the port is in use

#### Scenario: The server crashes
- **WHEN** the server process exits without being asked to
- **THEN** the icon turns red and the last log lines stay in the log file

### Requirement: Tray menu
The tray icon's menu SHALL offer, in the user's language, *Abrir panel* (opens the panel in the default browser),
*Carpeta de voces* (opens the voices folder in Explorer, creating it if missing), *Ver registro* (opens the log file),
and *Salir* (stops the server and every process it started, then removes the icon). A double click SHALL open the panel.

#### Scenario: Quit
- **WHEN** the user chooses *Salir*
- **THEN** the server, any `llama-server` it started, and the tray icon are gone within 10 seconds, and the port is free

#### Scenario: Open the panel while loading
- **WHEN** the user chooses *Abrir panel* while the icon is yellow
- **THEN** the browser opens the panel, which shows the loading progress

### Requirement: One companion at a time
Only one companion SHALL run per Windows user. Starting it again while one runs SHALL open the running companion's
panel and exit, without starting a second server.

#### Scenario: Second start
- **GIVEN** the companion is running
- **WHEN** the user clicks the Start-menu shortcut again
- **THEN** the panel opens in the browser and there is still one tray icon and one server process

### Requirement: Restart on request
The supervisor SHALL restart the server when the server asks for it (the panel's *Reiniciar*), re-reading `.env`, and
SHALL show yellow during the restart. A server started without the supervisor SHALL report that it cannot restart
itself.

#### Scenario: Restart from the panel
- **WHEN** the user saves settings and presses *Reiniciar*
- **THEN** the server stops, starts again with the new `.env`, the icon goes yellow then green, and the panel reconnects

#### Scenario: Started from a terminal
- **GIVEN** the server was started with `python -m companion`
- **WHEN** the panel asks for a restart
- **THEN** the request is refused with a message saying to restart it by hand, and the server keeps running

### Requirement: Log file
The server's log, including library warnings and progress output, SHALL be written to `logs\companion.log` in the
install folder. The file SHALL be rotated at start when it exceeds 5 MB, keeping the 3 previous files.

#### Scenario: Log survives a crash
- **WHEN** the server crashes
- **THEN** `logs\companion.log` holds the lines written before the crash, including the error

#### Scenario: Rotation
- **GIVEN** `logs\companion.log` is larger than 5 MB
- **WHEN** the companion starts
- **THEN** it is renamed to `companion.log.1` (older files shift, the fourth is deleted) and a new file starts

### Requirement: Models load after the server answers
The server SHALL accept requests before its models finish loading. While loading, every `/v1/*` endpoint SHALL answer
HTTP 503 with an OpenAI-style error saying the companion is loading; `/health` and the panel SHALL answer normally and
report the loading state.

#### Scenario: Cicada asks during start-up
- **WHEN** Cicada sends `/v1/chat/completions` while Whisper is still loading
- **THEN** it receives 503 with `{"error": {"message": "the companion is loading, try again in a moment", ...}}`

#### Scenario: Ready
- **WHEN** every configured model has loaded or failed
- **THEN** `/v1/*` endpoints answer as before this change, and `/health` reports `state: "ready"`

### Requirement: Console mode stays available
The install SHALL keep a way to run the companion in a visible console with its log on screen, for troubleshooting.

#### Scenario: Console shortcut
- **WHEN** the user opens *Cicada Companion (consola)* from the Start menu, or runs `scripts\start.ps1 -Console`
- **THEN** the server runs in a console window as before this change, with no tray icon

#### Scenario: Start script default
- **WHEN** the user runs `scripts\start.ps1` without parameters
- **THEN** the tray companion starts without a console and the script returns
