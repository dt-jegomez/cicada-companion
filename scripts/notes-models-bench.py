"""Compara modelos pequenos (GGUF) escribiendo el acta final de Cicada, sin Ollama.

Cada modelo se sirve con `llama-server` (llama.cpp, binario oficial) y recibe el mismo prompt de acta que usa
Cicada (el de scripts/notes-bench.py). Mide tiempo y JSON valido, y comprueba contra una reunion con hechos
conocidos: cuantos nombres, cifras, fechas y tareas aparecen, cuantas cifras se inventa y si las evidencias existen.
El texto de cada acta se guarda para leerlo a mano.

Uso:
  python scripts/notes-models-bench.py --server C:/llama/llama-server.exe --models D:/models
         [--only gemma3-4b,qwen3.5-2b] [--device cpu|gpu] [--long-minutes 30] [--out notes-bench-out]

Cada modelo se busca en --models como <archivo>.gguf (ver MODELS). `--list` muestra el archivo que espera cada uno.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import socket
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from companion.notes_schema import NOTES_SCHEMA  # noqa: E402  (the schema the companion uses)

# nombre -> (archivo GGUF Q4_K_M, repositorio de Hugging Face)
MODELS: dict[str, tuple[str, str]] = {
    "qwen3.5-4b": ("Qwen3.5-4B-Q4_K_M.gguf", "unsloth/Qwen3.5-4B-GGUF"),
}


def _load_notes_bench():
    spec = importlib.util.spec_from_file_location("notes_bench", HERE / "notes-bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


nb = _load_notes_bench()

# Una reunion corta con hechos conocidos. (segundos, quien, texto). "你" soy yo, "对方" la otra parte.
MEETING: list[tuple[float, str, str]] = [
    (5, "对方", "Good morning everyone, let's start with the status of the Acme pilot."),
    (14, "你", "Buenos dias. El piloto con Acme va bien, pero la integracion con Salesforce lleva dos semanas de retraso."),
    (30, "对方", "What is blocking the Salesforce integration?"),
    (41, "你", "Falta la aprobacion de seguridad. Lusia dice que la auditoria termina el 14 de marzo."),
    (58, "对方", "Lucia, can you confirm that date?"),
    (66, "说话人2", "Yes, the security audit will be done by March 14th. The auditor is Andres Gutierrez."),
    (85, "你", "Perfecto. Entonces propongo mover la entrega al lunes 17 de marzo."),
    (97, "对方", "That works for us, as long as the budget stays at 2,500 dollars."),
    (112, "你", "El presupuesto esta cerrado en 2.500 dolares, no hay cambios."),
    (128, "对方", "Good. Another risk: the payments API had three outages last week."),
    (141, "你", "Si, fueron tres caidas por el tiempo de espera de la base de datos. Daniel esta revisando los tiempos de espera."),
    (160, "对方", "Daniel, can you send a report on the outages by Friday?"),
    (171, "说话人3", "Sure, I will send the outage report on Friday."),
    (186, "你", "Yo me encargo de enviar el plan de la migracion a Marta antes del miercoles."),
    (201, "对方", "Great. Let's also decide: we will keep the night support team until the end of the quarter."),
    (218, "你", "De acuerdo, queda decidido: el soporte nocturno sigue hasta fin de trimestre."),
    (233, "对方", "One last thing, the web redesign is on hold until the audit is closed."),
    (247, "你", "Entendido. El rediseno web queda en pausa hasta cerrar la auditoria."),
    (262, "对方", "Thanks everyone, talk next week."),
    (270, "你", "Gracias, hasta la proxima semana."),
]

# Hechos que un acta correcta debe recoger: (etiqueta, alternativas; basta con que aparezca una).
FACTS: list[tuple[str, list[str]]] = [
    ("fecha auditoria 14 marzo", ["14 de marzo", "march 14", "14/03", "14-03"]),
    ("entrega lunes 17 marzo", ["17 de marzo", "lunes 17", "march 17"]),
    ("presupuesto 2.500 dolares", ["2.500", "2,500", "2500"]),
    ("nombre Lucia", ["lucia"]),
    ("nombre Andres Gutierrez", ["andres gutierrez", "gutierrez"]),
    ("nombre Daniel", ["daniel"]),
    ("nombre Marta", ["marta"]),
    ("Salesforce", ["salesforce"]),
    ("API de pagos / caidas", ["api de pagos", "payments api", "caidas", "outages"]),
    ("soporte nocturno hasta fin de trimestre", ["soporte nocturno"]),
    ("rediseno web en pausa", ["rediseno web", "web redesign"]),
    ("tarea Daniel informe viernes", ["viernes"]),
    ("tarea plan de migracion a Marta", ["migracion"]),
]
# La transcripcion dice "Lusia": un buen acta lo corrige a "Lucia" en terms; si deja "Lusia" lo contamos.
MISSPELLED = "lusia"

ES_WORDS = set("el la los las de del que y en un una es para con por se su al lo como mas pero sus este esta "
               "fue son entre sobre hasta tambien no si".split())


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def texts_of(notes: dict) -> list[str]:
    """Todo el texto que el modelo escribio, sin los ids de evidencia."""
    out: list[str] = [str(notes.get("title") or ""), str(notes.get("summary") or "")]
    for t in notes.get("topics") or []:
        if not isinstance(t, dict):
            continue
        out += [str(t.get("title") or ""), str(t.get("summary") or "")]
        out += [str(p.get("text") or "") for p in t.get("points") or [] if isinstance(p, dict)]
        fb = t.get("fishbone")
        if isinstance(fb, dict):
            out.append(str(fb.get("question") or ""))
            out += [f"{b.get('label', '')} {b.get('detail', '')}" for b in fb.get("branches") or [] if isinstance(b, dict)]
    for key in ("conclusions", "todos"):
        out += [str(c.get("text") or "") for c in notes.get(key) or [] if isinstance(c, dict)]
    out += [f"{t.get('name', '')} {t.get('note', '')}" for t in notes.get("terms") or [] if isinstance(t, dict)]
    return out


def evidence_ids(notes: dict) -> list[str]:
    ids: list[str] = []

    def add(v) -> None:
        ids.extend(str(x) for x in (v or []) if isinstance(v, list))

    for t in notes.get("topics") or []:
        if not isinstance(t, dict):
            continue
        add(t.get("evidence"))
        for p in t.get("points") or []:
            if isinstance(p, dict):
                add(p.get("evidence"))
        fb = t.get("fishbone")
        if isinstance(fb, dict):
            for b in fb.get("branches") or []:
                if isinstance(b, dict):
                    add(b.get("evidence"))
    for key in ("conclusions", "todos"):
        for c in notes.get(key) or []:
            if isinstance(c, dict):
                add(c.get("evidence"))
    return ids


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "").replace(".", "") for n in re.findall(r"\d[\d.,]*\d|\d", text)}


def score(content: str, lines: list[tuple[float, str, str]]) -> dict:
    res: dict = {}
    try:
        notes = json.loads(content)
        assert isinstance(notes, dict)
    except Exception:  # noqa: BLE001
        return {"json_ok": False}
    res["json_ok"] = True
    keys = {"title", "summary", "topics", "conclusions", "todos", "terms"}
    res["missing_keys"] = sorted(keys - notes.keys())
    body = fold("\n".join(texts_of(notes)))
    res["chars"] = len(body)
    res["topics"] = len(notes.get("topics") or [])
    res["todos"] = len(notes.get("todos") or [])
    found = [label for label, alts in FACTS if any(fold(a) in body for a in alts)]
    res["facts_found"] = f"{len(found)}/{len(FACTS)}"
    res["facts_missing"] = [label for label, _ in FACTS if label not in found]
    ids = evidence_ids(notes)
    valid = {f"L{i + 1}" for i in range(len(lines))}
    res["evidence_total"] = len(ids)
    res["evidence_bad"] = sum(1 for i in ids if i not in valid)
    source = fold(" ".join(t for _, _, t in lines))
    invented = sorted(numbers_in(body) - numbers_in(source))
    res["invented_numbers"] = invented
    words = re.findall(r"[a-z]+", body)
    res["spanish_ratio"] = round(sum(w in ES_WORDS for w in words) / max(1, len(words)), 2)
    res["kept_misspelling"] = MISSPELLED in body
    return res


class Server:
    def __init__(self, exe: str, model: Path, device: str, ctx: int, threads: int | None):
        self.port = free_port()
        cmd = [exe, "-m", str(model), "--port", str(self.port), "-c", str(ctx), "--jinja",
               "-ngl", "99" if device == "gpu" else "0", "--no-webui",
               "--chat-template-kwargs", '{"enable_thinking":false}']
        if threads:
            cmd += ["-t", str(threads)]
        self.log = Path(model).with_suffix(".server.log").open("w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(cmd, stdout=self.log, stderr=subprocess.STDOUT)
        self.base = f"http://127.0.0.1:{self.port}"

    def wait_ready(self, timeout: float = 300) -> float:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited with code {self.proc.returncode}; see {self.log.name}")
            try:
                if httpx.get(f"{self.base}/health", timeout=2).status_code == 200:
                    return time.time() - t0
            except httpx.HTTPError:
                pass
            time.sleep(1)
        raise RuntimeError("llama-server did not become ready")

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def chat(srv: Server, lines: list[tuple[float, str, str]], max_tokens: int, limit: float, schema: bool) -> dict:
    fmt = ({"type": "json_schema", "json_schema": {"name": "notes", "strict": True, "schema": NOTES_SCHEMA}}
           if schema else {"type": "json_object"})
    body = {
        "messages": [{"role": "system", "content": nb.prompt(lines)},
                     {"role": "user", "content": "Update the notes. Write them in Spanish."}],
        "temperature": 0.2, "max_tokens": max_tokens, "response_format": fmt,
    }
    t0 = time.time()
    r = httpx.post(f"{srv.base}/v1/chat/completions", json=body, timeout=limit)
    r.raise_for_status()
    d = r.json()
    usage = d.get("usage") or {}
    return {
        "total_s": round(time.time() - t0, 1),
        "prompt_tokens": usage.get("prompt_tokens"),
        "out_tokens": usage.get("completion_tokens"),
        "finish": d["choices"][0].get("finish_reason"),
        "content": d["choices"][0]["message"].get("content") or "",
    }


def bench(name: str, args: argparse.Namespace) -> dict:
    fname, _ = MODELS[name]
    path = Path(args.models) / fname
    res: dict = {"model": name, "device": args.device, "size_mb": round(path.stat().st_size / 2**20) if path.exists() else None}
    if not path.exists():
        res["error"] = f"missing {path}"
        return res
    ctx = max(8192, 1 << (nb.prompt(nb.transcript(args.long_minutes)).__len__() // 3 + 4000).bit_length())
    srv = Server(args.server, path, args.device, ctx, args.threads)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        res["load_s"] = round(srv.wait_ready(), 1)
        short = chat(srv, MEETING, args.max_tokens, args.limit, args.schema)
        (out_dir / f"{name}.short.json").write_text(short["content"], encoding="utf-8")
        res["short"] = {k: v for k, v in short.items() if k != "content"} | score(short["content"], MEETING)
        if args.long_minutes:
            long_lines = nb.transcript(args.long_minutes)
            try:
                lng = chat(srv, long_lines, args.max_tokens, args.limit, args.schema)
                (out_dir / f"{name}.long.json").write_text(lng["content"], encoding="utf-8")
                sc = score(lng["content"], long_lines)
                res["long"] = {k: v for k, v in lng.items() if k != "content"} | {
                    "json_ok": sc.get("json_ok"), "topics": sc.get("topics"), "chars": sc.get("chars"),
                    "evidence_bad": sc.get("evidence_bad"), "missing_keys": sc.get("missing_keys")}
            except httpx.TimeoutException:
                res["long"] = {"aborted": f"timeout > {args.limit:.0f} s"}
    except Exception as e:  # noqa: BLE001 - one model failing must not stop the others
        res["error"] = str(e)
    finally:
        srv.stop()
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", help="ruta de llama-server.exe")
    ap.add_argument("--models", default="models-notes", help="carpeta con los .gguf")
    ap.add_argument("--only", default="", help="nombres separados por comas (ver --list)")
    ap.add_argument("--device", choices=["cpu", "gpu"], default="cpu")
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--long-minutes", type=int, default=30, help="reunion sintetica larga para medir tiempo; 0 la omite")
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--limit", type=float, default=600, help="segundos maximos por acta")
    ap.add_argument("--schema", action="store_true", help="limita el JSON con NOTES_SCHEMA (json_schema de llama.cpp)")
    ap.add_argument("--out", default="notes-bench-out")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for name, (fname, repo) in MODELS.items():
            print(f"{name:12} {fname:40} https://huggingface.co/{repo}")
        return 0
    if not args.server:
        ap.error("--server is required")
    names = [n for n in (args.only.split(",") if args.only else MODELS) if n]
    unknown = [n for n in names if n not in MODELS]
    if unknown:
        ap.error(f"unknown models: {unknown}; see --list")
    for name in names:
        print(json.dumps(bench(name, args), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
