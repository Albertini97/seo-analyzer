"""Core SEO on-page analysis logic.

Extracted from the Flask monolith (app.py) so it can be tested and reused
independently of the web layer.
"""

from __future__ import annotations

import json as _json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Auditly/1.0; +https://github.com/Albertini97)"
}

PAGESPEED_API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
PAGESPEED_KEY = ""

# Hosts que nunca deben analizarse (evita SSRF y bucles contra el propio servidor).
BLOCKED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "::ffff:127.0.0.1",
}

# Rangos de direcciones privadas (RFC 1918 / RFC 4193 / RFC 5737).
_PRIVATE_PREFIXES = (
    "10.",
    "172.16.", "172.17.", "172.18.", "172.19.", "172.20.", "172.21.", "172.22.",
    "172.23.", "172.24.", "172.25.", "172.26.", "172.27.", "172.28.", "172.29.",
    "172.30.", "172.31.",
    "192.168.",
    "169.254.",   # link-local
    "224.", "239.", "240.", "241.", "242.", "243.", "244.", "245.", "246.", "247.",
    "248.", "249.", "250.", "251.", "252.", "253.", "254.", "255.",               # multicast/reserved
    "fc00:", "fd00:", "fe80:",                                               # IPv6 private/link-local
)


def _is_blocked_url(url: str) -> bool:
    """Devuelve True si la URL apunta a un host bloqueado o privado."""
    try:
        host = urlparse(url).hostname or ""
    except Exception:
        return True
    host_l = host.lower()
    if host_l in BLOCKED_HOSTS:
        return True
    if host_l.startswith(_PRIVATE_PREFIXES):
        return True
    return False


class HttpClient:
    """Sesión HTTP reutilizable con timeouts y guardias de seguridad."""

    def __init__(self, timeout: int = 20, max_redirects: int = 10):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.timeout = timeout
        self.max_redirects = max_redirects

    def get(self, url: str, **kwargs) -> requests.Response:
        if _is_blocked_url(url):
            raise ValueError(f"URL no permitida (SSRF guard): {url}")
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("allow_redirects", True)
        kwargs.setdefault("verify", True)
        kwargs.setdefault("headers", HEADERS)
        return self.session.get(url, **kwargs)

    def close(self) -> None:
        self.session.close()


# ── Instancia compartida (usada por el módulo y por app.py) ─────────────────

http = HttpClient()


# ── Funciones de análisis individuales ──────────────────────────────────────

def fetch_page(url: str, client: HttpClient | None = None):
    """Descarga una URL y devuelve (html, load_time_s, page_size_bytes)."""
    c = client or http
    start = time.time()
    resp = c.get(url)
    resp.raise_for_status()
    load_time = round(time.time() - start, 2)
    return resp.text, load_time, len(resp.content)


def fetch_pagespeed(url: str, client: HttpClient | None = None) -> dict:
    """Consulta la API de Google PageSpeed (móvil)."""
    c = client or http
    try:
        params = {
            "url": url,
            "strategy": "mobile",
            "category": ["performance", "seo", "accessibility"],
        }
        if PAGESPEED_KEY:
            params["key"] = PAGESPEED_KEY
        resp = c.get(PAGESPEED_API, params=params, timeout=30)
        data = resp.json()
        cats = data.get("lighthouseResult", {}).get("categories", {})
        audits = data.get("lighthouseResult", {}).get("audits", {})
        lcp = audits.get("largest-contentful-paint", {}).get("displayValue", "N/A")
        tbt = audits.get("total-blocking-time", {}).get("displayValue", "N/A")
        cls = audits.get("cumulative-layout-shift", {}).get("displayValue", "N/A")
        fcp = audits.get("first-contentful-paint", {}).get("displayValue", "N/A")
        perf_score = int((cats.get("performance", {}).get("score") or 0) * 100)
        seo_score = int((cats.get("seo", {}).get("score") or 0) * 100)
        a11y_score = int((cats.get("accessibility", {}).get("score") or 0) * 100)
        return {
            "available": True,
            "performance_score": perf_score,
            "seo_score": seo_score,
            "accessibility_score": a11y_score,
            "lcp": lcp,
            "tbt": tbt,
            "cls": cls,
            "fcp": fcp,
        }
    except Exception:
        return {"available": False}


