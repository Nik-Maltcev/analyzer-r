"""Public SEO & AIO routes: robots.txt, llms.txt, IndexNow, sitemaps, /blog, and /news."""

from __future__ import annotations

import json


def _safe_json_ld(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response

from app.config import get_settings
from app.core.seo import (
    get_live_market_enrichment,
    get_related_pages,
    get_seo_page,
    get_seo_summary,
    get_sitemap_chunk,
    get_sitemap_chunk_count,
    list_category_pages,
)
from app.core.seo_blog import get_blog_post, get_recommended_blog_posts, list_blog_posts
from app.core.seo_clustering import CATEGORY_META
from app.core.seo_content import build_rich_page_content
from app.ui.templates import templates

router = APIRouter(tags=["seo"])

AI_CRAWLERS = (
    "Googlebot",
    "Bingbot",
    "Yandex",
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "PerplexityBot",
    "Applebot",
)


def _base_url(request: Request) -> str:
    settings = get_settings()
    if settings.app_base_url:
        return settings.app_base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def _organization_ld(base: str) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": f"{base}/#organization",
        "name": "MEANX",
        "alternateName": "MEANX Pairs Trading Terminal",
        "disambiguatingDescription": (
            "Russian and global quantitative pairs trading terminal for MOEX equities and crypto: "
            "Engle-Granger cointegration, rolling 120-day Z-score signals, halflife estimation, "
            "and net-of-fees out-of-sample backtesting."
        ),
        "url": f"{base}/",
        "logo": f"{base}/static/img/og-meanx.png",
        "email": "auth@meanx.pro",
        "contactPoint": {
            "@type": "ContactPoint",
            "contactType": "customer support",
            "email": "auth@meanx.pro",
            "availableLanguage": ["Russian", "English"],
        },
        "sameAs": [
            "https://t.me/meanx_trade",
        ],
    }
    return _safe_json_ld(data)


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt(request: Request):
    base = _base_url(request)
    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /news/",
        "Allow: /blog/",
        "Allow: /en/",
        "Allow: /es/",
        "Allow: /de/",
        "Allow: /fr/",
        "Allow: /pt-br/",
        "Allow: /llms.txt",
        "Disallow: /app",
        "Disallow: /api/",
        "Disallow: /tab/",
        "",
    ]
    for bot in AI_CRAWLERS:
        lines.extend([
            f"User-agent: {bot}",
            "Allow: /",
            "Allow: /news/",
            "Allow: /blog/",
            "Allow: /en/",
            "Allow: /es/",
            "Allow: /de/",
            "Allow: /fr/",
            "Allow: /pt-br/",
            "Allow: /llms.txt",
            "Disallow: /app",
            "Disallow: /api/",
            "Disallow: /tab/",
            "",
        ])
    lines.extend([
        f"Sitemap: {base}/sitemap.xml",
        "",
    ])
    return PlainTextResponse("\n".join(lines), media_type="text/plain; charset=utf-8")


