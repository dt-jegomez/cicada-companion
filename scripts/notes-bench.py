"""Mide el acta final (estilo Cicada) con Ollama en CPU y GPU.

Uso: python scripts/notes-bench.py [--model qwen3.5:4b] [--runs cpu:30:8192,gpu:30:8192,...]
Cada run es dispositivo:minutos:num_ctx. Llama a /api/chat directamente y descarga
el modelo despues de cada run. Aborta un run que pase de --limit segundos.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time

import httpx

HOST = "http://127.0.0.1:11434"

ES = [
    "Vale, empecemos con el estado del proyecto de {t}.",
    "Creo que {t} va retrasado dos semanas por el tema de {u}.",
    "Necesitamos cerrar {t} antes del viernes, si no se complica {u}.",
    "Yo me encargo de revisar {t} con el equipo de {u}.",
    "El cliente pidió cambios en {t}, sobre todo en {u}.",
    "¿Podemos mover la entrega de {t} al lunes?",
    "De acuerdo, entonces dejamos {t} para la siguiente iteración.",
    "El presupuesto de {u} no alcanza para {t}.",
]
EN = [
    "So the main risk with {t} is that {u} is still unclear.",
    "I think we should ship {t} first and then look at {u}.",
    "Let's put {t} on the roadmap for next quarter, together with {u}.",
    "The latency in {t} is caused by {u}, mostly.",
    "Can you send me the numbers for {t} by tomorrow?",
    "We agreed that {u} will own {t} from now on.",
    "Okay, I'll write up the plan for {t} and share it today.",
]
TOPICS = ["la migración", "el onboarding", "la facturación", "el piloto con Acme",
          "el panel de métricas", "la API de pagos", "el soporte nocturno", "la auditoría de seguridad",
          "el rediseño web", "la integración con Salesforce"]
OTHER = ["Marta", "el equipo de datos", "legal", "infraestructura", "ventas", "Daniel", "el proveedor"]


def transcript(minutes: int) -> list[tuple[float, str, str]]:
    lines, t, i = [], 5.0, 0
    while t < minutes * 60:
        pool = ES if i % 3 else EN
        text = pool[(i * 7) % len(pool)].format(t=TOPICS[(i // 9 + i) % len(TOPICS)], u=OTHER[(i * 3) % len(OTHER)])
        lines.append((t, "你" if i % 4 == 0 else "对方", text))
        t += 5 + (i * 5) % 4  # 5-8 s
        i += 1
    return lines


def clock(t: float) -> str:
    return f"{int(t) // 60:02d}:{int(t) % 60:02d}"


FORMAT = (
    "Return the full notes as one JSON object with exactly these keys:\n"
    "{\"title\": \"the meeting's name: what it is about, a few words\",\n"
    " \"summary\": \"2-3 sentences on the whole meeting so far\",\n"
    " \"topics\": [{\"start\": seconds, \"title\": \"short title\", \"summary\": \"one sentence on the whole topic\", \"points\": [{\"text\": \"key point\", \"evidence\": [\"L4\"]}], \"evidence\": [\"L3\"],\n"
    "             \"fishbone\": null or {\"question\": \"the problem or question\", \"branches\": [{\"label\": \"2-6 words\", \"detail\": \"one short line\", \"t\": seconds, \"evidence\": [\"L5\"]}]}}],\n"
    " \"conclusions\": [{\"text\": \"...\", \"evidence\": [\"L7\", \"L8\"]}],\n"
    " \"todos\": [{\"text\": \"...\", \"owner\": \"对方\" or \"你\" or null, \"evidence\": [\"L9\"]}],\n"
    " \"terms\": [{\"name\": \"correct spelling\", \"note\": \"who or what, a few words\", \"heard\": [\"how it was misrecognised\"]}]}\n"
    "Rules (be brief: these notes are read at a glance during the meeting):\n"
    "- title: a name for the whole meeting, like a calendar entry (at most 12 Chinese characters or 6 words; no date, no quotes, not \"会议\" alone). Keep the current title unless the meeting's subject has clearly changed.\n"
    "- summary: at most 3 short sentences.\n"
    "- Topics in time order, at most 8 in total. A topic is a stretch of the meeting, usually 3-10 minutes, not a single remark: start a new one only when the subject clearly changes and the current topic started at least 2 minutes before the newest line. Otherwise add to the current one, and merge small neighbouring topics. Keep earlier topics as they are unless new lines correct them. The last topic is the one being discussed now.\n"
    "- A topic's summary is one sentence on the whole topic, at most 40 Chinese characters or 25 words: as the topic grows, rewrite it; never append to it or narrate what came next (\"最新\", \"又\", \"补充\", \"then\", \"later\").\n"
    "- At most 4 points per topic, each one short phrase. Merge rather than repeat.\n"
    "- At most 5 conclusions and only real to-dos (often none).\n"
    "- Add a fishbone only to a topic that discusses causes, reasons or factors (3-5 branches); otherwise null.\n"
    "- Every topic, point, branch, conclusion and to-do needs evidence: the ids of the lines that say it. Never state anything the transcript does not say.\n"
    "- terms: at most 10 in total, replacing less useful ones rather than adding: first names the transcript misspells (heard), then the people, places and jargon a reader would not know. Leave out what everyone knows (a famous company, index or politician) unless it was misheard. name is the correct spelling in the transcript's language (no translation in brackets); heard lists only the wrong forms the transcript used, and only of that same thing; note is a few words.\n"
    "- Write the meeting title and every summary, title, point, branch, conclusion and to-do in Spanish, even when the transcript is in another language. Only term names keep the transcript's spelling.\n"
    "- Write about what was said, never about the transcript or recognition quality.\n"
    "- Use empty arrays when there is nothing. No markdown, no text outside the JSON."
)


def prompt(lines: list[tuple[float, str, str]]) -> str:
    p = "You keep notes for a meeting that has just ended. Rewrite them from the whole transcript.\nWrite the notes in Spanish. Return JSON only.\n"
    p += ("Transcript (id, mm:ss, speaker 对方=the other side / 你=me / a name or 说话人N=one person on the other side, "
          "told apart by voice and possibly wrong / 未识别=someone on the other side not identified, text). Speech recognition "
          "makes mistakes, often in names: correct them from context, and write a public figure's name as the news spells it.\n")
    p += "\n".join(f"[L{i + 1} {clock(t)} {who}] {text}" for i, (t, who, text) in enumerate(lines))
    span = lines[-1][0] - lines[0][0]
    most = max(1, min(8, int(span / 180) + 1))
    p += f"\n\nThis meeting ran {clock(span)}: use at most {most} topic{'' if most == 1 else 's'}."
    return p + "\n\n" + FORMAT


def vram() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout.strip()
    return int(out.splitlines()[0])


def ollama_ram_mb() -> int:
    ps = ("(Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue | "
          "Measure-Object WorkingSet64 -Sum).Sum / 1MB")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    try:
        return int(float(out.replace(",", ".")))
    except ValueError:
        return -1


def unload(client: httpx.Client, model: str) -> None:
    client.post(f"{HOST}/api/generate", json={"model": model, "keep_alive": 0}, timeout=60)
    time.sleep(2)


def run(client: httpx.Client, model: str, device: str, minutes: int, num_ctx: int, limit: float) -> dict:
    lines = transcript(minutes)
    body = {
        "model": model, "stream": False, "think": False, "format": "json",
        "messages": [{"role": "system", "content": prompt(lines)},
                     {"role": "user", "content": "Update the notes. Write them in Spanish."}],
        "options": {"temperature": 0.2, "num_predict": 6000, "num_ctx": num_ctx},
        "keep_alive": "5m",
    }
    if device == "cpu":
        body["options"]["num_gpu"] = 0
    base = vram()
    peak = [base]
    stop = threading.Event()

    def poll() -> None:
        while not stop.is_set():
            peak[0] = max(peak[0], vram())
            time.sleep(0.5)

    th = threading.Thread(target=poll, daemon=True)
    th.start()
    ram_peak = [0]

    def poll_ram() -> None:
        while not stop.is_set():
            ram_peak[0] = max(ram_peak[0], ollama_ram_mb())
            time.sleep(3)

    th2 = threading.Thread(target=poll_ram, daemon=True)
    th2.start()
    res: dict = {"device": device, "min": minutes, "num_ctx": num_ctx, "lines": len(lines), "vram_before": base}
    t0 = time.time()
    try:
        r = client.post(f"{HOST}/api/chat", json=body, timeout=limit)
        if r.status_code >= 400:
            res["error"] = r.text[:200]
            return res
        d = r.json()
        res["total_s"] = round(time.time() - t0, 1)
        res["load_s"] = round(d.get("load_duration", 0) / 1e9, 1)
        res["prompt_tokens"] = d.get("prompt_eval_count")
        res["prompt_s"] = round(d.get("prompt_eval_duration", 0) / 1e9, 1)
        res["eval_tokens"] = d.get("eval_count")
        res["eval_s"] = round(d.get("eval_duration", 0) / 1e9, 1)
        res["tok_s"] = round(d["eval_count"] / (d["eval_duration"] / 1e9), 1) if d.get("eval_duration") else None
        try:
            ps = client.get(f"{HOST}/api/ps").json()["models"][0]
            res["size_vram_mb"] = round(ps.get("size_vram", 0) / 2**20)
            res["size_mb"] = round(ps.get("size", 0) / 2**20)
        except Exception:
            pass
        try:
            j = json.loads(d["message"]["content"])
            res["json_ok"] = True
            res["topics"] = len(j.get("topics") or [])
        except Exception:
            res["json_ok"] = False
            res["topics"] = 0
    except httpx.TimeoutException:
        res["total_s"] = round(time.time() - t0, 1)
        res["aborted"] = f"timeout > {limit:.0f} s"
    finally:
        stop.set()
        th.join()
        th2.join()
        res["vram_peak"] = peak[0]
        res["ram_mb"] = ram_peak[0]
        unload(client, model)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3.5:4b")
    ap.add_argument("--runs", default="cpu:30:8192,gpu:30:8192")
    ap.add_argument("--limit", type=float, default=120)
    a = ap.parse_args()
    with httpx.Client() as c:
        unload(c, a.model)
        for spec in a.runs.split(","):
            dev, mins, ctx = spec.split(":")
            print(json.dumps(run(c, a.model, dev, int(mins), int(ctx), a.limit), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