def analyze_title(soup: BeautifulSoup) -> dict:
    tag = soup.find("title")
    title = tag.get_text(strip=True) if tag else ""
    length = len(title)
    issues = []
    if not title:
        issues.append("❌ No tiene etiqueta <title>")
    elif length < 30:
        issues.append(f"⚠️ Título demasiado corto ({length} caracteres, mínimo recomendado: 30)")
    elif length > 60:
        issues.append(f"⚠️ Título demasiado largo ({length} caracteres, máximo recomendado: 60)")
    else:
        issues.append(f"✅ Longitud correcta ({length} caracteres)")
    return {"text": title, "length": length, "issues": issues}


def analyze_meta_description(soup: BeautifulSoup) -> dict:
    tag = soup.find("meta", attrs={"name": "description"})
    desc = tag.get("content", "").strip() if tag else ""
    length = len(desc)
    issues = []
    if not desc:
        issues.append("❌ No tiene meta description")
    elif length < 70:
        issues.append(f"⚠️ Meta description corta ({length} caracteres, mínimo recomendado: 70)")
    elif length > 160:
        issues.append(f"⚠️ Meta description larga ({length} caracteres, máximo recomendado: 160)")
    else:
        issues.append(f"✅ Longitud correcta ({length} caracteres)")
    return {"text": desc, "length": length, "issues": issues}


def analyze_headings(soup: BeautifulSoup) -> dict:
    result = {}
    issues = []
    for level in ["h1", "h2", "h3", "h4", "h5", "h6"]:
        tags = soup.find_all(level)
        result[level] = [t.get_text(strip=True) for t in tags]
    h1s = result["h1"]
    if not h1s:
        issues.append("❌ No hay ningún H1 en la página")
    elif len(h1s) > 1:
        issues.append(f"⚠️ Hay {len(h1s)} H1 — se recomienda solo uno")
    else:
        issues.append(f"✅ Un único H1: \"{h1s[0][:60]}\"")
    if not result["h2"]:
        issues.append("⚠️ No hay H2 — considera estructurar el contenido con subtítulos")
    else:
        issues.append(f"✅ {len(result['h2'])} H2 encontrados")
    return {"headings": result, "issues": issues}


def analyze_images(soup: BeautifulSoup, base_url: str) -> dict:
    imgs = soup.find_all("img")
    total = len(imgs)
    without_alt, empty_alt = [], []
    for img in imgs:
        alt = img.get("alt")
        src = img.get("src", "")
        if alt is None:
            without_alt.append(src)
        elif alt.strip() == "":
            empty_alt.append(src)
    issues = []
    if without_alt:
        issues.append(f"❌ {len(without_alt)} imagen(es) sin atributo alt")
    if empty_alt:
        issues.append(f"⚠️ {len(empty_alt)} imagen(es) con alt vacío")
    if not without_alt and not empty_alt:
        issues.append(f"✅ Todas las imágenes ({total}) tienen alt text")
    if total == 0:
        issues.append("ℹ️ No se encontraron imágenes en la página")
    return {
        "total": total,
        "without_alt": len(without_alt),
        "empty_alt": len(empty_alt),
        "issues": issues,
    }


def analyze_links(soup: BeautifulSoup, base_url: str) -> dict:
    links = soup.find_all("a", href=True)
    internal, external, nofollow = [], [], []
    base_domain = urlparse(base_url).netloc
    for a in links:
        href = a.get("href", "")
        rel = a.get("rel", [])
        full_url = urljoin(base_url, href)
        domain = urlparse(full_url).netloc
        text = a.get_text(strip=True)
        if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        if domain == base_domain:
            internal.append({"url": full_url, "text": text[:50]})
        else:
            external.append({"url": full_url, "text": text[:50]})
        if "nofollow" in rel:
            nofollow.append(full_url)
    issues = [f"ℹ️ {len(internal)} enlaces internos · {len(external)} enlaces externos"]
    if nofollow:
        issues.append(f"ℹ️ {len(nofollow)} enlace(s) con rel='nofollow'")
    return {
        "internal_count": len(internal),
        "external_count": len(external),
        "nofollow_count": len(nofollow),
        "issues": issues,
    }