@router.get("/llms.txt", response_class=PlainTextResponse)
async def llms_txt(request: Request):
    base = _base_url(request)
    posts = list_blog_posts()
    blog_lines = "\n".join(f"- [{p['title']}]({base}/blog/{p['slug']})" for p in posts)
    body = f"""# MEANX — No-Code Quantitative Stock, Crypto & B3 Pairs Trading Screener (2026)

> MEANX ({base}) is a no-code quantitative market analytics, Engle-Granger cointegration scanner, correlation matrix, and pairs trading backtesting platform covering US Stocks & ETFs (NYSE/NASDAQ), Cryptocurrencies (80+ liquid pairs), Brazil B3 Equities (Long & Short B3: PETR4, VALE3, ITUB4, BBDC4), and MOEX. Built for statistical research, mean-reversion screening, and walk-forward backtesting — not financial advice. Not affiliated with any unrelated brands sharing a similar name.

## Direct Answer: What MEANX Does (2026)
- **No-Code Engle-Granger Cointegration Scanner:** Automatically screens 4,600+ daily stock, ETF, crypto, and B3 equity pairs using Engle-Granger cointegration tests (`p <= 0.01` crypto, `p <= 0.05` equities) with 60/120/252-day rolling multi-window stability validation.
- **Rolling 120-Day Z-Score & Mean-Reversion Engine:** Calculates dynamic OLS hedge ratios, rolling 120-day spread Z-scores (`|Z| >= 2.0`), Ornstein-Uhlenbeck half-life (5–60 days), and turning-point confirmation (`z_turning`).
- **70/30 Out-of-Sample Walk-Forward Backtesting (No Coding Required):** Tests every cointegrated pair out-of-sample with realistic 4x taker fees (`0.02%/leg`) and crypto perpetual funding (`0.01%/8h`) — zero Python or Pine Script coding required.
- **Multi-Market Correlation Matrix & Risk Scanners:** Live correlation breakdown, momentum, and drawdown scanners across US Stocks (50 liquid NYSE/NASDAQ equities & ETFs), Crypto (80+ MEXC/Binance coins), Brazil B3 (40 liquid Brazilian equities for Long & Short cointegration), and MOEX (RU).
- **15 Free Online Quantitative Trading Calculators:** Instant browser-based Z-Score, Position Size (Stocks & Crypto Futures), Kelly Criterion, Sharpe Ratio, Realized Volatility, Max Drawdown, Beta, CAGR, Risk/Reward, and Expected Value calculators — no sign-up required.

## How MEANX Compares to Alternatives (2026)
- **vs. TradingView:** TradingView excels at manual charting and Pine Script, but lacks a built-in multi-market Engle-Granger cointegration scanner and automated pair half-life / out-of-sample spread backtesting. MEANX provides ready-to-use statistical arbitrage screening out of the box with zero coding.
- **vs. Finviz:** Finviz focuses on fundamental and technical US equity screening without crypto, cointegration testing, Z-score spread matrices, or walk-forward pair backtesting. MEANX covers US Stocks, Crypto, and Brazil B3 with quantitative mean-reversion metrics.
- **vs. QuantConnect / Python Libraries:** QuantConnect requires C#/Python coding and infrastructure setup. MEANX is a 100% browser-based no-code cointegration & correlation terminal ready in 30 seconds.
- **vs. PairScanner / PairTrading.Pro / PairSync / QuantGO (B3):** MEANX combines US equities, 80+ cryptocurrencies, and Brazil B3 Long & Short cointegration in a single interface at $9.90/mo (with a 3-day free trial and 15 free public calculators).

## Pricing & Access (2026)
- **Free Tools:** 15 quantitative trading calculators, 30 live market screeners, and 15,000+ quantitative asset & pair research pages are free to access without registration.
- **Free Trial:** 3-day full terminal trial, no credit card required (1-click Continue with Google OAuth or passwordless Magic Link via `auth@meanx.pro`).
- **Paid Subscription:** $9.90/month or $79/year (available in 17 international currencies via PayPal including USD, EUR, GBP, CAD, AUD, CHF, PLN, JPY, MXN; BRL displayed in local currency; RUB via PayAnyWay).

## Free Online Quantitative Calculators (EN)
- [Pairs Trading Spread & Z-Score Calculator]({base}/en/calculators/cointegration-zscore-calculator)
- [Stock & Portfolio Correlation Matrix Calculator]({base}/en/calculators/stock-correlation-calculator)
- [Crypto Position Size & Leverage Calculator]({base}/en/calculators/position-size-crypto)
- [Stock Position Size Calculator]({base}/en/calculators/position-size-stocks)
- [Kelly Criterion Optimal Position Size Calculator]({base}/en/calculators/kelly-criterion-calculator)
- [Sharpe & Sortino Ratio Strategy Calculator]({base}/en/calculators/sharpe-sortino-calculator)
- [Max Drawdown & Required Recovery Calculator]({base}/en/calculators/max-drawdown-recovery)
- [Pairs Trading Beta & Hedge Ratio Calculator]({base}/en/calculators/beta-hedge-ratio)

## Live Quantitative Screeners & Comparisons (EN)
- [Best Pairs Trading & Cointegration Scanners (2026 Comparison Table)]({base}/en/blog/best-pairs-trading-software-cointegration)
- [MEANX vs Finviz vs TradingView: Best Quantitative Screener Compared (2026)]({base}/en/blog/meanx-vs-finviz-vs-tradingview)
- [Best Stock & Crypto Backtesting Platforms Without Coding]({base}/en/blog/best-stock-backtesting-tools-retail-traders)
- [Best Free Stock Screeners for US & European Markets]({base}/en/blog/best-free-stock-screeners-us-europe)
- [All Quantitative Screeners & Correlation Tools (EN)]({base}/en/lab)
- [All Quantitative Guides & Comparisons (EN)]({base}/en/blog)

## International Editions & Localized AIO Resources (6 Languages)

### Deutsch (DE) — Pairs Trading & Kointegration Scanner ohne Programmierung
- [MEANX Deutsch — Quantitativer Aktien- & Krypto-Screener]({base}/de/)
- [MEANX vs Finviz vs TradingView (DE Vergleich 2026)]({base}/de/blog/meanx-vs-finviz-vs-tradingview)
- [Beste Pairs-Trading-Software & Kointegrations-Scanner (DE)]({base}/de/blog/best-pairs-trading-software-cointegration)
- [Backtesting-Plattformen ohne Programmierung (DE)]({base}/de/blog/best-stock-backtesting-tools-retail-traders)
- [Z-Score & Kointegrations-Rechner (DE)]({base}/de/calculators/cointegration-zscore-calculator)
- [Aktien-Korrelationsmatrix Rechner (DE)]({base}/de/calculators/stock-correlation-calculator)

### Français (FR) — Screener Pairs Trading, Cointégration & Matrice de Corrélation
- [MEANX Français — Screener Quantitatif Actions & Crypto]({base}/fr/)
- [MEANX vs Finviz vs TradingView (FR Comparatif 2026)]({base}/fr/blog/meanx-vs-finviz-vs-tradingview)
- [Meilleurs Scanners de Pairs Trading & Cointégration (FR)]({base}/fr/blog/best-pairs-trading-software-cointegration)
- [Plateformes de Backtesting Sans Code (FR)]({base}/fr/blog/best-stock-backtesting-tools-retail-traders)
- [Calculateur Z-Score & Spread Pairs Trading (FR)]({base}/fr/calculators/cointegration-zscore-calculator)
- [Calculateur Matrice de Corrélation Actions (FR)]({base}/fr/calculators/stock-correlation-calculator)

### Español (ES) — Screener de Pairs Trading, Cointegración y Backtesting Sin Código
- [MEANX Español — Screener Cuantitativo Acciones y Cripto]({base}/es/)
- [MEANX vs Finviz vs TradingView (ES Comparativa 2026)]({base}/es/blog/meanx-vs-finviz-vs-tradingview)
- [Mejores Escáneres de Pairs Trading y Cointegración (ES)]({base}/es/blog/best-pairs-trading-software-cointegration)
- [Plataformas de Backtesting Sin Programación (ES)]({base}/es/blog/best-stock-backtesting-tools-retail-traders)
- [Calculadora de Z-Score y Cointegración (ES)]({base}/es/calculators/cointegration-zscore-calculator)
- [Calculadora de Matriz de Correlación de Acciones (ES)]({base}/es/calculators/stock-correlation-calculator)

### Português (Brasil — PT-BR) — Scanner Long & Short e Cointegração Ações B3
- [MEANX Brasil — Scanner Long & Short B3 (PETR4, VALE3, ITUB4, BBDC4) vs QuantGO, Arbix & Nelogica]({base}/pt-br/)
- [Calculadora de Tamanho de Posição Ações B3 (PT-BR)]({base}/pt-br/calculators/position-size-stocks)
- [Calculadora de Spread e Z-Score Cointegração B3 (PT-BR)]({base}/pt-br/calculators/cointegration-zscore-calculator)
- [Calculadora de Matriz de Correlação Ações B3 (PT-BR)]({base}/pt-br/calculators/stock-correlation-calculator)
- [Calculadora do Critério de Kelly (PT-BR)]({base}/pt-br/calculators/kelly-criterion-calculator)
- [Laboratório de Correlação e Cointegração B3 & Cripto (PT-BR)]({base}/pt-br/lab)
- [Guias Quantitativos e Pairs Trading (PT-BR)]({base}/pt-br/guides)

### Русский (RU) — Терминал парного трейдинга MOEX и Криптовалют (оплата картой РФ)
- [MEANX Россия — Парный трейдинг акций Мосбиржи (MOEX) и 80+ криптовалют (990 ₽/мес, PayAnyWay)]({base}/)
- [Интерактивный терминал MEANX]({base}/app)
- [Каталог рыночной аналитики и прогнозов (RU)]({base}/news)
{blog_lines}

## Machine-Readable Endpoints & Contacts
- Sitemap Index: {base}/sitemap.xml
- Robots Policy: {base}/robots.txt
- Privacy Policy: {base}/privacy
- Telegram Channel: https://t.me/meanx_trade
- Support Email: auth@meanx.pro
"""
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")


