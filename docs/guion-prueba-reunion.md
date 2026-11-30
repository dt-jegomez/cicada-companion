# Guion de prueba en una reunión (Google Meet)

Unos 20 minutos. Hacen falta dos personas en la reunión, o tú con un segundo dispositivo (el móvil con audífonos)
para oír lo que oye la sala. Ten abierta la consola del companion: cada paso dice qué línea del log mirar.

Anota cada frase en la tabla del final. "Latencia" es el tiempo desde que sueltas la tecla (o el otro termina de
hablar) hasta que se oye tu voz (o aparece el subtítulo). Un cronómetro en el móvil basta.

## 0. Antes de empezar (5 min)

- [ ] El companion está arrancado y dice `ready` en la consola.
- [ ] `/health` muestra el glosario: `(Invoke-RestMethod http://127.0.0.1:8765/health).glossary`.
- [ ] En Cicada › AI Service, **Save and check** sale en verde.
- [ ] En Meet › Configuración › Audio: el micrófono es **CABLE Output (VB-Audio Virtual Cable)**.
- [ ] En Meet, la **cancelación de ruido** está desactivada para la primera ronda (en el paso 5 se prueba activada).
- [ ] La salida de audio de Windows **no** es CABLE Input (Cicada avisa si lo es).
- [ ] Idiomas en Cicada: la reunión en inglés y tú hablas en español.
- [ ] El otro participante (o el segundo dispositivo) te oye.

## 1. Escuchar a los demás: subtítulos en inglés → español

El otro participante lee estas frases en inglés con pausas de 2-3 s. Tú miras los subtítulos de Cicada.
Log: `hear …s audio [en→es] whisper …s + translate …s`.

| # | Frase (la dice el otro) | Qué comprobar |
|---|---|---|
| 1.1 | "Good morning everyone, let's get started." | Frase corta: latencia del subtítulo |
| 1.2 | "We closed the third quarter above target." | Glosario: **tercer trimestre** |
| 1.3 | "Staging is down again, we need a code review before the go-live." | Glosario: **staging**, **revisión de código**, **puesta en producción** |
| 1.4 | "Let's add that as an action item and update the roadmap." | Glosario: **punto de acción**, **hoja de ruta** |
| 1.5 | "Lucía and Andrés will send the report on March 14th for 2,500 dollars." | Nombres con tilde, fecha y cifra copiadas tal cual |
| 1.6 | "Can you share your screen?" | Una pregunta: debe traducirla, no contestarla |

## 2. Interpretación: tú hablas en español → la sala te oye en inglés con tu voz

Mantén pulsado **Ctrl derecho** mientras hablas y suéltalo al terminar. El otro participante anota lo que oye.
Log: `hear …s audio [es→en] …` y después `voice: N chars in X s`.

### 2a. Duración y latencia

| # | Qué decir | Qué comprobar |
|---|---|---|
| 2.1 | "Sí, de acuerdo." (≈1 s) | Frase mínima: ¿llega completa? |
| 2.2 | "Buenos días a todos, gracias por venir." (≈3 s) | Latencia de una frase corta |
| 2.3 | "Ayer revisamos los resultados con el equipo y creemos que podemos entregar el informe el viernes." (≈7 s) | Latencia normal; pausas entre trozos |
| 2.4 | Habla de seguido unos **25 s** sobre tu semana (sin soltar la tecla) | **Corte a los 20 s:** ¿la voz se corta a mitad? Si se corta, anota hasta dónde llegó |

### 2b. Glosario (español → inglés)

| # | Qué decir | Debe sonar |
|---|---|---|
| 2.5 | "Cerramos el tercer trimestre con ventas altas." | "third quarter" (no "trimester") |
| 2.6 | "Lo probamos primero en staging antes del deploy." | "staging" y "deploy" |
| 2.7 | "Agendemos una reunión de seguimiento para el jueves." | "follow-up meeting" |
| 2.8 | "Eso queda pendiente; lo pongo como punto de acción." | "this is still pending", "action item" |
| 2.9 | "Perfecto, quedamos así." | "let's leave it at that" |
| 2.10 | "Cerramos el TERCER TRIMESTRE" y "cerramos el tercer trimestré" (con tilde de más) | Mayúsculas y tildes no importan: igual "third quarter" |

### 2c. Lo difícil

| # | Qué decir | Qué comprobar |
|---|---|---|
| 2.11 | "Le pedí a Lucía que hable con Andrés." | Nombres bien pronunciados |
| 2.12 | "El presupuesto es de dos mil quinientos dólares para el catorce de marzo." | Cifra y fecha correctas |
| 2.13 | "¿Alguien puede compartir pantalla?" | Traduce la pregunta, no la contesta |
| 2.14 | "No sé, la verdad es que estamos un poco cortos de tiempo." | Modismo: ¿suena natural? |
| 2.15 | Dos frases seguidas con 1 s de pausa entre ellas (suelta y vuelve a pulsar) | ¿Se encolan bien o se pisan? |

## 3. Glosario en vivo (sin reiniciar)

1. Di: "Hay que avisar a la mesa de ayuda." Anota cómo sale "mesa de ayuda".
2. Abre `glossary.txt`, añade bajo `[es-en]` la línea `mesa de ayuda = help desk` y guarda.
3. Vuelve a decir la misma frase. Debe sonar "help desk".
4. Si una frase pierde un término, la consola muestra `glossary: lost <término>` y esa frase sale con la traducción
   normal. Anótalo.

## 4. Calidad de la voz

| # | Prueba | Qué comprobar |
|---|---|---|
| 4.1 | Repite la frase 2.3 y pide al otro que la grabe (o grábala tú en el segundo dispositivo) | ¿Suena a ti? ¿metálica, robótica, entrecortada? Nota de 1 a 5 |
| 4.2 | La misma frase con la **cancelación de ruido de Meet activada** | ¿Empeora? Si empeora mucho, el problema es Meet y no el companion |
| 4.3 | Compara con las muestras de `voice-ab/` escuchadas directamente en el PC | ¿La de Meet suena peor que la del archivo? |

## 5. Al terminar

- Copia de la consola del companion las líneas `hear …` y `voice: …` (son los tiempos reales) y pégalas junto a la
  tabla.
- Anota cualquier término que salió mal: es candidato a una entrada nueva del glosario.

## Tabla de resultados

| # | Lo que se oyó / el subtítulo | Latencia (s) | ¿Término correcto? | Calidad de voz (1-5) | Notas |
|---|---|---|---|---|---|
| 1.1 | | | | — | |
| 1.2 | | | | — | |
| 1.3 | | | | — | |
| 1.4 | | | | — | |
| 1.5 | | | | — | |
| 1.6 | | | | — | |
| 2.1 | | | | | |
| 2.2 | | | | | |
| 2.3 | | | | | |
| 2.4 | | | | | |
| 2.5 | | | | | |
| 2.6 | | | | | |
| 2.7 | | | | | |
| 2.8 | | | | | |
| 2.9 | | | | | |
| 2.10 | | | | | |
| 2.11 | | | | | |
| 2.12 | | | | | |
| 2.13 | | | | | |
| 2.14 | | | | | |
| 2.15 | | | | | |
| 3 | | | | — | |
| 4.1 | | | — | | |
| 4.2 | | | — | | |
| 4.3 | | | — | | |
