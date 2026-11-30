"""Measure which glossary placeholder OPUS-MT copies best, and try the glossary on real sentences.

Two modes, both with the real converted models (es-en, en-es) in --models-dir (default: MODELS_DIR of Settings):

    python scripts/glossary-check.py                      # measure placeholder survival (task 3.1)
    python scripts/glossary-check.py --glossary glossary.example.txt [--source es --target en] ["text" ...]

Measurement: each template has the term at the start, middle or end (one term) or two terms; the term is replaced by
a candidate placeholder, the sentence is translated, and a candidate "survives" in a sentence when every
placeholder shows up exactly once in the output.

RESULTS (run on the real es-en / en-es int8 models; 15 sentences per direction: 3 term at start, 4 in the middle,
4 at the end, 4 with two terms; a cell is "survived exactly once / sentences"):

    candidate       en-es/end en-es/mid en-es/start en-es/two es-en/end es-en/mid es-en/start es-en/two  total
    ZXQ{n}          4/4       4/4       3/3         4/4       4/4       4/4       3/3         4/4         30/30 = 100%
    number 907{n}   4/4       4/4       3/3         4/4       4/4       4/4       3/3         4/4         30/30 = 100%
    [T{n}]          4/4       4/4       3/3         4/4       4/4       4/4       3/3         4/4         30/30 = 100%
    {T<n>}          2/4       4/4       3/3         4/4       4/4       3/4       3/3         4/4         27/30 =  90%

(The braces candidate was lost when the model dropped it: "I think {T0} closed ..." -> "I think it closed ...".)
Three candidates tie at 100 %, so alternative (b) of design.md was not needed. Chosen: ZXQ{n} (n from 0), a module
constant in companion/translation.py: unlike a number it cannot be confused with figures in the sentence.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from companion.config import Settings  # noqa: E402
from companion.glossary import Glossary  # noqa: E402
from companion.translation import OpusMT  # noqa: E402

# name -> format with {n} (0-based index of the term in the sentence)
CANDIDATES = {
    "ZXQ{n}": "ZXQ{n}",
    "number 907{n}": "907{n}",
    "[T{n}]": "[T{n}]",
    "{T<n>}": "{{T{n}}}",
}

# (template, slots): {0} / {1} are the terms. Position of the first term: start / mid / end.
ES = [
    ("{0} cerró mejor de lo esperado.", "start"),
    ("{0} sigue pendiente de aprobación.", "start"),
    ("{0} es la prioridad de esta semana.", "start"),
    ("Creo que {0} cerró mejor de lo esperado.", "mid"),
    ("Mañana vamos a revisar {0} con todo el equipo.", "mid"),
    ("Ayer el director habló de {0} durante la reunión.", "mid"),
    ("El equipo todavía no ha terminado {0}.", "end"),
    ("Necesitamos más tiempo para {0}.", "end"),
    ("Hoy quiero hablar de {0}.", "end"),
    ("{0} y {1} dependen de la misma persona.", "two"),
    ("Antes de {0} tenemos que cerrar {1}.", "two"),
    ("Después de la reunión actualizaré {0} y también {1}.", "two"),
    ("¿Ya terminaron {0}?", "end"),
    ("No sé si {0}, que es lo que pidió Marta, llegará a tiempo.", "mid"),
    ("{0}, {1} y el presupuesto están bloqueados.", "two"),
]
EN = [
    ("{0} closed better than expected.", "start"),
    ("{0} is still waiting for approval.", "start"),
    ("{0} is the priority this week.", "start"),
    ("I think {0} closed better than expected.", "mid"),
    ("Tomorrow we will review {0} with the whole team.", "mid"),
    ("Yesterday the director talked about {0} during the meeting.", "mid"),
    ("The team has not finished {0} yet.", "end"),
    ("We need more time for {0}.", "end"),
    ("Today I want to talk about {0}.", "end"),
    ("{0} and {1} depend on the same person.", "two"),
    ("Before {0} we have to close {1}.", "two"),
    ("After the meeting I will update {0} and also {1}.", "two"),
    ("Have you finished {0} yet?", "end"),
    ("I do not know if {0}, which is what Marta asked for, will be ready on time.", "mid"),
    ("{0}, {1} and the budget are blocked.", "two"),
]
PHRASES = {"es-en": ["el tercer trimestre", "la hoja de ruta"], "en-es": ["the third quarter", "the roadmap"]}
PROPOSAL = ["Cerramos el tercer trimestre con ventas altas.", "Lo probamos primero en staging antes del viernes.",
            "Bueno, quedamos así."]


def translate_raw(opus: OpusMT, pair: str, text: str) -> str:
    translator, source_sp, target_sp = opus._model(pair)
    result = translator.translate_batch([source_sp.encode(text, out_type=str) + ["</s>"]], beam_size=2,
                                        max_decoding_length=512)[0]
    return target_sp.decode(result.hypotheses[0]).strip()


def measure(opus: OpusMT) -> None:
    table: dict[str, dict[str, list[int]]] = {c: {} for c in CANDIDATES}
    for pair, templates in (("es-en", ES), ("en-es", EN)):
        for name, form in CANDIDATES.items():
            for template, where in templates:
                marks = [form.format(n=i) for i in range(2)]
                text = template.format(*marks)
                out = translate_raw(opus, pair, text)
                used = marks[:2] if where == "two" else marks[:1]
                ok = all(out.count(m) == 1 for m in used)
                table[name].setdefault(f"{pair}/{where}", []).append(int(ok))
                if not ok:
                    print(f"  LOST [{name}] {pair}: {text!r} -> {out!r}")
    keys = sorted({k for rows in table.values() for k in rows})
    print()
    print(f"{'candidate':<16}" + "".join(f"{k:<14}" for k in keys) + "total")
    for name, rows in table.items():
        cells = "".join(f"{sum(rows[k])}/{len(rows[k]):<12}" for k in keys)
        allv = [v for r in rows.values() for v in r]
        print(f"{name:<16}{cells}{sum(allv)}/{len(allv)} = {100 * sum(allv) / len(allv):.0f}%")


def try_glossary(opus: OpusMT, glossary: Glossary, source: str, target: str, texts: list[str]) -> None:
    for text in texts:
        terms = glossary.match(text, source, target)
        out = opus.translate(text, source, target, terms=terms)
        print(f"{text}\n  terms: {[t.source for t in terms]}\n  -> {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models-dir", default=str(Settings().models_dir))
    ap.add_argument("--glossary", help="try this glossary file instead of measuring placeholders")
    ap.add_argument("--source", default="es")
    ap.add_argument("--target", default="en")
    ap.add_argument("texts", nargs="*", help="sentences for --glossary (default: the proposal's three)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    opus = OpusMT(Settings(models_dir=Path(args.models_dir)))
    if args.glossary:
        try_glossary(opus, Glossary(args.glossary), args.source, args.target, args.texts or PROPOSAL)
    else:
        measure(opus)


if __name__ == "__main__":
    main()