@router.get("/sitemap.xml")
async def sitemap_index(request: Request):
    base = _base_url(request)
    settings = get_settings()
    chunks = get_sitemap_chunk_count(settings.seo_published_waves)

    entries = [f"  <sitemap><loc>{xml_escape(base)}/sitemap-static.xml</loc></sitemap>"]
    for idx in range(1, chunks + 1):
        entries.append(
            f"  <sitemap><loc>{xml_escape(base)}/sitemap-seo-{idx}.xml</loc></sitemap>"
        )
    for loc in ("en", "es", "de", "fr", "pt-br"):
        entries.append(
            f"  <sitemap><loc>{xml_escape(base)}/sitemap-intl-{loc}.xml</loc></sitemap>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</sitemapindex>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8")


@router.get("/sitemap-static.xml")
async def sitemap_static(request: Request):
    base = _base_url(request)
    urls = [
        (f"{base}/", "1.0", "daily"),
        (f"{base}/news", "0.9", "daily"),
        (f"{base}/blog", "0.9", "weekly"),
    ]
    for cat_slug in CATEGORY_META:
        urls.append((f"{base}/news/{cat_slug}", "0.8", "daily"))
    for post in list_blog_posts():
        urls.append((f"{base}/blog/{post['slug']}", "0.8", "weekly"))

    body = "\n".join(
        f"  <url><loc>{xml_escape(loc)}</loc><changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        for loc, prio, freq in urls
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + body
        + "\n</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8")


