"""Auditly SEO analyzer package.

Extracts the on-page SEO analysis logic from the Flask monolith so it can be
tested and reused independently of the web layer.
"""

from .analyzer import (  # noqa: F401
    HEADERS,
    PAGESPEED_API,
    PAGESPEED_KEY,
    analyze_headings,
    analyze_images,
    analyze_keywords,
    analyze_links,
    analyze_meta_description,
    analyze_multi,
    analyze_opengraph,
    analyze_performance,
    analyze_schema,
    analyze_single_url,
    analyze_technical,
    analyze_title,
    compute_score,
    fetch_page,
    fetch_pagespeed,
    generate_recommendations,
    http,
    parse_sitemap,
)

from .pdf import build_pdf_reportlab  # noqa: F401

__all__ = [
    "HEADERS",
    "PAGESPEED_API",
    "PAGESPEED_KEY",
    "analyze_headings",
    "analyze_images",
    "analyze_keywords",
    "analyze_links",
    "analyze_meta_description",
    "analyze_multi",
    "analyze_opengraph",
    "analyze_performance",
    "analyze_schema",
    "analyze_single_url",
    "analyze_technical",
    "analyze_title",
    "build_pdf_reportlab",
    "compute_score",
    "fetch_page",
    "fetch_pagespeed",
    "generate_recommendations",
    "http",
    "parse_sitemap",
]
