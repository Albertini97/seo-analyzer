"""Tests para la lógica de análisis SEO (seo_analyzer.analyzer).

Usan BeautifulSoup sobre HTML sintético para no depender de red ni de la API
de Google PageSpeed.
"""

import pytest

from seo_analyzer.analyzer import (
    analyze_headings,
    analyze_images,
    analyze_keywords,
    analyze_links,
    analyze_meta_description,
    analyze_opengraph,
    analyze_performance,
    analyze_schema,
    analyze_technical,
    analyze_title,
    compute_score,
    generate_recommendations,
    _is_blocked_url,
)


from bs4 import BeautifulSoup


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def test_title_ok():
    s = _soup('<html><head><title>Título de ejemplo SEO</title></head></html>')
    d = analyze_title(s)
    assert d["text"] == "Título de ejemplo SEO"
    assert d["length"] == 21
    assert any("demasiado corto" in i for i in d["issues"])


def test_title_missing():
    s = _soup('<html><head></head></html>')
    d = analyze_title(s)
    assert d["text"] == ""
    assert any("No tiene etiqueta <title>" in i for i in d["issues"])


def test_meta_description_ok():
    s = _soup('<meta name="description" content="Una meta description de ejemplo bastante completa y optimizada para motores de búsqueda.">')
    d = analyze_meta_description(s)
    assert d["text"] == "Una meta description de ejemplo bastante completa y optimizada para motores de búsqueda."
    assert any("Longitud correcta" in i for i in d["issues"])


def test_meta_description_missing():
    s = _soup('<html></html>')
    d = analyze_meta_description(s)
    assert d["text"] == ""
    assert any("No tiene meta description" in i for i in d["issues"])


def test_headings_one_h1():
    s = _soup('<h1>Solo uno</h1><h2>Subtítulo</h2><h3>Detalle</h3>')
    d = analyze_headings(s)
    assert d["headings"]["h1"] == ["Solo uno"]
    assert any("Un único H1" in i for i in d["issues"])
    assert any("H2 encontrados" in i for i in d["issues"])


def test_headings_multiple_h1():
    s = _soup('<h1>A</h1><h1>B</h1>')
    d = analyze_headings(s)
    assert any("Hay 2 H1" in i for i in d["issues"])


def test_headings_no_h1():
    s = _soup('<h2>Solo h2</h2>')
    d = analyze_headings(s)
    assert any("No hay ningún H1" in i for i in d["issues"])


# ── images / links ────────────────────────────────────────────────────────

def test_images_with_alt():
    s = _soup('<img src="a.jpg" alt="una imagen"><img src="b.jpg" alt="otra">')
    d = analyze_images(s, "https://ejemplo.com")
    assert d["total"] == 2
    assert d["without_alt"] == 0
    assert d["empty_alt"] == 0


def test_images_without_alt():
    s = _soup('<img src="a.jpg"><img src="b.jpg">')
    d = analyze_images(s, "https://ejemplo.com")
    assert d["without_alt"] == 2
    assert any("sin atributo alt" in i for i in d["issues"])


def test_links_split_internal_external():
    s = _soup('''
        <a href="/about">Sobre nosotros</a>
        <a href="https://otro.com">Externo</a>
        <a href="mailto:a@b.com">Correo</a>
    ''')
    d = analyze_links(s, "https://ejemplo.com")
    assert d["internal_count"] == 1
    assert d["external_count"] == 1


# ── technical ─────────────────────────────────────────────────────────────

def test_technical_https_canonical_lang_viewport():
    s = _soup('''
        <html lang="es">
        <head>
            <link rel="canonical" href="https://ejemplo.com/">
            <meta name="robots" content="index, follow">
            <meta name="viewport" content="width=device-width, initial-scale=1">
        </head></html>
    ''')
    d = analyze_technical(s, "https://ejemplo.com/")
    assert d["https"] is True
    assert d["canonical"] == "https://ejemplo.com/"
    assert d["lang"] == "es"
    assert d["viewport"] is True


def test_technical_noindex():
    s = _soup('<meta name="robots" content="noindex">')
    d = analyze_technical(s, "https://ejemplo.com/")
    assert any("noindex" in i for i in d["issues"])


# ── opengraph ─────────────────────────────────────────────────────────────

