"""Tests for multi-locale (en, es, de, fr, pt-br) Quantitative Lab SEO pages, hreflang, and 0-Cyrillic gate."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app.core.seo_intl_guides import list_intl_guides
from app.core.seo_intl_i18n import INTL_LOCALES
from app.main import app

CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")


def test_all_intl_locales_render_with_zero_cyrillic_and_valid_hreflang():
    client = TestClient(app)

    for loc in INTL_LOCALES:
        paths = [
            f"/{loc}/",
            f"/{loc}/lab",
            f"/{loc}/lab/crypto/btc",
            f"/{loc}/lab/stocks/aapl",
            f"/{loc}/lab/pair/btc-vs-eth",
            f"/{loc}/guides",
        ]
        for g in list_intl_guides(loc):
            paths.append(f"/{loc}/guides/{g['slug']}")

        for path in paths:
            resp = client.get(path)
            assert resp.status_code == 200, f"Failed {path}: {resp.status_code}"
            html = resp.text
            cyr = CYRILLIC_RE.findall(html)
            assert not cyr, f"Found Cyrillic characters on {path}: {cyr[:10]}"
            assert 'href="/ru/' not in html, f"Broken /ru/ link leaked on {path}"
            assert f'href="/{loc}/lab"' in html, f"Missing localized /{loc}/lab nav link on {path}"
            assert 'rel="canonical"' in html, f"Missing canonical on {path}"
            assert 'hreflang="x-default"' in html, f"Missing x-default hreflang on {path}"
            assert 'hreflang="en"' in html, f"Missing en hreflang on {path}"
            assert 'hreflang="pt-BR"' in html, f"Missing pt-BR hreflang on {path}"
            assert '"@type": "Organization"' in html, f"Missing Organization JSON-LD on {path}"
            assert "og-meanx.png" in html, f"Missing og:image on {path}"


def test_intl_sitemaps_and_robots_entries():
    client = TestClient(app)

    r_sm = client.get("/sitemap.xml")
    assert r_sm.status_code == 200
    for loc in INTL_LOCALES:
        assert f"sitemap-intl-{loc}.xml" in r_sm.text
        r_loc = client.get(f"/sitemap-intl-{loc}.xml")
        assert r_loc.status_code == 200
        assert f"/{loc}/lab/crypto/btc" in r_loc.text
        assert f"/{loc}/lab/stocks/aapl" in r_loc.text
        assert f"/{loc}/guides/" in r_loc.text

    r_robots = client.get("/robots.txt")
    assert r_robots.status_code == 200
    for loc in INTL_LOCALES:
        assert f"Allow: /{loc}/" in r_robots.text

    # Ensure /{locale} wildcard does not shadow /app or /
    assert client.get("/").status_code == 200
    assert client.get("/app").status_code == 200
