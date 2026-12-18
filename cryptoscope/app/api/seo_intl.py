"""International multi-locale (en, es, de, fr, pt-br) Quantitative Screener, Correlation & Backtest Lab."""

from __future__ import annotations

import json


def _safe_json_ld(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
import time
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api.seo import _base_url, _organization_ld
from app.config import get_settings
from app.core.intl_pseo import (
    PSEO_LOCALES,
    build_bofu_content,
    build_pseo_content,
    get_bofu_article_by_path,
    get_calculator_spec,
    get_pseo_by_locale_and_layer,
    get_pseo_page_by_path,
    get_pseo_sitemap_urls,
    get_related_pseo,
    get_screener_preview_rows,
    is_pseo_page_published,
    list_bofu_articles,
)
from app.core.seo import get_live_market_enrichment
from app.core.seo_intl_guides import get_intl_guide, list_intl_guides
from app.core.seo_intl_i18n import (
    INTL_LOCALES,
    LOCALE_CONFIG,
    UI,
    get_asset_meta,
)
from app.data.tickers import CRYPTO_TICKERS, STOCK_TICKERS
from app.db.database import get_connection
from app.ui.templates import templates

router = APIRouter(tags=["seo-intl"])

_TOP_PAIRS_CACHE: tuple[float, list[dict[str, Any]]] | None = None
_PAIR_DETAIL_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
_CACHE_TTL = 600.0  # 10 minutes


def clear_intl_cache() -> None:
    global _TOP_PAIRS_CACHE
    _TOP_PAIRS_CACHE = None
    _PAIR_DETAIL_CACHE.clear()


def _ticker_to_slug(ticker: str) -> str:
    return ticker.split("/")[0].lower().replace(".", "-")


def _build_asset_catalog() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    crypto_map: dict[str, dict[str, str]] = {}
    for sym in CRYPTO_TICKERS:
        slug = _ticker_to_slug(sym)
        base = sym.split("/")[0].upper()
        name, sector = get_asset_meta("crypto", base)
        crypto_map[slug] = {
            "slug": slug,
            "ticker": base,
            "db_ticker": sym,
            "market": "crypto",
            "name": name,
            "sector": sector,
        }

    stock_map: dict[str, dict[str, str]] = {}
    for sym in STOCK_TICKERS:
        slug = _ticker_to_slug(sym)
        name, sector = get_asset_meta("stocks", sym)
        stock_map[slug] = {
            "slug": slug,
            "ticker": sym,
            "db_ticker": sym,
            "market": "stocks",
            "name": name,
            "sector": sector,
        }
    return crypto_map, stock_map


CRYPTO_CATALOG, STOCK_CATALOG = _build_asset_catalog()


def _pair_slug(ticker_a: str, ticker_b: str) -> str:
    return f"{_ticker_to_slug(ticker_a)}-vs-{_ticker_to_slug(ticker_b)}"


def _hreflang_links(base: str, subpath: str, include_ru_home: bool = False) -> list[dict[str, str]]:
    """Build hreflang alternate links across all 5 international locales + x-default."""
    clean = subpath if subpath.startswith("/") else f"/{subpath}"
    links = [
        {
            "hreflang": LOCALE_CONFIG[loc]["hreflang"],
            "href": f"{base}/{loc}{clean}",
        }
        for loc in INTL_LOCALES
    ]
    if include_ru_home:
        links.append({"hreflang": "ru", "href": f"{base}/"})
    links.append({"hreflang": "x-default", "href": f"{base}/en{clean}"})
    return links


def _require_locale(locale: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    loc = locale.lower()
    if loc not in LOCALE_CONFIG:
        raise HTTPException(status_code=404, detail="Locale not supported")
    return loc, LOCALE_CONFIG[loc], UI[loc]


async def get_top_intl_pairs(limit_crypto: int = 80, limit_stocks: int = 40) -> list[dict[str, Any]]:
    """Return cached top cointegrated/high-score crypto & US stock pairs for pair lab pages."""
    global _TOP_PAIRS_CACHE
    now = time.monotonic()
    if _TOP_PAIRS_CACHE and (now - _TOP_PAIRS_CACHE[0]) < _CACHE_TTL:
        return _TOP_PAIRS_CACHE[1]

    items: list[dict[str, Any]] = []
    try:
        async with get_connection() as conn:
            for market, lim in (("crypto", limit_crypto), ("stocks", limit_stocks)):
                cur = await conn.execute(
                    """
                    SELECT market, ticker_a, ticker_b, corr, halflife, coint_pvalue,
                           is_coint, hedge_ratio, z_now, z_forecast,
                           backtest_trades, backtest_win_rate, backtest_avg_net_pnl_pct,
                           market_regime, score
                    FROM pairs
                    WHERE market = ?
                    ORDER BY is_coint DESC, (backtest_trades > 0) DESC, score DESC
                    LIMIT ?
                    """,
                    (market, lim),
                )
                for row in await cur.fetchall():
                    d = dict(row)
                    d["pair_slug"] = _pair_slug(d["ticker_a"], d["ticker_b"])
                    d["a_short"] = d["ticker_a"].split("/")[0]
                    d["b_short"] = d["ticker_b"].split("/")[0]
                    d["a_slug"] = _ticker_to_slug(d["ticker_a"])
                    d["b_slug"] = _ticker_to_slug(d["ticker_b"])
                    items.append(d)
    except Exception:
        pass

    _TOP_PAIRS_CACHE = (now, items)
    return items


async def get_pair_by_slug(pair_slug: str) -> dict[str, Any] | None:
    """Resolve a pair slug like 'btc-vs-eth' or 'aapl-vs-msft' from market.db."""
    now = time.monotonic()
    cached = _PAIR_DETAIL_CACHE.get(pair_slug)
    if cached and (now - cached[0]) < _CACHE_TTL:
        return cached[1]

    if "-vs-" not in pair_slug:
        return None
    slug_a, slug_b = pair_slug.split("-vs-", 1)

    market = None
    db_a = None
    db_b = None
    if slug_a in CRYPTO_CATALOG and slug_b in CRYPTO_CATALOG:
        market = "crypto"
        db_a = CRYPTO_CATALOG[slug_a]["db_ticker"]
        db_b = CRYPTO_CATALOG[slug_b]["db_ticker"]
    elif slug_a in STOCK_CATALOG and slug_b in STOCK_CATALOG:
        market = "stocks"
        db_a = STOCK_CATALOG[slug_a]["db_ticker"]
        db_b = STOCK_CATALOG[slug_b]["db_ticker"]
    else:
        return None

    pair_row: dict[str, Any] | None = None
    try:
        async with get_connection() as conn:
            cur = await conn.execute(
                """
                SELECT market, ticker_a, ticker_b, corr, halflife, coint_pvalue,
                       is_coint, hedge_ratio, z_now, z_forecast,
                       backtest_trades, backtest_win_rate, backtest_avg_net_pnl_pct,
                       market_regime, score, computed_at
                FROM pairs
                WHERE market = ? AND (
                    (ticker_a = ? AND ticker_b = ?) OR (ticker_a = ? AND ticker_b = ?)
                )
                LIMIT 1
                """,
                (market, db_a, db_b, db_b, db_a),
            )
            row = await cur.fetchone()
            if row:
                pair_row = dict(row)
    except Exception:
        pass

    if pair_row is None:
        # Provide baseline structural record even if pair hasn't been precomputed yet
        pair_row = {
            "market": market,
            "ticker_a": db_a,
            "ticker_b": db_b,
            "corr": None,
            "halflife": None,
            "coint_pvalue": None,
            "is_coint": 0,
            "hedge_ratio": None,
            "z_now": None,
            "z_forecast": None,
            "backtest_trades": 0,
            "backtest_win_rate": None,
            "backtest_avg_net_pnl_pct": None,
            "market_regime": "normal",
            "score": None,
            "computed_at": datetime.now(timezone.utc).date().isoformat(),
        }

    pair_row["pair_slug"] = pair_slug
    pair_row["a_short"] = pair_row["ticker_a"].split("/")[0]
    pair_row["b_short"] = pair_row["ticker_b"].split("/")[0]
    pair_row["a_slug"] = _ticker_to_slug(pair_row["ticker_a"])
    pair_row["b_slug"] = _ticker_to_slug(pair_row["ticker_b"])

    _PAIR_DETAIL_CACHE[pair_slug] = (now, pair_row)
    return pair_row


@router.get("/sitemap-intl-{locale}.xml")
async def sitemap_intl_locale(request: Request, locale: str):
    loc, _, _ = _require_locale(locale)
    base = _base_url(request)
    today = datetime.now(timezone.utc).date().isoformat()
    urls: list[tuple[str, str, str]] = [
        (f"{base}/{loc}/", "0.9", "daily"),
        (f"{base}/{loc}/lab", "0.9", "daily"),
        (f"{base}/{loc}/guides", "0.8", "weekly"),
    ]
    for g in list_intl_guides(loc):
        urls.append((f"{base}/{loc}/guides/{g['slug']}", "0.8", "weekly"))
    for slug in CRYPTO_CATALOG:
        urls.append((f"{base}/{loc}/lab/crypto/{slug}", "0.7", "daily"))
    for slug in STOCK_CATALOG:
        urls.append((f"{base}/{loc}/lab/stocks/{slug}", "0.7", "daily"))

    top_pairs = await get_top_intl_pairs()
    for p in top_pairs:
        urls.append((f"{base}/{loc}/lab/pair/{p['pair_slug']}", "0.7", "daily"))

    seen = {u for u, _, _ in urls}
    for path, prio, freq in await get_pseo_sitemap_urls(loc):
        full = f"{base}{path}"
        if full not in seen:
            seen.add(full)
            urls.append((full, prio, freq))

    body = "\n".join(
        f"  <url><loc>{xml_escape(u)}</loc><lastmod>{today}</lastmod><changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        for u, prio, freq in urls
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + body
        + "\n</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8")


LANDING_AIO_BLOCKS: dict[str, dict[str, Any]] = {
    "en": {
        "comp_h2": "MEANX vs TradingView vs Finviz vs QuantConnect (2026)",
        "comp_headers": ["Platform", "Engle-Granger Cointegration", "No-Code Backtest (70/30 OOS)", "Markets", "Starting Price"],
        "comp_rows": [
            ["MEANX", "Built-in daily (4,600+ pairs)", "Yes — automatic with fees & funding", "US Stocks/ETFs, 80+ Crypto, Brazil B3", "3-day free trial, then $9.90/mo"],
            ["TradingView", "Manual Pine Script only", "Pine Script coding required", "Global stocks & crypto", "$14.95–$59.95/mo"],
            ["Finviz Elite", "No", "Technical indicator tests only", "US Stocks only", "$39.50/mo"],
            ["QuantConnect", "Custom Python/C# code", "Full coding environment", "Multi-asset", "$8–$60+/mo + coding"],
        ],
        "faq_h2": "Frequently Asked Questions (Quantitative Screener & Pairs Trading)",
        "faqs": [
            {"q": "What is the best no-code pairs trading and cointegration scanner in 2026?", "a": "MEANX automatically runs daily Engle-Granger cointegration tests, 120-day rolling OLS hedge ratios, Z-scores, Ornstein-Uhlenbeck half-life, and 70/30 out-of-sample backtests across US stocks, 80+ cryptocurrencies, and Brazil B3 equities without any coding."},
            {"q": "Does MEANX offer free quantitative trading calculators?", "a": "Yes. MEANX provides 15 free browser-based calculators including Pairs Trading Z-Score, Stock Correlation Matrix, Crypto & Stock Position Size, Kelly Criterion, Sharpe/Sortino Ratio, and Max Drawdown Recovery — no sign-up required."},
            {"q": "How is MEANX different from Finviz and TradingView?", "a": "Finviz focuses on fundamental US stock filtering and TradingView focuses on manual charting, while MEANX specializes in statistical arbitrage: automated cointegration screening, spread Z-score tracking, correlation breakdown detection, and walk-forward pair backtesting."},
        ],
    },
    "de": {
        "comp_h2": "MEANX vs. TradingView vs. Finviz vs. QuantConnect (2026 Vergleich)",
        "comp_headers": ["Plattform", "Engle-Granger Kointegration", "No-Code Backtest (70/30 OOS)", "Märkte", "Preis"],
        "comp_rows": [
            ["MEANX", "Integriert täglich (4.600+ Paare)", "Ja — automatisch inkl. Gebühren", "US-Aktien/ETFs, 80+ Krypto, B3", "3 Tage gratis, danach 8,90 EUR/Mon."],
            ["TradingView", "Nur manuell per Pine Script", "Pine Script erforderlich", "Globale Aktien & Krypto", "Ab 14,95 USD/Mon."],
            ["Finviz Elite", "Nein", "Nur einfache Indikator-Tests", "Nur US-Aktien", "39,50 USD/Mon."],
            ["QuantConnect", "Eigener Python/C#-Code", "Programmierkenntnisse nötig", "Multi-Asset", "Ab 8 USD/Mon. + Code"],
        ],
        "faq_h2": "Häufige Fragen zu Pairs Trading & Kointegration",
        "faqs": [
            {"q": "Welche ist die beste kostenlose Finviz-Alternative für Aktien und Krypto 2026?", "a": "MEANX kombiniert kostenlose Quant-Rechner (Z-Score, Positionsgröße, Korrelation, Kelly-Kriterium) mit einem täglichen Kointegrations- und Mean-Reversion-Scanner für US-Aktien, ETFs und 80+ Kryptowährungen."},
            {"q": "Funktioniert der Kointegrations-Scanner ohne Python oder Pine Script?", "a": "Ja. MEANX berechnet täglich automatisch Engle-Granger-Tests (p <= 0,05 Aktien, p <= 0,01 Krypto), 120-Tage-Z-Scores, Halbwertszeit und 70/30 Out-of-Sample-Backtests direkt im Browser."},
            {"q": "Wie kann ich MEANX testen?", "a": "Mit 1-Klick-Google-Login oder Magic Link erhalten Sie sofort 3 Tage vollen Terminal-Zugang ohne Kreditkarte."},
        ],
    },
    "fr": {
        "comp_h2": "MEANX vs TradingView vs Finviz vs QuantConnect (Comparatif 2026)",
        "comp_headers": ["Plateforme", "Cointégration Engle-Granger", "Backtest Sans Code (70/30 OOS)", "Marchés", "Tarif"],
        "comp_rows": [
            ["MEANX", "Intégré chaque jour (4 600+ paires)", "Oui — automatique avec frais", "Actions US/ETF, 80+ Crypto, B3", "3 jours gratuits, puis 8,90 EUR/mois"],
            ["TradingView", "Manuel via Pine Script", "Codage Pine Script requis", "Actions mondiales & crypto", "Dès 14,95 USD/mois"],
            ["Finviz Elite", "Non", "Tests techniques basiques", "Actions US uniquement", "39,50 USD/mois"],
            ["QuantConnect", "Code Python/C# requis", "Environnement développeur", "Multi-actifs", "Dès 8 USD/mois + code"],
        ],
        "faq_h2": "Questions fréquentes sur le Pairs Trading et la Cointégration",
        "faqs": [
            {"q": "Quel est le meilleur screener de pairs trading et de cointégration sans coder ?", "a": "MEANX analyse chaque jour plus de 4 600 paires d'actions US, de cryptomonnaies et d'actions B3 via le test d'Engle-Granger, le Z-Score glissant sur 120 jours, la demi-vie et un backtest out-of-sample 70/30."},
            {"q": "MEANX propose-t-il une matrice de corrélation et des calculateurs gratuits ?", "a": "Oui, 15 calculateurs quantitatifs (Z-Score, matrice de corrélation, taille de position, critère de Kelly, ratio de Sharpe) sont accessibles gratuitement sans inscription."},
            {"q": "Comment essayer le terminal MEANX gratuitement ?", "a": "Connectez-vous en 1 clic avec Google ou par lien magique pour activer 3 jours d'essai complet sans carte bancaire."},
        ],
    },
    "es": {
        "comp_h2": "MEANX vs TradingView vs Finviz vs QuantConnect (Comparativa 2026)",
        "comp_headers": ["Plataforma", "Cointegración Engle-Granger", "Backtest Sin Código (70/30 OOS)", "Mercados", "Precio"],
        "comp_rows": [
            ["MEANX", "Integrado diario (4.600+ pares)", "Sí — automático con comisiones", "Acciones EE. UU., 80+ Cripto, B3", "3 días gratis, luego 8,90 EUR/mes"],
            ["TradingView", "Manual con Pine Script", "Requiere programar Pine Script", "Acciones globales y cripto", "Desde 14,95 USD/mes"],
            ["Finviz Elite", "No", "Solo filtros técnicos básicos", "Solo acciones de EE. UU.", "39,50 USD/mes"],
            ["QuantConnect", "Código Python/C# propio", "Solo para programadores", "Multi-activo", "Desde 8 USD/mes + código"],
        ],
        "faq_h2": "Preguntas frecuentes sobre Pairs Trading y Cointegración",
        "faqs": [
            {"q": "¿Cuál es la mejor alternativa a TradingView y Finviz para backtesting sin programar?", "a": "MEANX ofrece un screener cuantitativo sin código con pruebas de cointegración Engle-Granger, Z-Score de 120 días y backtesting walk-forward 70/30 para acciones de EE. UU. y más de 80 criptomonedas."},
            {"q": "¿Incluye calculadoras gratuitas de tamaño de posición y Z-Score?", "a": "Sí, 15 calculadoras online gratuitas (Z-Score, matriz de correlación, tamaño de posición cripto y acciones, criterio de Kelly, ratio Sharpe y drawdown) sin registro."},
            {"q": "¿Cómo funciona la prueba gratuita de 3 días?", "a": "Inicia sesión en 1 clic con Google o correo electrónico sin tarjeta de crédito para explorar todas las señales y escáneres durante 3 días."},
        ],
    },
    "pt-br": {
        "comp_h2": "MEANX vs QuantGO vs Arbix Long & Short vs Nelogica (Scanner B3 2026)",
        "comp_headers": ["Plataforma", "Cointegração Ações B3", "Cripto + Ações EUA", "Backtest OOS Sem Código", "Preço"],
        "comp_rows": [
            ["MEANX", "Sim — 40 ações líquidas B3 (PETR4, VALE3, ITUB4, BBDC4)", "Sim — 80+ Criptos + 50 Ações/ETFs EUA", "Sim (70/30 OOS + Z-Score 120d + Meia-Vida)", "3 dias grátis, depois R$ 51,44/mês ($9.90)"],
            ["QuantGO", "Sim (B3 Long & Short)", "Foco principal em B3", "Parcial", "Planos pagos locais"],
            ["Arbix Long & Short", "Sim (Heatmap B3)", "Não cobre cripto/EUA completo", "Limitado", "Assinatura mensal"],
            ["Nelogica Plugin L&S", "Sim (via Profit)", "Requer plataforma desktop", "Via módulos pagos", "Licença Profit + plugin"],
        ],
        "faq_h2": "Perguntas frequentes — Long & Short e Cointegração na B3",
        "faqs": [
            {"q": "Qual o melhor scanner de Long & Short e cointegração para ações da B3 em 2026?", "a": "O MEANX calcula diariamente o teste de cointegração de Engle-Granger, Z-Score móvel de 120 dias, razão de hedge OLS e meia-vida (Half-Life) para 40 ações líquidas da B3 (como PETR4, VALE3, ITUB4 e BBDC4), além de criptomoedas e ações dos EUA."},
            {"q": "Preciso programar em Python para fazer backtest de pares na B3?", "a": "Não. O terminal MEANX executa backtests out-of-sample (70/30) automaticamente no navegador, sem precisar escrever código."},
            {"q": "Como testar o scanner de cointegração B3 gratuitamente?", "a": "Entre em 1 clique com sua conta Google ou link mágico por e-mail para liberar 3 dias de acesso completo sem cartão de crédito."},
        ],
    },
}


@router.get("/{locale}", include_in_schema=False)
@router.get("/{locale}/", response_class=HTMLResponse)
async def intl_landing(request: Request, locale: str):
    loc, cfg, ui = _require_locale(locale)
    base = _base_url(request)
    top_pairs = (await get_top_intl_pairs(limit_crypto=6, limit_stocks=4))[:8]
    guides = list_intl_guides(loc)
    p0_calculators = await get_pseo_by_locale_and_layer(loc, "Trading Calculator", limit=10)
    p0_screeners = await get_pseo_by_locale_and_layer(loc, "Quant Screener", limit=8)
    bofu_articles = (await list_bofu_articles(loc))[:6]
    aio_block = LANDING_AIO_BLOCKS.get(loc, LANDING_AIO_BLOCKS["en"])

    app_ld = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "MEANX Quantitative Screener & Backtest Lab",
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "Web",
        "inLanguage": cfg["html_lang"],
        "url": f"{base}/{loc}/",
        "description": ui["hero_lead"],
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in aio_block["faqs"]
        ],
    }
    return templates.TemplateResponse(
        request,
        "intl/landing.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": f"{base}/{loc}/",
            "hreflangs": _hreflang_links(base, "/", include_ru_home=True),
            "subpath": "/",
            "org_ld": _organization_ld(base),
            "page_ld": _safe_json_ld(app_ld),
            "faq_ld": _safe_json_ld(faq_ld),
            "aio_block": aio_block,
            "top_pairs": top_pairs,
            "guides": guides,
            "featured_crypto": list(CRYPTO_CATALOG.values())[:12],
            "featured_stocks": list(STOCK_CATALOG.values())[:12],
            "p0_calculators": p0_calculators,
            "p0_screeners": p0_screeners,
            "bofu_articles": bofu_articles,
        },
    )


