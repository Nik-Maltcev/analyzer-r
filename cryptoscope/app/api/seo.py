"""Public SEO routes: robots.txt, chunked sitemaps, hubs, and programmatic pages."""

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
from app.core.seo_clustering import CATEGORY_META
from app.ui.templates import templates

router = APIRouter(tags=["seo"])


def _base_url(request: Request) -> str:
    settings = get_settings()
    if settings.app_base_url:
        return settings.app_base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt(request: Request):
    base = _base_url(request)
    body = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Allow: /news/",
        "Disallow: /app",
        "Disallow: /api/",
        "Disallow: /tab/",
        "",
        f"Sitemap: {base}/sitemap.xml",
        "",
    ])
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
    ]
    for cat_slug in CATEGORY_META:
        urls.append((f"{base}/news/{cat_slug}", "0.8", "daily"))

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
            "summary": summary,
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
    related = get_related_pages(
        category,
        slug,
        page_data.get("ticker"),
        settings.seo_published_waves,
        limit=8,
    )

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
        "datePublished": date_published,
        "dateModified": date_modified,
        "author": {"@type": "Organization", "name": "MEANX"},
        "publisher": {"@type": "Organization", "name": "MEANX"},
        "mainEntityOfPage": canonical,
    }

    return templates.TemplateResponse(
        request,
        "seo/page.html",
        {
            "request": request,
            "page": page_data,
            "category": category,
            "category_meta": CATEGORY_META[category],
            "live": live,
            "related": related,
            "is_published": is_published,
            "canonical_url": canonical,
            "date_modified": date_modified,
            "breadcrumbs_ld": json.dumps(breadcrumbs_ld, ensure_ascii=False),
            "article_ld": json.dumps(article_ld, ensure_ascii=False),
            "faq_ld": json.dumps(faq_ld, ensure_ascii=False) if faq_ld else None,
        },
    )
