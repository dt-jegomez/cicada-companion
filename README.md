# Cicada local companion

**English** · [中文](README.zh-CN.md) · [Español](README.es.md)

A local server for [Cicada (知了)](https://github.com/wquguru/cicada) on Windows: **it listens, translates and speaks in your own voice, with no cloud services**. Cicada connects to it through its **Other (OpenAI-compatible)** setting, so Cicada itself needs no changes.

> **A separate, unofficial project.** It is made by a contributor to [Cicada](https://github.com/wquguru/cicada), but it is not part of Cicada or of its official releases; it only uses the *Other (OpenAI-compatible)* setting Cicada already offers.

## Download

**[Download `Cicada-Companion-Setup.exe`](https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe)** (Windows 10/11; best with an NVIDIA GPU, also runs on the CPU alone) · [all versions and `SHA256SUMS.txt`](https://github.com/dt-jegomez/cicada-companion/releases) · [project page](https://dt-jegomez.github.io/cicada-companion/)

The installer is not code-signed yet, so Windows may show *"Windows protected your PC"*. First check that its SHA-256 matches the one in `SHA256SUMS.txt` (`Get-FileHash .\Cicada-Companion-Setup.exe`), then choose **More info › Run anyway**. What it installs and downloads: *[With the installer](#with-the-installer-no-python-or-ollama)*. To install it by hand from the source (for development), follow *[Installation](#installation)*.

```
                 Cicada (Windows)
                        │  http://127.0.0.1:8765/v1
                        ▼
         ┌──────── companion ─────────┐
 audio ─►│ faster-whisper (GPU)       │─► text + language
         │ Ollama (qwen3.5:4b)        │─► translation, notes  (no "thinking", native JSON)
 text  ─►│ Chatterbox (optional)      │─► your cloned voice in English ─► VB-Cable ─► the meeting
         └────────────────────────────┘
```

It solves the problems of using Cicada with only Ollama or LM Studio:

| Problem in Cicada | What the companion does |
|---|---|
| Listening: *"this service can't hear audio"* | Receives the audio, transcribes it with Whisper on your GPU and translates it with Ollama |
| *"Thinks first"*: the model reasons and every sentence takes longer | Calls Ollama with `think: false` |
| LM Studio: *"doesn't support JSON, so notes can't be written"* | Uses Ollama's native JSON mode |
| The Windows voice sounds robotic | Speaks in your voice, cloned from a 10–20 s recording |

## Requirements

- Windows 10/11 with an NVIDIA GPU (tested on an RTX 4060 with 8 GB) and recent drivers. Without one it runs on the CPU, without your cloned voice: see *[Without an NVIDIA GPU](#without-an-nvidia-gpu)*.
- Python 3.11: the one from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH* when installing) or, if you have [uv](https://docs.astral.sh/uv/), `install.ps1` installs it with `uv python install 3.11` (≈ 25 MB, for your user only). Python 3.12 or newer does not work: the voice dependencies have no wheels for it.
- [Ollama](https://ollama.com/download) with a local model (`ollama pull qwen3.5:4b`) and **two requests in parallel**, so notes do not hold up translation (see *Latency*):
  ```powershell
  [Environment]::SetEnvironmentVariable('OLLAMA_NUM_PARALLEL', '2', 'User')
  ```
  Then quit Ollama from its tray icon and open it again. The line `OLLAMA_NUM_PARALLEL:2` in `%LOCALAPPDATA%\Ollama\server.log` confirms it.
- Cicada for Windows and, for interpreting, VB-Cable (Cicada's wizard guides you).

## Installation

In PowerShell, inside the repository folder:

```powershell
# Listening + translation only (≈ 1 GB)
powershell -ExecutionPolicy Bypass -File scripts\install.ps1

# With your cloned voice (≈ 4 GB more: PyTorch with CUDA + Chatterbox)
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Voice
```

Start the companion:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

It opens no console: an icon appears next to the clock. **Yellow** while it loads the models (or if one with a fallback failed, such as the voice: Cicada then uses the Windows voice), **green** when it is ready, and **red** if Cicada cannot use it (it stopped, the port is taken, a `.env` setting is invalid or Whisper did not load). Hover over it to see why. Its menu: **Open panel**, **Voices folder**, **View log** and **Quit**. The log is in `logs\companion.log`.

The **panel** is at `http://127.0.0.1:8765/` (double-click the icon). It only answers on your PC, even if `COMPANION_HOST` opens the companion to the network, and it works offline. It has four tabs:

- **Status**: each model (Whisper, voice, OPUS-MT, notes LLM) with its state and device, the video memory in use and the values for Cicada, each with a copy button.
- **Voices**: your samples in `voices\`; record a 10–20 s one in the browser or upload a WAV, FLAC or MP3; listen to it, delete it and hear how it sounds in English.
- **Glossary and settings**: edit `glossary.txt` (applied on save) and the main `.env` settings (the previous copy stays in `.env.bak`), with **Restart** to apply them. Secret values (`*KEY*`, `*TOKEN*`…) are never shown. `COMPANION_HOST` is only changed by hand in `.env`.
- **Log**: the log, **Check** (the same steps as Cicada's **Save and check**: models, translation, JSON and listening) and **Copy report** to ask for help (no secrets, no user folder and nothing said in meetings).

To see everything in one window, as before, use `scripts\start.ps1 -Console` (or **Cicada Companion (consola)** in the Start menu); stop it with Ctrl+C.

The first time, it downloads the Whisper model (≈ 1.6 GB) and, if you enabled the voice, Chatterbox (≈ 3 GB). On load, Whisper runs a test transcription to confirm the GPU works; the panel shows Whisper `cuda` (in the console: `Whisper large-v3-turbo ready on cuda (float16)`). If it says `cpu`, see *Troubleshooting*. While it loads, Cicada gets `503 the companion is loading`. `scripts\smoke-test.ps1` runs the same check as the panel from PowerShell.

### With the installer (no Python or Ollama)

`Cicada-Companion-Setup.exe` (2 MB) installs the companion for your user, without administrator rights, in `%LOCALAPPDATA%\Programs\CicadaCompanion`. Then it downloads what does not fit in it: Python 3.11 (with uv), PyTorch, Whisper, your voice (Chatterbox Turbo), OPUS-MT, llama.cpp with CUDA and the Qwen3.5 4B notes model (2.7 GB). uv, llama.cpp, the notes model and VB-Cable are checked against a fixed SHA-256; Python packages (pip) and Hugging Face models arrive over HTTPS from their services. In total it is about 10 GB and 15 to 40 minutes depending on your connection. At the end it loads each model once, so a driver or GPU that does not work shows up during setup and not in your first meeting. It writes a `.env` with `llama-server`, OPUS-MT, the Turbo voice and notes at the end of the meeting.

The installer and its Start menu entries are in Spanish for now (translating them is a [good first contribution](CONTRIBUTING.md)). The Start menu has **Cicada Companion** (the icon next to the clock, no console), **Cicada Companion (consola)** for diagnosing, **Carpeta de voces** (voices folder) and **Reparar o reinstalar componentes** (repair or reinstall components). At the end, the *Iniciar Cicada Companion ahora* box (start now, ticked) starts it. To update, the installer asks you to close the companion (icon > **Quit**).

Requirements: Windows 10/11 and an NVIDIA GPU with a driver that supports CUDA 12.4 or newer, or, without one, a CPU with 6 cores and 16 GB of RAM (see below). Wizard options: your cloned voice, VB-Cable (if missing; it is a driver, needs administrator rights and a restart), a desktop icon and starting with Windows. If a download fails, the detail is in `install.log` and **Reparar o reinstalar componentes** (Start menu) picks up where it stopped. Uninstalling removes the downloaded components but keeps your `.env`, `glossary.txt` and your voices.

### Without an NVIDIA GPU

When the installer finds no NVIDIA GPU (or `HARDWARE=cpu` in `.env`), everything runs on the CPU: Whisper `small` instead of `large-v3-turbo`, OPUS-MT for translation, the Qwen3.5 2B notes model and notes written when the meeting ends. It downloads no CUDA libraries and no voice, about 3 GB instead of 10. Cicada speaks with the Windows voice: the cloned voice takes 3 times as long as the audio it makes on the CPU, too slow for a meeting.

Measured on 6 cores (an i9-13900HX limited to 6 cores, as a stand-in for a Ryzen 5; a desktop with DDR4 will be somewhat slower):

| Part | On 6 CPU cores |
|---|---|
| Whisper `small` (int8) | 0.4 s per second of audio (`large-v3-turbo`: 1.6 s, slower than real time) |
| Notes, Qwen3.5 2B Q4_K_M | reads 156–176 tokens/s, writes 29 tokens/s: about 2–3 minutes for a 30-minute meeting |
| Cloned voice (Chatterbox Turbo) | 3.1 s per second of speech, 11 s before the first word |

`HARDWARE=auto` (the default) picks the GPU when the NVIDIA driver sees one; `gpu` or `cpu` force it. Any value you set in `.env` still wins over the CPU defaults; values only a GPU can run (`WHISPER_DEVICE=cuda`, `float16`) are replaced. The panel's **Status** tab says when everything runs on the CPU. To install by hand: `scripts\install.ps1 -Cpu`.

To build the installer you need [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`):

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

The result is `dist\Cicada-Companion-Setup.exe`. The versions and checksums of what it downloads are at the top of `installer\install-deps.ps1`. Hugging Face models (Whisper, voice) are stored in your user cache (`%USERPROFILE%\.cache\huggingface`), which the uninstaller leaves alone.

## Set up Cicada

Cicada's first-run wizard only offers Ling, OpenRouter or ZenMux (see [docs/upstream-issues.md](docs/upstream-issues.md)). Close or finish it and set up the companion from **Settings**.

**Settings › AI Service › Other (OpenAI-compatible)**:

| Section | Field | Value |
|---|---|---|
| Translation and notes | URL | `http://127.0.0.1:8765/v1` |
| | key | *(empty)* |
| | Model | `qwen3.5:4b` (the Ollama one) |
| | Notes | Same service |
| Listening | Model | `local-hearing` |
| | URL | *(empty = same as above)* |
| Interpreting voice | Model | `chatterbox` |
| | Voice | `my-voice` (the name of your file in `voices/`) |
| | URL | *(empty = same as above)* |

If you did not install the voice, leave **Interpreting voice › Model** empty: Cicada uses the Windows voice. Press **Save and check** in each section. If something fails, the detail is in `%TEMP%\cicada-debug.log`: look for the line `ai custom: check -> …`. With the companion it should say `hear=ok` and translation should not say `thinks`. Then in **Settings › Interpreting** pick **English** as the target language, and in your meeting app use **CABLE Output** as the microphone.

> If Cicada says it cannot reach `127.0.0.1`, start the companion with `COMPANION_HOST=0.0.0.0` in `.env` and use in Cicada the IP that `ipconfig` shows (for example `http://172.24.128.1:8765/v1`). With `0.0.0.0` other computers on your network can use it too.

## Your voice

1. Record 10–20 seconds of natural speech, with no noise or music. It can be in Spanish (or another language): the model speaks English in your voice.
2. Save it as `voices\my-voice.wav` (`.flac` or `.mp3` also work).
3. In Cicada, **Interpreting voice › Voice**: `my-voice`.

The `voices/` folder is in `.gitignore`: your voice is never uploaded to the repository. Only clone a voice you have the right to use, normally your own.

Settings in `.env`: `VOICE_CFG_WEIGHT=0.3` if the voice is too fast; `0` reduces the accent of the sample's language.

## Video memory (8 GB)

When video memory fills up, Windows silently moves part of the GPU's memory to RAM. `ollama ps` still says `100% GPU`, but everything becomes several times slower. Measured on an 8 GB RTX 4060 Laptop, with Whisper large-v3-turbo, `qwen3.5:4b` (`OLLAMA_NUM_PARALLEL=2`) and Chatterbox loaded together:

| `WHISPER_COMPUTE_TYPE` / `VOICE_DTYPE` | Whisper + voice | Everything loaded | 8 s sentence (median) | Sentence during notes (median) | Voice, 6–7 s sentence |
|---|---|---|---|---|---|
| No voice (baseline) | 2.1 GB | 7.4 GB | 1.1 s | 1.3–4.9 s | — |
| `float16` / `float32` (defaults) | 6.0 GB | 7.7 GB | **10.3 s** | 11.0 s | — |
| `float16` / `bfloat16` | 5.4 GB | 7.7 GB | 3.7 s | 2.6 s | 7.7 s |
| **`int8_float16` / `bfloat16`** | **4.2 GB** | 7.8 GB | **2.5 s** | **1.9 s** | 9.1 s |
| `VOICE_DEVICE=cpu` (i9-13900HX) | — | — | — | — | ≈ 6× the sentence length |

With the voice enabled on an 8 GB card, use in `.env`:

```
WHISPER_COMPUTE_TYPE=int8_float16
VOICE_DTYPE=bfloat16
```

Chatterbox generates at roughly real time: a 3 s sentence takes ≈ 3.5 s to be ready, and it only starts playing when the piece is complete. That is why the companion cuts the first sentence at a clause of ~40 characters (`VOICE_FIRST_PIECE_CHARS`) and generates the rest while that piece plays: the room hears you sooner, at the cost of an occasional pause between pieces. `scripts\interpret-bench.py` measures when the room starts hearing you after you release the key. A voice on the CPU is too slow for interpreting. Other levers, if you need more memory: `WHISPER_MODEL=small` (understands worse) or a smaller Ollama model.

To see usage: `nvidia-smi` and `ollama ps`.

## Latency

### Recommended setup for conversation (8 GB)

If you do not want notes to occupy the GPU during the meeting, you do not need a large language model. A dedicated translation model, [OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-es-en) (Helsinki-NLP, Apache-2.0), translates Spanish↔English on the CPU: 76 MB per direction, 0.08–0.2 s per sentence and no GPU memory. Since it only translates, it never answers a question instead of translating it. In `.env`:

```
NOTES_MODE=final
TRANSLATE_ENGINE=opus-mt
VOICE_ENABLED=true
VOICE_ENGINE=turbo
VOICE_DTYPE=bfloat16
WHISPER_COMPUTE_TYPE=int8_float16
```

The first time, the companion converts the Hugging Face models to CTranslate2 in `models/`. It takes a few seconds and needs PyTorch and `transformers`, which `install.ps1 -Voice` installs. After that it only uses `ctranslate2` and `sentencepiece`. It also answers Cicada's subtitles and its **Save and check**, so **Ollama is not even loaded**. Pairs it does not have (for example, someone speaking French) still go to Ollama.

Measured on an 8 GB RTX 4060 Laptop:

| | qwen3.5:4b in Ollama | **OPUS-MT on CPU** |
|---|---|---|
| Total video memory (Whisper + your voice + translation) | 7.6 GB | **4.2 GB** |
| Others speak 8 s → translated subtitle | 1.7–1.9 s | **0.71–0.73 s** |
| You say 7 s → the room hears you in your voice | 2.65–3.5 s | **1.51–1.68 s** |
| You say 3 s → the room hears you | 3.2–4.8 s | **2.3–2.5 s** |

Quality, with 10 meeting sentences: OPUS-MT translated them all. It is more literal than qwen and gets some terms and idioms wrong ("tercer trimestre" → *third trimester*, "staging" → *tagging*, "quedamos así" → *we'll be like this*). The companion restores the accents on names it copies (Lucía, Andrés).

### If you do not need notes

Cicada writes notes (topics, decisions, tasks) every 45 s and has no option to turn them off. Each update holds Ollama and the GPU for 7–17 s. The companion solves it with `NOTES_MODE` in `.env`:

| `NOTES_MODE` | During the meeting | At the end |
|---|---|---|
| `final` (**recommended**) | empty notes at once, without calling Ollama; the GPU stays free for the conversation | the model writes the full notes |
| `off` | empty notes | empty notes (the meeting ends with no summary) |
| `live` | the model writes every update Cicada asks for | same |

With empty notes (a "—") Cicada shows no error; the notes window just says "—". The companion tells live notes from final ones by the text of Cicada's prompt; if Cicada changes that text, it treats them as live (it never loads the model mid-meeting) and says so once in the log. In `final`, empty notes carry up to 20 phrases from your glossary as names, so Cicada keeps passing them to Whisper. In `final` with `TRANSLATE_ENGINE=opus-mt`, Ollama is not loaded at startup: it loads when the meeting ends.

### Without Ollama: `LLM_ENGINE=llama-server`

With `LLM_ENGINE=llama-server` the companion does not use Ollama: it starts [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) itself with a GGUF file and stops it after `LLAMA_IDLE_SECONDS` (120 s) without requests, so the GPU stays free for the voice. You only need `llama-server.exe` (the CUDA build, with its CUDA DLLs in the same folder) and the model. In `.env`:

```
LLM_ENGINE=llama-server
LLAMA_SERVER_PATH=C:\cicada\llama\llama-server.exe
LLAMA_MODEL_PATH=C:\cicada\models\Qwen3.5-4B-Q4_K_M.gguf
NOTES_MODE=final
TRANSLATE_ENGINE=opus-mt
```

Notes are written constrained by a JSON schema (`companion/notes_schema.py`): at most 4 evidence ids per item, 8 topics, 4 points per topic, and so on. Without that limit a 4B model fills the 6000 tokens Cicada allows with evidence ids and the JSON is cut off. If Cicada changes its notes format, the companion stops recognizing it and asks for plain JSON instead of forcing an outdated one.

Measured with Qwen3.5 4B Q4_K_M (2.7 GB) on an 8 GB RTX 4060 Laptop, with `scripts/notes-models-bench.py`:

| Final notes | CPU, no schema | GPU, no schema | **GPU, with schema** |
|---|---|---|---|
| 4.5 min meeting | 70 s | 18 s | **22 s** |
| Synthetic 30 min meeting | 640 s, JSON cut off | 98 s, JSON cut off | **44 s, valid JSON** |

Cicada waits 90 s for notes, so on the CPU only the short meeting fits (`LLAMA_GPU_LAYERS=0`). With the voice active, notes wait their turn on the GPU, as with Ollama.

`NOTES_ENABLED` is **deprecated**: it is still read when there is no `NOTES_MODE` (`false` = `off`, `true` = `live`), and `NOTES_MODE` wins if both are set.

Measured with `NOTES_MODE=off`, `VOICE_ENGINE=turbo`, `VOICE_DTYPE=bfloat16` and `WHISPER_COMPUTE_TYPE=int8_float16` (7.5 GB), with Cicada asking for notes at the same time:

| | Time |
|---|---|
| Hearing others: 8 s sentence → translated subtitle | 1.7–1.9 s |
| Your voice: you say 7 s in Spanish → the room hears you | **2.65–3.5 s** (median 2.8), pauses ≤ 0.4 s |
| Your voice: you say 3 s → the room hears you | 3.2–4.8 s |

### Final notes when the meeting ends

With `NOTES_MODE=final` the full notes are written when the meeting ends, with the GPU free. Measured on the 8 GB RTX 4060 Laptop with Whisper and the voice loaded (details in `docs/notes-device.md`, repeatable with `scripts\notes-bench.py`):

| | Time | Peak video memory |
|---|---|---|
| 30 min meeting on GPU | ≈ 76 s | 7.77 GB of 8.19 GB |
| 15 min meeting on GPU | ≈ 53 s | 7.32 GB |
| 15 min meeting on CPU | does not finish in 120 s | — |

That is why notes stay on the GPU. Things to know:

- **Cicada waits 90 s per attempt** (and only splits the meeting into parts if it lasts more than 100 min). On 8 GB, a meeting longer than ~35 min may not fit in 90 s and the final notes fail; this cannot be fixed in the companion without making the notes worse (see `docs/upstream-issues.md`).
- The video memory margin is ~0.4 GB. If Ollama warns that it is running out of memory, use `VOICE_DTYPE=bfloat16` (−0.4 GB, same speed).
- Each notes request asks Ollama for its own context: the next power of two ≥ (request characters / 3) + the reserved output tokens, between 8192 and `NOTES_MAX_CTX` (default 32768). A 30 min meeting needs 16384; `OLLAMA_NUM_CTX` (e.g. 2048) still applies only to translations. If the request exceeds `NOTES_MAX_CTX`, the companion trims it and warns in the log that the notes may fail. Ollama reloads the model when the context changes (~3.6 s).

### With notes (`NOTES_MODE=live`)

In this mode, during the meeting, Cicada updates the notes with large requests: about 2000 input tokens and up to 6000 output tokens, taking 7–17 s. If Ollama serves one request at a time, your sentence waits for the notes to finish. The companion recognizes those requests (`max_tokens` ≥ 2000), lets **only one notes request through at a time** and, with `OLLAMA_NUM_PARALLEL=2`, there is always a free slot for translation. Each update leaves a `notes …s` line in the log.

Measured on an 8 GB RTX 4060 with `scripts\contention.py` (8 s sentence, a 2400-token notes request in progress):

| | No notes | Sentence every 2 s during notes (median / worst) | Sentence every 5 s during notes (worst) |
|---|---|---|---|
| Before | 1.1 s | 9.0 s / 12.0 s | 12.0 s |
| `OLLAMA_NUM_PARALLEL=2` + one notes request at a time | 1.1 s | 4.6 s / 6.4 s | 4.9 s |

Translation no longer waits (0.5–0.6 s, also during notes). What remains is Whisper sharing the GPU with Ollama while it writes the notes. To repeat the measurement:

```powershell
.\.venv\Scripts\python.exe scripts\contention.py --no-notes   # baseline
.\.venv\Scripts\python.exe scripts\contention.py              # with notes in progress
```

### Interpreting with your cloned voice

Measured with `scripts\interpret-bench.py`: you say 7 s in Spanish and the room hears about 6 s in English. "The room hears you" counts from when you release the key.

| Setup | Video memory | Translation ready | The room hears you (median, range) | Pauses between pieces |
|---|---|---|---|---|
| Windows voice (no cloned voice) | 5.5 GB | 1.0 s | ≈ 1.2–1.5 s (Cicada log) | — |
| All on GPU, whole sentence | 7.8 GB | 1.2 s | 13.0 s (8.8–21.6) | 0 s |
| All on GPU, short first piece | 7.8 GB | 1–4.5 s | 7.3 s (3.5–9.5) | ≈ 4 s |
| Ollama on CPU, short first piece | 4.2 GB | 2.1 s | 5.4 s (5.1–5.7) | 3–7 s; with notes in progress, **15–25 s** |
| **`VOICE_ENGINE=turbo`**, short first piece | 7.6 GB | 1.0 s | **3.3 s (2.7–3.9)** | 0.3–1.9 s |
| `VOICE_ENGINE=turbo`, whole sentence | 7.6 GB | 1.0 s | 4.2 s (4.2–4.7) | 0 s |

**Chatterbox Turbo** (`VOICE_ENGINE=turbo`, English only, MIT) generates at 0.45× real time, instead of 1.2× like Multilingual. A short piece takes 0.9 s instead of 2.5–3.3 s. If Cicada asks it for another language, the companion answers with an error and Cicada uses the Windows voice. The first time it downloads 3.8 GB.

On an 8 GB GPU, Whisper large-v3-turbo, `qwen3.5:4b` and Chatterbox fit together, but **not while Ollama processes a notes prompt and the voice speaks at the same time**. Then Windows pages the memory and everything stalls: in one measurement the voice stopped at token 32 and Ollama cancelled the notes after 110 s. That is why, with the voice enabled, **the voice and the notes take turns on the GPU** (`companion/turns.py`):
- notes wait while you speak, and for a few seconds of silence after;
- if you speak while notes are being written, the companion cancels them and asks again when there is silence. Cicada just receives them a little later, within its 90 s;
- translations and Whisper do not wait.

Worst case measured with Turbo (notes start 3 s before you speak):

| | The room hears you | Notes |
|---|---|---|
| No turns | stalls (voice stopped, notes cancelled at 110 s) | — |
| The voice waits for the notes | 4.1–11.8 s | 10–33 s |
| **Notes are cancelled and repeated** | **2.9–6.1 s** | **22–25 s** |

With Multilingual, times vary between 4 and 20 s even without notes. `qwen3.5:0.8b` is no way to free memory: it left 3 of 8 sentences untranslated and confused who did what in the notes. **For your voice in meetings, use `VOICE_ENGINE=turbo`**; the Windows voice is still the fastest (≈1.2–1.5 s).

## Glossary

OPUS-MT is literal and gets terms from your work and idioms wrong: "tercer trimestre" becomes *third trimester*, "staging" becomes *tagging* and "quedamos así" becomes *we'll be like this*. A glossary tells the companion how to translate those phrases, and both OPUS-MT and Ollama follow it when they translate what you hear.

Copy `glossary.example.txt` as `glossary.txt` (in the companion's folder, or point `GLOSSARY_PATH` in `.env` to another file; empty = no glossary) and edit it:

```
[es-en]
tercer trimestre = third quarter
staging = staging
quedamos así = let's leave it at that

[en-es]
third quarter = tercer trimestre
```

- Each `[es-en]` section is one direction: language heard → language translated to. One entry per line, `phrase = translation`, split at the first `=`. Lines starting with `#` are comments.
- Case and accents are ignored, and only whole words match: "stage" does not match "staging".
- If two entries overlap, the longer one wins.
- There are no plurals or conjugations: add every form you need.
- Avoid short or generic entries (`es = is`): they would rewrite many sentences. Prefer multi-word phrases or your own terms.
- The file is read again when you save it, without restarting; it works mid-meeting. Badly written lines are skipped and logged with their line number.
- `http://127.0.0.1:8765/health` shows how many entries there are per direction and how many lines were skipped.
- To test it with the real models: `.\.venv\Scripts\python.exe scripts\glossary-check.py`.

It does not cover subtitles answered by Ollama (when OPUS-MT does not have the pair): it only applies to what you hear and to subtitles answered by OPUS-MT.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `Whisper could not start on cuda… Falling back to CPU` | cuBLAS/cuDNN are missing. Reinstall with `scripts\install.ps1`; if it persists, install the [CUDA Toolkit 12](https://developer.nvidia.com/cuda-downloads) |
| Cicada: *can't hear audio* | Listening › Model must be exactly `local-hearing` and the companion must be running |
| Cicada: timeout or error 503 on the first sentence | Wait until the icon is green (or the panel says *Ready*) before using Cicada |
| The icon is red | Hover over it to see why; **View log** shows the detail. If you changed a setting, `.env.bak` has the previous version |
| Slow translations | Check that Ollama is on the GPU (`ollama ps`) and that the `hear …` line in the log shows the `translate` time |
| A sentence takes 10–15 s now and then | It is waiting behind the notes: set `OLLAMA_NUM_PARALLEL=2` (see *Requirements*) and restart Ollama |
| No voice | Without `VOICE_ENABLED=true` the companion answers 404 and Cicada uses the Windows voice. Check the log |

Start with `scripts\start.ps1 -Console -Debug` for more detail. Still stuck? [Open an issue](https://github.com/dt-jegomez/cicada-companion/issues/new/choose) with the panel's **Copy report**.

## How it works

Formats taken from the code of Cicada for Windows (`windows/src/Cicada.Core/Translator.cs`, `Ling.cs`, `AIProviders.cs`):

- **Listening** (`POST /v1/chat/completions` with audio): Cicada sends a 16 kHz WAV in an `input_audio` part and asks for three lines `LANG / ORIGINAL / TRANSLATION`. The companion transcribes with Whisper, uses Cicada's language hint when Whisper is unsure, translates with Ollama and answers in that format. Silence → `ORIGINAL: NONE`.
- **Text** (`POST /v1/chat/completions` without audio): forwarded to Ollama's `/api/chat` with `think: false` and `format: json` when Cicada asks for JSON.
- **Voice** (`POST /v1/audio/speech`): generates sentence by sentence and streams back 24 kHz PCM, which is what Cicada plays.
- **Models** (`GET /v1/models`): marks `local-hearing` with `input_modalities: ["audio", "text"]`, which is how Cicada decides which model can listen.

## Development

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

The tests need no GPU, Whisper or Ollama: they use test doubles with the same messages Cicada sends. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report a problem, propose a change or measure on your GPU.

### End-to-end test (without Cicada)

With the companion running, in another window:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\e2e-hear.ps1                              # Spanish Windows voice
powershell -ExecutionPolicy Bypass -File scripts\e2e-hear.ps1 -Wav my-sentence.wav -Runs 5  # your own recording
```

It generates a sentence with a Windows voice, converts it to 16 kHz mono WAV, sends it the way Cicada does and shows the three lines and the time for Whisper, the translation and the total. The time of each stage comes in the response's `Server-Timing` header. The first run includes loading the model in Ollama. If Windows has no Spanish voice (*Settings › Time & language › Speech › Add voices*), try English → Spanish, which goes through the same stages.

### Publishing a version

The `.github/workflows/release.yml` workflow builds the installer and publishes the release when you push a `v…` tag; nothing needs to be built on your PC.

1. Bump `version` in `pyproject.toml` (for example to `0.2.0`), commit and push to `main`.
2. Try a prerelease first, which does not change the download link:
   ```powershell
   git tag v0.2.0-rc1
   git push origin v0.2.0-rc1
   ```
   **Actions › release** shows each step. The release appears in **Releases** marked *Pre-release*, with `Cicada-Companion-Setup.exe` and `SHA256SUMS.txt`. Install it and check that it starts.
3. Publish the final version with `git tag v0.2.0` and `git push origin v0.2.0`. It becomes *Latest* and the link `releases/latest/download/Cicada-Companion-Setup.exe` (the one in the README and on the page) now downloads this version.

If the tag number does not match `pyproject.toml` or a test fails, the workflow stops and publishes nothing; the log says why. To fix a wrong tag: `git push origin :refs/tags/v0.2.0` and `git tag -d v0.2.0`.

**Withdrawing a bad version:** in **Releases**, edit it and mark it *Pre-release* (or delete it). The download link goes back to the previous version. Then publish the fix with a new number; never reuse a published tag.

## Contributing

Bug reports, measurements on other GPUs, translations and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Problems with Cicada itself belong in [Cicada's repository](https://github.com/wquguru/cicada/issues).

## Licenses

This project: MIT. Components: faster-whisper (MIT), OpenAI's Whisper models (MIT), Chatterbox (MIT), Ollama (MIT). The Ollama model you choose has its own license; check it if you use it with clients.

Cicada belongs to [@wquguru](https://github.com/wquguru) (Apache-2.0); this project is not affiliated.