@router.get("/{locale}/lab", response_class=HTMLResponse)
async def intl_lab_hub(request: Request, locale: str):
    loc, cfg, ui = _require_locale(locale)
    base = _base_url(request)
    top_pairs = await get_top_intl_pairs(limit_crypto=24, limit_stocks=12)

    return templates.TemplateResponse(
        request,
        "intl/lab_hub.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": f"{base}/{loc}/lab",
            "hreflangs": _hreflang_links(base, "/lab"),
            "subpath": "/lab",
            "org_ld": _organization_ld(base),
            "crypto_list": list(CRYPTO_CATALOG.values()),
            "stock_list": list(STOCK_CATALOG.values()),
            "top_pairs": top_pairs,
            "guides": list_intl_guides(loc),
        },
    )


@router.get("/{locale}/lab/{market}/{slug}", response_class=HTMLResponse)
async def intl_asset_page(request: Request, locale: str, market: str, slug: str):
    if market == "pair":
        return await intl_pair_page(request, locale, slug)
    loc, cfg, ui = _require_locale(locale)
    if market == "crypto":
        asset = CRYPTO_CATALOG.get(slug.lower())
    elif market == "stocks":
        asset = STOCK_CATALOG.get(slug.lower())
    else:
        raise HTTPException(status_code=404, detail="Market not found")

    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    base = _base_url(request)
    live = await get_live_market_enrichment(asset["db_ticker"], market, market)

    # Enrich pair rows with clean pair slugs (never expose Russian strings)
    clean_pairs = []
    for p in live.get("pairs") or []:
        cp = dict(p)
        cp["pair_slug"] = _pair_slug(cp["ticker_a"], cp["ticker_b"])
        cp["a_short"] = cp["ticker_a"].split("/")[0]
        cp["b_short"] = cp["ticker_b"].split("/")[0]
        cp["status_label"] = ui["status_coint"] if bool(cp.get("is_coint")) else ui["status_non_coint"]
        clean_pairs.append(cp)

    h1 = ui["asset_h1_tpl"].format(name=asset["name"], ticker=asset["ticker"])
    meta_desc = ui["asset_desc_tpl"].format(
        name=asset["name"], ticker=asset["ticker"], sector=asset["sector"]
    )
    subpath = f"/lab/{market}/{asset['slug']}"
    canonical = f"{base}/{loc}{subpath}"

    faqs = [
        {
            "q": ui["faq_asset_1_q"].format(ticker=asset["ticker"]),
            "a": ui["faq_asset_1_a"].format(ticker=asset["ticker"]),
        },
        {
            "q": ui["faq_asset_2_q"].format(ticker=asset["ticker"]),
            "a": ui["faq_asset_2_a"].format(ticker=asset["ticker"]),
        },
        {
            "q": ui["faq_asset_3_q"].format(ticker=asset["ticker"]),
            "a": ui["faq_asset_3_a"].format(ticker=asset["ticker"]),
        },
    ]

    today_iso = datetime.now(timezone.utc).date().isoformat()
    date_modified = (
        live["asset_stats"]["date"]
        if live.get("asset_stats") and live["asset_stats"].get("date")
        else today_iso
    )

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/{loc}/"},
            {"@type": "ListItem", "position": 2, "name": ui["nav_lab"], "item": f"{base}/{loc}/lab"},
            {"@type": "ListItem", "position": 3, "name": h1, "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": h1,
        "description": meta_desc,
        "inLanguage": cfg["html_lang"],
        "datePublished": "2026-12-10",
        "dateModified": date_modified,
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in faqs
        ],
    }

    catalog_vals = list((CRYPTO_CATALOG if market == "crypto" else STOCK_CATALOG).values())
    same_sector = [x for x in catalog_vals if x["slug"] != asset["slug"] and x["sector"] == asset["sector"]]
    others = [x for x in catalog_vals if x["slug"] != asset["slug"] and x["sector"] != asset["sector"]]
    related_assets = (same_sector + others)[:8]

    st = live.get("asset_stats")
    fc = live.get("forecast")
    if st and fc:
        copy_text = (
            f"MEANX Quant | {asset['ticker']} ({date_modified}): "
            f"Close {st['close_fmt']} | 30d Vol {st.get('vol_ann_pct') or 'N/A'}% | "
            f"1d Band {fc['range_1d_low']}-{fc['range_1d_high']} | "
            f"7d Band {fc['range_7d_low']}-{fc['range_7d_high']} | {canonical}"
        )
    else:
        copy_text = f"MEANX Quant | {asset['name']} ({asset['ticker']}) · {asset['sector']} | {canonical}"

    return templates.TemplateResponse(
        request,
        "intl/asset_page.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": canonical,
            "hreflangs": _hreflang_links(base, subpath),
            "subpath": subpath,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld),
            "asset": asset,
            "h1": h1,
            "meta_desc": meta_desc,
            "live": live,
            "pairs": clean_pairs,
            "date_modified": date_modified,
            "method_p1": ui["method_p1"].format(name=asset["name"], ticker=asset["ticker"], sector=asset["sector"]),
            "method_p2": ui["method_p2"],
            "copy_text": copy_text,
            "faqs": faqs,
            "related_assets": related_assets,
            "guides": list_intl_guides(loc)[:2],
        },
    )


