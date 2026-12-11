"""Runtime SEO repository and cached live market enrichment."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.core.seo_clustering import CATEGORY_META
from app.db.database import get_connection

_ENRICH_CACHE: dict[tuple[str | None, str | None], tuple[float, dict[str, Any]]] = {}
_ENRICH_TTL_SECONDS = 600.0  # 10 minutes


def clear_seo_cache() -> None:
    """Clear the live enrichment TTL cache (used in tests)."""
    _ENRICH_CACHE.clear()


def _resolve_seo_db_path() -> Path | None:
    settings = get_settings()
    candidates = [
        Path(settings.seo_db_path),
        Path(__file__).resolve().parents[2] / "data" / "seo.db",
        Path("data/seo.db"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _connect_seo() -> sqlite3.Connection | None:
    db_path = _resolve_seo_db_path()
    if db_path is None:
        return None
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_page_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["keywords"] = json.loads(d.get("keywords_json") or "[]")
    except json.JSONDecodeError:
        d["keywords"] = []
    try:
        d["faqs"] = json.loads(d.get("faq_json") or "[]")
    except json.JSONDecodeError:
        d["faqs"] = []
    return d


def get_seo_summary(published_waves: int) -> dict[str, Any]:
    """Return hub counts and top featured pages per category."""
    conn = _connect_seo()
    if conn is None:
        return {
            "total_published": 0,
            "total_all": 0,
            "categories": [],
            "featured_pages": [],
        }

    try:
        total_all = conn.execute("SELECT COUNT(*) FROM seo_pages").fetchone()[0]
        total_pub = conn.execute(
            "SELECT COUNT(*) FROM seo_pages WHERE publish_wave <= ?",
            (published_waves,),
        ).fetchone()[0]

        cat_rows = conn.execute(
            """
            SELECT category, COUNT(*) AS cnt, SUM(total_wordstat) AS ws
            FROM seo_pages
            WHERE publish_wave <= ?
            GROUP BY category
            """,
            (published_waves,),
        ).fetchall()
        counts = {r["category"]: (r["cnt"], r["ws"] or 0) for r in cat_rows}

        categories = []
        for cat_slug, meta in CATEGORY_META.items():
            cnt, ws = counts.get(cat_slug, (0, 0))
            if cnt > 0:
                categories.append({
                    "slug": cat_slug,
                    "label": meta["label"],
                    "description": meta["description"],
                    "count": cnt,
                    "wordstat": ws,
                })

        featured_rows = conn.execute(
            """
            SELECT slug, category, category_label, intent_label, asset_name,
                   ticker, db_ticker, h1, primary_keyword, keyword_count, total_wordstat
            FROM seo_pages
            WHERE publish_wave <= ?
            ORDER BY priority_score DESC, total_wordstat DESC
            LIMIT 24
            """,
            (published_waves,),
        ).fetchall()
        featured = [dict(r) for r in featured_rows]
    finally:
        conn.close()

    return {
        "total_published": total_pub,
        "total_all": total_all,
        "categories": categories,
        "featured_pages": featured,
    }


def list_category_pages(
    category: str,
    published_waves: int,
    *,
    page: int = 1,
    per_page: int = 60,
) -> dict[str, Any]:
    """Return paginated published pages for a category hub."""
    page = max(1, page)
    conn = _connect_seo()
    if conn is None:
        return {"items": [], "total": 0, "page": page, "total_pages": 1}

    try:
        total = conn.execute(
            """
            SELECT COUNT(*) FROM seo_pages
            WHERE category = ? AND publish_wave <= ?
            """,
            (category, published_waves),
        ).fetchone()[0]
        total_pages = max(1, math.ceil(total / per_page))
        page = min(page, total_pages)
        offset = (page - 1) * per_page

        rows = conn.execute(
            """
            SELECT slug, category, category_label, intent_label, asset_name,
                   ticker, db_ticker, h1, primary_keyword, keyword_count, total_wordstat
            FROM seo_pages
            WHERE category = ? AND publish_wave <= ?
            ORDER BY priority_score DESC, total_wordstat DESC
            LIMIT ? OFFSET ?
            """,
            (category, published_waves, per_page, offset),
        ).fetchall()
        items = [dict(r) for r in rows]
    finally:
        conn.close()

    return {
        "items": items,
        "total": total,
        "page": page,
        "total_pages": total_pages,
    }


def get_seo_page(category: str, slug: str) -> dict[str, Any] | None:
    """Fetch a single SEO page by (category, slug)."""
    conn = _connect_seo()
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT * FROM seo_pages WHERE category = ? AND slug = ?",
            (category, slug),
        ).fetchone()
        return _parse_page_row(row) if row else None
    finally:
        conn.close()


def get_related_pages(
    category: str,
    slug: str,
    ticker: str | None,
    published_waves: int,
    *,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Return sibling pages (same asset first, then top peers in same category)."""
    conn = _connect_seo()
    if conn is None:
        return []
    related: list[dict[str, Any]] = []
    seen = {(category, slug)}
    try:
        if ticker:
            rows = conn.execute(
                """
                SELECT slug, category, h1, intent_label, keyword_count
                FROM seo_pages
                WHERE ticker = ? AND publish_wave <= ?
                ORDER BY priority_score DESC
                LIMIT ?
                """,
                (ticker, published_waves, limit),
            ).fetchall()
            for r in rows:
                key = (r["category"], r["slug"])
                if key not in seen:
                    seen.add(key)
                    related.append(dict(r))

        if len(related) < limit:
            rows = conn.execute(
                """
                SELECT slug, category, h1, intent_label, keyword_count
                FROM seo_pages
                WHERE category = ? AND publish_wave <= ?
                ORDER BY priority_score DESC
                LIMIT ?
                """,
                (category, published_waves, limit + 4),
            ).fetchall()
            for r in rows:
                key = (r["category"], r["slug"])
                if key not in seen:
                    seen.add(key)
                    related.append(dict(r))
                if len(related) >= limit:
                    break
    finally:
        conn.close()
    return related[:limit]


