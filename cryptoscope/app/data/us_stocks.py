"""US stocks and ETFs daily price ingestion via TwelveData (with Yahoo Finance fallback)."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence

import pandas as pd

from app.config import get_settings
from app.data.tickers import STOCK_TICKERS
from app.data.yahoo_market import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_HISTORY_YEARS,
    fetch_yahoo_prices,
    normalize_download,
    upsert_market_prices,
)

TWELVEDATA_BATCH_SIZE = 8
TWELVEDATA_BATCH_PAUSE_SECONDS = 62.0


def _get_twelvedata_api_key() -> str:
    return (
        os.environ.get("TWELVEDATA_API_KEY")
        or os.environ.get("TWELVE_DATA_API_KEY")
        or get_settings().twelve_data_api_key
        or ""
    ).strip()


def normalize_us_download(
    raw: pd.DataFrame,
    symbol_to_ticker: dict[str, str],
) -> pd.DataFrame:
    return normalize_download(raw, symbol_to_ticker)


def _parse_twelvedata_payload(payload: dict, requested: Sequence[str]) -> list[dict]:
    """Parse single-symbol or multi-symbol TwelveData time_series JSON payload."""
    records: list[dict] = []
    if not isinstance(payload, dict):
        return records

    # Single-symbol response has {"meta": ..., "values": [...], "status": "ok"}
    if "values" in payload and len(requested) == 1:
        items = {requested[0]: payload}
    else:
        items = {sym: payload.get(sym) for sym in requested if isinstance(payload.get(sym), dict)}

    for ticker, entry in items.items():
        if not entry or entry.get("status") != "ok":
            continue
        for bar in entry.get("values") or []:
            dt = str(bar.get("datetime") or "").strip()[:10]
            try:
                close = float(bar.get("close"))
            except (TypeError, ValueError):
                continue
            if not dt or close <= 0:
                continue
            try:
                vol = float(bar.get("volume") or 0)
            except (TypeError, ValueError):
                vol = 0.0
            records.append({
                "ticker": ticker,
                "date": dt,
                "close": close,
                "volume": vol,
            })
    return records


def fetch_us_stock_prices_twelvedata(
    tickers: Sequence[str] | None = None,
    history_years: int = DEFAULT_HISTORY_YEARS,
    api_key: str | None = None,
    batch_size: int = TWELVEDATA_BATCH_SIZE,
    pause_seconds: float = TWELVEDATA_BATCH_PAUSE_SECONDS,
    retries: int = 2,
) -> pd.DataFrame:
    """Fetch daily US stock & ETF closes from TwelveData in rate-limit-safe batches."""
    key = (api_key or _get_twelvedata_api_key()).strip()
    if not key:
        return pd.DataFrame(columns=["ticker", "date", "close", "volume"])

    selected = list(tickers or STOCK_TICKERS)
    outputsize = min(5000, max(260, int(history_years * 260) + 30))
    all_records: list[dict] = []
    total_batches = (len(selected) + batch_size - 1) // batch_size

    for b_idx, offset in enumerate(range(0, len(selected), batch_size)):
        batch = selected[offset:offset + batch_size]
        symbols_param = urllib.parse.quote(",".join(batch), safe=",.")
        url = (
            f"https://api.twelvedata.com/time_series"
            f"?symbol={symbols_param}&interval=1day&outputsize={outputsize}&apikey={key}"
        )

        batch_records: list[dict] = []
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "meanx/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if payload.get("code") == 429:
                    raise RuntimeError(payload.get("message") or "TwelveData rate limit")
                batch_records = _parse_twelvedata_payload(payload, batch)
                if batch_records:
                    break
            except Exception as exc:
                if attempt == retries:
                    print(f"[US/TwelveData] Failed batch {batch}: {exc}")
                else:
                    time.sleep(max(15.0, pause_seconds / 2))

        all_records.extend(batch_records)
        fetched_syms = {r["ticker"] for r in batch_records}
        print(
            f"  [US/TwelveData] batch {b_idx + 1}/{total_batches}: "
            f"ok={len(fetched_syms)}/{len(batch)} rows={len(batch_records)}",
            flush=True,
        )
        if b_idx + 1 < total_batches and pause_seconds > 0:
            time.sleep(pause_seconds)

    if not all_records:
        return pd.DataFrame(columns=["ticker", "date", "close", "volume"])

    prices = pd.DataFrame(all_records)
    prices = prices.drop_duplicates(subset=["ticker", "date"], keep="last")
    return prices.sort_values(["ticker", "date"]).reset_index(drop=True)


def fetch_us_stock_prices(
    tickers: Sequence[str] | None = None,
    history_years: int = DEFAULT_HISTORY_YEARS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    retries: int = 2,
    download_fn: Callable | None = None,
) -> pd.DataFrame:
    """Download adjusted US stock prices via TwelveData when key is set, else Yahoo Finance."""
    if download_fn is None and _get_twelvedata_api_key():
        td_prices = fetch_us_stock_prices_twelvedata(
            tickers=tickers,
            history_years=history_years,
            retries=retries,
        )
        if not td_prices.empty:
            return td_prices
        print("[US] TwelveData returned empty dataset, falling back to Yahoo Finance")

    return fetch_yahoo_prices(
        tickers=list(tickers or STOCK_TICKERS),
        suffix="",
        market_label="US",
        history_years=history_years,
        batch_size=batch_size,
        retries=retries,
        download_fn=download_fn,
    )


def upsert_us_stock_prices(
    conn: sqlite3.Connection,
    prices: pd.DataFrame,
    active_tickers: Sequence[str] | None = None,
) -> int:
    return upsert_market_prices(conn, prices, "stocks", active_tickers)
