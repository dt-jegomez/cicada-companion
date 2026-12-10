# Tasks

## 1. Dependencies and scaffolding

- [x] 1.1 Add `pystray>=0.19` and `Pillow>=10` to `requirements.txt`; verify `.venv\Scripts\python -m pip install -r requirements.txt` installs them and `python -c "import pystray, PIL"` succeeds
- [x] 1.2 Create `companion/panel/` (`__init__.py`, `guard.py`, `settings_schema.py`, `dotenv_edit.py`, `diagnostics.py`, `static/`) and `companion/status.py` as empty modules, add `logs/` and `.env.bak` to `.gitignore`; verify `pytest` still passes

## 2. Background loading and status

- [x] 2.1 Add `companion/status.py` (overall state + per-component state, device, model, seconds, error) and fill it from the existing loads in `server.py` without changing their log lines; add a `ready_client` test fixture that waits for `state == ready`; verify the existing tests pass using it
- [x] 2.2 Move model loading from the `lifespan` body to a background task, and answer `/v1/*` with 503 `service_unavailable` while loading; verify new tests: a request during a slow fake load gets 503 with the loading message, and the same request after ready gets 200
- [x] 2.3 Add `state` and `components` to `/health` (keeping `ok` and the existing fields), including `running`/`idle` for `llama-server`; verify `test_health_shows_the_glossary` still passes and a new test checks a failed voice shows `failed` with its error
- [x] 2.4 Move the start-up checks in `__main__.py` (GGUF file, `llama-server` path, engine names) into `Settings.validate()` used by both start-up and the panel; verify a test for each error message

## 3. Supervisor and tray

- [x] 3.1 Add `--supervised` and `RESTART_EXIT_CODE = 3` to `companion/__main__.py`; verify a test that the restart route exits with 3 only when supervised and answers 409 otherwise
- [x] 3.2 Write `companion/tray.py`: single-instance mutex (`Local\CicadaCompanionTray`, second start opens the panel), log rotation (5 MB × 3), child start with `CREATE_NO_WINDOW` + job object + output to `logs\companion.log`, restart on exit code 3, health polling → icon state; verify unit tests with a fake child and fake health (states yellow → green, failed voice → yellow with reason, failed Whisper → red, crash → red, port in use → red with reason, rotation keeps 3 files)
- [x] 3.3 Draw the icons with Pillow (base glyph + green/yellow/red dot), add `scripts/make-icon.py` and commit `companion/panel/static/icon.ico`; build the menu (*Abrir panel*, *Carpeta de voces*, *Ver registro*, *Salir*, double click = panel) with labels from the panel's i18n files; verify a test that every menu label key exists in `es.json` and `en.json`
- [x] 3.4 Make *Salir* stop the child and wait (10 s, then kill) before removing the icon; verify on Windows: after *Salir*, `Get-NetTCPConnection -LocalPort 8765` finds nothing and no `python`/`llama-server` process of the companion remains
- [x] 3.5 Add a test that every `subprocess` call in `companion/` passes `CREATE_NO_WINDOW` on Windows (including `nvidia-smi`); verify it fails if the flag is removed from `llama_server.py`

## 4. Panel shell and local-only guard

- [x] 4.1 Implement `guard.py` (loopback client, allowed `Host`, token + `Origin` on POST/PUT/DELETE) and mount the panel router, `/` page (token in a `<meta>` tag) and `/panel/static`; verify tests in `tests/test_panel_guard.py`: LAN client → 403, `Host: evil.example:8765` → 403, PUT without token → 403, PUT with foreign `Origin` → 403, no `Access-Control-Allow-Origin` in any response, `/v1/models` from a LAN client still 200
- [x] 4.2 Build `index.html`, `style.css`, `app.js` with the four tabs, the language switch and `data-i18n` strings in `i18n/es.json` and `i18n/en.json`; add a test that both files have the same keys and every `data-i18n` key in `index.html`/`app.js` exists; verify by opening the panel offline (Wi-Fi off) and checking the browser's network tab shows only `127.0.0.1:8765`

## 5. Status and connection

- [x] 5.1 `GET /panel/api/status`: overall state, components, GPU (`nvidia-smi` with timeout, cached 2 s, "no GPU" when missing) and the Cicada values (URL, LAN URL + warning with `0.0.0.0`, models, voice names); verify tests with a fake `nvidia-smi` output, a missing `nvidia-smi`, and `COMPANION_HOST=0.0.0.0`
- [ ] 5.2 *Estado* tab: components with device and errors, CPU-fallback warning for Whisper, GPU bar, copy buttons (`navigator.clipboard`), refresh every 3 s while loading and 10 s after; verify by hand on the RTX 4060: yellow → green matches the tray, and pasting each copied value into Cicada passes *Save and check*

## 6. Voices