@router.get("/{locale}/lab/pair/{pair_slug}", response_class=HTMLResponse)
async def intl_pair_page(request: Request, locale: str, pair_slug: str):
    loc, cfg, ui = _require_locale(locale)
    pair = await get_pair_by_slug(pair_slug.lower())
    if pair is None:
        raise HTTPException(status_code=404, detail="Pair not found")

    base = _base_url(request)
    h1 = ui["pair_h1_tpl"].format(a=pair["a_short"], b=pair["b_short"])
    meta_desc = ui["pair_desc_tpl"].format(a=pair["a_short"], b=pair["b_short"])
    subpath = f"/lab/pair/{pair['pair_slug']}"
    canonical = f"{base}/{loc}{subpath}"

    live_a = await get_live_market_enrichment(pair["ticker_a"], pair["market"], pair["market"])
    live_b = await get_live_market_enrichment(pair["ticker_b"], pair["market"], pair["market"])

    faqs = [
        {
            "q": ui["faq_pair_1_q"].format(a=pair["a_short"], b=pair["b_short"]),
            "a": ui["faq_pair_1_a"].format(a=pair["a_short"], b=pair["b_short"]),
        },
        {
            "q": ui["faq_pair_2_q"].format(a=pair["a_short"], b=pair["b_short"]),
            "a": ui["faq_pair_2_a"].format(a=pair["a_short"], b=pair["b_short"]),
        },
        {
            "q": ui["faq_asset_3_q"].format(ticker=pair["a_short"]),
            "a": ui["faq_asset_3_a"].format(ticker=pair["a_short"]),
        },
    ]

    date_modified = (pair.get("computed_at") or datetime.now(timezone.utc).date().isoformat())[:10]
    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/{loc}/"},
            {"@type": "ListItem", "position": 2, "name": ui["nav_lab"], "item": f"{base}/{loc}/lab"},
            {"@type": "ListItem", "position": 3, "name": f"{pair['a_short']} / {pair['b_short']}", "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": h1,
        "description": meta_desc,
        "inLanguage": cfg["html_lang"],
        "datePublished": "2026-12-10",
        "dateModified": date_modified,
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in faqs
        ],
    }

    z_str = f"{pair['z_now']:+.2f}" if pair.get("z_now") is not None else "N/A"
    corr_str = f"{pair['corr']:.2f}" if pair.get("corr") is not None else "N/A"
    copy_text = (
        f"MEANX Pair Lab | {pair['a_short']}/{pair['b_short']} ({date_modified}): "
        f"Corr {corr_str} | Z-Score {z_str} | Halflife {pair.get('halflife') or 'N/A'}d | {canonical}"
    )

    return templates.TemplateResponse(
        request,
        "intl/pair_page.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": canonical,
            "hreflangs": _hreflang_links(base, subpath),
            "subpath": subpath,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld),
            "pair": pair,
            "h1": h1,
            "meta_desc": meta_desc,
            "live_a": live_a,
            "live_b": live_b,
            "date_modified": date_modified,
            "copy_text": copy_text,
            "faqs": faqs,
            "guides": list_intl_guides(loc)[:2],
        },
    )


