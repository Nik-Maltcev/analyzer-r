"""Build cryptoscope/data/intl_pseo.db from SEO/meanx_pseo_matrix_20k.csv and SEO/meanx_editorial_bofu.csv."""

from __future__ import annotations

import argparse
import collections
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data.tickers import CRYPTO_TICKERS, STOCK_TICKERS  # noqa: E402

CRYPTO_MAP = {s.split("/")[0].upper(): s for s in CRYPTO_TICKERS}
STOCK_SET = {s.upper() for s in STOCK_TICKERS}

PRIORITY_RANK = {"P0": 1, "P1": 2, "P2": 3}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS intl_pseo_pages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    url_path        TEXT NOT NULL UNIQUE,
    locale          TEXT NOT NULL,
    page_layer      TEXT NOT NULL,
    sector          TEXT NOT NULL,
    entity_ticker   TEXT NOT NULL,
    mode            TEXT NOT NULL,
    priority        TEXT NOT NULL,
    priority_rank   INTEGER NOT NULL,
    target_keyword  TEXT NOT NULL,
    h1_title        TEXT NOT NULL,
    app_prefill_url TEXT NOT NULL,
    db_ticker       TEXT,
    db_market       TEXT
);
CREATE INDEX IF NOT EXISTS idx_intl_pseo_loc_prio
    ON intl_pseo_pages(locale, priority_rank, page_layer);
CREATE INDEX IF NOT EXISTS idx_intl_pseo_loc_sector
    ON intl_pseo_pages(locale, sector, priority_rank);

CREATE TABLE IF NOT EXISTS intl_bofu_articles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    url_path        TEXT NOT NULL UNIQUE,
    slug            TEXT NOT NULL,
    locale          TEXT NOT NULL,
    funnel_stage    TEXT NOT NULL,
    topic_en        TEXT NOT NULL,
    schema_req      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_intl_bofu_loc
    ON intl_bofu_articles(locale);
"""


def _resolve_db_binding(page_layer: str, entity_ticker: str) -> tuple[str | None, str | None]:
    raw = (entity_ticker or "").strip().upper()
    if not raw:
        return None, None
    if "Crypto" in page_layer:
        if raw in CRYPTO_MAP:
            return CRYPTO_MAP[raw], "crypto"
    elif "Stock" in page_layer:
        if raw in STOCK_SET:
            return raw, "stocks"
    return None, None


def build_intl_pseo_db(matrix_csv: Path, bofu_csv: Path, out_db: Path) -> dict:
    out_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = out_db.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    pseo_rows = []
    seen_paths: set[str] = set()
    with matrix_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            url_path = "/" + (r.get("URL_Path") or "").strip().lstrip("/")
            if not url_path or url_path in seen_paths:
                continue
            seen_paths.add(url_path)
            layer = (r.get("Page_Layer") or "").strip()
            ticker = (r.get("Entity_Ticker") or "").strip()
            prio = (r.get("Priority") or "P2").strip().upper()
            db_ticker, db_market = _resolve_db_binding(layer, ticker)
            pseo_rows.append((
                url_path,
                (r.get("Locale") or "en").strip().lower(),
                layer,
                (r.get("Sector") or "").strip(),
                ticker,
                (r.get("Mode") or "").strip(),
                prio,
                PRIORITY_RANK.get(prio, 3),
                (r.get("Target_Keyword") or "").strip(),
                (r.get("H1_Title") or "").strip(),
                (r.get("App_Prefill_URL") or "/app?lang=en").strip(),
                db_ticker,
                db_market,
            ))

    bofu_rows = []
    seen_bofu: set[str] = set()
    with bofu_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            url_path = "/" + (r.get("URL_Path") or "").strip().lstrip("/")
            if not url_path or url_path in seen_bofu:
                continue
            seen_bofu.add(url_path)
            slug = url_path.rstrip("/").split("/")[-1]
            bofu_rows.append((
                url_path,
                slug,
                (r.get("Locale") or "en").strip().lower(),
                (r.get("Funnel_Stage") or "BOFU").strip(),
                (r.get("Article_Topic_EN_Base") or "").strip(),
                (r.get("Required_AIO_Schema") or "").strip(),
            ))

    conn = sqlite3.connect(str(tmp_db))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.executemany(
            """
            INSERT INTO intl_pseo_pages (
                url_path, locale, page_layer, sector, entity_ticker, mode,
                priority, priority_rank, target_keyword, h1_title,
                app_prefill_url, db_ticker, db_market
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            pseo_rows,
        )
        conn.executemany(
            """
            INSERT INTO intl_bofu_articles (
                url_path, slug, locale, funnel_stage, topic_en, schema_req
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            bofu_rows,
        )
        conn.commit()
    finally:
        conn.close()

    tmp_db.replace(out_db)
    by_prio = dict(collections.Counter(r[6] for r in pseo_rows))
    live_matched = sum(1 for r in pseo_rows if r[11])
    return {
        "pseo_total": len(pseo_rows),
        "bofu_total": len(bofu_rows),
        "by_priority": by_prio,
        "live_matched": live_matched,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build intl_pseo.db from SEO/ CSV files.")
    parser.add_argument("--matrix", default=str(ROOT.parent / "SEO" / "meanx_pseo_matrix_20k.csv"))
    parser.add_argument("--bofu", default=str(ROOT.parent / "SEO" / "meanx_editorial_bofu.csv"))
    parser.add_argument("--out", default=str(ROOT / "data" / "intl_pseo.db"))
    args = parser.parse_args()

    stats = build_intl_pseo_db(Path(args.matrix), Path(args.bofu), Path(args.out))
    print(f"[INTL pSEO] Built {args.out}")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
