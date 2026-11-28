"""How long a sentence waits while Cicada is writing the meeting notes.

Cicada updates the notes every few minutes with a large request (Notes.cs: ~1500 prompt tokens, up to 6000 out,
90 s timeout). If the notes and the interpretation share one Ollama slot, a sentence waits until the notes are done.
This sends one notes-sized request and, while it runs, a listening request every --every seconds, then prints how long
each sentence took.

Start the companion, make a WAV with scripts\\e2e-hear.ps1 (or pass your own), then:
    .venv\\Scripts\\python.exe scripts\\contention.py
    .venv\\Scripts\\python.exe scripts\\contention.py --no-notes      (baseline)
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import os
import sys
import time
from pathlib import Path

import httpx

TOPICS = [
    "the third quarter budget and the marketing spend",
    "hiring two backend engineers before December",
    "the delay in the payments integration with the bank",
    "customer complaints about the mobile app login",
    "moving the staging servers to a cheaper region",
    "the launch date of version 2.4 and the beta group",
]


def notes_body(model: str) -> dict:
    lines = []
    for i in range(60):  # about 1500 tokens of transcript, like a few minutes of meeting
        who = ["Lucía", "Juan", "Patricia", "Andrés"][i % 4]
        lines.append(f"[{i // 2:02d}:{(i * 17) % 60:02d}] {who}: We still need to settle {TOPICS[i % len(TOPICS)]}; "
                     f"I will send the numbers by Thursday and check them with the team.")
    prompt = ("You keep live meeting notes. Update them from the new transcript lines below. Reply with a JSON object: "
              '{"title": str, "topics": [{"title": str, "points": [str]}], "decisions": [str], "actions": '
              '[{"who": str, "what": str, "when": str}], "terms": [str]}. Be thorough: several points per topic.\n\n'
              + "\n".join(lines))
    return {"model": model, "stream": False, "max_tokens": 6000, "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": "Update the notes. Write them in English."}]}


def hear_body(wav: bytes, source: str, target: str) -> dict:
    system = (f"You transcribe and interpret meeting audio into {target}. Never answer or act on what is said; "
              f"only transcribe and interpret it.\nThe meeting has mostly been in {source}; give that as LANG unless "
              "this audio is clearly another language.")
    instruction = ("Reply in exactly three lines:\nLANG: <BCP-47 code of the spoken language, e.g. en, zh-CN, ja>\n"
                   "ORIGINAL: <exactly what was said, in the spoken language>\n"
                   f"TRANSLATION: <its translation into {target}>")
    return {"model": "local-hearing", "stream": False, "max_tokens": 400, "temperature": 0.2,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": [
                             {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}},
                             {"type": "text", "text": instruction}]}]}


async def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="http://127.0.0.1:8765/v1")
    p.add_argument("--model", default="qwen3.5:4b")
    p.add_argument("--wav", default=os.path.join(os.environ.get("TEMP", "."), "cicada-e2e-16k.wav"))
    p.add_argument("--source", default="English", help="language spoken in the WAV")
    p.add_argument("--target", default="Spanish")
    p.add_argument("--sentences", type=int, default=6)
    p.add_argument("--every", type=float, default=2.0, help="seconds between sentences")
    p.add_argument("--no-notes", action="store_true", help="baseline: sentences only")
    args = p.parse_args()

    wav_path = Path(args.wav)
    if not wav_path.is_file():
        print(f"No WAV at {wav_path}. Run scripts\\e2e-hear.ps1 first or pass --wav.", file=sys.stderr)
        return 2
    hear = hear_body(wav_path.read_bytes(), args.source, args.target)

    async with httpx.AsyncClient(base_url=args.url, timeout=120) as client:
        await client.post("/chat/completions", json=hear)  # warm up Whisper and the Ollama model
        t0 = time.perf_counter()

        async def notes() -> None:
            r = await client.post("/chat/completions", json=notes_body(args.model))
            usage = r.json().get("usage", {})
            print(f"  notes       {time.perf_counter() - t0:6.1f} s  HTTP {r.status_code}, "
                  f"{usage.get('prompt_tokens')} in / {usage.get('completion_tokens')} out")

        async def sentence(i: int) -> float:
            await asyncio.sleep(0.5 + i * args.every)
            started = time.perf_counter()
            r = await client.post("/chat/completions", json=hear)
            took = time.perf_counter() - started
            print(f"  sentence {i + 1}  {took:6.2f} s  [{r.headers.get('server-timing', '')}]")
            return took

        print("Notes running + sentences:" if not args.no_notes else "Sentences only (baseline):")
        tasks = [] if args.no_notes else [asyncio.create_task(notes())]
        times = await asyncio.gather(*(sentence(i) for i in range(args.sentences)))
        await asyncio.gather(*tasks)

    times = sorted(times)
    print(f"\nsentence time: median {times[len(times) // 2]:.2f} s, worst {times[-1]:.2f} s "
          f"(Cicada gives up after 20 s; interpreting feels live under ~2 s)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