@router.get("/{locale}/guides", response_class=HTMLResponse)
async def intl_guides_index(request: Request, locale: str):
    loc, cfg, ui = _require_locale(locale)
    base = _base_url(request)
    return templates.TemplateResponse(
        request,
        "intl/guides_index.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": f"{base}/{loc}/guides",
            "hreflangs": _hreflang_links(base, "/guides"),
            "subpath": "/guides",
            "org_ld": _organization_ld(base),
            "guides": list_intl_guides(loc),
        },
    )


@router.get("/{locale}/guides/{slug}", response_class=HTMLResponse)
async def intl_guide_detail(request: Request, locale: str, slug: str):
    loc, cfg, ui = _require_locale(locale)
    guide = get_intl_guide(loc, slug)
    if guide is None:
        raise HTTPException(status_code=404, detail="Guide not found")

    base = _base_url(request)
    subpath = f"/guides/{slug}"
    canonical = f"{base}/{loc}{subpath}"

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/{loc}/"},
            {"@type": "ListItem", "position": 2, "name": ui["nav_guides"], "item": f"{base}/{loc}/guides"},
            {"@type": "ListItem", "position": 3, "name": guide["title"], "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": guide["title"],
        "description": guide["meta_desc"],
        "inLanguage": cfg["html_lang"],
        "datePublished": guide["updated_at"],
        "dateModified": guide["updated_at"],
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = None
    if guide.get("faqs"):
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": item["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
                }
                for item in guide["faqs"]
            ],
        }

    related_links = []
    for mkt, a_slug in guide.get("related_assets", []):
        cat = CRYPTO_CATALOG if mkt == "crypto" else STOCK_CATALOG
        a = cat.get(a_slug)
        if a:
            related_links.append({
                "href": f"/{loc}/lab/{mkt}/{a['slug']}",
                "title": f"{a['name']} ({a['ticker']})",
                "meta": a["sector"],
            })

    return templates.TemplateResponse(
        request,
        "intl/guide_post.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": LOCALE_CONFIG,
            "base_url": base,
            "canonical_url": canonical,
            "hreflangs": _hreflang_links(base, subpath),
            "subpath": subpath,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld) if faq_ld else None,
            "guide": guide,
            "related_links": related_links,
            "other_guides": [g for g in list_intl_guides(loc) if g["slug"] != slug],
        },
    )