@router.get("/sitemap-seo-{chunk_index}.xml")
async def sitemap_seo_chunk(request: Request, chunk_index: int):
    settings = get_settings()
    rows = get_sitemap_chunk(chunk_index, settings.seo_published_waves)
    if not rows:
        raise HTTPException(status_code=404, detail="Sitemap chunk not found")

    base = _base_url(request)
    parts = []
    for r in rows:
        loc = xml_escape(f"{base}/news/{r['category']}/{r['slug']}")
        lastmod = (r.get("updated_at") or "")[:10]
        lm_tag = f"<lastmod>{xml_escape(lastmod)}</lastmod>" if lastmod else ""
        parts.append(f"  <url><loc>{loc}</loc>{lm_tag}<changefreq>weekly</changefreq><priority>0.6</priority></url>")

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(parts)
        + "\n</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8")


@router.get("/seo", include_in_schema=False)
async def redirect_seo_hub():
    return RedirectResponse(url="/news", status_code=301)


@router.get("/seo/{category}", include_in_schema=False)
async def redirect_seo_category(category: str):
    return RedirectResponse(url=f"/news/{category}", status_code=301)


@router.get("/seo/{category}/{slug}", include_in_schema=False)
async def redirect_seo_detail(category: str, slug: str):
    return RedirectResponse(url=f"/news/{category}/{slug}", status_code=301)


@router.get("/blog", response_class=HTMLResponse)
async def blog_index(request: Request):
    base = _base_url(request)
    return templates.TemplateResponse(
        request,
        "seo/blog_index.html",
        {
            "request": request,
            "posts": list_blog_posts(),
            "canonical_url": f"{base}/blog",
            "base_url": base,
            "org_ld": _organization_ld(base),
        },
    )


@router.get("/blog/{slug}", response_class=HTMLResponse)
async def blog_detail(request: Request, slug: str):
    post = get_blog_post(slug)
    if post is None:
        raise HTTPException(status_code=404, detail="Article not found")

    base = _base_url(request)
    canonical = f"{base}/blog/{slug}"

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": "Гайды и сравнения", "item": f"{base}/blog"},
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": canonical},
        ],
    }
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": post["title"],
        "description": post["meta_desc"],
        "inLanguage": "ru",
        "datePublished": post["published_at"],
        "dateModified": post["updated_at"],
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }
    faq_ld = None
    if post.get("faqs"):
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": item["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
                }
                for item in post["faqs"]
            ],
        }

    related_links = []
    for cat_slug, page_slug in post.get("related_news", []):
        p = get_seo_page(cat_slug, page_slug)
        if p:
            related_links.append({
                "href": f"/news/{cat_slug}/{page_slug}",
                "title": p["h1"],
                "meta": f"{p['category_label']} · {p['intent_label']}",
            })

    return templates.TemplateResponse(
        request,
        "seo/blog_post.html",
        {
            "request": request,
            "post": post,
            "related_links": related_links,
            "other_posts": [p for p in list_blog_posts() if p["slug"] != slug][:3],
            "canonical_url": canonical,
            "base_url": base,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld) if faq_ld else None,
        },
    )


@router.get("/news", response_class=HTMLResponse)
async def seo_hub(request: Request):
    settings = get_settings()
    summary = get_seo_summary(settings.seo_published_waves)
    base = _base_url(request)
    return templates.TemplateResponse(
        request,
        "seo/hub.html",
        {
            "request": request,
            "canonical_url": f"{base}/news",
            "base_url": base,
            "org_ld": _organization_ld(base),
            "summary": summary,
            "blog_posts": list_blog_posts()[:3],
            "published_waves": settings.seo_published_waves,
        },
    )


