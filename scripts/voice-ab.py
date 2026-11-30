"""A/B voice test: the same sentence in the cloned voice under several configurations, to listen side by side.

Run from the repo root:  python scripts/voice-ab.py
Writes voice-ab/*.wav (24 kHz mono 16-bit) and voice-ab/results.md. Loads one engine at a time.
"""

from __future__ import annotations

import dataclasses
import gc
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from companion import audio, voice as voice_mod  # noqa: E402
from companion.config import Settings  # noqa: E402

TEXT = ("Thanks everyone. We closed the third quarter with strong sales, and next week we'll move the "
        "release to staging. Let's leave it at that for today.")
VOICE = "juan"
SEED = 1234
OUT = ROOT / "voice-ab"
RATE = 24000

# name, engine, dtype, forced CFM steps
CONFIGS = [
    ("A_turbo_bf16", "turbo", "bfloat16", None),
    ("B_turbo_fp32", "turbo", "float32", None),
    ("C_turbo_fp32_steps10", "turbo", "float32", 10),
    ("D_multilingual_fp32", "multilingual", "float32", None),
    ("E_multilingual_bf16", "multilingual", "bfloat16", None),
]


def force_steps(model, steps: int) -> None:
    """Turbo's S3Gen is a meanflow model distilled for 2 steps; its generate() hardcodes n_cfm_timesteps=2.
    Override it to see whether more Euler steps sound cleaner (meanflow can take any count, but is not trained for it)."""
    original = model.s3gen.inference

    def inference(*args, **kwargs):
        kwargs["n_cfm_timesteps"] = steps
        return original(*args, **kwargs)

    model.s3gen.inference = inference


def run(tts, text: str) -> tuple[bytes, float, float]:
    """Return (pcm, seconds to first piece, total seconds)."""
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    started = time.perf_counter()
    first = None
    chunks = []
    for pcm in tts.speak(text, VOICE, "en"):
        if first is None:
            first = time.perf_counter() - started
        chunks.append(pcm)
    return b"".join(chunks), first or 0.0, time.perf_counter() - started


def main() -> None:
    OUT.mkdir(exist_ok=True)
    base = Settings.from_env(ROOT / ".env")
    ref = voice_mod.ChatterboxVoice(base).reference(VOICE)
    prepared = voice_mod.prepared_reference(ref)
    (OUT / "ref_juan_10s.wav").write_bytes(prepared.read_bytes())

    real_pieces = voice_mod.pieces
    rows = []
    for name, engine, dtype, steps in CONFIGS:
        print(f"== {name}", flush=True)
        tts = None
        try:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            settings = dataclasses.replace(base, voice_engine=engine, voice_dtype=dtype)
            tts = voice_mod.ChatterboxVoice(settings)
            tts.load()  # includes the warm-up and the prepared reference
            if steps:
                force_steps(tts._model, steps)
            for suffix, splitter in (("", real_pieces), ("_onepiece", lambda t, n: [t])):
                voice_mod.pieces = splitter
                pcm, first, total = run(tts, TEXT)
                (OUT / f"{name}{suffix}.wav").write_bytes(audio.wav_bytes(pcm, RATE))
                dur = len(pcm) / 2 / RATE
                rows.append((name + suffix, torch.cuda.max_memory_allocated() / 2**30, first, total, dur,
                             total / dur if dur else float("nan"), ""))
                print(f"   {name}{suffix}: first {first:.2f}s total {total:.2f}s audio {dur:.2f}s", flush=True)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            rows.append((name, float("nan"), float("nan"), float("nan"), float("nan"), float("nan"), f"FAILED: {e}"))
        finally:
            voice_mod.pieces = real_pieces
            del tts
            gc.collect()
            torch.cuda.empty_cache()

    lines = ["# Voice A/B", "", f"Text: {TEXT}", f"Seed: {SEED}, voice: {VOICE}, GPU: {torch.cuda.get_device_name(0)}", "",
             "VRAM peak is per engine load (load + warm-up + both runs), so the _onepiece row repeats it.", "",
             "| config | VRAM peak (GiB) | first piece (s) | total (s) | audio (s) | real-time factor | note |",
             "|---|---|---|---|---|---|---|"]
    for n, v, f, t, d, r, note in rows:
        lines.append(f"| {n} | {v:.2f} | {f:.2f} | {t:.2f} | {d:.2f} | {r:.2f} | {note} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