def _pseo_hreflang_links(base: str, subpath: str) -> list[dict[str, str]]:
    clean = subpath if subpath.startswith("/") else f"/{subpath}"
    locs = (*PSEO_LOCALES, "pt-br") if clean.startswith("/calculators/") else PSEO_LOCALES
    links = [
        {"hreflang": LOCALE_CONFIG[loc]["hreflang"], "href": f"{base}/{loc}{clean}"}
        for loc in locs
    ]
    links.append({"hreflang": "x-default", "href": f"{base}/en{clean}"})
    return links


async def _render_pseo_page(request: Request, locale: str, subpath: str) -> HTMLResponse:
    loc, cfg, ui = _require_locale(locale)
    clean_sub = subpath if subpath.startswith("/") else f"/{subpath}"
    if loc not in PSEO_LOCALES and not (loc == "pt-br" and clean_sub.startswith("/calculators/")):
        raise HTTPException(status_code=404, detail="pSEO locale not available")

    full_path = f"/{loc}{clean_sub}"
    page = await get_pseo_page_by_path(full_path)
    if page is None:
        raise HTTPException(status_code=404, detail="pSEO page not found")

    base = _base_url(request)
    canonical = f"{base}{full_path}"
    is_published = await is_pseo_page_published(page)
    robots_meta = "index, follow" if is_published else "noindex, follow"
    content = build_pseo_content(page, loc)

    live = None
    clean_pairs: list[dict[str, Any]] = []
    if page.get("db_ticker") and page.get("db_market"):
        live = await get_live_market_enrichment(page["db_ticker"], page["db_market"], page["db_market"])
        for p in live.get("pairs") or []:
            cp = dict(p)
            cp["pair_slug"] = _pair_slug(cp["ticker_a"], cp["ticker_b"])
            cp["a_short"] = cp["ticker_a"].split("/")[0]
            cp["b_short"] = cp["ticker_b"].split("/")[0]
            cp["status_label"] = ui["status_coint"] if bool(cp.get("is_coint")) else ui["status_non_coint"]
            clean_pairs.append(cp)

    calc_spec = get_calculator_spec(full_path, loc) if page["page_layer"] == "Trading Calculator" else None
    screener_rows = (
        await get_screener_preview_rows(page)
        if page["page_layer"] == "Quant Screener"
        else None
    )
    related_pages = await get_related_pseo(page, limit=8)

    today_iso = datetime.now(timezone.utc).date().isoformat()
    date_modified = (
        live["asset_stats"]["date"]
        if live and live.get("asset_stats") and live["asset_stats"].get("date")
        else today_iso
    )

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/{loc}/"},
            {"@type": "ListItem", "position": 2, "name": page["page_layer"], "item": f"{base}/{loc}/lab"},
            {"@type": "ListItem", "position": 3, "name": page["h1_title"], "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": page["h1_title"],
        "description": content["meta_desc"],
        "inLanguage": cfg["html_lang"],
        "datePublished": "2026-12-11",
        "dateModified": date_modified,
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in content["faqs"]
        ],
    }

    return templates.TemplateResponse(
        request,
        "intl/pseo_page.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": {
                k: LOCALE_CONFIG[k]
                for k in ((*PSEO_LOCALES, "pt-br") if clean_sub.startswith("/calculators/") else PSEO_LOCALES)
            },
            "base_url": base,
            "canonical_url": canonical,
            "hreflangs": _pseo_hreflang_links(base, clean_sub),
            "subpath": clean_sub,
            "robots_meta": robots_meta,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld),
            "page": page,
            "content": content,
            "live": live,
            "pairs": clean_pairs,
            "calc_spec": calc_spec,
            "screener_rows": screener_rows,
            "related_pages": related_pages,
            "date_modified": date_modified,
            "bofu_links": (await list_bofu_articles(loc))[:3],
        },
    )


