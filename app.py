"""Auditly — Flask web layer.

Delegates SEO analysis, CSV and PDF generation to the ``seo_analyzer`` package.
Kept thin on purpose: all business logic lives in ``seo_analyzer/``.
"""

from __future__ import annotations

import os

from flask import Flask, request, jsonify, render_template, Response
from flask_cors import CORS

from seo_analyzer import (
    analyze_multi,
    analyze_single_url,
    build_pdf_reportlab,
    http,
    parse_sitemap,
)

app = Flask(__name__)
CORS(app)

# API key opcional de PageSpeed (se lee de variable de entorno).
PAGESPEED_KEY = os.environ.get("PAGESPEED_KEY", "")
if PAGESPEED_KEY:
    from seo_analyzer.analyzer import PAGESPEED_API  # noqa: F401  (used indirectly via module)
    import seo_analyzer.analyzer as _an
    _an.PAGESPEED_KEY = PAGESPEED_KEY


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    include_pagespeed = bool(data.get("pagespeed", True))
    if not url:
        return jsonify({"error": "URL requerida"}), 400
    try:
        result = analyze_single_url(url, client=http, include_pagespeed=include_pagespeed)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:  # pragma: no cover - red de seguridad
        return jsonify({"error": f"Error al analizar la URL: {str(e)}"}), 500
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)


@app.route("/analyze-multi", methods=["POST"])
def analyze_multi_route():
    data = request.get_json(silent=True) or {}
    urls = data.get("urls", [])
    include_pagespeed = bool(data.get("pagespeed", False))
    try:
        result = analyze_multi(urls, client=http, include_pagespeed=include_pagespeed)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)


@app.route("/parse-sitemap", methods=["POST"])
def parse_sitemap_route():
    data = request.get_json(silent=True) or {}
    sitemap_url = (data.get("url") or "").strip()
    try:
        result = parse_sitemap(sitemap_url, client=http)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)


@app.route("/export-csv", methods=["POST"])
def export_csv():
    import csv
    import io
    from urllib.parse import urlparse

    d = request.get_json(silent=True) or {}
    try:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Prioridad', 'Area', 'Problema', 'Accion recomendada', 'Estado'])

        for rec in d.get('recommendations', []):
            writer.writerow([
                rec.get('priority', ''),
                rec.get('area', ''),
                rec.get('problem', ''),
                rec.get('action', ''),
                'Pendiente',
            ])

        writer.writerow([])
        writer.writerow(['SECCION', 'CHECK', '', '', ''])
        sections = [
            ('Titulo', d.get('title', {}).get('issues', [])),
            ('Meta Description', d.get('meta_description', {}).get('issues', [])),
            ('Headings', d.get('headings', {}).get('issues', [])),
            ('Imagenes', d.get('images', {}).get('issues', [])),
            ('SEO Tecnico', d.get('technical', {}).get('issues', [])),
            ('Performance', d.get('performance', {}).get('issues', [])),
            ('Open Graph', d.get('open_graph', {}).get('issues', [])),
            ('Keywords', d.get('keywords', {}).get('issues', [])),
            ('Schema', d.get('schema', {}).get('issues', [])),
        ]
        for section_name, issues in sections:
            for issue in issues:
                clean_issue = (issue
                               .replace('✅', '[OK]').replace('⚠️', '[!]')
                               .replace('❌', '[X]').replace('ℹ️', '[i]'))
                estado = 'OK' if '[OK]' in clean_issue else 'Revisar'
                writer.writerow([section_name, clean_issue, '', '', estado])

        domain = urlparse(d.get("url", "")).netloc.replace("www.", "")
        client = d.get('client_name', '').strip().replace(' ', '_')
        filename = f"seo-checklist-{domain}{'-' + client if client else ''}.csv"
        return Response(
            '\ufeff' + output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/export-pdf", methods=["POST"])
def export_pdf():
    d = request.get_json(silent=True) or {}
    try:
        pdf = build_pdf_reportlab(d)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    from urllib.parse import urlparse
    domain = urlparse(d.get("url", "")).netloc.replace("www.", "")
    client = d.get('client_name', '').strip().replace(' ', '_')
    filename = f"seo-report-{domain}{'-para-' + client if client else ''}.pdf"
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.route("/ping")
def ping():
    return jsonify({"status": "ok", "service": "Auditly"}), 200


@app.route("/health")
def health():
    return jsonify({"status": "healthy"}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5050)
