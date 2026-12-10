# Spec Delta

## Purpose

Gives the user one local web page, served by the companion itself, to see whether it is ready and how to connect Cicada
to it, and guarantees that this page and its endpoints can only be used from the same machine.

## ADDED Requirements

### Requirement: Panel served by the companion
The companion SHALL serve the panel at `/` on its own port. The page and everything it loads (scripts, styles, icons,
strings) SHALL come from the companion; the page SHALL make no request to any other host.

#### Scenario: Open the panel
- **WHEN** the user opens `http://127.0.0.1:8765/` with the companion running on the default port
- **THEN** the panel loads with no network request outside `127.0.0.1:8765`

#### Scenario: No internet
- **GIVEN** the PC has no internet connection
- **WHEN** the user opens the panel
- **THEN** it loads and works completely

### Requirement: Panel languages
The panel and the tray menu SHALL be available in Spanish and English. The panel SHALL start in Spanish when the
browser's preferred language is Spanish and in English otherwise, and SHALL offer a switch that is remembered in the
browser. Every string SHALL exist in both languages.

#### Scenario: Spanish browser
- **WHEN** the browser's language is `es-CO`
- **THEN** the panel shows Spanish text

#### Scenario: A missing translation
- **WHEN** a panel string exists in one language file and not in the other
- **THEN** the test suite fails, naming the language and the key

### Requirement: Panel only from this machine
Every panel endpoint, including `/`, SHALL answer HTTP 403 unless the connection comes from a loopback address and the
`Host` header is `127.0.0.1`, `localhost` or `[::1]` with the companion's port. This SHALL hold whatever
`COMPANION_HOST` is.

#### Scenario: Another machine on the network
- **GIVEN** `COMPANION_HOST=0.0.0.0`
- **WHEN** a computer on the LAN requests `/` or any `/panel/api/` path
- **THEN** it receives 403 and nothing is read or changed

#### Scenario: DNS rebinding
- **WHEN** a request from this machine arrives with `Host: evil.example:8765`
- **THEN** it receives 403

### Requirement: Changes need the panel's token
Every panel request that changes something (settings, glossary, voices, restart, diagnostics run) SHALL be a `POST`,
`PUT` or `DELETE` carrying the per-run token that the companion embeds in the panel page, and, when an `Origin` header
is present, an origin equal to the panel's own. Otherwise it SHALL answer 403. The companion SHALL send no CORS headers.

#### Scenario: A web page tries to change a setting
- **WHEN** a page from another site open in the user's browser sends a `PUT` to `/panel/api/settings`
- **THEN** the companion answers 403 and `.env` is unchanged

#### Scenario: The panel saves a setting
- **WHEN** the panel sends the change with its token from `http://127.0.0.1:8765`
- **THEN** the change is applied

### Requirement: Cicada endpoints are unchanged by the guard
The local-only rules SHALL apply only to the panel's paths. `/v1/*` and `/health` SHALL keep answering any client they
answer today.

#### Scenario: Cicada on another machine
- **GIVEN** `COMPANION_HOST=0.0.0.0`
- **WHEN** Cicada on another PC calls `/v1/models`
- **THEN** it gets the model list as before

### Requirement: Status view
The panel SHALL show whether the companion is loading, ready or in error, and, for each component (Whisper, voice,
OPUS-MT, notes LLM), whether it is off, loading, ready or failed, with its device (`cuda` or `cpu`), its model name and,
when failed, the error. It SHALL refresh on its own at least every 3 seconds while loading and every 10 seconds after.

#### Scenario: Whisper fell back to the CPU
- **WHEN** Whisper loaded on `cpu` although `WHISPER_DEVICE=cuda`
- **THEN** the panel shows Whisper ready on `cpu` with a warning that it will be slow

#### Scenario: Notes model idle
- **GIVEN** `LLM_ENGINE=llama-server` and the server stopped after being idle
- **THEN** the panel shows the notes LLM as ready and idle, with its GGUF file name

### Requirement: GPU view
The panel SHALL show the GPU name, total VRAM and VRAM in use, read from the NVIDIA driver, and SHALL say so plainly
when no NVIDIA GPU or driver is found instead of failing.

#### Scenario: GPU present
- **WHEN** the panel loads on a PC with an RTX 4060
- **THEN** it shows "NVIDIA GeForce RTX 4060", 8 GB total and the MB in use

#### Scenario: No driver
- **WHEN** `nvidia-smi` is not available
- **THEN** the GPU section says no NVIDIA GPU was found and the rest of the panel works

### Requirement: Connection values for Cicada
The panel SHALL list the values to enter in Cicada's *Other (OpenAI-compatible)* settings — base URL, the translation
and notes model, the listening model, the voice model and each voice name — each with a button that copies it to the
clipboard. The URL SHALL use `127.0.0.1` and the configured port; with `COMPANION_HOST=0.0.0.0` it SHALL also show the
LAN URL and a warning that the companion is reachable from the network.

#### Scenario: Copy the URL
- **WHEN** the user presses the copy button next to the URL
- **THEN** the clipboard holds `http://127.0.0.1:8765/v1` and the button confirms it

#### Scenario: Exposed to the network
- **GIVEN** `COMPANION_HOST=0.0.0.0`
- **THEN** the panel shows both URLs and the network warning
