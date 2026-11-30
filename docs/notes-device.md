# Medición de las actas finales (GPU frente a CPU)

Medición de la tarea 4.1 de `add-notes-at-meeting-end`. Reproducible con `scripts/notes-bench.py`.

La medición descartó el ajuste `NOTES_DEVICE` que se había pensado: la CPU no sirve para actas finales, así que las actas se quedan en la GPU y el ajuste no existe.

## Condiciones

- Portátil: i9-13900HX, 64 GB de RAM, RTX 4060 Laptop de 8 GB (8188 MiB).
- El companion corría a la vez con Whisper large-v3-turbo y la voz Chatterbox Turbo (float32) cargados: unos 3,0-3,8 GB de VRAM ocupados antes de cada prueba (5,8 GB con Ollama descargado y todo cargado en el momento de empezar).
- Ollama, `qwen3.5:4b`, `/api/chat` con `stream: false`, `think: false`, `format: json`, `temperature 0.2`, `num_predict 6000`.
- Prompt de acta final con la estructura de Cicada (`Notes.Prompt`/`Format` con `final=true`) sobre una transcripción sintética es/en de 15 min (138 líneas) y 30 min (277 líneas), una línea cada 5-8 s.
- Una pasada por configuración; se aborta a los 120 s. El modelo se descargó tras cada prueba.

## Resultados

| Dispositivo | Reunión | num_ctx | Tokens prompt | Total | Prompt | Generación | JSON | Pico VRAM |
|---|---|---|---|---|---|---|---|---|
| GPU | 30 min | 2048 | n/d | error 400 | - | - | - | 7390 MiB |
| GPU | 30 min | 8192 | n/d (> 8192) | error 400 | - | - | - | 7702 MiB |
| GPU | 30 min | 16384 | 9259 | **75,8 s** (carga 3,6 s) | 3,0 s | 4256 tok en 69,2 s (61,5 tok/s) | válido, 8 temas | 7769 MiB |
| GPU | 15 min | 8192 | 5015 | **52,8 s** (carga 3,6 s) | 1,7 s | 3033 tok en 47,4 s (64,0 tok/s) | válido, 5 temas | 7316 MiB |
| CPU (`num_gpu=0`) | 30 min | 8192 | - | error 400 | - | - | - | sin cambio (3,0 GB) |
| CPU (`num_gpu=0`) | 30 min | 16384 | - | **abortado a 120 s** | - | - | - | sin cambio |
| CPU (`num_gpu=0`) | 15 min | 8192 | - | **abortado a 120 s** | - | - | - | sin cambio |

Notas:

- En GPU el modelo cupo entero en VRAM (`size_vram == size`, 3,5-3,9 GB según el contexto): no hubo offload parcial. El pico de 7,77 GB sobre 8,19 GB deja solo ~0,4 GB de margen con el companion cargado.
- El pico de VRAM en CPU es el de línea base (el modelo no toca la GPU).
- La RAM del proceso `ollama` no se midió de forma fiable (el script solo suma el `WorkingSet` de procesos `ollama*` y devolvió ~83 MB, que no refleja el runner); no se usa.
- Las líneas sintéticas son cortas (~30 tokens por línea con el prefijo `[Ln mm:ss quién]`). Una reunión real con frases más largas gastará más tokens por línea.

## ¿Trunca OLLAMA_NUM_CTX=2048?

No trunca en silencio: esta versión de Ollama **rechaza** la petición con HTTP 400 (`the prompt is longer than the context length currently available to the model`). Con 2048 (y con 8192) el acta final de 30 min falla; hace falta 16384 (el prompt de 30 min son ~9300 tokens más hasta 6000 de salida). Incluso 15 min (5000 tokens de prompt) no cabe en 2048.

## Conclusión

- **GPU**: un acta final de 30 min se genera en ~76 s y una de 15 min en ~53 s, con el companion cargado. Cabe en los 90 s de Cicada, pero con poco margen en 30 min (la salida de ~4300 tokens a ~62 tok/s domina el tiempo; reuniones más largas o con más contenido pasarían de 90 s).
- **CPU**: **supera los 80 s también para 30 min, y ni siquiera 15 min terminó en 120 s** (abortado). No cabe en los 90 s de Cicada ni de lejos; no es viable para actas finales.
- La condición de la tarea 4.1 se cumple (CPU > 80 s).

## Recomendación

- Las actas finales van en la **GPU**; no hay ajuste de dispositivo (`NOTES_DEVICE` se descartó por esta medición).
- La CPU solo sería razonable para actas cortas o si se acepta que el acta final llegue muy tarde.
- Vigilar la VRAM: con Whisper + voz cargados quedan ~0,4 GB de margen en 8 GB durante el acta con `num_ctx` 16384 (`VOICE_DTYPE=bfloat16` libera ~0,4 GB).

## `num_ctx` de las actas finales

- Usar **16384** como mínimo para actas finales de hasta 30 min (8192 no basta: el prompt ya son ~9300 tokens).
- Pasarlo **por petición** (`options.num_ctx` en cada `/api/chat` del acta final), no cambiando `OLLAMA_NUM_CTX`: la traducción sigue con 2048 y cambiar el valor global la ralentizaría y cambiaría su huella de VRAM. Ollama recarga el modelo cuando cambia el contexto, así que el acta final paga una carga (~3,6 s aquí) y la traducción otra después.
- Para reuniones más largas, calcular el contexto con ~4 caracteres por token más la salida reservada, o troceado por partes como hace Cicada (`part`).
