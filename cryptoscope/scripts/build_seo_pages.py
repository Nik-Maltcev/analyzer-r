"""Build cryptoscope/data/seo.db from a Keys.so semantic core CSV."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.seo_clustering import build_seo_database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Build programmatic SEO SQLite database.")
    parser.add_argument(
        "--csv",
        default=str(
            ROOT.parent
            / "data"
            / "semantic_core_keys_so_full - semantic_core_keys_so_full.csv.csv"
        ),
        help="Path to the semantic core CSV file.",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "data" / "seo.db"),
        help="Output SQLite DB path.",
    )
    parser.add_argument(
        "--wave-size",
        type=int,
        default=500,
        help="Number of SEO pages per publish wave.",
    )
    parser.add_argument(
        "--min-singleton-wordstat",
        type=int,
        default=10,
        help="Minimum exact !Wordstat to keep a 1-keyword general cluster.",
    )
    args = parser.parse_args()

    stats = build_seo_database(
        args.csv,
        args.out,
        wave_size=args.wave_size,
        min_singleton_wordstat=args.min_singleton_wordstat,
    )
    print(f"[SEO] Built {args.out}")
    print(f"  Input rows:       {stats.total_input_rows}")
    print(f"  Filtered noise:   {stats.filtered_noise_rows}")
    print(f"  Total SEO pages:  {stats.total_pages}")
    print(f"  With live DB data:{stats.live_data_pages}")
    print(f"  Publish waves:    {stats.waves_count} (x{args.wave_size} pages)")
    print(f"  By category:      {stats.by_category}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