- [x] 6.1 Voice routes: list (name, type, seconds, warnings), audio, save (`PUT`, name rule, path inside `VOICES_DIR`, type sniffing, 20 MB cap, `replace` flag, atomic write) and delete; verify tests in `tests/test_panel_voices.py` for each spec scenario, including `..\..\.env` → 400 and nothing written
- [x] 6.2 Accept an optional `language` in `/v1/audio/speech`; verify a test where Cicada last asked for Spanish and `language: "en"` makes the fake voice speak English, and the existing speech tests pass
- [ ] 6.3 *Voces* tab: list with play/delete, recorder (`getUserMedia` → 16-bit mono WAV, level meter, timer, stop at 30 s), upload, *Probar* with an English sentence (disabled with reason when the voice is off or failed); verify by hand: record 15 s, save as `mi-voz`, play it, and *Probar* speaks English with it without restarting
- [x] 6.4 Update `voices/README.md` to mention the panel; verify it reads correctly in the installed folder

## 7. Glossary and settings

- [x] 7.1 Glossary routes: read, save atomically (created from `glossary.example.txt` if missing), answer entries per direction and skipped line numbers, read-only when `GLOSSARY_PATH` is empty; verify tests, including that a translation after the save uses the new term with no restart
- [x] 7.2 `dotenv_edit.py`: parse, merge (existing line / after commented example / append), quote when needed, `.env.bak`, atomic write, mtime conflict → 409; verify tests in `tests/test_panel_settings.py` with a `.env` holding comments, an unknown line, a commented example and a BOM: only the changed lines differ
- [x] 7.3 `settings_schema.py` (the form's settings, groups, kinds, choices) and the settings routes: masked secrets, validation through `Settings.from_env` + `Settings.validate()`, nothing saved on any error; verify tests: `HF_TOKEN=hf_abc` never appears in any response and survives a save, `WHISPER_BEAM_SIZE=cinco` → field error and file unchanged, missing GGUF → error, a save with `COMPANION_HOST` → 400 and file unchanged
- [x] 7.4 *Glosario y ajustes* tab: glossary editor with results, grouped form, `COMPANION_HOST` read-only with the `.env` hint, *Reiniciar* with progress and auto-reconnect; verify by hand: change `WHISPER_MODEL` to `medium`, restart, the status shows `medium`; restore `large-v3-turbo`

## 8. Log and diagnostics

- [x] 8.1 Log route: tail of `logs\companion.log` (default 500 lines, level filter), "log is in the terminal" when there is no file; verify tests with a temp log
- [x] 8.2 `diagnostics.run_checks()`: the four checks of `smoke-test.ps1` with the configured models, each with time and message, all run even if one fails, refused while loading; verify tests against the app with fakes, plus a test that the step names match those in `scripts/smoke-test.ps1`
- [x] 8.3 Report builder with redaction (secrets, `%USERPROFILE%`, heard text in `hear` lines); verify a test with a log containing a user path and a `hear` line, and a `.env` with `HF_TOKEN`: the report contains none of them
- [x] 8.4 *Registro* tab: log view that follows new lines, filter, *Comprobar*, *Copiar informe*; verify by hand that the copied report pasted in a text editor has no user name

## 9. Installer, start script and docs

- [x] 9.1 `installer/cicada-companion.iss`: shortcuts to `pythonw.exe -m companion.tray` with the icon, new *Cicada Companion (consola)* shortcut, `AppMutex=CicadaCompanionTray`, `{app}\logs` in `[UninstallDelete]`, a start checkbox at the end of Setup checked by default; verify `installer\build.ps1` compiles
- [x] 9.2 `scripts/start.ps1`: tray by default, `-Console` for the old behavior, `-Debug` in both; verify both modes by hand
- [x] 9.3 Update `README.md` (panel, tray, console mode, where the log is) and `SECURITY.md` (the panel is local-only; `/v1/*` still is not); verify the README's steps match the installed shortcuts

## 10. End-to-end on the owner's PC

- [ ] 10.1 Build the installer, install over rc2 on the RTX 4060 PC; verify: no console appears, the icon goes yellow → green, the panel's four tabs work, *Comprobar* passes, `scripts\smoke-test.ps1` passes, Cicada's *Save and check* passes, and a short test meeting (`docs/guion-prueba-reunion.md`) runs with subtitles and voice
- [ ] 10.2 From another PC on the LAN with `COMPANION_HOST=0.0.0.0`: `/` and `/panel/api/settings` → 403, `/v1/models` → 200; then set `COMPANION_HOST` back to `127.0.0.1`
- [ ] 10.3 Run Setup again while the companion runs; verify Setup asks to close it, and after *Salir* the update completes with `.env`, `glossary.txt` and `voices/` intact

## Workflow follow-up

- Release as `v0.1.0-rc3` once PR dt-jegomez/cicada-companion#1 is merged and this change is implemented.
- Archive the change after review; verify `openspec/specs/` gains the five new capabilities.
