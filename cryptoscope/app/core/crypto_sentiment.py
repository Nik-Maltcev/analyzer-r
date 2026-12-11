"""Daily crypto news & sentiment collector + single-batch OpenRouter LLM analyzer."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any

from app.config import get_settings

RSS_FEEDS: tuple[tuple[str, str], ...] = (
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("The Block", "https://www.theblock.co/rss.xml"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("CoinTelegraph", "https://cointelegraph.com/rss"),
)

REDDIT_SUBREDDITS: tuple[str, ...] = (
    "CryptoCurrency",
    "CryptoMarkets",
    "CryptoTechnology",
    "defi",
    "ethtrader",
    "ethereum",
    "solana",
    "BitcoinMarkets",
    "cardano",
    "Chainlink",
)

TWITTER_HANDLES: tuple[str, ...] = (
    "lookonchain",
    "spotonchain",
    "santimentfeed",
    "glassnode",
    "cryptoquant_com",
    "ArkhamIntel",
    "nansen_ai",
    "DefiLlama",
    "Tokenomist_ai",
    "MessariCrypto",
    "coingecko",
    "CoinMarketCap",
    "CoinDesk",
    "TheBlock__",
    "Blockworks_",
    "DLNewsInfo",
    "decryptmedia",
    "WuBlockchain",
    "DefiIgnas",
    "zachxbt",
)

FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1"
DEFAULT_SENTIMENT_MODELS: tuple[str, ...] = (
    "deepseek/deepseek-chat",
    "google/gemini-2.5-flash",
)

SENTIMENT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS crypto_sentiment_daily (
    digest_date      TEXT PRIMARY KEY,
    fear_greed_value INTEGER,
    fear_greed_label TEXT,
    mood             TEXT NOT NULL,
    score            INTEGER NOT NULL,
    sources_count    INTEGER NOT NULL,
    items_count      INTEGER NOT NULL,
    model_used       TEXT NOT NULL,
    payload_json     TEXT NOT NULL,
    created_at       TEXT NOT NULL
);
"""


def ensure_sentiment_table(conn: sqlite3.Connection) -> None:
    conn.execute(SENTIMENT_TABLE_SQL)
    conn.commit()


