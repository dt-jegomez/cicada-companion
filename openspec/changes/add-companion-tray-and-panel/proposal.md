# Proposal

## Why

The installed companion's only interface is a PowerShell console full of log lines (`scripts\start.ps1`, started by
the Start-menu shortcuts). To know whether it is ready, which device a model landed on, or which values to type in
Cicada, the owner has to read that log; to add a voice, fix the glossary or change a setting they have to find and edit
files under `%LOCALAPPDATA%\Programs\CicadaCompanion`. Now that release `v0.1.0-rc2` installs and runs on a real PC,
the next obstacle for a non-developer is this missing interface.

## What Changes

- **No console**: the shortcuts start a small supervisor with `pythonw.exe` (no window). It shows an icon in the
  Windows notification area and runs the server as a hidden child process whose output goes to a log file.
- **Tray icon**: green = ready with every model; yellow = loading, or ready but a model with a fallback failed (voice,
  OPUS-MT, notes LLM); red = Cicada cannot use it (the server stopped or could not start, or Whisper failed). Menu: *Abrir panel*, *Carpeta de voces*, *Ver registro*, *Salir*. A second start does not run a
  second companion: it opens the panel.
- **Models load in the background**: the server answers as soon as it starts, so the panel can show the loading. While
  loading, the `/v1/*` endpoints answer `503` with an OpenAI-style error instead of refusing the connection.
- **Web panel at `http://127.0.0.1:<port>/`**, served by the companion itself, with no CDN or external request, in
  Spanish and English:
  1. *Estado y conexión*: ready or not; each model (Whisper, voice, OPUS-MT, notes LLM) with its state and device; GPU
     name and VRAM use; the values to enter in Cicada, each with a copy button.
  2. *Voces*: list `voices/`; record 10–20 s in the browser or upload a file; play it back; try how it sounds in English
     through `/v1/audio/speech`.
  3. *Glosario y ajustes*: edit `glossary.txt` (applied at once, as today) and the main `.env` settings in a form, keeping
     comments and unknown lines; *Reiniciar* applies them. Secret-like values are never sent to the page.
  4. *Registro y diagnóstico*: view the log; run the checks of `scripts\smoke-test.ps1` from a button; copy a report
     (versions, GPU, settings without secrets or user paths, check results, last log lines) to ask for help.
- **Local-only panel**: every panel endpoint refuses requests that do not come from this machine, carry a foreign
  `Host`/`Origin`, or lack the panel's per-run token, also when `COMPANION_HOST=0.0.0.0`. Cicada's `/v1/*` endpoints
  keep their current behavior.
- `/v1/audio/speech` accepts an optional `language` field (ignored by Cicada) so the panel can ask for English.
- **New dependencies**: `pystray` and `Pillow` in `requirements.txt`.
- **Installer**: shortcuts point at `.venv\Scripts\pythonw.exe -m companion.tray`; a new *Cicada Companion (consola)*
  shortcut keeps the old console for troubleshooting; `AppMutex` stops an update while the companion runs.
  `scripts\start.ps1` starts the tray by default and keeps the console with `-Console`.

Not in scope: authentication for Cicada's `/v1/*` endpoints, remote administration, auto-update, a native (non-web)
window, more panel languages than Spanish and English, and editing advanced settings that are not in the form (they
stay editable in `.env` by hand).

## Capabilities

### New Capabilities
- `background-tray`: how the companion runs without a console — supervisor, hidden server process, tray icon states and
  menu, single instance, restart, log file, background model loading, and the shortcuts and start script that launch it.
- `control-panel`: the local web page — how it is served, its languages, the local-only access rules for every panel
  endpoint, and the status and connection view.
- `voice-library`: managing the cloned-voice samples in `voices/` from the panel — list, record, upload, play, try.
- `settings-editor`: editing `glossary.txt` and `.env` from the panel without losing the user's text or exposing
  secrets, and restarting to apply.
- `companion-diagnostics`: the log viewer, the in-panel version of the smoke test, and the help report.

### Modified Capabilities
<!-- None: meeting-notes and translation-glossary keep their requirements. The glossary file format and its reload on
     change are reused as they are. -->

## Impact

- **Base**: built on branch `claude/companion-page-public-repo-8e18f6` (PR dt-jegomez/cicada-companion#1), which brings
  the installer; that PR should merge first.
- New code: `companion/tray.py` (supervisor + tray), `companion/panel/` (routes, access guard, settings schema, `.env`
  editor, diagnostics, static `index.html`/`app.js`/`style.css`/`i18n/{es,en}.json`), `companion/status.py`.
- Touched: `companion/server.py` (background loading, 503 while loading, panel mount, `language` on speech),
  `companion/__main__.py` (supervised mode, restart exit code), `companion/voice.py` (rescan of new voice files),
  `requirements.txt`, `installer/cicada-companion.iss`, `scripts/start.ps1`, `.gitignore` (`logs/`), `README.md`,
  `voices/README.md`, `SECURITY.md`.
- Tests: new pytest files for the panel endpoints, the access guard, the `.env` editor and the diagnostics; existing tests
  that rely on loading inside start-up wait for the ready state.
- Behavior change for Cicada: during start-up it now gets `503 companion is loading` instead of "connection refused".