def analyze_technical(soup: BeautifulSoup, url: str) -> dict:
    issues = []
    canonical = soup.find("link", rel="canonical")
    canonical_url = canonical.get("href", "") if canonical else ""
    if not canonical_url:
        issues.append("⚠️ No tiene URL canónica (rel=canonical)")
    else:
        issues.append(f"✅ Canonical: {canonical_url[:60]}")
    robots = soup.find("meta", attrs={"name": re.compile("robots", re.I)})
    robots_content = robots.get("content", "") if robots else ""
    if "noindex" in robots_content.lower():
        issues.append("❌ La página tiene meta robots=noindex — Google no la indexará")
    elif robots_content:
        issues.append(f"✅ Meta robots: {robots_content}")
    else:
        issues.append("ℹ️ No tiene meta robots (se asume indexable)")
    viewport = soup.find("meta", attrs={"name": "viewport"})
    if not viewport:
        issues.append("❌ Sin meta viewport — puede no ser móvil-friendly")
    else:
        issues.append("✅ Meta viewport presente (móvil-friendly)")
    html_tag = soup.find("html")
    lang = html_tag.get("lang", "") if html_tag else ""
    if not lang:
        issues.append("⚠️ El atributo lang no está definido en <html>")
    else:
        issues.append(f"✅ Idioma declarado: {lang}")
    if url.startswith("https://"):
        issues.append("✅ Usa HTTPS")
    else:
        issues.append("❌ No usa HTTPS — penalización SEO y de seguridad")
    return {
        "canonical": canonical_url,
        "robots": robots_content,
        "viewport": bool(viewport),
        "lang": lang,
        "https": url.startswith("https://"),
        "issues": issues,
    }


def analyze_opengraph(soup: BeautifulSoup) -> dict:
    og_tags = {}
    for tag in soup.find_all("meta", property=re.compile("^og:")):
        og_tags[tag.get("property", "")] = tag.get("content", "")
    twitter_tags = {}
    for tag in soup.find_all("meta", attrs={"name": re.compile("^twitter:")}):
        twitter_tags[tag.get("name", "")] = tag.get("content", "")
    issues = []
    essential_og = ["og:title", "og:description", "og:image", "og:url"]
    missing = [k for k in essential_og if k not in og_tags]
    if missing:
        issues.append(f"⚠️ Open Graph incompleto — faltan: {', '.join(missing)}")
    else:
        issues.append("✅ Open Graph completo (title, description, image, url)")
    if not twitter_tags:
        issues.append("⚠️ Sin Twitter/X Card meta tags")
    else:
        issues.append("✅ Twitter/X Card meta tags presentes")
    return {"og": og_tags, "twitter": twitter_tags, "issues": issues}


def analyze_performance(load_time: float, page_size_bytes: int) -> dict:
    issues = []
    size_kb = round(page_size_bytes / 1024, 1)
    if load_time < 1.0:
        issues.append(f"✅ Tiempo de carga del servidor: {load_time}s (excelente)")
    elif load_time < 2.5:
        issues.append(f"✅ Tiempo de carga del servidor: {load_time}s (bueno)")
    elif load_time < 4.0:
        issues.append(f"⚠️ Tiempo de carga del servidor: {load_time}s (mejorable)")
    else:
        issues.append(f"❌ Tiempo de carga del servidor: {load_time}s (lento)")
    if size_kb < 200:
        issues.append(f"✅ Tamaño HTML: {size_kb} KB (ligero)")
    elif size_kb < 500:
        issues.append(f"ℹ️ Tamaño HTML: {size_kb} KB (normal)")
    else:
        issues.append(f"⚠️ Tamaño HTML: {size_kb} KB (considera optimizar)")
    return {"load_time": load_time, "size_kb": size_kb, "issues": issues}


