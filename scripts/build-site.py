"""Builds the project page into _site/ from site/template.html and one strings file per language (site/i18n/<lang>.json).

    python scripts/build-site.py [output folder, default _site]

English goes to the root, every other language to /<lang>/. The build fails, naming the language and the key, when a
language lacks a string the template uses or has one the template does not use, so no page ships half translated.
Standard library only, so the Pages workflow needs nothing but Python.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BASE_URL = "https://dt-jegomez.github.io/cicada-companion/"
DEFAULT = "en"
LANGS = ["en", "es", "fr", "pt", "de", "zh"]  # the order of the language menu
META = {"html_lang", "lang_name"}  # in every strings file, used by the build itself
GENERATED = {"root", "lang_menu", "alternates", "canonical", "og_locale", "og_image", "jsonld"}  # filled in here, never in a strings file
OG_IMAGE = BASE_URL + "img/og.png"  # 1200x630, made by scripts/make-og-image.ps1
OG_LOCALE = {"en": "en_US", "es": "es_ES", "fr": "fr_FR", "pt": "pt_BR", "de": "de_DE", "zh": "zh_CN"}
REPO = "https://github.com/dt-jegomez/cicada-companion"
DOWNLOAD = REPO + "/releases/latest/download/Cicada-Companion-Setup.exe"
PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")


class SiteError(Exception):
    pass


def page_path(lang: str) -> str:
    return "" if lang == DEFAULT else f"{lang}/"


def load(site: Path = SITE) -> tuple[str, dict[str, dict[str, str]]]:
    template = (site / "template.html").read_text(encoding="utf-8")
    strings = {lang: json.loads((site / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}
    return template, strings


def check(template: str, strings: dict[str, dict[str, str]]) -> None:
    used = set(PLACEHOLDER.findall(template)) - GENERATED
    problems = []
    for lang, table in strings.items():
        missing = sorted((used | META) - set(table))
        unused = sorted(set(table) - used - META)
        if missing:
            problems.append(f"{lang}: missing {', '.join(missing)}")
        if unused:
            problems.append(f"{lang}: not in the template {', '.join(unused)}")
        empty = sorted(k for k, v in table.items() if not str(v).strip())
        if empty:
            problems.append(f"{lang}: empty {', '.join(empty)}")
    if problems:
        raise SiteError("site strings do not match site/template.html:\n  " + "\n  ".join(problems))


def jsonld(strings: dict[str, str], lang: str) -> str:
    """schema.org data for search engines and AI answers: what the program is, where it runs and that it works with Cicada."""
    data = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "Cicada Companion",
        "alternateName": ["Cicada local companion", "知了 Cicada 本地伴侣"],
        "description": strings["description"],
        "url": BASE_URL + page_path(lang),
        "inLanguage": strings["html_lang"],
        "applicationCategory": "MultimediaApplication",
        "applicationSubCategory": "Speech recognition, translation and voice cloning for Cicada",
        "operatingSystem": "Windows 10, Windows 11",
        "softwareRequirements": "NVIDIA GPU with a CUDA 12.4 driver; Cicada (https://github.com/wquguru/cicada)",
        "downloadUrl": DOWNLOAD,
        "license": "https://opensource.org/licenses/MIT",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "sameAs": [REPO],
        "isRelatedTo": {"@type": "SoftwareApplication", "name": "Cicada (知了)", "url": "https://github.com/wquguru/cicada"},
        # A string last, so the JSON never ends in "}}", which would read as a leftover template placeholder.
        "keywords": "Cicada, 知了, wquguru/cicada, Ollama, LM Studio, Whisper, faster-whisper, Chatterbox, OPUS-MT, "
                    "local AI, offline speech translation, simultaneous interpretation, voice cloning, meeting notes",
    }
    # "</" would end the <script> element early; "<\/" is the same string to a JSON parser.
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def sitemap(strings: dict[str, dict[str, str]]) -> str:
    """One <url> per language, each listing every language version, as Google's hreflang sitemaps expect.

    A project page cannot serve robots.txt at the host's root, so the sitemap is submitted in Google Search Console and
    Bing Webmaster Tools instead of being announced there."""
    links = "".join(
        f'\n    <xhtml:link rel="alternate" hreflang="{strings[lang]["html_lang"]}" href="{BASE_URL}{page_path(lang)}"/>'
        for lang in LANGS) + f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{BASE_URL}"/>'
    urls = "".join(f"\n  <url>\n    <loc>{BASE_URL}{page_path(lang)}</loc>{links}\n  </url>" for lang in LANGS)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">'
            f"{urls}\n</urlset>\n")


def render(template: str, strings: dict[str, dict[str, str]], lang: str) -> str:
    root = "" if lang == DEFAULT else "../"
    menu = "\n".join(
        f'<li><a href="{root}{page_path(other)}" lang="{strings[other]["html_lang"]}" hreflang="{strings[other]["html_lang"]}"'
        + (' aria-current="page"' if other == lang else "")
        + f'>{strings[other]["lang_name"]}</a></li>'
        for other in LANGS)
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{strings[other]["html_lang"]}" href="{BASE_URL}{page_path(other)}">'
        for other in LANGS) + f'\n<link rel="alternate" hreflang="x-default" href="{BASE_URL}">'
    values = dict(strings[lang], root=root, lang_menu=menu, alternates=alternates,
                  canonical=BASE_URL + page_path(lang), og_locale=OG_LOCALE[lang], og_image=OG_IMAGE,
                  jsonld=jsonld(strings[lang], lang))
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def build(out: Path, site: Path = SITE) -> list[Path]:
    template, strings = load(site)
    check(template, strings)
    if out.exists():
        shutil.rmtree(out)
    written = []
    for lang in LANGS:
        target = out / page_path(lang) / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(template, strings, lang), encoding="utf-8")
        written.append(target)
    (out / "sitemap.xml").write_text(sitemap(strings), encoding="utf-8")
    shutil.copy2(site / "style.css", out / "style.css")
    if (site / "img").is_dir():
        shutil.copytree(site / "img", out / "img")
    return written


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    try:
        pages = build(out)
    except SiteError as e:
        sys.exit(str(e))
    for page in pages:
        print(page.relative_to(out).as_posix())
    print(f"site built in {out}")


if __name__ == "__main__":
    main()
