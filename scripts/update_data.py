"""
Universe refresh — incremental fetch into data/universe.pkl.

Usage:
    python scripts/update_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kr_equity_mr.data.naver_source import update_incremental  # noqa: E402


def main():
    print("Refreshing universe (incremental)…", flush=True)
    universe = update_incremental(refresh_days_back=1)
    latest = max(df.index.max() for df in universe.values())
    print(f"\n{len(universe):,} tickers; latest bar: {latest.date()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
