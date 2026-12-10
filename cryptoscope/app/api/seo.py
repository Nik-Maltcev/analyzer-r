"""Public SEO & AIO routes: robots.txt, llms.txt, IndexNow, sitemaps, /blog, and /news."""

from __future__ import annotations

import json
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
    return json.dumps(data, ensure_ascii=False)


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
    body = f"""# MEANX — Pairs Trading & Quantitative Market Analytics Terminal

> MEANX ({base}) is a quantitative pairs trading and statistical arbitrage web terminal for Moscow Exchange (MOEX, 48 liquid equities) and cryptocurrency markets (80+ MEXC spot coins reconciled against Binance). Not affiliated with any unrelated brands sharing a similar name.

## What MEANX Does
- **Cointegration engine:** Engle-Granger cointegration testing across 4,600+ daily pairs (`p <= 0.01` for crypto, `p <= 0.05` for equities) with rolling multi-window stability checks (60/120/252 days).
- **Z-score & AR(1) signals:** Rolling 120-day hedge ratio and Z-score (`|Z| >= 2.0`), reversal-entry filter (`z_turning`), and halflife estimation (5–60 days).
- **Honest out-of-sample backtesting:** 70/30 train/test split accounting for 4x taker fees (0.02%/leg) and perpetual funding (0.01%/8h on crypto).
- **Market risk & scanners:** Volatility regime detector (Normal / Elevated / Stress), MOEX event-gap filter, correlation breakdown, momentum, and drawdown scanners.
- **Daily dynamic forecasts:** Public asset pages under `/news/` show daily updated prices, ±1σ / ±2σ next-day and weekly volatility corridors, oriented pairwise Z-score consensus, and 60-day SVG price charts.

## Pricing & Access
- **Free trial:** 3 days full access, no credit card required (magic-link sign-in via `auth@meanx.pro`).
- **Paid plans:** Monthly and annual subscriptions via PayAnyWay (RUB cards) and PayPal (USD).

## Key Sections
- [Home & Pricing (RU)]({base}/)
- [International Quant Lab (EN)]({base}/en/)
- [Español (ES)]({base}/es/) | [Deutsch (DE)]({base}/de/) | [Français (FR)]({base}/fr/) | [Português BR (PT-BR)]({base}/pt-br/)
- [English Quant Correlation & Backtest Lab]({base}/en/lab)
- [English Quant Guides & Comparisons]({base}/en/guides)
- [Interactive Terminal]({base}/app)
- [Market Analytics & Live Forecasts Hub]({base}/news)
- [Crypto Analytics]({base}/news/crypto)
- [MOEX Russian Stocks Analytics]({base}/news/ru)
- [US Stocks Analytics]({base}/news/stocks)
- [Trading & Screeners]({base}/news/trading)
- [Editorial Guides & Comparisons]({base}/blog)

## Editorial Guides (BOFU & Methodology)
{blog_lines}

## Machine-Readable Endpoints & Contacts
- Sitemap Index: {base}/sitemap.xml
- Robots Policy: {base}/robots.txt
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
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False) if faq_ld else None,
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
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False) if faq_ld else None,
        },
    )


@router.get("/{key_name}.txt", response_class=PlainTextResponse, include_in_schema=False)
async def indexnow_key_file(key_name: str):
    """Serve IndexNow ownership verification key file at /<key>.txt."""
    expected = get_settings().seo_indexnow_key.strip()
    if expected and key_name == expected:
        return PlainTextResponse(expected, media_type="text/plain; charset=utf-8")
    raise HTTPException(status_code=404, detail="Not found")
