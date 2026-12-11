"""Submit published MEANX SEO and blog URLs to IndexNow (Bing / ChatGPT Search / Yandex)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sqlite3

from app.config import get_settings  # noqa: E402
from app.core.seo import get_sitemap_chunk, get_sitemap_chunk_count  # noqa: E402
from app.core.seo_blog import list_blog_posts  # noqa: E402
from app.core.seo_clustering import CATEGORY_META  # noqa: E402
from app.core.seo_intl_guides import list_intl_guides  # noqa: E402
from app.core.seo_intl_i18n import INTL_LOCALES  # noqa: E402
from app.api.seo_intl import CRYPTO_CATALOG, STOCK_CATALOG  # noqa: E402


def collect_urls(base_url: str, published_waves: int) -> list[str]:
    settings = get_settings()
    base = base_url.rstrip("/")
    urls = [
        f"{base}/",
        f"{base}/news",
        f"{base}/blog",
    ]
    for cat in CATEGORY_META:
        urls.append(f"{base}/news/{cat}")
    for post in list_blog_posts():
        urls.append(f"{base}/blog/{post['slug']}")
    for loc in INTL_LOCALES:
        urls.extend([f"{base}/{loc}/", f"{base}/{loc}/lab", f"{base}/{loc}/guides"])
        for g in list_intl_guides(loc):
            urls.append(f"{base}/{loc}/guides/{g['slug']}")
        for slug in CRYPTO_CATALOG:
            urls.append(f"{base}/{loc}/lab/crypto/{slug}")
        for slug in STOCK_CATALOG:
            urls.append(f"{base}/{loc}/lab/stocks/{slug}")

    pseo_db = Path(settings.intl_pseo_db_path)
    if pseo_db.exists():
        conn = sqlite3.connect(str(pseo_db))
        try:
            for (path,) in conn.execute("SELECT url_path FROM intl_bofu_articles ORDER BY id ASC"):
                urls.append(f"{base}{path}")
            for (path,) in conn.execute(
                "SELECT url_path FROM intl_pseo_pages WHERE priority_rank <= ? ORDER BY priority_rank ASC, id ASC",
                (settings.intl_pseo_max_priority,),
            ):
                urls.append(f"{base}{path}")
        finally:
            conn.close()

    chunks = get_sitemap_chunk_count(published_waves, chunk_size=1000)
    for idx in range(1, chunks + 1):
        for row in get_sitemap_chunk(idx, published_waves, chunk_size=1000):
            urls.append(f"{base}/news/{row['category']}/{row['slug']}")
    return list(dict.fromkeys(urls))


def ping_indexnow(base_url: str, key: str, urls: list[str], endpoint: str = "https://api.indexnow.org/indexnow") -> int:
    host = urlparse(base_url).netloc
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{base_url.rstrip('/')}/{key}.txt",
        "urlList": urls[:10_000],
    }
    resp = httpx.post(endpoint, json=payload, timeout=30.0)
    print(f"[IndexNow] {endpoint} -> HTTP {resp.status_code} ({len(payload['urlList'])} URLs)")
    if resp.text:
        print("  Body:", resp.text[:300])
    return resp.status_code


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Ping IndexNow with published MEANX URLs.")
    parser.add_argument("--base-url", default=settings.app_base_url or "https://meanx.pro")
    parser.add_argument("--waves", type=int, default=settings.seo_published_waves)
    parser.add_argument("--key", default=settings.seo_indexnow_key)
    args = parser.parse_args()

    urls = collect_urls(args.base_url, args.waves)
    status = ping_indexnow(args.base_url, args.key, urls)
    return 0 if status in (200, 202) else 1


if __name__ == "__main__":
    raise SystemExit(main())