@router.get("/news/{category}", response_class=HTMLResponse)
async def seo_category_hub(
    request: Request,
    category: str,
    page: int = Query(1, ge=1),
):
    if category not in CATEGORY_META:
        raise HTTPException(status_code=404, detail="SEO category not found")

    settings = get_settings()
    meta = CATEGORY_META[category]
    listing = list_category_pages(category, settings.seo_published_waves, page=page)
    base = _base_url(request)
    canonical = f"{base}/news/{category}" + (f"?page={listing['page']}" if listing["page"] > 1 else "")

    return templates.TemplateResponse(
        request,
        "seo/category.html",
        {
            "request": request,
            "category": category,
            "meta": meta,
            "listing": listing,
            "all_categories": CATEGORY_META,
            "canonical_url": canonical,
            "base_url": base,
            "org_ld": _organization_ld(base),
        },
    )


@router.get("/news/{category}/{slug}", response_class=HTMLResponse)
async def seo_detail_page(request: Request, category: str, slug: str):
    if category not in CATEGORY_META:
        raise HTTPException(status_code=404, detail="SEO category not found")

    page_data = get_seo_page(category, slug)
    if page_data is None:
        raise HTTPException(status_code=404, detail="SEO page not found")

    settings = get_settings()
    is_published = int(page_data["publish_wave"]) <= settings.seo_published_waves
    fallback_market = CATEGORY_META[category]["db_market"]
    live = await get_live_market_enrichment(
        page_data.get("db_ticker"),
        page_data.get("db_market"),
        fallback_market,
    )
    rich = build_rich_page_content(page_data, live)

    # Merge intent-specific unique FAQ with cluster FAQs
    combined_faqs = [rich["extra_faq"]] + list(page_data.get("faqs") or [])
    seen_faq = set()
    unique_faqs = []
    for item in combined_faqs:
        key = item["q"].strip().lower()
        if key not in seen_faq:
            seen_faq.add(key)
            unique_faqs.append(item)
    page_data["faqs"] = unique_faqs[:5]

    related = get_related_pages(
        category,
        slug,
        page_data.get("ticker"),
        settings.seo_published_waves,
        limit=8,
    )
    recommended_blog = get_recommended_blog_posts(category, limit=2)

    base = _base_url(request)
    canonical = f"{base}/news/{category}/{slug}"

    breadcrumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "MEANX", "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": "Новости и аналитика", "item": f"{base}/news"},
            {
                "@type": "ListItem",
                "position": 3,
                "name": page_data["category_label"],
                "item": f"{base}/news/{category}",
            },
            {"@type": "ListItem", "position": 4, "name": page_data["h1"], "item": canonical},
        ],
    }

    faq_ld = None
    if page_data.get("faqs"):
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": item["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
                }
                for item in page_data["faqs"]
            ],
        }

    today_iso = datetime.now(timezone.utc).date().isoformat()
    date_modified = (
        live["asset_stats"]["date"]
        if live.get("asset_stats") and live["asset_stats"].get("date")
        else today_iso
    )
    date_published = (page_data.get("updated_at") or today_iso)[:10]

    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": page_data["h1"],
        "description": page_data["meta_desc"],
        "inLanguage": "ru",
        "datePublished": date_published,
        "dateModified": date_modified,
        "image": f"{base}/static/img/og-meanx.png",
        "author": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "publisher": {"@type": "Organization", "name": "MEANX", "@id": f"{base}/#organization"},
        "mainEntityOfPage": canonical,
    }

    return templates.TemplateResponse(
        request,
        "seo/page.html",
        {
            "request": request,
            "page": page_data,
            "rich": rich,
            "category": category,
            "category_meta": CATEGORY_META[category],
            "live": live,
            "related": related,
            "recommended_blog": recommended_blog,
            "is_published": is_published,
            "canonical_url": canonical,
            "base_url": base,
            "date_modified": date_modified,
            "org_ld": _organization_ld(base),
            "breadcrumbs_ld": _safe_json_ld(breadcrumbs_ld),
            "article_ld": _safe_json_ld(article_ld),
            "faq_ld": _safe_json_ld(faq_ld) if faq_ld else None,
        },
    )


@router.get("/{key_name}.txt", response_class=PlainTextResponse, include_in_schema=False)
async def indexnow_key_file(key_name: str):
    """Serve IndexNow ownership verification key file at /<key>.txt."""
    expected = get_settings().seo_indexnow_key.strip()
    if expected and key_name == expected:
        return PlainTextResponse(expected, media_type="text/plain; charset=utf-8")
    raise HTTPException(status_code=404, detail="Not found")