def analyze_keywords(soup: BeautifulSoup, title: str, meta_desc: str) -> dict:
    stopwords = set([
        'de', 'la', 'el', 'en', 'y', 'a', 'los', 'las', 'un', 'una', 'por', 'con', 'del',
        'se', 'que', 'es', 'su', 'lo', 'al', 'para', 'como', 'pero', 'o', 'si', 'no', 'le',
        'the', 'and', 'of', 'to', 'in', 'is', 'it', 'that', 'this', 'for', 'on', 'are', 'at',
    ])
    # Trabajar sobre una copia para no mutar el soup del llamante.
    soup_copy = BeautifulSoup(soup.prettify(), "html.parser")
    for tag in soup_copy.find_all(['script', 'style', 'nav', 'footer', 'header']):
        tag.decompose()
    text = soup_copy.get_text(separator=' ', strip=True).lower()
    words = re.findall(r'\b[a-záéíóúñü]{4,}\b', text)
    freq = {}
    for w in words:
        if w not in stopwords:
            freq[w] = freq.get(w, 0) + 1
    top_keywords = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:10]
    title_lower = title.lower()
    meta_lower = meta_desc.lower()
    matches_title = [kw for kw, _ in top_keywords[:5] if kw in title_lower]
    matches_meta = [kw for kw, _ in top_keywords[:5] if kw in meta_lower]
    issues = []
    if matches_title:
        issues.append(f"✅ Keywords del contenido presentes en el título: {', '.join(matches_title)}")
    else:
        issues.append("⚠️ Las palabras más frecuentes del contenido no aparecen en el título")
    if matches_meta:
        issues.append(f"✅ Keywords del contenido presentes en meta description: {', '.join(matches_meta)}")
    else:
        issues.append("⚠️ Las palabras más frecuentes del contenido no aparecen en la meta description")
    return {
        "top_keywords": top_keywords,
        "matches_title": matches_title,
        "matches_meta": matches_meta,
        "issues": issues,
    }


def analyze_schema(soup: BeautifulSoup) -> dict:
    issues = []
    schemas_found = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = _json.loads(script.string or "{}")
            schema_type = data.get("@type", "Desconocido")
            if isinstance(schema_type, list):
                schema_type = ", ".join(schema_type)
            schemas_found.append({"type": schema_type, "format": "JSON-LD"})
        except Exception:
            pass
    for m in soup.find_all(attrs={"itemtype": True}):
        itype = m.get("itemtype", "")
        schema_type = itype.split("/")[-1] if "/" in itype else itype
        schemas_found.append({"type": schema_type, "format": "Microdata"})
    if not schemas_found:
        issues.append(
            "⚠️ No se detectaron datos estructurados (Schema.org). "
            "Recomendado para rich snippets en Google"
        )
    else:
        types = list(set(s['type'] for s in schemas_found))
        issues.append(
            f"✅ {len(schemas_found)} schema(s) detectado(s): {', '.join(types[:5])}"
        )
        types_lower = [t.lower() for t in types]
        if any(t in types_lower for t in ['organization', 'localbusiness', 'website']):
            issues.append("✅ Schema de organización/negocio presente")
        if any(t in types_lower for t in ['product', 'offer']):
            issues.append("✅ Schema de producto presente")
        if any(t in types_lower for t in ['breadcrumb', 'breadcrumblist']):
            issues.append("✅ Breadcrumbs estructurados presentes")
        if any(t in types_lower for t in ['faqpage', 'faq']):
            issues.append("✅ Schema FAQ presente — puede generar rich snippets")
    return {"schemas": schemas_found, "count": len(schemas_found), "issues": issues}


