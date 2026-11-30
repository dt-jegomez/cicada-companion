from __future__ import annotations

import asyncio

from companion.config import Settings
from companion.glossary import Glossary
from test_companion import fake_ollama


def run_translate(terms, text="Bueno, quedamos así."):
    settings = Settings(preload=False)
    seen: list[dict] = []
    llm = fake_ollama(settings, seen)
    asyncio.run(llm.translate(text, "es", "en", [], terms))
    return seen[-1]["messages"][0]["content"]


def test_only_matching_entries_reach_the_prompt(tmp_path):
    path = tmp_path / "glossary.txt"
    lines = ["[es-en]", "quedamos así = let's leave it at that"]
    lines += [f"termino{i} = term{i}" for i in range(49)]
    path.write_text("\n".join(lines), encoding="utf-8")
    text = "Bueno, quedamos así."
    terms = Glossary(path).match(text, "es", "en")
    system = run_translate(terms, text)
    assert "Translate these terms exactly as given: quedamos así → let's leave it at that." in system
    assert "termino" not in system


def test_no_terms_leaves_prompt_unchanged():
    assert "Translate these terms" not in run_translate(())
