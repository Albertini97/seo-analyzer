"""Tests para el generador de PDF (seo_analyzer.pdf)."""

from datetime import datetime

from seo_analyzer.pdf import build_pdf_reportlab


def _full_results() -> dict:
    now = datetime.now().strftime("%d/%m/%Y  %H:%M")
    return {
        "url": "https://ejemplo.com/",
        "now": now,
        "score": 88,
        "deductions": [],
        "title": {"text": "Título de ejemplo", "length": 18, "issues": ["✅ Longitud correcta (18 caracteres)"]},
        "meta_description": {"text": "Una meta description de ejemplo bastante completa y optimizada para SEO.", "length": 56, "issues": ["✅ Longitud correcta (56 caracteres)"]},
        "headings": {"headings": {"h1": ["Solo uno"], "h2": ["Subtítulo"], "h3": [], "h4": [], "h5": [], "h6": []}, "issues": ["✅ Un único H1: \"Solo uno\"", "✅ 1 H2 encontrados"]},
        "images": {"total": 3, "without_alt": 0, "empty_alt": 0, "issues": ["✅ Todas las imágenes (3) tienen alt text"]},
        "technical": {"canonical": "https://ejemplo.com/", "https": True, "lang": "es", "viewport": True, "robots": "", "issues": ["✅ Usa HTTPS", "✅ Idioma declarado: es"]},
        "open_graph": {"og": {"og:title": "T", "og:description": "D", "og:image": "i", "og:url": "u"}, "twitter": {}, "issues": ["✅ Open Graph completo (title, description, image, url)"]},
        "performance": {"load_time": 0.8, "size_kb": 50, "issues": ["✅ Tiempo de carga del servidor: 0.8s (excelente)"]},
        "pagespeed": {"available": False},
    }


def test_build_pdf_returns_bytes():
    pdf = build_pdf_reportlab(_full_results())
    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")


def test_build_pdf_handles_low_score():
    d = _full_results()
    d["score"] = 40
    d["deductions"] = ["Sin título (-15)", "Sin HTTPS (-10)"]
    d["title"]["text"] = ""
    d["title"]["length"] = 0
    d["title"]["issues"] = ["❌ No tiene etiqueta <title>"]
    pdf = build_pdf_reportlab(d)
    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")