def generate_recommendations(results: dict) -> list:
    recs = []
    if not results["title"]["text"]:
        recs.append({
            "priority": "CRITICO", "area": "Titulo",
            "problem": "No hay etiqueta title",
            "action": "Añade una etiqueta <title> única de 30-60 caracteres con la keyword principal al inicio.",
        })
    elif results["title"]["length"] < 30:
        recs.append({
            "priority": "IMPORTANTE", "area": "Titulo",
            "problem": f'Titulo corto ({results["title"]["length"]} chars)',
            "action": "Amplía el título a 30-60 caracteres. Incluye la keyword principal y el nombre de la marca.",
        })
    elif results["title"]["length"] > 60:
        recs.append({
            "priority": "IMPORTANTE", "area": "Titulo",
            "problem": f'Titulo largo ({results["title"]["length"]} chars)',
            "action": "Reduce el título a menos de 60 caracteres. Google trunca el resto. Mantén la keyword principal al inicio.",
        })
    if not results["meta_description"]["text"]:
        recs.append({
            "priority": "IMPORTANTE", "area": "Meta Description",
            "problem": "No hay meta description",
            "action": "Escribe una meta description de 70-160 caracteres con una llamada a la acción clara.",
        })
    elif results["meta_description"]["length"] > 160:
        recs.append({
            "priority": "MENOR", "area": "Meta Description",
            "problem": f'Meta description larga ({results["meta_description"]["length"]} chars)',
            "action": "Reduce a menos de 160 caracteres. Google la truncará de todas formas. Pon lo más importante al principio.",
        })
    elif results["meta_description"]["length"] < 70:
        recs.append({
            "priority": "MENOR", "area": "Meta Description",
            "problem": "Meta description corta",
            "action": "Amplía a al menos 70 caracteres para aprovechar el espacio en los resultados de búsqueda.",
        })
    h1s = results["headings"]["headings"]["h1"]
    if not h1s:
        recs.append({
            "priority": "CRITICO", "area": "Headings",
            "problem": "No hay H1",
            "action": "Añade un único H1 con la keyword principal. Es el elemento de contenido más importante para el SEO on-page.",
        })
    elif len(h1s) > 1:
        recs.append({
            "priority": "IMPORTANTE", "area": "Headings",
            "problem": f"Hay {len(h1s)} H1",
            "action": "Deja solo un H1 y convierte los demás en H2 o H3. Cada página debe tener exactamente un H1.",
        })
    if results["images"]["without_alt"] > 0:
        recs.append({
            "priority": "IMPORTANTE", "area": "Imagenes",
            "problem": f'{results["images"]["without_alt"]} imagen(es) sin alt',
            "action": "Añade alt descriptivo a todas las imágenes. Usa keywords de forma natural. Mejora SEO y accesibilidad.",
        })
    if results["images"]["empty_alt"] > 0:
        recs.append({
            "priority": "MENOR", "area": "Imagenes",
            "problem": f'{results["images"]["empty_alt"]} imagen(es) con alt vacío',
            "action": "Rellena los alt vacíos con descripciones relevantes o confirma que son decorativas (alt='' intencionalmente).",
        })
    if not results["technical"]["canonical"]:
        recs.append({
            "priority": "IMPORTANTE", "area": "SEO Tecnico",
            "problem": "No hay URL canónica",
            "action": 'Añade <link rel="canonical" href="URL"> en el <head>. Evita problemas de contenido duplicado.',
        })
    if not results["technical"]["https"]:
        recs.append({
            "priority": "CRITICO", "area": "SEO Tecnico",
            "problem": "No usa HTTPS",
            "action": "Instala un certificado SSL. Google penaliza HTTP. Let's Encrypt es gratuito en la mayoría de hostings.",
        })
    if not results["technical"]["lang"]:
        recs.append({
            "priority": "MENOR", "area": "SEO Tecnico",
            "problem": "Sin atributo lang",
            "action": 'Añade lang al <html>. Ejemplo: <html lang="es">. Ayuda a buscadores y lectores de pantalla.',
        })
    if not results["technical"]["viewport"]:
        recs.append({
            "priority": "CRITICO", "area": "SEO Tecnico",
            "problem": "Sin meta viewport",
            "action": 'Añade <meta name="viewport" content="width=device-width, initial-scale=1"> en el <head>.',
        })
    if results["performance"]["load_time"] > 4:
        recs.append({
            "priority": "CRITICO", "area": "Performance",
            "problem": f'Carga muy lenta: {results["performance"]["load_time"]}s',
            "action": "Activa Gzip/Brotli, usa CDN, optimiza imágenes y elimina recursos bloqueantes. Objetivo: <2.5s.",
        })
    elif results["performance"]["load_time"] > 2.5:
        recs.append({
            "priority": "IMPORTANTE", "area": "Performance",
            "problem": f'Carga lenta: {results["performance"]["load_time"]}s',
            "action": "Activa compresión Gzip, optimiza imágenes y usa caché de navegador. Objetivo de Google para LCP: <2.5s.",
        })
    if results["performance"]["size_kb"] > 500:
        recs.append({
            "priority": "MENOR", "area": "Performance",
            "problem": f'HTML pesado: {results["performance"]["size_kb"]} KB',
            "action": "Minifica el HTML y elimina comentarios y código muerto. HTML >500KB suele indicar contenido inline innecesario.",
        })
    essential_og = ["og:title", "og:description", "og:image", "og:url"]
    missing_og = [k for k in essential_og if k not in results["open_graph"]["og"]]
    if missing_og:
        recs.append({
            "priority": "MENOR", "area": "Open Graph",
            "problem": f'Faltan: {", ".join(missing_og)}',
            "action": "Añade las meta tags Open Graph faltantes. Controlan cómo se ve la página al compartirla en redes sociales.",
        })
    if not results["open_graph"]["twitter"]:
        recs.append({
            "priority": "MENOR", "area": "Twitter/X",
            "problem": "Sin Twitter Card",
            "action": 'Añade <meta name="twitter:card" content="summary_large_image"> y las demás twitter: meta tags.',
        })
    if results.get("schema", {}).get("count", 0) == 0:
        recs.append({
            "priority": "IMPORTANTE", "area": "Schema.org",
            "problem": "Sin datos estructurados",
            "action": "Implementa Schema.org en JSON-LD. Mínimo: Organization o WebSite. Para e-commerce añade Product. Mejora los rich snippets.",
        })
    kw = results.get("keywords", {})
    if kw and not kw.get("matches_title"):
        top5 = ", ".join(k for k, _ in kw.get("top_keywords", [])[:5])
        recs.append({
            "priority": "IMPORTANTE", "area": "Keywords",
            "problem": "Keywords del contenido ausentes en el título",
            "action": f'Las palabras más frecuentes son: {top5}. Considera incluir alguna en el título y la meta description.',
        })
    order = {"CRITICO": 0, "IMPORTANTE": 1, "MENOR": 2}
    recs.sort(key=lambda x: order.get(x["priority"], 3))
    return recs


