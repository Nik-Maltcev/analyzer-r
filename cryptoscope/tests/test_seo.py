"""Tests for programmatic SEO clustering, sitemaps, robots.txt, and SSR pages."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.core.seo import clear_seo_cache
from app.core.seo_clustering import build_seo_database, slugify_ru
from app.main import app


def _write_sample_csv(path: Path) -> None:
    headers = [
        "Запрос (Ключевая фраза)",
        "Рынок / Категория",
        "Тип страницы / Интент",
        "Актив / Тикер",
        "Частотная группа",
        "Wordstat (Базовая)",
        "!Wordstat (Точная)",
        "[!Wordstat] (Сверхточная)",
        "Слов в запросе",
        "CPC (Цена клика, руб)",
        "Объявлений в Директе",
        "KEI",
        "Источник (Домен / Отчет)",
        "Посадочный URL конкурента",
        "Встречается у конкурентов (шт)",
    ]
    rows = [
        ["курс биткоина сегодня", "Криптовалюты", "Страница актива / Котировки и стоимость", "Bitcoin (BTC)", "НЧ", "5000", "400", "350", "3", "10", "2", "15", "beststocks.ru", "/crypto/btc", "3"],
        ["сколько стоит биткоин", "Криптовалюты", "Страница актива / Котировки и стоимость", "Bitcoin (BTC)", "НЧ", "3000", "250", "200", "3", "10", "2", "15", "beststocks.ru", "/crypto/btc", "2"],
        ["сбербанк дивиденды 2026", "Акции РФ (Мосбиржа)", "Дивидендная аналитика и прогноз", "Сбербанк (SBER)", "СЧ", "2000", "180", "160", "3", "12", "3", "20", "finrange.com", "/ru/SBER/div", "4"],
        ["что такое корреляция акций", "Трейдинг / Скринеры / Корреляция", "Скринер / Корреляция / Парный трейдинг", "Общий рынок / Мульти-актив", "НЧ", "800", "90", "80", "4", "8", "1", "10", "smart.ru", "/corr", "2"],
        ["корреляция акций это", "Трейдинг / Скринеры / Корреляция", "Скринер / Корреляция / Парный трейдинг", "Общий рынок / Мульти-актив", "НЧ", "400", "45", "40", "3", "8", "1", "10", "smart.ru", "/corr", "2"],
        ["скринер дигаш бесплатно", "Трейдинг / Скринеры / Корреляция", "Скринер / Корреляция / Парный трейдинг", "Общий рынок / Мульти-актив", "НЧ", "900", "150", "140", "3", "5", "1", "5", "digash.ru", "/", "1"],
        ["нулевой мусорный запрос", "Фондовый рынок и аналитика (Общее)", "Аналитический обзор актива", "Общий рынок / Мульти-актив", "НЧ", "0", "0", "0", "3", "0", "0", "0", "test.ru", "/", "1"],
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def test_slugify_ru():
    assert slugify_ru("Курс Биткоина — 2026!") == "kurs-bitkoina-2026"
    assert slugify_ru("BTC/USD парный трейдинг") == "btc-usd-parnyy-treyding"


def test_clustering_filters_noise_and_assigns_waves(tmp_path: Path):
    csv_path = tmp_path / "core.csv"
    db_path = tmp_path / "seo.db"
    _write_sample_csv(csv_path)

    stats = build_seo_database(csv_path, db_path, wave_size=2, min_singleton_wordstat=10)
    assert stats.total_input_rows == 7
    assert stats.filtered_noise_rows == 2  # digash brand noise + 0-wordstat row
    assert stats.total_pages == 3  # btc-quotes, sber-dividends, correlation cluster
    assert stats.live_data_pages == 2  # BTC/USD and SBER are in MEANX tickers
    assert stats.waves_count == 2  # 2 pages in wave 1, 1 page in wave 2

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM seo_pages ORDER BY publish_wave, priority_score DESC").fetchall()
    conn.close()

    assert len(rows) == 3
    btc_row = next(r for r in rows if r["ticker"] == "BTC")
    assert btc_row["db_ticker"] == "BTC/USD"
    assert btc_row["keyword_count"] == 2
    assert btc_row["publish_wave"] == 1


def test_seo_routes_sitemaps_and_wave_gating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    csv_path = tmp_path / "core.csv"
    db_path = tmp_path / "seo.db"
    _write_sample_csv(csv_path)
    build_seo_database(csv_path, db_path, wave_size=2, min_singleton_wordstat=10)

    monkeypatch.setenv("SEO_DB_PATH", str(db_path))
    monkeypatch.setenv("SEO_PUBLISHED_WAVES", "1")
    get_settings.cache_clear()
    clear_seo_cache()

    try:
        client = TestClient(app)

        # robots.txt
        r_robots = client.get("/robots.txt")
        assert r_robots.status_code == 200
        assert "Allow: /news/" in r_robots.text
        assert "Disallow: /api/" in r_robots.text
        assert "Sitemap:" in r_robots.text

        # sitemap index
        r_sm = client.get("/sitemap.xml")
        assert r_sm.status_code == 200
        assert "sitemap-static.xml" in r_sm.text
        assert "sitemap-seo-1.xml" in r_sm.text

        # sitemap chunk 1 only contains wave 1 (2 pages) with /news/ URLs
        r_chunk = client.get("/sitemap-seo-1.xml")
        assert r_chunk.status_code == 200
        assert r_chunk.text.count("<url>") == 2
        assert "/news/" in r_chunk.text

        # hub and category pages render without auth
        r_hub = client.get("/news")
        assert r_hub.status_code == 200
        assert "Аналитика рынков" in r_hub.text

        r_cat = client.get("/news/crypto")
        assert r_cat.status_code == 200
        assert "Bitcoin (BTC)" in r_cat.text

        # wave 1 page is indexable and contains JSON-LD
        r_btc = client.get("/news/crypto/btc-quotes")
        assert r_btc.status_code == 200
        assert 'content="index, follow"' in r_btc.text
        assert '"@type": "BreadcrumbList"' in r_btc.text
        assert '"@type": "FAQPage"' in r_btc.text

        # legacy /seo routes 301-redirect to /news
        r_redir = client.get("/seo/crypto/btc-quotes", follow_redirects=False)
        assert r_redir.status_code == 301
        assert r_redir.headers["location"] == "/news/crypto/btc-quotes"

        # wave 2 page renders with noindex until wave 2 is enabled
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        wave2 = conn.execute("SELECT category, slug FROM seo_pages WHERE publish_wave = 2").fetchone()
        conn.close()
        assert wave2 is not None

        r_w2 = client.get(f"/news/{wave2['category']}/{wave2['slug']}")
        assert r_w2.status_code == 200
        assert 'content="noindex, follow"' in r_w2.text

        # 404 on unknown category or slug
        assert client.get("/news/unknown-cat").status_code == 404
        assert client.get("/news/crypto/does-not-exist").status_code == 404
    finally:
        get_settings.cache_clear()
        clear_seo_cache()


def test_dynamic_forecast_and_sparkline_from_market_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import asyncio
    from datetime import date, timedelta

    from app.db.database import init_db, set_db_path

    csv_path = tmp_path / "core.csv"
    seo_db = tmp_path / "seo.db"
    market_db = tmp_path / "market.db"
    _write_sample_csv(csv_path)
    build_seo_database(csv_path, seo_db, wave_size=10, min_singleton_wordstat=10)

    asyncio.run(init_db(str(market_db)))
    conn = sqlite3.connect(str(market_db))
    start = date(2026, 10, 21)
    for i in range(45):
        d = (start + timedelta(days=i)).isoformat()
        price = 300.0 + (i % 5) * 1.5 + i * 0.2
        conn.execute(
            "INSERT INTO prices (ticker, date, close, volume, market) VALUES (?, ?, ?, ?, ?)",
            ("SBER", d, price, 1_000_000.0, "ru"),
        )
    conn.execute(
        """
        INSERT INTO pairs (
            market, ticker_a, ticker_b, corr, halflife, is_coint,
            z_now, z_forecast, signal, signal_type, strength,
            backtest_win_rate, backtest_avg_net_pnl_pct, score, market_regime
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ("ru", "SBER", "VTBR", 0.91, 14, 1, -2.35, -1.5, "LONG SBER / SHORT VTBR", "long_a", "Сильный", 68.0, 2.4, 1.45, "normal"),
    )
    conn.commit()
    conn.close()

    prev_db = get_settings().db_path
    monkeypatch.setenv("SEO_DB_PATH", str(seo_db))
    monkeypatch.setenv("SEO_PUBLISHED_WAVES", "1")
    get_settings.cache_clear()
    clear_seo_cache()
    set_db_path(str(market_db))

    try:
        client = TestClient(app)
        resp = client.get("/news/ru/sber-dividends")
        assert resp.status_code == 200
        html = resp.text
        assert "Прогноз Сбербанк (SBER) на завтра и неделю" in html
        assert "Статистическая недооценка" in html
        assert "Базовый коридор на завтра" in html
        assert 'class="seo-sparkline"' in html
        assert '"@type": "Article"' in html
        assert '"dateModified": "2026-12-04"' in html
        assert "SBER / VTBR" in html
    finally:
        set_db_path(prev_db)
        get_settings.cache_clear()
        clear_seo_cache()


