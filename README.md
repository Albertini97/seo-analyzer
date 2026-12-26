# 🔍 Auditly

Herramienta web para analizar el SEO on-page de cualquier URL. Construida con **Python + Flask + BeautifulSoup** en el backend y **HTML/CSS/JS vanilla** en el frontend.

## ✨ Qué analiza

| Sección | Checks |
|---|---|
| **Título** | Existencia, longitud (30-60 chars) |
| **Meta Description** | Existencia, longitud (70-160 chars) |
| **Headings** | Estructura H1-H6, unicidad del H1 |
| **Imágenes** | Alt text ausente o vacío |
| **Performance** | Tiempo de carga, tamaño del HTML |
| **SEO Técnico** | Canonical, robots, viewport, lang, HTTPS |
| **Enlazado** | Links internos, externos, nofollow |
| **Open Graph** | og:title, og:description, og:image, og:url, Twitter Cards |
| **Keywords** | Frecuencia y presencia en título/meta |
| **Schema.org** | Datos estructurados JSON-LD y Microdata |
| **Puntuación** | Score 0-100 con desglose de penalizaciones |

## 🚀 Instalación y uso

```bash
# 1. Clona el repositorio
git clone https://github.com/Albertini97/seo-analyzer
cd seo-analyzer

# 2. Instala dependencias
pip install -r requirements.txt

# 3. Lanza el servidor
python app.py

# 4. Abre el navegador en
http://localhost:5050
```

### Variables de entorno

| Variable | Descripción |
|---|---|
| `PAGESPEED_KEY` | API key de Google PageSpeed (opcional). Si no se define, PageSpeed se consulta sin key y puede limitarse por cuota. |

## 🧪 Tests

```bash
pip install -r requirements-dev.txt
pytest
```

38 tests cubren lógica de análisis, generación de PDF, rutas Flask y guardia SSRF.

## 🛠️ Estructura

```
seo-analyzer/
├── app.py                 # Capa Flask (rutas solo)
├── seo_analyzer/
│   ├── __init__.py        # Exportes públicos del paquete
│   ├── analyzer.py        # Lógica de análisis SEO (extraída de app.py)
│   └── pdf.py             # Generador de informe PDF (Reportlab)
├── templates/
│   └── index.html         # Frontend (HTML/CSS/JS vanilla)
├── tests/
│   ├── test_analyzer.py   # Tests unitarios del analizador
│   ├── test_app.py        # Tests de rutas Flask
│   └── test_pdf.py        # Tests del generador de PDF
├── requirements.txt       # Dependencias de producción
├── requirements-dev.txt   # Dependencias de desarrollo (pytest, etc.)
├── .gitignore
├── Procfile
├── railway.json
└── README.md
```

## 🔒 Seguridad

- **Guardia SSRF**: `fetch_page` y `parse-sitemap` rechazan `localhost`, `127.0.0.1`, rangos privados (RFC 1918), link-local y multicast para evitar peticiones a servicios internos.
- **Sesión HTTP compartida**: `requests.Session` reutilizado entre peticiones para reducir overhead de conexiones.
- **Múltiples URLs en paralelo**: `/analyze-multi` usa `ThreadPoolExecutor` en lugar de bucle secuencial.

## 📦 Despliegue

**Railway** (ver `railway.json`) o cualquier host con gunicorn:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 60 --keep-alive 5
```

## 📁 Endpoints API

| Endpoint | Método | Cuerpo | Descripción |
|---|---|---|---|
| `/` | GET | — | Interfaz web |
| `/analyze` | POST | `{ url, pagespeed? }` | Analiza una URL |
| `/analyze-multi` | POST | `{ urls: [...] }` | Analiza varias URLs en paralelo |
| `/parse-sitemap` | POST | `{ url }` | Extrae URLs de un sitemap.xml |
| `/export-csv` | POST | resultados | Exporta checklist CSV |
| `/export-pdf` | POST | resultados | Exporta informe PDF |
| `/ping`, `/health` | GET | — | Health checks |

## 🔮 Próximas mejoras

- [ ] Historial de análisis con base de datos
- [ ] API REST pública con autenticación
- [ ] Comparar dos URLs (ya en UI)

---

Construido por [Alberto Labarta Holgado](https://github.com/Albertini97) · Zaragoza, España 🇪🇸
