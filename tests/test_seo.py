import inspect
import os
import shutil

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient

from beaverhabits.frontend import layout
from beaverhabits.main import Digest
from beaverhabits.routes import astro


def test_astro_routes_get_and_head(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    repo_statics = os.path.join(os.path.dirname(os.path.dirname(__file__)), "statics")
    shutil.copytree(repo_statics, tmp_path / "statics")
    astro_dist = tmp_path / "statics" / "astro" / "dist"
    (astro_dist / "_astro").mkdir(parents=True, exist_ok=True)
    (astro_dist / "landing").mkdir(parents=True, exist_ok=True)
    (astro_dist / "privacy" / "ios").mkdir(parents=True, exist_ok=True)
    (astro_dist / "index.html").write_text("<html><title>Home</title></html>")
    (astro_dist / "privacy" / "ios" / "index.html").write_text("<html><title>iOS Privacy</title></html>")

    test_app = FastAPI()
    astro.init_astro_routes(test_app)
    client = TestClient(test_app)

    for path in ["/robots.txt", "/llms.txt", "/sitemap.xml", "/", "/privacy/ios", "/privacy/ios/"]:
        get_resp = client.get(path)
        head_resp = client.head(path)
        assert get_resp.status_code == 200
        assert head_resp.status_code == 200
        assert head_resp.content == b""

    llms_text = client.get("/llms.txt").text
    assert "# Beaver Habit Tracker" in llms_text
    assert "linkedin.com/in/daya0576" in llms_text

    robots_text = client.get("/robots.txt").text
    assert "Crawl-delay" not in robots_text
    assert "Sitemap: https://beaverhabits.com/sitemap.xml" in robots_text

    sitemap_text = client.get("/sitemap.xml").text
    assert sitemap_text.count("2026-12-08") == 5

    for path in ["/pricing", "/pricing/"]:
        get_resp = client.get(path, follow_redirects=False)
        head_resp = client.head(path, follow_redirects=False)
        assert get_resp.status_code == 301
        assert head_resp.status_code == 301
        assert get_resp.headers["location"] == "/#pricing"
        assert head_resp.headers["location"] == "/#pricing"


def test_api_docs_noindex_and_head_middleware():
    test_app = FastAPI()
    test_app.middleware("http")(Digest)

    for path in ["/demo", "/privacy", "/terms", "/login", "/register"]:
        @test_app.get(path)
        def _page(p=path):
            return HTMLResponse(f"<html><body>{p}</body></html>")

    client = TestClient(test_app)

    for path in ["/docs", "/redoc", "/openapi.json"]:
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("x-robots-tag") == "noindex, nofollow"

    for path in ["/demo", "/privacy", "/terms", "/login", "/register"]:
        get_resp = client.get(path)
        head_resp = client.head(path)
        assert get_resp.status_code == 200
        assert path in get_resp.text
        assert head_resp.status_code == 200
        assert head_resp.content == b""


def test_privacy_terms_and_demo_seo_metadata():
    astro_src = inspect.getsource(astro)
    assert '<meta name="robots" content="index, follow">' in astro_src
    assert '<meta property="og:title" content="Privacy Policy - Beaver Habit Tracker">' in astro_src
    assert '<meta property="og:title" content="Terms of Service - Beaver Habit Tracker">' in astro_src
    assert '<meta name="twitter:card" content="summary">' in astro_src

    layout_src = inspect.getsource(layout.custom_headers)
    assert "https://beaverhabits.com/landing/statics/screenshot-1.jpg" in layout_src
    assert '"operatingSystem": "Web, iOS, iPadOS"' in layout_src
    assert '"name": "Henry Zhu"' in layout_src
    assert '"https://www.linkedin.com/in/daya0576/"' in layout_src

    help_src = inspect.getsource(layout.show_help_dialog)
    assert "https://beaverhabits.com/#pricing" in help_src
    assert "www.beaverhabits.com/pricing" not in help_src