def get_sitemap_chunk_count(published_waves: int, chunk_size: int = 1000) -> int:
    conn = _connect_seo()
    if conn is None:
        return 0
    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM seo_pages WHERE publish_wave <= ?",
            (published_waves,),
        ).fetchone()[0]
    finally:
        conn.close()
    return math.ceil(total / chunk_size) if total > 0 else 0


def get_sitemap_chunk(
    chunk_index: int,
    published_waves: int,
    chunk_size: int = 1000,
) -> list[dict[str, str]]:
    """Return (category, slug, updated_at) tuples for 1-based sitemap chunk."""
    if chunk_index < 1:
        return []
    conn = _connect_seo()
    if conn is None:
        return []
    offset = (chunk_index - 1) * chunk_size
    try:
        rows = conn.execute(
            """
            SELECT category, slug, updated_at
            FROM seo_pages
            WHERE publish_wave <= ?
            ORDER BY publish_wave ASC, priority_score DESC, id ASC
            LIMIT ? OFFSET ?
            """,
            (published_waves, chunk_size, offset),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _format_price(val: float) -> str:
    if val < 1:
        return f"{val:.4f}"
    if val < 100:
        return f"{val:.2f}"
    return f"{val:,.2f}".replace(",", " ")


def _build_sparkline(closes_chrono: list[float], width: int = 640, height: int = 150) -> dict[str, Any] | None:
    """Build normalized SVG polyline/area coordinates for recent daily closes."""
    if len(closes_chrono) < 5:
        return None
    pad_x = 12.0
    pad_y = 14.0
    lo = min(closes_chrono)
    hi = max(closes_chrono)
    span = hi - lo if hi > lo else max(abs(hi) * 0.01, 1e-6)
    usable_w = width - 2 * pad_x
    usable_h = height - 2 * pad_y
    n = len(closes_chrono)

    pts: list[str] = []
    for i, val in enumerate(closes_chrono):
        x = pad_x + (i / (n - 1)) * usable_w
        y = pad_y + (1.0 - (val - lo) / span) * usable_h
        pts.append(f"{x:.1f},{y:.1f}")

    line_points = " ".join(pts)
    area_points = f"{pad_x:.1f},{height - pad_y:.1f} {line_points} {width - pad_x:.1f},{height - pad_y:.1f}"
    trend_up = closes_chrono[-1] >= closes_chrono[0]
    return {
        "width": width,
        "height": height,
        "line_points": line_points,
        "area_points": area_points,
        "trend_up": trend_up,
        "min_label": _format_price(lo),
        "max_label": _format_price(hi),
        "days": n,
    }


def _build_dynamic_forecast(
    *,
    db_ticker: str,
    market: str,
    last_close: float,
    latest_date: str,
    daily_vol: float | None,
    ret_7d: float | None,
    ret_30d: float | None,
    pairs: list[dict[str, Any]],
    market_regime: str,
) -> dict[str, Any]:
    """Build daily/weekly statistical price corridor and Z-score consensus."""
    sigma = daily_vol if (daily_vol and daily_vol > 0) else 0.02
    horizon_week = math.sqrt(7.0 if market == "crypto" else 5.0)

    r1_lo = max(0.0, last_close * (1.0 - sigma))
    r1_hi = last_close * (1.0 + sigma)
    r1_ext_lo = max(0.0, last_close * (1.0 - 2.0 * sigma))
    r1_ext_hi = last_close * (1.0 + 2.0 * sigma)
    r7_lo = max(0.0, last_close * (1.0 - sigma * horizon_week))
    r7_hi = last_close * (1.0 + sigma * horizon_week)

    oriented_z: list[float] = []
    halflives: list[int] = []
    active_signals = 0
    for p in pairs:
        z_raw = p.get("z_now")
        if z_raw is None:
            continue
        sign = 1.0 if p.get("ticker_a") == db_ticker else -1.0
        oriented_z.append(float(z_raw) * sign)
        if p.get("halflife"):
            halflives.append(int(p["halflife"]))
        if p.get("signal_type") and p.get("signal_type") != "wait":
            active_signals += 1

    avg_z = round(sum(oriented_z) / len(oriented_z), 2) if oriented_z else None
    avg_hl = round(sum(halflives) / len(halflives)) if halflives else None

    if avg_z is not None and avg_z <= -1.2:
        stance = "bullish"
        stance_label = "Статистическая недооценка (потенциал отскока)"
    elif avg_z is not None and avg_z >= 1.2:
        stance = "bearish"
        stance_label = "Статистическая перекупленность (риск коррекции)"
    elif ret_7d is not None and ret_7d >= 3.0:
        stance = "bullish"
        stance_label = "Умеренный позитивный импульс (нейтральный спред)"
    elif ret_7d is not None and ret_7d <= -3.0:
        stance = "bearish"
        stance_label = "Давление продавцов (нейтральный спред)"
    else:
        stance = "neutral"
        stance_label = "Нейтральный баланс (в пределах нормы)"

    regime_ru = {
        "stress": "стрессовый (повышенный риск резких движений)",
        "elevated": "повышенной волатильности",
        "normal": "спокойный (нормальная волатильность)",
    }.get(market_regime, "спокойный")

    parts = [
        f"По закрытию {latest_date} цена {db_ticker} составляет {_format_price(last_close)}.",
        f"Исходя из 30-дневной дневной волатильности ({sigma * 100:.2f}%), базовый расчётный коридор на завтра (68% сценариев) — "
        f"от {_format_price(r1_lo)} до {_format_price(r1_hi)}, на горизонте недели — от {_format_price(r7_lo)} до {_format_price(r7_hi)}.",
    ]
    if avg_z is not None:
        parts.append(
            f"По {len(oriented_z)} коинтегрированным парам MEANX средний ориентированный Z-score равен {avg_z:+.2f}"
            + (f" (средний период возврата к среднему ~{avg_hl} дн.)." if avg_hl else ".")
        )
    parts.append(f"Текущий режим рынка: {regime_ru}.")

    return {
        "updated_date": latest_date,
        "daily_vol_pct": round(sigma * 100.0, 2),
        "range_1d_low": _format_price(r1_lo),
        "range_1d_high": _format_price(r1_hi),
        "range_1d_ext_low": _format_price(r1_ext_lo),
        "range_1d_ext_high": _format_price(r1_ext_hi),
        "range_7d_low": _format_price(r7_lo),
        "range_7d_high": _format_price(r7_hi),
        "avg_oriented_z": avg_z,
        "avg_halflife": avg_hl,
        "pairs_checked": len(oriented_z),
        "active_signals": active_signals,
        "stance": stance,
        "stance_label": stance_label,
        "regime_label": regime_ru,
        "summary_text": " ".join(parts),
    }


async def get_live_market_enrichment(
    db_ticker: str | None,
    db_market: str | None,
    fallback_market: str,
) -> dict[str, Any]:
    """Fetch cached live prices, dynamic forecast, sparkline & cointegrated pairs from market.db."""
    market = db_market or fallback_market
    cache_key = (db_ticker, market)
    now = time.monotonic()
    cached = _ENRICH_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _ENRICH_TTL_SECONDS:
        return cached[1]

    result: dict[str, Any] = {
        "has_asset_stats": False,
        "asset_stats": None,
        "forecast": None,
        "sparkline": None,
        "pairs": [],
        "market": market,
        "market_regime": "normal",
    }

    try:
        async with get_connection() as conn:
            daily_vol: float | None = None
            last_close: float | None = None
            latest_date: str | None = None
            ret_7d: float | None = None
            ret_30d: float | None = None

            if db_ticker:
                cur = await conn.execute(
                    """
                    SELECT date, close
                    FROM prices
                    WHERE ticker = ?
                    ORDER BY date DESC
                    LIMIT 95
                    """,
                    (db_ticker,),
                )
                price_rows = await cur.fetchall()
                if price_rows:
                    latest_date = str(price_rows[0]["date"])
                    last_close = float(price_rows[0]["close"])

                    def _ret(days_ago: int) -> float | None:
                        if len(price_rows) <= days_ago:
                            return None
                        prev = float(price_rows[days_ago]["close"])
                        if prev <= 0:
                            return None
                        return round((last_close - prev) / prev * 100.0, 2)

                    ret_7d = _ret(7)
                    ret_30d = _ret(30)
                    closes_30 = [float(r["close"]) for r in price_rows[:30]]
                    closes_90 = [float(r["close"]) for r in price_rows[:90]]
                    vol_pct = None
                    if len(closes_30) >= 10:
                        rets = [
                            (closes_30[i] - closes_30[i + 1]) / closes_30[i + 1]
                            for i in range(len(closes_30) - 1)
                            if closes_30[i + 1] > 0
                        ]
                        if rets:
                            mean_r = sum(rets) / len(rets)
                            var = sum((x - mean_r) ** 2 for x in rets) / len(rets)
                            daily_vol = math.sqrt(var)
                            vol_pct = round(daily_vol * math.sqrt(252) * 100.0, 1)

                    result["has_asset_stats"] = True
                    result["asset_stats"] = {
                        "ticker": db_ticker,
                        "date": latest_date,
                        "close": last_close,
                        "close_fmt": _format_price(last_close),
                        "ret_7d": ret_7d,
                        "ret_30d": ret_30d,
                        "ret_90d": _ret(min(89, len(price_rows) - 1)),
                        "low_90d": min(closes_90),
                        "high_90d": max(closes_90),
                        "vol_ann_pct": vol_pct,
                    }
                    closes_60_chrono = [float(r["close"]) for r in reversed(price_rows[:60])]
                    result["sparkline"] = _build_sparkline(closes_60_chrono)

                p_cur = await conn.execute(
                    """
                    SELECT ticker_a, ticker_b, corr, z_now, z_forecast, halflife,
                           is_coint, coint_pvalue, signal,
                           signal_type, strength, backtest_win_rate,
                           backtest_avg_net_pnl_pct, market_regime, score
                    FROM pairs
                    WHERE market = ? AND (ticker_a = ? OR ticker_b = ?)
                    ORDER BY is_coint DESC, score DESC
                    LIMIT 8
                    """,
                    (market, db_ticker, db_ticker),
                )
                pair_rows = await p_cur.fetchall()
            else:
                p_cur = await conn.execute(
                    """
                    SELECT ticker_a, ticker_b, corr, z_now, z_forecast, halflife,
                           is_coint, coint_pvalue, signal,
                           signal_type, strength, backtest_win_rate,
                           backtest_avg_net_pnl_pct, market_regime, score
                    FROM pairs
                    WHERE market = ? AND is_coint = 1
                    ORDER BY (signal_type != 'wait') DESC, score DESC
                    LIMIT 6
                    """,
                    (market,),
                )
                pair_rows = await p_cur.fetchall()

            if pair_rows:
                result["market_regime"] = pair_rows[0]["market_regime"] or "normal"
                result["pairs"] = [dict(r) for r in pair_rows]

            if db_ticker and last_close is not None and latest_date is not None:
                result["forecast"] = _build_dynamic_forecast(
                    db_ticker=db_ticker,
                    market=market,
                    last_close=last_close,
                    latest_date=latest_date,
                    daily_vol=daily_vol,
                    ret_7d=ret_7d,
                    ret_30d=ret_30d,
                    pairs=result["pairs"],
                    market_regime=result["market_regime"],
                )
    except Exception:
        # Fail-soft: SEO pages always render even if market.db is empty or rebuilding.
        pass

    _ENRICH_CACHE[cache_key] = (now, result)
    return result