def fetch_fear_greed() -> tuple[int | None, str | None]:
    try:
        req = urllib.request.Request(
            FEAR_GREED_URL,
            headers={"User-Agent": "meanx-sentiment/1.0 (+https://meanx.pro)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        row = (data.get("data") or [{}])[0]
        val = int(row["value"]) if row.get("value") is not None else None
        lbl = str(row.get("value_classification") or "").strip() or None
        return val, lbl
    except Exception as exc:
        print(f"[sentiment] Fear & Greed fetch failed: {exc}")
        return None, None


def collect_crypto_news_items(max_per_feed: int = 14) -> tuple[list[dict[str, str]], int]:
    """Fetch latest headlines from verified crypto RSS feeds."""
    items: list[dict[str, str]] = []
    seen_titles: set[str] = set()
    sources_ok = 0

    for source_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "meanx-sentiment/1.0 (+https://meanx.pro)"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                xml_bytes = resp.read()
            root = ET.fromstring(xml_bytes)
            count = 0
            for elem in root.iter():
                if elem.tag.endswith("item") or elem.tag.endswith("entry"):
                    title = ""
                    pub = ""
                    for child in elem:
                        if child.tag.endswith("title") and child.text:
                            title = re.sub(r"\s+", " ", child.text).strip()
                        elif child.tag.endswith(("pubDate", "published", "updated")) and child.text:
                            pub = child.text.strip()[:25]
                    key = title.lower()
                    if title and key not in seen_titles:
                        seen_titles.add(key)
                        items.append({
                            "source": source_name,
                            "title": title[:220],
                            "published": pub,
                        })
                        count += 1
                        if count >= max_per_feed:
                            break
            if count > 0:
                sources_ok += 1
        except Exception as exc:
            print(f"[sentiment] RSS {source_name} failed: {exc}")

    return items, sources_ok


def collect_reddit_items(max_per_sub: int = 5) -> tuple[list[dict[str, str]], int]:
    """Fetch top 24h posts from crypto subreddits via official Reddit OAuth (when configured)."""
    client_id = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return [], 0

    import base64
    import urllib.parse

    ua = os.environ.get("REDDIT_USER_AGENT", "meanx-sentiment/1.0 by meanx_pro").strip()
    auth = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    try:
        tok_req = urllib.request.Request(
            "https://www.reddit.com/api/v1/access_token",
            data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8"),
            headers={"Authorization": f"Basic {auth}", "User-Agent": ua},
            method="POST",
        )
        with urllib.request.urlopen(tok_req, timeout=12) as resp:
            token = json.loads(resp.read().decode("utf-8")).get("access_token")
        if not token:
            return [], 0
    except Exception as exc:
        print(f"[sentiment] Reddit OAuth token failed: {exc}")
        return [], 0

    items: list[dict[str, str]] = []
    subs_ok = 0
    for sub in REDDIT_SUBREDDITS:
        try:
            url = f"https://oauth.reddit.com/r/{sub}/top?t=day&limit={max_per_sub}"
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Bearer {token}", "User-Agent": ua},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            children = (data.get("data") or {}).get("children") or []
            added = 0
            for ch in children:
                post = ch.get("data") or {}
                title = re.sub(r"\s+", " ", str(post.get("title") or "")).strip()
                if title:
                    items.append({
                        "source": f"r/{sub}",
                        "title": title[:220],
                        "published": "",
                    })
                    added += 1
            if added:
                subs_ok += 1
        except Exception as exc:
            print(f"[sentiment] Reddit r/{sub} failed: {exc}")
    return items, subs_ok


def collect_apify_twitter_items(max_items: int = 80) -> tuple[list[dict[str, str]], int]:
    """Fetch recent tweets from tracked crypto X handles via Apify (apidojo/tweet-scraper)."""
    token = os.environ.get("APIFY_API_TOKEN", "").strip()
    if not token:
        return [], 0
    actor_id = os.environ.get("APIFY_TWITTER_ACTOR_ID", "apidojo~tweet-scraper").strip().replace("/", "~")
    url = (
        f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items"
        f"?token={token}&timeout=90&memory=512"
    )
    payload = json.dumps({
        "twitterHandles": list(TWITTER_HANDLES),
        "maxItems": max_items,
        "sort": "Latest",
    }).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "meanx-sentiment/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=100) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
        items: list[dict[str, str]] = []
        authors: set[str] = set()
        for r in rows if isinstance(rows, list) else []:
            txt = re.sub(r"\s+", " ", str(r.get("text") or r.get("full_text") or "")).strip()
            author = (
                (r.get("author") or {}).get("userName")
                if isinstance(r.get("author"), dict)
                else r.get("username")
            ) or "X"
            if txt:
                authors.add(str(author))
                items.append({
                    "source": f"@{author}",
                    "title": txt[:220],
                    "published": str(r.get("createdAt") or "")[:25],
                })
        return items, len(authors)
    except Exception as exc:
        print(f"[sentiment] Apify X fetch failed: {exc}")
        return [], 0


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM response did not contain a JSON object")
    return json.loads(cleaned[start : end + 1])


def analyze_sentiment_batch(
    items: list[dict[str, str]],
    fear_greed_value: int | None,
    fear_greed_label: str | None,
    api_key: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Send all collected headlines & social posts in ONE compact batch to DeepSeek API (or OpenRouter fallback)."""
    deepseek_key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    openrouter_key = (
        api_key
        or os.environ.get("CONTENT_OPENROUTER_API_KEY")
        or get_settings().content_openrouter_api_key
        or ""
    ).strip()

    endpoints: list[tuple[str, str, str, dict[str, str]]] = []
    if deepseek_key:
        ds_model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"
        endpoints.append((
            "https://api.deepseek.com/chat/completions",
            ds_model,
            deepseek_key,
            {"Content-Type": "application/json"},
        ))
    if openrouter_key:
        preferred = os.environ.get("SENTIMENT_OPENROUTER_MODEL", "").strip()
        or_models = [preferred] if preferred else []
        for m in DEFAULT_SENTIMENT_MODELS:
            if m not in or_models:
                or_models.append(m)
        for m in or_models:
            endpoints.append((
                "https://openrouter.ai/api/v1/chat/completions",
                m,
                openrouter_key,
                {
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://meanx.pro",
                    "X-Title": "MEANX Sentiment Digest",
                },
            ))
    if not endpoints:
        raise RuntimeError("Neither DEEPSEEK_API_KEY nor CONTENT_OPENROUTER_API_KEY is configured")

    headlines_block = "\n".join(
        f"- [{it['source']}] {it['title']}" for it in items[:120]
    )
    fg_line = (
        f"Crypto Fear & Greed Index today: {fear_greed_value}/100 ({fear_greed_label})."
        if fear_greed_value is not None
        else "Crypto Fear & Greed Index: unavailable."
    )

    system_prompt = (
        "You are a quantitative crypto market research analyst for MEANX. "
        "Analyze the batch of recent crypto headlines and social posts objectively (no financial advice, no hype). "
        "Return ONLY valid JSON matching the exact schema requested."
    )
    user_prompt = (
        f"{fg_line}\n\n"
        f"Recent 24h crypto headlines & social posts ({len(items[:120])} items):\n"
        f"{headlines_block}\n\n"
        "Return ONLY a JSON object with these exact keys:\n"
        "{\n"
        '  "mood": "bullish" | "neutral" | "bearish",\n'
        '  "score": integer from -100 (extreme fear/bearish) to +100 (extreme greed/bullish),\n'
        '  "summary_ru": "2 concise sentences in Russian summarizing today\'s crypto market sentiment",\n'
        '  "summary_en": "2 concise sentences in English summarizing today\'s crypto market sentiment",\n'
        '  "drivers_ru": ["3 short bullet narratives in Russian (max 110 chars each)"],\n'
        '  "drivers_en": ["3 short bullet narratives in English (max 110 chars each)"],\n'
        '  "top_coins": [\n'
        '    {"ticker": "BTC", "sentiment": "bullish|neutral|bearish", "score": -100..100, "reason_ru": "short Russian reason", "reason_en": "short English reason"}\n'
        "  ]\n"
        "}\n"
        "Include 4 to 5 most discussed liquid crypto tickers in top_coins (e.g. BTC, ETH, SOL, XRP, LINK, DOGE, BNB, ADA)."
    )

    last_err: Exception | None = None
    for endpoint_url, model, key, extra_headers in endpoints:
        try:
            body = json.dumps({
                "model": model,
                "temperature": 0.2,
                "max_tokens": 900,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }).encode("utf-8")
            headers = {"Authorization": f"Bearer {key}", **extra_headers}
            req = urllib.request.Request(
                endpoint_url,
                data=body,
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
            content = resp_data["choices"][0]["message"]["content"]
            parsed = _extract_json_object(content)
            mood = str(parsed.get("mood") or "neutral").lower()
            if mood not in ("bullish", "neutral", "bearish"):
                mood = "neutral"
            score = max(-100, min(100, int(round(float(parsed.get("score", 0))))))
            parsed["mood"] = mood
            parsed["score"] = score
            parsed["drivers_ru"] = list(parsed.get("drivers_ru") or [])[:3]
            parsed["drivers_en"] = list(parsed.get("drivers_en") or [])[:3]
            parsed["top_coins"] = list(parsed.get("top_coins") or [])[:5]
            return parsed, model
        except Exception as exc:
            last_err = exc
            print(f"[sentiment] LLM {model} ({endpoint_url}) failed: {exc}")

    raise RuntimeError(f"All sentiment LLM endpoints failed: {last_err}")


def refresh_daily_crypto_sentiment(db_path: str | None = None) -> dict[str, Any]:
    """Collect news + Fear & Greed, run 1-batch LLM analysis, and upsert into market.db."""
    path = db_path or get_settings().db_path
    fg_val, fg_lbl = fetch_fear_greed()
    items, sources_ok = collect_crypto_news_items()
    reddit_items, reddit_ok = collect_reddit_items()
    x_items, x_ok = collect_apify_twitter_items()
    items = items + reddit_items + x_items
    sources_ok += reddit_ok + x_ok
    if not items:
        raise RuntimeError("No crypto news/social items collected")

    parsed, model_used = analyze_sentiment_batch(items, fg_val, fg_lbl)
    now = datetime.now(UTC)
    digest_date = now.date().isoformat()
    created_at = now.strftime("%Y-%m-%d %H:%M UTC")

    conn = sqlite3.connect(path, timeout=10.0)
    try:
        ensure_sentiment_table(conn)
        conn.execute(
            """
            INSERT INTO crypto_sentiment_daily (
                digest_date, fear_greed_value, fear_greed_label,
                mood, score, sources_count, items_count,
                model_used, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(digest_date) DO UPDATE SET
                fear_greed_value = excluded.fear_greed_value,
                fear_greed_label = excluded.fear_greed_label,
                mood = excluded.mood,
                score = excluded.score,
                sources_count = excluded.sources_count,
                items_count = excluded.items_count,
                model_used = excluded.model_used,
                payload_json = excluded.payload_json,
                created_at = excluded.created_at
            """,
            (
                digest_date,
                fg_val,
                fg_lbl,
                parsed["mood"],
                parsed["score"],
                sources_ok,
                len(items),
                model_used,
                json.dumps(parsed, ensure_ascii=False),
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "digest_date": digest_date,
        "mood": parsed["mood"],
        "score": parsed["score"],
        "fear_greed_value": fg_val,
        "fear_greed_label": fg_lbl,
        "sources_count": sources_ok,
        "items_count": len(items),
        "model_used": model_used,
        "created_at": created_at,
    }


def get_latest_crypto_sentiment(db_path: str | None = None) -> dict[str, Any] | None:
    """Return latest daily crypto sentiment digest from market.db (or None if not yet generated)."""
    path = db_path or get_settings().db_path
    try:
        conn = sqlite3.connect(path, timeout=2.0)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                """
                SELECT digest_date, fear_greed_value, fear_greed_label,
                       mood, score, sources_count, items_count,
                       model_used, payload_json, created_at
                FROM crypto_sentiment_daily
                ORDER BY digest_date DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if not row:
            return None
        payload = json.loads(row["payload_json"])
        return {
            "digest_date": row["digest_date"],
            "fear_greed_value": row["fear_greed_value"],
            "fear_greed_label": row["fear_greed_label"],
            "mood": row["mood"],
            "score": row["score"],
            "sources_count": row["sources_count"],
            "items_count": row["items_count"],
            "model_used": row["model_used"],
            "created_at": row["created_at"],
            "summary_ru": payload.get("summary_ru") or "",
            "summary_en": payload.get("summary_en") or "",
            "drivers_ru": payload.get("drivers_ru") or [],
            "drivers_en": payload.get("drivers_en") or [],
            "top_coins": payload.get("top_coins") or [],
        }
    except Exception:
        return None
