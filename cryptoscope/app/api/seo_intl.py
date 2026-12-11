"""International multi-locale (en, es, de, fr, pt-br) Quantitative Screener, Correlation & Backtest Lab."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from app.api.seo import _base_url, _organization_ld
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


@router.get("/{locale}", include_in_schema=False)
@router.get("/{locale}/", response_class=HTMLResponse)
async def intl_landing(request: Request, locale: str):
    loc, cfg, ui = _require_locale(locale)
    base = _base_url(request)
    top_pairs = (await get_top_intl_pairs(limit_crypto=6, limit_stocks=4))[:8]
    guides = list_intl_guides(loc)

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
            "page_ld": json.dumps(app_ld, ensure_ascii=False),
            "top_pairs": top_pairs,
            "guides": guides,
            "featured_crypto": list(CRYPTO_CATALOG.values())[:12],
            "featured_stocks": list(STOCK_CATALOG.values())[:12],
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
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False),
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
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False),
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
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False) if faq_ld else None,
            "guide": guide,
            "related_links": related_links,
            "other_guides": [g for g in list_intl_guides(loc) if g["slug"] != slug],
        },
    )
