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


def test_intl_pseo_and_bofu_pages_wave_gating_and_zero_cyrillic():
    client = TestClient(app)

    for loc in ("en", "de", "fr", "es"):
        # P0 Calculator (index, follow + interactive DOM)
        r_calc = client.get(f"/{loc}/calculators/position-size-stocks")
        assert r_calc.status_code == 200
        assert not CYRILLIC_RE.search(r_calc.text), f"Cyrillic leaked on /{loc}/calculators/position-size-stocks"
        assert 'href="/ru/' not in r_calc.text
        assert 'content="index, follow"' in r_calc.text
        assert 'id="meanx-calc"' in r_calc.text

        # P0 Screener (index, follow + blurred paywall)
        r_scr = client.get(f"/{loc}/screeners/pairs-trading-cointegration")
        assert r_scr.status_code == 200
        assert not CYRILLIC_RE.search(r_scr.text), f"Cyrillic leaked on /{loc}/screeners/pairs-trading-cointegration"
        assert 'href="/ru/' not in r_scr.text
        assert 'content="index, follow"' in r_scr.text
        assert "pseo-paywall-card" in r_scr.text

        # P0 Stock & Crypto quant pages
        for path in (f"/{loc}/stocks/aapl", f"/{loc}/crypto/btc"):
            r = client.get(path)
            assert r.status_code == 200, f"Failed {path}"
            assert not CYRILLIC_RE.search(r.text), f"Cyrillic leaked on {path}"
            assert 'href="/ru/' not in r.text
            assert 'content="index, follow"' in r.text

        # P1 & P2 pages remain accessible with noindex, follow under default max_priority=1
        r_p1 = client.get(f"/{loc}/stocks/aapl/backtest")
        assert r_p1.status_code == 200
        assert 'content="noindex, follow"' in r_p1.text
        assert not CYRILLIC_RE.search(r_p1.text)

        r_p2 = client.get(f"/{loc}/pairs/aapl-vs-msft")
        assert r_p2.status_code == 200
        assert 'content="noindex, follow"' in r_p2.text
        assert not CYRILLIC_RE.search(r_p2.text)

        # BOFU Blog index + detail with native HTML <table>
        r_bidx = client.get(f"/{loc}/blog")
        assert r_bidx.status_code == 200
        assert not CYRILLIC_RE.search(r_bidx.text)
        assert 'href="/ru/' not in r_bidx.text

        r_bofu = client.get(f"/{loc}/blog/meanx-vs-finviz-vs-tradingview")
        assert r_bofu.status_code == 200
        assert not CYRILLIC_RE.search(r_bofu.text)
        assert 'href="/ru/' not in r_bofu.text
        assert '<table class="seo-table">' in r_bofu.text
        assert '"@type": "FAQPage"' in r_bofu.text

        # Sitemap includes P0 calculators, screeners, BOFU blog, and excludes P2 pairs
        r_sm = client.get(f"/sitemap-intl-{loc}.xml")
        assert r_sm.status_code == 200
        assert f"/{loc}/calculators/position-size-stocks" in r_sm.text
        assert f"/{loc}/screeners/pairs-trading-cointegration" in r_sm.text
        assert f"/{loc}/blog/meanx-vs-finviz-vs-tradingview" in r_sm.text
        assert f"/{loc}/pairs/aapl-vs-msft" not in r_sm.text