def test_opengraph_complete():
    s = _soup('''
        <meta property="og:title" content="T">
        <meta property="og:description" content="D">
        <meta property="og:image" content="img.jpg">
        <meta property="og:url" content="https://e.com">
        <meta name="twitter:card" content="summary">
    ''')
    d = analyze_opengraph(s)
    assert d["og"]["og:title"] == "T"
    assert any("Open Graph completo" in i for i in d["issues"])


def test_opengraph_incomplete():
    s = _soup('<meta property="og:title" content="T">')
    d = analyze_opengraph(s)
    assert any("faltan" in i for i in d["issues"])


# ── performance ───────────────────────────────────────────────────────────

def test_performance_buckets():
    fast = analyze_performance(0.5, 100000)
    assert any("excelente" in i for i in fast["issues"])
    slow = analyze_performance(5.0, 600000)
    assert any("lento" in i for i in slow["issues"])


# ── keywords ──────────────────────────────────────────────────────────────

def test_keywords_stopwords_and_matches():
    s = _soup('''
        <html><body>
        <script>console.log("x")</script>
        <style>body{}</style>
        <nav>menu</nav>
        <footer>pie</footer>
        <header>cabecera</header>
        SEO posicionamiento web optimización buscadores estrategia contenidos
        </body></html>
    ''')
    d = analyze_keywords(s, "SEO posicionamiento web", "optimización buscadores")
    assert len(d["top_keywords"]) > 0
    assert any("presentes en el título" in i for i in d["issues"])


# ── schema ────────────────────────────────────────────────────────────────

def test_schema_jsonld():
    s = _soup('<script type="application/ld+json">{"@type": "Organization"}</script>')
    d = analyze_schema(s)
    assert d["count"] == 1
    assert any("Organization" in s_["type"] for s_ in d["schemas"])


def test_schema_none():
    s = _soup('<html></html>')
    d = analyze_schema(s)
    assert d["count"] == 0
    assert any("No se detectaron datos estructurados" in i for i in d["issues"])


# ── score / recommendations ───────────────────────────────────────────────

def _full_results() -> dict:
    return {
        "title": {"text": "Título de ejemplo SEO optimizado para buscadores", "length": 48, "issues": []},
        "meta_description": {"text": "Una meta description de ejemplo bastante completa y optimizada para SEO y buscadores.", "length": 77, "issues": []},
        "headings": {"headings": {"h1": ["Solo uno"], "h2": ["Sub"]}, "issues": []},
        "images": {"total": 2, "without_alt": 0, "empty_alt": 0, "issues": []},
        "technical": {"canonical": "https://e.com/", "https": True, "lang": "es", "viewport": True, "issues": []},
        "open_graph": {"og": {"og:title": "T", "og:description": "D", "og:image": "i", "og:url": "u"}, "twitter": {}, "issues": []},
        "performance": {"load_time": 0.8, "size_kb": 50, "issues": []},
    }


def test_compute_score_perfect():
    score, deductions = compute_score(_full_results())
    assert score == 100, deductions
    assert deductions == []


def test_compute_score_penalties():
    r = _full_results()
    r["title"]["text"] = ""
    r["technical"]["https"] = False
    score, deductions = compute_score(r)
    assert score < 100
    assert any("Sin título" in d for d in deductions)
    assert any("Sin HTTPS" in d for d in deductions)


def test_generate_recommendations_sorted():
    r = _full_results()
    r["title"]["text"] = ""
    r["technical"]["https"] = False
    r["headings"]["headings"]["h1"] = []
    recs = generate_recommendations(r)
    priorities = [rec["priority"] for rec in recs]
    assert priorities == sorted(priorities, key=lambda p: {"CRITICO": 0, "IMPORTANTE": 1, "MENOR": 2}.get(p, 9))


# ── SSRF guard ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "http://localhost/",
    "https://127.0.0.1/",
    "http://0.0.0.0/",
    "http://[::1]/",
    "http://10.0.0.1/",
    "http://172.16.0.1/",
    "http://192.168.1.1/",
    "http://169.254.169.254/",
])
def test_blocked_urls(url):
    assert _is_blocked_url(url) is True


@pytest.mark.parametrize("url", [
    "https://ejemplo.com/",
    "https://www.google.com/",
])
def test_allowed_urls(url):
    assert _is_blocked_url(url) is False
