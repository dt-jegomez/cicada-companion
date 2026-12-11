"""The project page (scripts/build-site.py): every language builds, and none ships with a missing string."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build-site.py")
build_site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_site)

DOWNLOAD = "https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe"


def test_every_language_builds_completely(tmp_path):
    pages = build_site.build(tmp_path / "out")
    assert [p.relative_to(tmp_path / "out").as_posix() for p in pages] == [
        "index.html", "es/index.html", "fr/index.html", "pt/index.html", "de/index.html", "zh/index.html"]
    assert (tmp_path / "out" / "style.css").is_file()
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert "{{" not in html and "}}" not in html, page
        assert DOWNLOAD in html
        assert html.count('rel="alternate"') == len(build_site.LANGS) + 1  # every language and x-default


def test_english_is_the_root_page(tmp_path):
    build_site.build(tmp_path / "out")
    root = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="en">' in root
    assert 'href="de/"' in root and 'href="../style.css"' not in root
    german = (tmp_path / "out" / "de" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="de">' in german
    assert 'href="../"' in german and 'href="../style.css"' in german


def test_language_menu_marks_the_current_page(tmp_path):
    build_site.build(tmp_path / "out")
    french = (tmp_path / "out" / "fr" / "index.html").read_text(encoding="utf-8")
    assert 'hreflang="fr" aria-current="page">Français</a>' in french
    assert french.count('aria-current="page"') == 1


def _site_copy(tmp_path) -> Path:
    site = tmp_path / "site"
    shutil.copytree(build_site.SITE, site)
    return site


def test_missing_translation_fails_the_build(tmp_path):
    site = _site_copy(tmp_path)
    fr = site / "i18n" / "fr.json"
    strings = json.loads(fr.read_text(encoding="utf-8"))
    del strings["step3_title"]
    fr.write_text(json.dumps(strings, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(build_site.SiteError, match=r"fr: missing step3_title"):
        build_site.build(tmp_path / "out", site)
    assert not (tmp_path / "out").exists()


def test_string_the_template_no_longer_uses_fails_the_build(tmp_path):
    site = _site_copy(tmp_path)
    de = site / "i18n" / "de.json"
    strings = json.loads(de.read_text(encoding="utf-8"))
    strings["old_section"] = "Alt"
    de.write_text(json.dumps(strings, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(build_site.SiteError, match=r"de: not in the template old_section"):
        build_site.build(tmp_path / "out", site)


def test_pages_carry_share_and_search_metadata(tmp_path):
    build_site.build(tmp_path / "out")
    for lang in build_site.LANGS:
        html = (tmp_path / "out" / build_site.page_path(lang) / "index.html").read_text(encoding="utf-8")
        assert f'<meta property="og:image" content="{build_site.OG_IMAGE}">' in html
        assert f'<meta property="og:locale" content="{build_site.OG_LOCALE[lang]}">' in html
        assert f'<meta property="og:url" content="{build_site.BASE_URL}{build_site.page_path(lang)}">' in html
        assert '<meta name="twitter:card" content="summary_large_image">' in html
        raw = html.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
        data = json.loads(raw)
        assert data["@type"] == "SoftwareApplication"
        assert data["downloadUrl"] == DOWNLOAD
        assert data["url"] == build_site.BASE_URL + build_site.page_path(lang)
        assert data["isRelatedTo"]["url"] == "https://github.com/wquguru/cicada"
    assert (tmp_path / "out" / "img" / "og.png").is_file()


def test_json_ld_cannot_close_its_script_element():
    strings = {"description": "ends </script><b>", "html_lang": "en"}
    raw = build_site.jsonld(strings, "en")
    assert "</" not in raw
    assert json.loads(raw)["description"] == "ends </script><b>"


def test_sitemap_lists_every_language_with_its_alternates(tmp_path):
    build_site.build(tmp_path / "out")
    sitemap = (tmp_path / "out" / "sitemap.xml").read_text(encoding="utf-8")
    import xml.etree.ElementTree as ET
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    urls = ET.fromstring(sitemap).findall("s:url", ns)
    assert [u.find("s:loc", ns).text for u in urls] == [build_site.BASE_URL + build_site.page_path(l) for l in build_site.LANGS]
    for url in urls:
        assert len(url.findall("x:link", ns)) == len(build_site.LANGS) + 1  # every language and x-default


def test_help_links_point_at_a_readme_in_the_page_language(tmp_path):
    build_site.build(tmp_path / "out")
    spanish = (tmp_path / "out" / "es" / "index.html").read_text(encoding="utf-8")
    chinese = (tmp_path / "out" / "zh" / "index.html").read_text(encoding="utf-8")
    english = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert "README.es.md#soluci%C3%B3n-de-problemas" in spanish
    assert "README.zh-CN.md#" in chinese
    assert "cicada-companion#troubleshooting" in english
