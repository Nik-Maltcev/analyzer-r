"""Brazil B3 daily price ingestion via brapi.dev (with Yahoo Finance fallback)."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import pandas as pd

from app.data.tickers import BRAZIL_TICKERS
from app.data.yahoo_market import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_HISTORY_YEARS,
    fetch_yahoo_prices,
    normalize_download,
    provider_symbol,
    upsert_market_prices,
)

YAHOO_SUFFIX = ".SA"


def yahoo_symbol(ticker: str) -> str:
    return provider_symbol(ticker, YAHOO_SUFFIX)


def normalize_brazil_download(
    raw: pd.DataFrame,
    symbol_to_ticker: dict[str, str],
) -> pd.DataFrame:
    """Convert a yfinance batch response into the application's price schema."""
    return normalize_download(raw, symbol_to_ticker)


def _get_brapi_token() -> str:
    return (os.environ.get("BRAPI_API_TOKEN") or "").strip()


def fetch_brazil_prices_brapi(
    tickers: Sequence[str] | None = None,
    api_token: str | None = None,
    preferred_range: str = "2y",
) -> pd.DataFrame:
    """Fetch daily B3 prices from brapi.dev (automatically falling back to 3mo on free tier)."""
    token = (api_token or _get_brapi_token()).strip()
    if not token:
        return pd.DataFrame(columns=["ticker", "date", "close", "volume"])

    selected = list(tickers or BRAZIL_TICKERS)
    records: list[dict] = []
    active_range = preferred_range

    for idx, sym in enumerate(selected):
        sym_q = urllib.parse.quote(sym)
        fetched_sym = False
        for rng in ([active_range, "3mo"] if active_range != "3mo" else ["3mo"]):
            url = (
                f"https://brapi.dev/api/quote/{sym_q}"
                f"?range={rng}&interval=1d"
            )
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "meanx/1.0",
                        "Authorization": f"Bearer {token}",
                    },
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                results = payload.get("results") or []
                hist = (results[0].get("historicalDataPrice") or []) if results else []
                if hist:
                    for bar in hist:
                        ts = bar.get("date")
                        close = bar.get("adjustedClose") or bar.get("close")
                        if ts is None or close is None:
                            continue
                        try:
                            close_f = float(close)
                            dt = datetime.fromtimestamp(int(ts), tz=UTC).strftime("%Y-%m-%d")
                            vol_f = float(bar.get("volume") or 0)
                        except (TypeError, ValueError, OSError):
                            continue
                        if close_f > 0:
                            records.append({
                                "ticker": sym,
                                "date": dt,
                                "close": close_f,
                                "volume": vol_f,
                            })
                    fetched_sym = True
                    active_range = rng
                    break
            except urllib.error.HTTPError as exc:
                if exc.code in (402, 403) and rng != "3mo":
                    continue
                print(f"[BR/brapi] {sym} ({rng}) HTTP {exc.code}")
                break
            except Exception as exc:
                print(f"[BR/brapi] {sym} ({rng}) failed: {exc}")
                break

        if (idx + 1) % 10 == 0 or idx + 1 == len(selected):
            print(f"  [BR/brapi] progress {idx + 1}/{len(selected)} rows={len(records)}", flush=True)
        time.sleep(0.25)

    if not records:
        return pd.DataFrame(columns=["ticker", "date", "close", "volume"])
    prices = pd.DataFrame(records)
    prices = prices.drop_duplicates(subset=["ticker", "date"], keep="last")
    return prices.sort_values(["ticker", "date"]).reset_index(drop=True)


def fetch_brazil_prices(
    tickers: Sequence[str] | None = None,
    history_years: int = DEFAULT_HISTORY_YEARS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    retries: int = 2,
    download_fn: Callable | None = None,
) -> pd.DataFrame:
    """Download adjusted B3 prices via brapi.dev when BRAPI_API_TOKEN is set, else Yahoo Finance."""
    if download_fn is None and _get_brapi_token():
        br_prices = fetch_brazil_prices_brapi(tickers=tickers)
        if not br_prices.empty:
            return br_prices
        print("[BR] brapi.dev returned empty dataset, falling back to Yahoo Finance")

    return fetch_yahoo_prices(
        tickers=list(tickers or BRAZIL_TICKERS),
        suffix=YAHOO_SUFFIX,
        market_label="BR",
        history_years=history_years,
        batch_size=batch_size,
        retries=retries,
        download_fn=download_fn,
    )


def upsert_brazil_prices(
    conn: sqlite3.Connection,
    prices: pd.DataFrame,
    active_tickers: Sequence[str] | None = None,
) -> int:
    """Upsert B3 prices without wiping older history when incremental ranges (e.g. 3mo) are fetched."""
    if prices.empty:
        return 0
    rows = [
        (
            str(row.ticker),
            str(row.date),
            float(row.close),
            float(row.volume or 0),
            "br",
        )
        for row in prices.itertuples(index=False)
    ]
    conn.executemany(
        """
        INSERT INTO prices (ticker, date, close, volume, market)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(ticker, date) DO UPDATE SET
            close = excluded.close,
            volume = excluded.volume,
            market = excluded.market
        """,
        rows,
    )
    conn.commit()
    return len(rows)