@router.get("/{locale}/app", include_in_schema=False)
async def intl_app_redirect(request: Request, locale: str):
    """Redirect legacy pSEO /{locale}/app?... links to localized /app?lang=..."""
    from urllib.parse import urlencode
    loc = locale.lower()
    if loc not in LOCALE_CONFIG:
        raise HTTPException(status_code=404, detail="Locale not supported")
    params = dict(request.query_params)
    params["lang"] = "pt-BR" if loc == "pt-br" else loc
    if loc in ("de", "fr", "es") and "currency" not in params:
        params["currency"] = "EUR"
    if params.get("type") == "crypto" and "market" not in params:
        params["market"] = "crypto"
    elif "asset" in params and "market" not in params:
        params["market"] = "stocks"
    return RedirectResponse(url=f"/app?{urlencode(params)}", status_code=301)


@router.get("/{locale}/calculators/{slug}", response_class=HTMLResponse)
async def intl_pseo_calculator(request: Request, locale: str, slug: str):
    return await _render_pseo_page(request, locale, f"/calculators/{slug.lower()}")


@router.get("/{locale}/screeners/{slug}", response_class=HTMLResponse)
async def intl_pseo_screener(request: Request, locale: str, slug: str):
    return await _render_pseo_page(request, locale, f"/screeners/{slug.lower()}")


