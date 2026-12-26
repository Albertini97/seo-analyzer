"""Tests de las rutas Flask (app.py) con cliente de prueba y mockeo de red."""

import json

import pytest

import app as app_module
from seo_analyzer.analyzer import _is_blocked_url


@pytest.fixture
def client():
    app_module.app.testing = True
    with app_module.app.test_client() as client:
        yield client


class FakeResponse:
    def __init__(self, text="<html><head><title>Título de prueba SEO aquí</title></head><body><h1>H1 único</h1><p>contenido de la página para analizar palabras clave y SEO</p></body></html>", status_code=200):
        self.text = text
        self.status_code = status_code
        self.content = text.encode()

    def raise_for_status(self):
        if self.status_code >= 400:
            from requests.exceptions import HTTPError
            raise HTTPError(self.status_code)

    def json(self):
        return {
            "lighthouseResult": {
                "categories": {
                    "performance": {"score": 0.85},
                    "seo": {"score": 0.9},
                    "accessibility": {"score": 0.8},
                },
                "audits": {
                    "largest-contentful-paint": {"displayValue": "1.2 s"},
                    "total-blocking-time": {"displayValue": "150 ms"},
                    "cumulative-layout-shift": {"displayValue": "0.05"},
                    "first-contentful-paint": {"displayValue": "0.9 s"},
                },
            }
        }


class FakeClient:
    def get(self, url, **kwargs):
        # Replicar el guardia SSRF de HttpClient.get para que las rutas lo respeten.
        if _is_blocked_url(url):
            raise ValueError(f"URL no permitida (SSRF guard): {url}")
        if "pagespeedonline" in url:
            return FakeResponse(status_code=200)
        return FakeResponse()

    def close(self):
        pass


@pytest.fixture(autouse=True)
def patch_http(monkeypatch):
    monkeypatch.setattr(app_module.http, "get", FakeClient().get)


def test_analyze_ok(client):
    resp = client.post("/analyze", data=json.dumps({"url": "https://ejemplo.com/", "pagespeed": True}), content_type="application/json")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["url"] == "https://ejemplo.com/"
    assert data["score"] > 0
    assert data["title"]["text"] == "Título de prueba SEO aquí"
    assert "recommendations" in data


def test_analyze_missing_url(client):
    resp = client.post("/analyze", data=json.dumps({}), content_type="application/json")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_analyze_blocked_url(client):
    resp = client.post("/analyze", data=json.dumps({"url": "http://127.0.0.1/"}), content_type="application/json")
    assert resp.status_code == 400
    assert "no permitida" in resp.get_json()["error"]


def test_analyze_multi_ok(client):
    resp = client.post("/analyze-multi", data=json.dumps({"urls": ["https://ejemplo.com/", "https://otro.com/"]}), content_type="application/json")
    assert resp.status_code == 200
    data = resp.get_json()
    assert "results" in data
    assert "summary" in data
    assert data["summary"]["total_urls"] == 2


def test_parse_sitemap_blocked(client):
    resp = client.post("/parse-sitemap", data=json.dumps({"url": "http://localhost/sitemap.xml"}), content_type="application/json")
    assert resp.status_code == 400
    assert "no permitida" in resp.get_json()["error"]