def compute_score(results: dict) -> tuple[int, list]:
    score = 100
    deductions = []
    if not results["title"]["text"]:
        score -= 15
        deductions.append("Sin título (-15)")
    elif results["title"]["length"] > 60 or results["title"]["length"] < 30:
        score -= 5
        deductions.append("Título fuera de rango (-5)")
    if not results["meta_description"]["text"]:
        score -= 10
        deductions.append("Sin meta description (-10)")
    elif results["meta_description"]["length"] > 160 or results["meta_description"]["length"] < 70:
        score -= 3
        deductions.append("Meta description fuera de rango (-3)")
    h1s = results["headings"]["headings"]["h1"]
    if not h1s:
        score -= 10
        deductions.append("Sin H1 (-10)")
    elif len(h1s) > 1:
        score -= 5
        deductions.append("Múltiples H1 (-5)")
    if results["images"]["without_alt"] > 0:
        ded = min(results["images"]["without_alt"] * 2, 10)
        score -= ded
        deductions.append(f"Imágenes sin alt (-{ded})")
    if not results["technical"]["canonical"]:
        score -= 5
        deductions.append("Sin canonical (-5)")
    if not results["technical"]["viewport"]:
        score -= 8
        deductions.append("Sin viewport (-8)")
    if not results["technical"]["https"]:
        score -= 10
        deductions.append("Sin HTTPS (-10)")
    if not results["technical"]["lang"]:
        score -= 3
        deductions.append("Sin lang (-3)")
    essential_og = ["og:title", "og:description", "og:image", "og:url"]
    missing_og = [k for k in essential_og if k not in results["open_graph"]["og"]]
    if len(missing_og) >= 3:
        score -= 5
        deductions.append("Open Graph incompleto (-5)")
    if results["performance"]["load_time"] > 4:
        score -= 8
        deductions.append("Carga muy lenta (-8)")
    elif results["performance"]["load_time"] > 2.5:
        score -= 4
        deductions.append("Carga lenta (-4)")
    return max(score, 0), deductions


# ── Orquestador de una URL ──────────────────────────────────────────────────

def analyze_single_url(url: str, client: HttpClient | None = None, include_pagespeed: bool = True) -> dict:
    """Analiza una URL individual y devuelve el diccionario de resultados completo."""
    c = client or http
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        html, load_time, page_size = fetch_page(url, client=c)
    except Exception as e:
        return {"url": url, "error": str(e), "score": 0}
    soup = BeautifulSoup(html, "html.parser")
    title_data = analyze_title(soup)
    meta_data = analyze_meta_description(soup)

    results = {
        "url": url,
        "title": title_data,
        "meta_description": meta_data,
        "headings": analyze_headings(soup),
        "images": analyze_images(soup, url),
        "links": analyze_links(soup, url),
        "technical": analyze_technical(soup, url),
        "open_graph": analyze_opengraph(soup),
        "performance": analyze_performance(load_time, page_size),
        "keywords": analyze_keywords(soup, title_data["text"], meta_data["text"]),
        "schema": analyze_schema(soup),
        "pagespeed": fetch_pagespeed(url, client=c) if include_pagespeed else {"available": False},
    }
    score, deductions = compute_score(results)
    results["score"] = score
    results["deductions"] = deductions
    results["recommendations"] = generate_recommendations(results)
    return results