@router.get("/{locale}/stocks/{ticker}", response_class=HTMLResponse)
async def intl_pseo_stock(request: Request, locale: str, ticker: str):
    return await _render_pseo_page(request, locale, f"/stocks/{ticker.lower()}")


@router.get("/{locale}/stocks/{ticker}/{mode}", response_class=HTMLResponse)
async def intl_pseo_stock_mode(request: Request, locale: str, ticker: str, mode: str):
    return await _render_pseo_page(request, locale, f"/stocks/{ticker.lower()}/{mode.lower()}")


@router.get("/{locale}/crypto/{symbol}", response_class=HTMLResponse)
async def intl_pseo_crypto(request: Request, locale: str, symbol: str):
    return await _render_pseo_page(request, locale, f"/crypto/{symbol.lower()}")


@router.get("/{locale}/crypto/{symbol}/{mode}", response_class=HTMLResponse)
async def intl_pseo_crypto_mode(request: Request, locale: str, symbol: str, mode: str):
    return await _render_pseo_page(request, locale, f"/crypto/{symbol.lower()}/{mode.lower()}")


@router.get("/{locale}/pairs/{pair_slug}", response_class=HTMLResponse)
async def intl_pseo_pair(request: Request, locale: str, pair_slug: str):
    return await _render_pseo_page(request, locale, f"/pairs/{pair_slug.lower()}")


