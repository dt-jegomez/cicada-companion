# Cicada local companion

[English](README.md) · [中文](README.zh-CN.md) · **Español**

Servidor local para [Cicada (知了)](https://github.com/wquguru/cicada) en Windows: **escucha, traduce y habla con tu propia voz sin servicios en la nube**. Se conecta a Cicada por la opción **Other (OpenAI-compatible)**, así que no hace falta modificar Cicada.

> **Proyecto aparte, no oficial.** Lo hace un colaborador de [Cicada](https://github.com/wquguru/cicada), pero no forma parte de Cicada ni de sus versiones oficiales; solo usa la configuración *Other (OpenAI-compatible)* que Cicada ya ofrece. / *A separate, unofficial companion by a Cicada contributor; not part of Cicada or its official releases.*

## Descargar

**[Descargar `Cicada-Companion-Setup.exe`](https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe)** (Windows 10/11; mejor con GPU NVIDIA, también funciona solo con la CPU) · [todas las versiones y `SHA256SUMS.txt`](https://github.com/dt-jegomez/cicada-companion/releases) · [página del proyecto](https://dt-jegomez.github.io/cicada-companion/)

El instalador todavía no está firmado: Windows puede mostrar *"Windows protegió tu PC"*. Comprueba antes que su SHA-256 coincide con el de `SHA256SUMS.txt` (`Get-FileHash .\Cicada-Companion-Setup.exe`) y luego elige **Más información › Ejecutar de todas formas**. Qué instala y qué descarga: *[Con el instalador](#con-el-instalador-sin-python-ni-ollama)*. Si prefieres instalarlo a mano desde el código (para desarrollar), sigue *[Instalación](#instalación)*.

```
                 Cicada (Windows)
                        │  http://127.0.0.1:8765/v1
                        ▼
         ┌──────── companion ─────────┐
 audio ─►│ faster-whisper (GPU)       │─► texto + idioma
         │ Ollama (qwen3.5:4b)        │─► traducción, actas  (sin "thinking", JSON nativo)
 texto ─►│ Chatterbox (opcional)      │─► tu voz clonada en inglés ─► VB-Cable ─► la reunión
         └────────────────────────────┘
```

Resuelve los tres problemas de usar Cicada solo con Ollama o LM Studio:

| Problema en Cicada | Qué hace el companion |
|---|---|
| Listening: *"this service can't hear audio"* | Recibe el audio, lo transcribe con Whisper en tu GPU y lo traduce con Ollama |
| *"Thinks first"*: el modelo razona y cada frase tarda más | Llama a Ollama con `think: false` |
| LM Studio: *"doesn't support JSON, so notes can't be written"* | Usa el modo JSON nativo de Ollama |
| La voz de Windows suena robótica | Habla con tu voz clonada a partir de 10–20 s de grabación |

## Requisitos

- Windows 10/11 con GPU NVIDIA (probado para una RTX 4060 de 8 GB) y drivers recientes. Sin ella funciona en la CPU, sin tu voz clonada: mira *[Sin GPU NVIDIA](#sin-gpu-nvidia)*.
- Python 3.11: el de [python.org](https://www.python.org/downloads/) (marca *Add python.exe to PATH* al instalar) o, si tienes [uv](https://docs.astral.sh/uv/), `install.ps1` lo instala solo con `uv python install 3.11` (≈ 25 MB, solo para tu usuario). Python 3.12 o superior no sirve: faltan wheels de las dependencias de la voz.
- [Ollama](https://ollama.com/download) con un modelo local (`ollama pull qwen3.5:4b`) y **dos pedidos en paralelo**, para que las actas no frenen la traducción (ver *Latencia*):
  ```powershell
  [Environment]::SetEnvironmentVariable('OLLAMA_NUM_PARALLEL', '2', 'User')
  ```
  Después cierra Ollama desde el ícono de la bandeja y ábrelo de nuevo. Lo confirma la línea `OLLAMA_NUM_PARALLEL:2` en `%LOCALAPPDATA%\Ollama\server.log`.
- Cicada para Windows y, para la interpretación, VB-Cable (el asistente de Cicada te guía).

## Instalación

En PowerShell, dentro de la carpeta del repositorio:

```powershell
# Solo escucha + traducción (≈ 1 GB)
powershell -ExecutionPolicy Bypass -File scripts\install.ps1

# Con tu voz clonada (≈ 4 GB más: PyTorch con CUDA + Chatterbox)
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Voice
```

Arranca el companion:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

No abre ninguna consola: aparece un icono junto al reloj. **Amarillo** mientras carga los modelos (o si falló uno que tiene sustituto, como la voz: Cicada usa entonces la de Windows), **verde** cuando está listo y **rojo** si Cicada no puede usarlo (se detuvo, el puerto está ocupado, un ajuste de `.env` no vale o Whisper no cargó). Pasa el ratón por encima para ver el motivo. Su menú: **Abrir panel**, **Carpeta de voces**, **Ver registro** y **Salir**. El registro queda en `logs\companion.log`.

El **panel** está en `http://127.0.0.1:8765/` (doble clic en el icono). Solo responde en tu PC, aunque `COMPANION_HOST` abra el companion a la red, y funciona sin internet. Tiene cuatro pestañas:

- **Estado**: cada modelo (Whisper, voz, OPUS-MT, LLM de actas) con su estado y dispositivo, la VRAM en uso y los valores para Cicada, cada uno con un botón para copiarlo.
- **Voces**: tus muestras de `voices\`; grabar una de 10 a 20 s en el navegador o subir un WAV, FLAC o MP3; escucharla, borrarla y probar cómo suena en inglés.
- **Glosario y ajustes**: editar `glossary.txt` (se aplica al guardar) y los ajustes principales de `.env` (la copia anterior queda en `.env.bak`), con **Reiniciar** para aplicarlos. Los valores secretos (`*KEY*`, `*TOKEN*`…) nunca se muestran. `COMPANION_HOST` solo se cambia a mano en `.env`.
- **Registro**: el log, **Comprobar** (los mismos pasos que **Save and check** de Cicada: modelos, traducción, JSON y escucha) y **Copiar informe** para pedir ayuda (sin secretos, sin tu carpeta de usuario y sin lo que se dijo en reuniones).

Para verlo todo en una ventana, como antes, usa `scripts\start.ps1 -Console` (o **Cicada Companion (consola)** en el menú Inicio); se detiene con Ctrl+C.

La primera vez descarga el modelo de Whisper (≈ 1,6 GB) y, si activaste la voz, Chatterbox (≈ 3 GB). Al cargar, Whisper hace una transcripción de prueba para confirmar que la GPU funciona; el panel muestra Whisper `cuda` (en la consola: `Whisper large-v3-turbo ready on cuda (float16)`). Si dice `cpu`, mira *Solución de problemas*. Mientras carga, Cicada recibe `503 the companion is loading`. `scripts\smoke-test.ps1` hace la misma comprobación que el panel desde PowerShell.

### Con el instalador (sin Python ni Ollama)

`Cicada-Companion-Setup.exe` (2 MB) instala el companion para tu usuario, sin permisos de administrador, en `%LOCALAPPDATA%\Programs\CicadaCompanion`. Después descarga lo que no cabe en él: Python 3.11 (con uv), PyTorch, Whisper, tu voz (Chatterbox Turbo), OPUS-MT, llama.cpp con CUDA y el modelo de actas Qwen3.5 4B (2,7 GB). uv, llama.cpp, el modelo de actas y VB-Cable se verifican contra un SHA-256 fijo; los paquetes de Python (pip) y los modelos de Hugging Face llegan por HTTPS desde sus servicios. En total son unos 10 GB y de 15 a 40 minutos según tu conexión. Al final carga cada modelo una vez, así que un driver o una GPU que no sirven aparecen al instalar y no en tu primera reunión. Escribe un `.env` con `llama-server`, OPUS-MT, voz Turbo y actas al terminar la reunión.

El menú Inicio tiene **Cicada Companion** (el icono junto al reloj, sin consola), **Cicada Companion (consola)** para diagnosticar, **Carpeta de voces** y **Reparar o reinstalar componentes**. Al terminar, la casilla *Iniciar Cicada Companion ahora* (marcada) lo arranca. Para actualizar, el instalador te pide cerrar el companion (icono > **Salir**).

Requisitos: Windows 10/11 y una GPU NVIDIA con un driver que soporte CUDA 12.4 o más, o, sin ella, una CPU de 6 núcleos y 16 GB de RAM (mira abajo). Opciones del asistente: tu voz clonada, VB-Cable (si falta; es un driver, pide administrador y reiniciar), icono en el escritorio y arrancar con Windows. Si una descarga falla, el detalle queda en `install.log` y **Reparar o reinstalar componentes** (menú Inicio) retoma donde se quedó. Al desinstalar se borran los componentes descargados, pero se conservan tu `.env`, `glossary.txt` y tus voces.

### Sin GPU NVIDIA

Cuando el instalador no encuentra una GPU NVIDIA (o con `HARDWARE=cpu` en `.env`), todo corre en la CPU: Whisper `small` en lugar de `large-v3-turbo`, OPUS-MT para traducir, el modelo de actas Qwen3.5 2B y actas al terminar la reunión. No descarga las librerías de CUDA ni la voz: unos 3 GB en lugar de 10. Cicada habla con la voz de Windows: en la CPU la voz clonada tarda 3 veces lo que dura el audio, demasiado para una reunión.

Medido con 6 núcleos (un i9-13900HX limitado a 6 núcleos, en lugar de un Ryzen 5; un escritorio con DDR4 irá algo más lento):

| Pieza | Con 6 núcleos de CPU |
|---|---|
| Whisper `small` (int8) | 0,4 s por segundo de audio (`large-v3-turbo`: 1,6 s, más lento que el tiempo real) |
| Actas, Qwen3.5 2B Q4_K_M | lee 156–176 tokens/s, escribe 29 tokens/s: unos 2–3 minutos para una reunión de 30 minutos |
| Voz clonada (Chatterbox Turbo) | 3,1 s por segundo de voz, 11 s hasta la primera palabra |

`HARDWARE=auto` (por defecto) usa la GPU cuando el driver de NVIDIA ve una; `gpu` o `cpu` lo fuerzan. Cualquier valor que pongas en `.env` sigue mandando sobre los de la CPU; los que solo puede ejecutar una GPU (`WHISPER_DEVICE=cuda`, `float16`) se reemplazan. La pestaña **Estado** del panel avisa cuando todo corre en la CPU. Para instalar a mano: `scripts\install.ps1 -Cpu`.

Para generar el instalador hace falta [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`):

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

El resultado queda en `dist\Cicada-Companion-Setup.exe`. Las versiones y checksums de lo que descarga están en la parte alta de `installer\install-deps.ps1`. Los modelos de Hugging Face (Whisper, voz) se guardan en la caché de tu usuario (`%USERPROFILE%\.cache\huggingface`), que el desinstalador no toca.

## Configurar Cicada

El asistente de primer inicio de Cicada solo ofrece Ling, OpenRouter o ZenMux (ver [docs/upstream-issues.md](docs/upstream-issues.md)). Ciérralo o termínalo y configura el companion desde **Settings**.

**Settings › AI Service › Other (OpenAI-compatible)**:

| Sección | Campo | Valor |
|---|---|---|
| Translation and notes | URL | `http://127.0.0.1:8765/v1` |
| | key | *(vacío)* |
| | Model | `qwen3.5:4b` (el de Ollama) |
| | Notes | Same service |
| Listening | Model | `local-hearing` |
| | URL | *(vacío = same as above)* |
| Interpreting voice | Model | `chatterbox` |
| | Voice | `mi-voz` (el nombre de tu archivo en `voices/`) |
| | URL | *(vacío = same as above)* |

Si no instalaste la voz, deja vacío **Interpreting voice › Model**: Cicada usa la voz de Windows. Presiona **Save and check** en cada sección. Si algo falla, el detalle está en `%TEMP%\cicada-debug.log`: busca la línea `ai custom: check -> …`. Con el companion debería decir `hear=ok` y la traducción no debería decir `thinks`. Luego en **Settings › Interpreting** elige **English** como idioma de destino, y en tu app de reuniones usa **CABLE Output** como micrófono.

> Si Cicada dice que no alcanza `127.0.0.1`, inicia el companion con `COMPANION_HOST=0.0.0.0` en `.env` y usa en Cicada la IP que muestra `ipconfig` (por ejemplo `http://172.24.128.1:8765/v1`). Con `0.0.0.0` otros equipos de tu red también pueden usarlo.

## Tu voz

1. Graba 10–20 segundos hablando con naturalidad, sin ruido ni música. Puede ser en español: el modelo habla inglés con tu voz.
2. Guárdalo como `voices\mi-voz.wav` (también sirve `.flac` o `.mp3`).
3. En Cicada, **Interpreting voice › Voice**: `mi-voz`.

La carpeta `voices/` está en `.gitignore`: tu voz nunca se sube al repositorio.

Ajustes en `.env`: `VOICE_CFG_WEIGHT=0.3` si la voz va muy rápida; `0` reduce el acento del idioma de la muestra.

## Memoria de video (8 GB)

Cuando la VRAM se llena, Windows pasa parte de la memoria de la GPU a la RAM sin avisar. `ollama ps` sigue diciendo `100% GPU`, pero todo se vuelve varias veces más lento. Medido en una RTX 4060 Laptop de 8 GB, con Whisper large-v3-turbo, `qwen3.5:4b` (`OLLAMA_NUM_PARALLEL=2`) y Chatterbox cargados a la vez:

| `WHISPER_COMPUTE_TYPE` / `VOICE_DTYPE` | Whisper + voz | Todo cargado | Frase de 8 s (mediana) | Frase durante un acta (mediana) | Voz, frase de 6–7 s |
|---|---|---|---|---|---|
| Sin voz (referencia) | 2,1 GB | 7,4 GB | 1,1 s | 1,3–4,9 s | — |
| `float16` / `float32` (valores por defecto) | 6,0 GB | 7,7 GB | **10,3 s** | 11,0 s | — |
| `float16` / `bfloat16` | 5,4 GB | 7,7 GB | 3,7 s | 2,6 s | 7,7 s |
| **`int8_float16` / `bfloat16`** | **4,2 GB** | 7,8 GB | **2,5 s** | **1,9 s** | 9,1 s |
| `VOICE_DEVICE=cpu` (i9-13900HX) | — | — | — | — | ≈ 6× el largo de la frase |

Con la voz activada en una tarjeta de 8 GB, usa en `.env`:

```
WHISPER_COMPUTE_TYPE=int8_float16
VOICE_DTYPE=bfloat16
```

Chatterbox genera más o menos a tiempo real: una frase de 3 s tarda ≈ 3,5 s en estar lista, y solo empieza a sonar cuando el trozo está completo. Por eso el companion corta la primera oración en una cláusula de ~40 caracteres (`VOICE_FIRST_PIECE_CHARS`) y genera el resto mientras ese trozo suena: la sala te escucha antes, a cambio de alguna pausa entre trozos. `scripts\interpret-bench.py` mide cuándo empieza a escucharte la sala después de soltar la tecla. La voz en CPU no sirve para interpretar. Otras palancas, si hace falta más memoria: `WHISPER_MODEL=small` (entiende peor) o un modelo de Ollama más chico.

Para ver el uso: `nvidia-smi` y `ollama ps`.

## Latencia

### Configuración recomendada para conversar (8 GB)

Si no quieres que las actas ocupen la GPU durante la reunión, no hace falta un modelo de lenguaje grande. Un modelo de traducción dedicado, [OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-es-en) (Helsinki-NLP, Apache-2.0), traduce español↔inglés en CPU: pesa 76 MB por dirección, tarda 0,08–0,2 s por frase y no usa memoria de GPU. Como solo traduce, nunca responde una pregunta en lugar de traducirla. En `.env`:

```
NOTES_MODE=final
TRANSLATE_ENGINE=opus-mt
VOICE_ENABLED=true
VOICE_ENGINE=turbo
VOICE_DTYPE=bfloat16
WHISPER_COMPUTE_TYPE=int8_float16
```

La primera vez, el companion convierte los modelos de Hugging Face a CTranslate2 en `models/`. Tarda unos segundos y necesita PyTorch y `transformers`, que instala `install.ps1 -Voice`. Después solo usa `ctranslate2` y `sentencepiece`. También responde los subtítulos de Cicada y su **Save and check**, así que **Ollama ni siquiera se carga**. Los pares que no tiene (por ejemplo, alguien que habla francés) siguen yendo a Ollama.

Medido en una RTX 4060 Laptop de 8 GB:

| | qwen3.5:4b en Ollama | **OPUS-MT en CPU** |
|---|---|---|
| VRAM total (Whisper + tu voz + traducción) | 7,6 GB | **4,2 GB** |
| Los demás hablan 8 s → subtítulo traducido | 1,7–1,9 s | **0,71–0,73 s** |
| Dices 7 s → la sala te escucha con tu voz | 2,65–3,5 s | **1,51–1,68 s** |
| Dices 3 s → la sala te escucha | 3,2–4,8 s | **2,3–2,5 s** |

Calidad, con 10 frases de reunión: OPUS-MT las tradujo todas. Es más literal que qwen y falla con algunos términos y modismos ("tercer trimestre" → *third trimester*, "staging" → *tagging*, "quedamos así" → *we'll be like this*). Las tildes de los nombres que copia (Lucía, Andrés) las repone el companion.

### Si las actas no te interesan

Cicada escribe actas (notas de la reunión: temas, decisiones, tareas) cada 45 s y no tiene opción para apagarlas. Cada acta ocupa Ollama y la GPU durante 7–17 s. El companion lo resuelve con `NOTES_MODE` en `.env`:

| `NOTES_MODE` | Durante la reunión | Al terminar |
|---|---|---|
| `final` (**recomendado**) | acta vacía al instante, sin llamar a Ollama; la GPU queda para la conversación | el modelo escribe el acta completa |
| `off` | acta vacía | acta vacía (la reunión termina sin resumen) |
| `live` | el modelo escribe cada acta que Cicada pide | igual |

Con acta vacía (un "—") Cicada no muestra error; la ventana de notas solo dice "—". El companion distingue las actas en vivo de las finales por el texto del prompt de Cicada; si Cicada cambia ese texto, las trata como en vivo (nunca carga el modelo a mitad de reunión) y lo avisa una vez en el log. En `final`, las actas vacías llevan hasta 20 frases de tu glosario como nombres, para que Cicada las siga pasando a Whisper. En `final` con `TRANSLATE_ENGINE=opus-mt`, Ollama no se carga al arrancar: se carga cuando termina la reunión.

### Sin Ollama: `LLM_ENGINE=llama-server`

Con `LLM_ENGINE=llama-server` el companion no usa Ollama: arranca por su cuenta [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) con un archivo GGUF y lo detiene tras `LLAMA_IDLE_SECONDS` (120 s) sin pedidos, así que la GPU queda libre para la voz. Solo hacen falta `llama-server.exe` (la versión CUDA, junto con sus DLL de CUDA en la misma carpeta) y el modelo. En `.env`:

```
LLM_ENGINE=llama-server
LLAMA_SERVER_PATH=C:\cicada\llama\llama-server.exe
LLAMA_MODEL_PATH=C:\cicada\models\Qwen3.5-4B-Q4_K_M.gguf
NOTES_MODE=final
TRANSLATE_ENGINE=opus-mt
```

Las actas se escriben limitadas por un esquema JSON (`companion/notes_schema.py`): como máximo 4 ids de evidencia por elemento, 8 temas, 4 puntos por tema, etc. Sin ese límite un modelo de 4B llena los 6000 tokens que Cicada permite con ids de evidencia y el JSON queda cortado. Si Cicada cambia el formato de sus actas, el companion deja de reconocerlo y pide JSON simple en vez de forzar uno obsoleto.

Medido con Qwen3.5 4B Q4_K_M (2,7 GB) en una RTX 4060 Laptop de 8 GB, con `scripts/notes-models-bench.py`:

| Acta final | CPU, sin esquema | GPU, sin esquema | **GPU, con esquema** |
|---|---|---|---|
| Reunión de 4,5 min | 70 s | 18 s | **22 s** |
| Reunión sintética de 30 min | 640 s, JSON cortado | 98 s, JSON cortado | **44 s, JSON válido** |

Cicada espera 90 s por las actas, así que en CPU solo cabe la reunión corta (`LLAMA_GPU_LAYERS=0`). Con la voz activa las actas esperan su turno en la GPU, igual que con Ollama.

`NOTES_ENABLED` está **obsoleto**: se sigue leyendo si no hay `NOTES_MODE` (`false` = `off`, `true` = `live`), y `NOTES_MODE` gana si están los dos.

Medido con `NOTES_MODE=off`, `VOICE_ENGINE=turbo`, `VOICE_DTYPE=bfloat16` y `WHISPER_COMPUTE_TYPE=int8_float16` (7,5 GB), con Cicada pidiendo actas al mismo tiempo:

| | Tiempo |
|---|---|
| Escuchar a los demás: frase de 8 s → subtítulo traducido | 1,7–1,9 s |
| Tu voz: dices 7 s en español → la sala te escucha | **2,65–3,5 s** (mediana 2,8), pausas ≤ 0,4 s |
| Tu voz: dices 3 s → la sala te escucha | 3,2–4,8 s |

### Actas finales al terminar la reunión

Con `NOTES_MODE=final` el acta completa se escribe cuando termina la reunión, con la GPU libre. Medido en la RTX 4060 Laptop de 8 GB con Whisper y la voz cargados (detalle en `docs/notes-device.md`, repetible con `scripts\notes-bench.py`):

| | Tiempo | Pico de VRAM |
|---|---|---|
| Reunión de 30 min en GPU | ≈ 76 s | 7,77 GB de 8,19 GB |
| Reunión de 15 min en GPU | ≈ 53 s | 7,32 GB |
| Reunión de 15 min en CPU | no termina en 120 s | — |

Por eso las actas se quedan en la GPU. Cosas a saber:

- **Cicada espera 90 s por intento** (y solo parte la reunión en trozos si dura más de 100 min). En 8 GB, una reunión de más de ~35 min puede no entrar en 90 s y el acta final fallar; no se puede arreglar en el companion sin empeorar el acta (ver `docs/upstream-issues.md`).
- El margen de VRAM es de ~0,4 GB. Si Ollama avisa que se queda sin memoria, usa `VOICE_DTYPE=bfloat16` (−0,4 GB, misma velocidad).
- Cada acta pide su propio contexto a Ollama: la siguiente potencia de dos ≥ (caracteres del pedido / 3) + los tokens de salida reservados, entre 8192 y `NOTES_MAX_CTX` (por defecto 32768). Una reunión de 30 min necesita 16384; `OLLAMA_NUM_CTX` (p. ej. 2048) sigue valiendo solo para las traducciones. Si el pedido pasa de `NOTES_MAX_CTX`, el companion lo recorta y avisa en el log que el acta puede fallar. Ollama recarga el modelo al cambiar de contexto (~3,6 s).

### Con actas (`NOTES_MODE=live`)

En este modo, durante la reunión, Cicada actualiza las actas con pedidos grandes: unos 2000 tokens de entrada y hasta 6000 de salida, que tardan 7–17 s. Si Ollama atiende de a un pedido, tu frase espera a que termine el acta. El companion reconoce esos pedidos (`max_tokens` ≥ 2000), deja pasar **una sola acta a la vez** y, con `OLLAMA_NUM_PARALLEL=2`, siempre queda un lugar libre para traducir. Cada acta deja en el log una línea `notes …s`.

Medido en una RTX 4060 de 8 GB con `scripts\contention.py` (frase de 8 s, un acta de 2400 tokens en curso):

| | Sin actas | Frase cada 2 s durante el acta (mediana / peor) | Frase cada 5 s durante el acta (peor) |
|---|---|---|---|
| Antes | 1,1 s | 9,0 s / 12,0 s | 12,0 s |
| `OLLAMA_NUM_PARALLEL=2` + una acta a la vez | 1,1 s | 4,6 s / 6,4 s | 4,9 s |

La traducción ya no espera (0,5–0,6 s también durante el acta). Lo que queda es Whisper compartiendo la GPU con Ollama mientras escribe el acta. Para repetir la medición:

```powershell
.\.venv\Scripts\python.exe scripts\contention.py --no-notes   # línea base
.\.venv\Scripts\python.exe scripts\contention.py              # con un acta en curso
```

### Interpretación con tu voz clonada

Medido con `scripts\interpret-bench.py`: dices 7 s en español y la sala escucha unos 6 s en inglés. "La sala te escucha" cuenta desde que sueltas la tecla.

| Configuración | VRAM | Traducción lista | La sala te escucha (mediana, rango) | Pausas entre trozos |
|---|---|---|---|---|
| Voz de Windows (sin voz clonada) | 5,5 GB | 1,0 s | ≈ 1,2–1,5 s (log de Cicada) | — |
| Todo en GPU, oración entera | 7,8 GB | 1,2 s | 13,0 s (8,8–21,6) | 0 s |
| Todo en GPU, primer trozo corto | 7,8 GB | 1–4,5 s | 7,3 s (3,5–9,5) | ≈ 4 s |
| Ollama en CPU, primer trozo corto | 4,2 GB | 2,1 s | 5,4 s (5,1–5,7) | 3–7 s; con un acta en curso, **15–25 s** |
| **`VOICE_ENGINE=turbo`**, primer trozo corto | 7,6 GB | 1,0 s | **3,3 s (2,7–3,9)** | 0,3–1,9 s |
| `VOICE_ENGINE=turbo`, oración entera | 7,6 GB | 1,0 s | 4,2 s (4,2–4,7) | 0 s |

**Chatterbox Turbo** (`VOICE_ENGINE=turbo`, solo inglés, MIT) genera a 0,45× tiempo real, en vez de 1,2× como Multilingual. Un trozo corto tarda 0,9 s en vez de 2,5–3,3 s. Si Cicada le pide otro idioma, el companion responde con error y Cicada usa la voz de Windows. La primera vez descarga 3,8 GB.

En una GPU de 8 GB, Whisper large-v3-turbo, `qwen3.5:4b` y Chatterbox caben juntos, pero **no mientras Ollama procesa el prompt de un acta y la voz habla al mismo tiempo**. En ese caso Windows pagina la memoria y todo se traba: en una medición, la voz se detuvo en el token 32 y Ollama canceló el acta a los 110 s. Por eso, con la voz activada, **la voz y las actas se turnan en la GPU** (`companion/turns.py`):
- el acta espera mientras hablas, y unos segundos de silencio después;
- si hablas mientras se escribe un acta, el companion la cancela y la vuelve a pedir cuando hay silencio. Cicada solo la recibe un poco más tarde, dentro de sus 90 s;
- las traducciones y Whisper no esperan.

Peor caso medido con Turbo (el acta empieza 3 s antes de que hables):

| | La sala te escucha | Acta |
|---|---|---|
| Sin turnos | se traba (voz detenida, acta cancelada a los 110 s) | — |
| La voz espera al acta | 4,1–11,8 s | 10–33 s |
| **El acta se cancela y se repite** | **2,9–6,1 s** | **22–25 s** |

Con Multilingual los tiempos varían entre 4 y 20 s aun sin actas. `qwen3.5:0.8b` no sirve para liberar memoria: dejó 3 de 8 frases sin traducir y confundió quién hacía qué en el acta. **Para tu voz en reuniones, usa `VOICE_ENGINE=turbo`**; la voz de Windows sigue siendo la más rápida (≈1,2–1,5 s).

## Glosario

OPUS-MT es literal y falla con términos de tu trabajo y con modismos: "tercer trimestre" sale *third trimester*, "staging" sale *tagging* y "quedamos así" sale *we'll be like this*. Un glosario le dice al companion cómo traducir esas frases, y las respeta tanto OPUS-MT como Ollama cuando traduce lo que oyes.

Copia `glossary.example.txt` como `glossary.txt` (en la carpeta del companion, o apunta `GLOSSARY_PATH` en `.env` a otro archivo; vacío = sin glosario) y edítalo:

```
[es-en]
tercer trimestre = third quarter
staging = staging
quedamos así = let's leave it at that

[en-es]
third quarter = tercer trimestre
```

- Cada sección `[es-en]` es una dirección: idioma que se oye → idioma al que se traduce. Una entrada por línea, `frase = traducción`, dividida en el primer `=`. Las líneas con `#` son comentarios.
- Se ignoran mayúsculas y tildes, y solo coinciden palabras completas: "stage" no coincide con "staging".
- Si dos entradas se solapan, gana la más larga.
- No hay plurales ni conjugaciones: añade cada forma que necesites.
- Evita entradas cortas o genéricas (`es = is`): reescribirían muchas frases. Mejor frases de varias palabras o términos propios.
- El archivo se vuelve a leer al guardarlo, sin reiniciar; sirve en plena reunión. Las líneas mal escritas se saltan y se anotan en el log con su número.
- `http://127.0.0.1:8765/health` muestra cuántas entradas hay por dirección y cuántas líneas se saltaron.
- Para probarlo con los modelos reales: `.\.venv\Scripts\python.exe scripts\glossary-check.py`.

No cubre los subtítulos que responde Ollama (cuando OPUS-MT no tiene el par): solo se aplica a lo que oyes y a los subtítulos que responde OPUS-MT.

## Solución de problemas

| Síntoma | Causa probable y arreglo |
|---|---|
| `Whisper could not start on cuda… Falling back to CPU` | Faltan cuBLAS/cuDNN. Reinstala con `scripts\install.ps1`; si persiste, instala el [CUDA Toolkit 12](https://developer.nvidia.com/cuda-downloads) |
| Cicada: *can't hear audio* | Listening › Model debe ser exactamente `local-hearing` y el companion debe estar corriendo |
| Cicada: timeout o error 503 en la primera frase | Espera a que el icono esté verde (o el panel diga *Listo*) antes de usar Cicada |
| El icono está rojo | Pasa el ratón por encima para ver el motivo; **Ver registro** muestra el detalle. Si cambiaste un ajuste, `.env.bak` tiene la versión anterior |
| Traducciones lentas | Revisa que Ollama esté en GPU (`ollama ps`) y que la línea `hear …` del log muestre el tiempo de `translate` |
| Una frase tarda 10–15 s cada tanto | Está esperando detrás de las actas: configura `OLLAMA_NUM_PARALLEL=2` (ver *Requisitos*) y reinicia Ollama |
| La voz no suena | Sin `VOICE_ENABLED=true` el companion responde 404 y Cicada usa la voz de Windows. Revisa el log |

Inicia con `scripts\start.ps1 -Console -Debug` para ver más detalle.

## Cómo funciona

Formatos tomados del código de Cicada para Windows (`windows/src/Cicada.Core/Translator.cs`, `Ling.cs`, `AIProviders.cs`):

- **Escucha** (`POST /v1/chat/completions` con audio): Cicada envía un WAV de 16 kHz en una parte `input_audio` y pide tres líneas `LANG / ORIGINAL / TRANSLATION`. El companion transcribe con Whisper, usa la pista de idioma de Cicada cuando Whisper duda, traduce con Ollama y responde en ese formato. Silencio → `ORIGINAL: NONE`.
- **Texto** (`POST /v1/chat/completions` sin audio): se reenvía a `/api/chat` de Ollama con `think: false` y `format: json` cuando Cicada pide JSON.
- **Voz** (`POST /v1/audio/speech`): genera frase por frase y devuelve PCM de 24 kHz en streaming, que es lo que Cicada reproduce.
- **Modelos** (`GET /v1/models`): marca `local-hearing` con `input_modalities: ["audio", "text"]`, que es como Cicada decide qué modelo puede escuchar.

## Desarrollo

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

Los tests no necesitan GPU, Whisper ni Ollama: usan dobles de prueba con los mismos mensajes que envía Cicada.

### Prueba de punta a punta (sin Cicada)

Con el companion corriendo, en otra ventana:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\e2e-hear.ps1                         # voz de Windows en español
powershell -ExecutionPolicy Bypass -File scripts\e2e-hear.ps1 -Wav mi-frase.wav -Runs 5  # tu propia grabación
```

Genera una frase con una voz de Windows, la convierte a WAV de 16 kHz mono, la envía igual que Cicada y muestra las tres líneas y el tiempo de Whisper, de la traducción y el total. Los tiempos de cada etapa vienen en el header `Server-Timing` de la respuesta. La primera vuelta incluye la carga del modelo en Ollama. Si Windows no tiene voz en español (*Configuración › Hora e idioma › Voz › Agregar voces*), prueba inglés → español, que pasa por las mismas etapas.

### Publicar una versión

El workflow `.github/workflows/release.yml` arma el instalador y publica la release cuando subes un tag `v…`; no hace falta compilar nada en tu PC.

1. Sube `version` en `pyproject.toml` (por ejemplo a `0.2.0`), haz commit y súbelo a `main`.
2. Prueba primero con una prerelease, que no cambia el enlace de descarga:
   ```powershell
   git tag v0.2.0-rc1
   git push origin v0.2.0-rc1
   ```
   En **Actions › release** verás el paso a paso. La release aparece en **Releases** marcada como *Pre-release*, con `Cicada-Companion-Setup.exe` y `SHA256SUMS.txt`. Instálala y comprueba que arranca.
3. Publica la versión final con `git tag v0.2.0` y `git push origin v0.2.0`. Pasa a ser *Latest* y el enlace `releases/latest/download/Cicada-Companion-Setup.exe` (el del README y de la página) ya baja esta versión.

Si el número del tag no coincide con `pyproject.toml` o falla un test, el workflow se detiene y no publica nada; el registro dice el motivo. Para corregir un tag mal puesto: `git push origin :refs/tags/v0.2.0` y `git tag -d v0.2.0`.

**Retirar una versión mala:** en **Releases**, edítala y márcala como *Pre-release* (o bórrala). El enlace de descarga vuelve a la versión anterior. Después publica el arreglo con un número nuevo; no reutilices un tag ya publicado.

## Contribuir

Son bienvenidos los reportes de problemas, las mediciones en otras GPUs, las traducciones y los pull requests: mira [CONTRIBUTING.md](CONTRIBUTING.md). Los problemas de Cicada en sí van en [su repositorio](https://github.com/wquguru/cicada/issues).

## Licencias

Este proyecto: MIT. Componentes: faster-whisper (MIT), modelos Whisper de OpenAI (MIT), Chatterbox (MIT), Ollama (MIT). El modelo de Ollama que elijas tiene su propia licencia; revísala si lo usas con clientes.

Cicada es de [@wquguru](https://github.com/wquguru) (Apache-2.0); este proyecto no está afiliado.