# ── Múltiples URLs (paralelo) ───────────────────────────────────────────────

def analyze_multi(urls: list[str], client: HttpClient | None = None, include_pagespeed: bool = False) -> dict:
    """Analiza varias URLs en paralelo y devuelve resultados + resumen agregado."""
    c = client or http
    cleaned = []
    for u in urls[:10]:
        u = u.strip()
        if u:
            if not u.startswith(("http://", "https://")):
                u = "https://" + u
            cleaned.append(u)
    if not cleaned:
        return {"error": "No se encontraron URLs válidas", "results": [], "summary": {}}

    results = []
    # requests.Session no es garantizado thread-safe bajo cargas concurrentes,
    # así que cada worker construye su propio HttpClient clonando la configuracion
    # del cliente compartido. Los clientes "duck-typed" inyectados (tests) se usan
    # tal cual para conservar la inyectabilidad sin tocar la red.
    def _analyze_one(u: str) -> dict:
        if isinstance(c, HttpClient):
            worker = HttpClient(timeout=c.timeout, max_redirects=c.max_redirects)
        else:
            worker = c
        return analyze_single_url(u, worker, include_pagespeed)

    with ThreadPoolExecutor(max_workers=min(len(cleaned), 8)) as pool:
        future_to_url = {pool.submit(_analyze_one, u): u for u in cleaned}
        for future in as_completed(future_to_url):
            results.append(future.result())
    # Mantener el orden original de las URLs.
    order = {u: i for i, u in enumerate(cleaned)}
    results.sort(key=lambda r: order.get(r.get("url", ""), 10**9))

    valid = [r for r in results if "error" not in r]
    summary = {
        "total_urls": len(cleaned),
        "analyzed": len(valid),
        "errors": len(results) - len(valid),
        "avg_score": round(sum(r["score"] for r in valid) / len(valid), 1) if valid else 0,
        "min_score": min((r["score"] for r in valid), default=0),
        "max_score": max((r["score"] for r in valid), default=0),
        "no_title": sum(1 for r in valid if not r["title"]["text"]),
        "no_meta": sum(1 for r in valid if not r["meta_description"]["text"]),
        "no_h1": sum(1 for r in valid if not r["headings"]["headings"]["h1"]),
        "no_canonical": sum(1 for r in valid if not r["technical"]["canonical"]),
        "no_https": sum(1 for r in valid if not r["technical"]["https"]),
        "images_no_alt": sum(r["images"]["without_alt"] for r in valid),
        "slow_pages": sum(1 for r in valid if r["performance"]["load_time"] > 3),
        "critical_issues": [],
    }
    if summary["no_title"] > 0:
        summary["critical_issues"].append(f"{summary['no_title']} página(s) sin título")
    if summary["no_h1"] > 0:
        summary["critical_issues"].append(f"{summary['no_h1']} página(s) sin H1")
    if summary["no_https"] > 0:
        summary["critical_issues"].append(f"{summary['no_https']} página(s) sin HTTPS")
    if summary["no_canonical"] > 0:
        summary["critical_issues"].append(f"{summary['no_canonical']} página(s) sin canonical")
    if summary["images_no_alt"] > 0:
        summary["critical_issues"].append(f"{summary['images_no_alt']} imagen(es) sin alt en total")

    return {"results": results, "summary": summary}


def parse_sitemap(sitemap_url: str, client: HttpClient | None = None) -> dict:
    """Extrae URLs de un sitemap.xml."""
    c = client or http
    if not sitemap_url.startswith(("http://", "https://")):
        sitemap_url = "https://" + sitemap_url
    if "sitemap" not in sitemap_url.lower():
        base = sitemap_url.rstrip("/")
        sitemap_url = base + "/sitemap.xml"
    try:
        resp = c.get(sitemap_url, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "xml")
        locs = soup.find_all("loc")
        urls = [loc.get_text(strip=True) for loc in locs if loc.get_text(strip=True)]
        urls = [u for u in urls if not any(u.lower().endswith(ext) for ext in ['.jpg', '.png', '.gif', '.pdf', '.xml', '.css', '.js'])]
        return {"urls": urls[:50], "total": len(urls)}
    except Exception as e:
        return {"error": f"No se pudo leer el sitemap: {str(e)}", "urls": [], "total": 0}