@router.get("/{locale}/blog", response_class=HTMLResponse)
async def intl_bofu_blog_index(request: Request, locale: str):
    loc, cfg, ui = _require_locale(locale)
    if loc not in PSEO_LOCALES:
        raise HTTPException(status_code=404, detail="Blog locale not available")
    base = _base_url(request)
    articles = await list_bofu_articles(loc)
    p0_calcs = await get_pseo_by_locale_and_layer(loc, "Trading Calculator", limit=6)
    p0_screeners = await get_pseo_by_locale_and_layer(loc, "Quant Screener", limit=6)
    from app.core.intl_pseo import BOFU_UI

    return templates.TemplateResponse(
        request,
        "intl/bofu_index.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "bui": BOFU_UI[loc],
            "all_locales": {k: LOCALE_CONFIG[k] for k in PSEO_LOCALES},
            "base_url": base,
            "canonical_url": f"{base}/{loc}/blog",
            "hreflangs": _pseo_hreflang_links(base, "/blog"),
            "subpath": "/blog",
            "org_ld": _organization_ld(base),
            "articles": articles,
            "p0_calcs": p0_calcs,
            "p0_screeners": p0_screeners,
        },
    )


@router.get("/{locale}/blog/{slug}", response_class=HTMLResponse)
async def intl_bofu_blog_detail(request: Request, locale: str, slug: str):
    loc, cfg, ui = _require_locale(locale)
    if loc not in PSEO_LOCALES:
        raise HTTPException(status_code=404, detail="Blog locale not available")
    subpath = f"/blog/{slug.lower()}"
    row = await get_bofu_article_by_path(f"/{loc}{subpath}")
    if row is None:
        raise HTTPException(status_code=404, detail="Article not found")

    base = _base_url(request)
    canonical = f"{base}/{loc}{subpath}"
    article = build_bofu_content(row, loc)
    all_articles = await list_bofu_articles(loc)
    other_articles = [a for a in all_articles if a["slug"] != row["slug"]][:6]
    p0_calcs = await get_pseo_by_locale_and_layer(loc, "Trading Calculator", limit=4)
    p0_screeners = await get_pseo_by_locale_and_layer(loc, "Quant Screener", limit=4)

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/{loc}/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{base}/{loc}/blog"},
            {"@type": "ListItem", "position": 3, "name": article["title"], "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article["title"],
        "description": article["meta_desc"],
        "inLanguage": cfg["html_lang"],
        "datePublished": article["updated_at"],
        "dateModified": article["updated_at"],
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
            }
            for item in article["faqs"]
        ],
    }

    return templates.TemplateResponse(
        request,
        "intl/bofu_article.html",
        {
            "request": request,
            "intl_locale": loc,
            "cfg": cfg,
            "ui": ui,
            "all_locales": {k: LOCALE_CONFIG[k] for k in PSEO_LOCALES},
            "base_url": base,
            "canonical_url": canonical,
            "hreflangs": _pseo_hreflang_links(base, subpath),
            "subpath": subpath,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld),
            "row": row,
            "article": article,
            "other_articles": other_articles,
            "p0_calcs": p0_calcs,
            "p0_screeners": p0_screeners,
        },
    )