def test_aio_llms_txt_blog_indexnow_and_anti_duplicate():
    from difflib import SequenceMatcher

    from app.core.seo_blog import list_blog_posts
    from app.core.seo_content import build_rich_page_content

    client = TestClient(app)

    # /llms.txt
    r_llms = client.get("/llms.txt")
    assert r_llms.status_code == 200
    assert "# MEANX" in r_llms.text
    assert "/sitemap.xml" in r_llms.text
    assert "/blog/" in r_llms.text

    # AI crawlers explicitly allowed in /robots.txt
    r_robots = client.get("/robots.txt")
    assert r_robots.status_code == 200
    for bot in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "PerplexityBot", "Bingbot"):
        assert f"User-agent: {bot}" in r_robots.text

    # IndexNow key endpoint
    key = get_settings().seo_indexnow_key
    r_key = client.get(f"/{key}.txt")
    assert r_key.status_code == 200
    assert r_key.text.strip() == key
    assert client.get("/wrong-indexnow-key.txt").status_code == 404

    # BOFU Editorial blog + HTML tables + Organization JSON-LD + og:image
    r_blog = client.get("/blog")
    assert r_blog.status_code == 200
    assert 'og:image' in r_blog.text
    assert '"@type": "Organization"' in r_blog.text

    posts = list_blog_posts()
    assert len(posts) >= 6
    for post in posts:
        r_post = client.get(f"/blog/{post['slug']}")
        assert r_post.status_code == 200
        assert "<table" in r_post.text
        assert '"@type": "Article"' in r_post.text

    # Custom HTML 404 on unknown web route
    r_404 = client.get("/non-existent-page-xyz", headers={"accept": "text/html"})
    assert r_404.status_code == 404
    assert "Страница не найдена" in r_404.text

    # Anti-duplicate check: sibling intents of the same asset must differ significantly (<65% similarity)
    c_quotes = build_rich_page_content(
        {"category": "crypto", "intent_slug": "quotes", "asset_name": "Bitcoin (BTC)", "slug": "btc-quotes", "ticker": "BTC"},
        {},
    )
    c_forecast = build_rich_page_content(
        {"category": "crypto", "intent_slug": "forecast", "asset_name": "Bitcoin (BTC)", "slug": "btc-forecast", "ticker": "BTC"},
        {},
    )
    c_buy = build_rich_page_content(
        {"category": "crypto", "intent_slug": "buy", "asset_name": "Bitcoin (BTC)", "slug": "btc-buy", "ticker": "BTC"},
        {},
    )

    def _flatten(c: dict) -> str:
        return " ".join([
            c["section_title"],
            c["thesis"],
            c["field_tip"],
            " ".join(c["steps"]),
            " ".join(" ".join(r) for r in c["table_rows"]),
            c["extra_faq"]["q"],
            c["extra_faq"]["a"],
        ])

    sim_qf = SequenceMatcher(None, _flatten(c_quotes), _flatten(c_forecast)).ratio()
    sim_qb = SequenceMatcher(None, _flatten(c_quotes), _flatten(c_buy)).ratio()
    assert sim_qf < 0.65, f"Too similar: quotes vs forecast = {sim_qf:.2f}"
    assert sim_qb < 0.65, f"Too similar: quotes vs buy = {sim_qb:.2f}"
