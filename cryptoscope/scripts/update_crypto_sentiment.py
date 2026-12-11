#!/usr/bin/env python3
"""Daily crypto sentiment digest runner (09:00 MSK / 06:00 UTC)."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.crypto_sentiment import refresh_daily_crypto_sentiment  # noqa: E402


def main() -> int:
    db_path = os.environ.get("DB_PATH") or None
    result = refresh_daily_crypto_sentiment(db_path=db_path)
    print(
        f"[sentiment] Saved {result['digest_date']}: mood={result['mood']} "
        f"score={result['score']:+d} fng={result['fear_greed_value']} "
        f"items={result['items_count']} sources={result['sources_count']} "
        f"model={result['model_used']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
