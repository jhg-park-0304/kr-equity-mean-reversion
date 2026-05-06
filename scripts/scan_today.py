"""
Scan latest signals — current day's top-N entries.

Usage:
    python scripts/scan_today.py --config config/strategy.example.yaml
    python scripts/scan_today.py --config config/strategy.example.yaml --no-update
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kr_equity_mr.backtest.engine import scan_latest  # noqa: E402
from kr_equity_mr.data.naver_source import update_incremental  # noqa: E402
from kr_equity_mr.data.universe import load_universe  # noqa: E402
from kr_equity_mr.utils.config_loader import load_single_preset  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Today's top-N signals")
    parser.add_argument("--config", required=True)
    parser.add_argument("--tier", default="small", choices=["small", "medium", "large"])
    parser.add_argument(
        "--no-update", action="store_true", help="Skip incremental data refresh (cache only)"
    )
    args = parser.parse_args()

    if args.no_update:
        print("  cache load...", flush=True)
        universe = load_universe()
    else:
        print("  incremental refresh + cache load...", flush=True)
        universe = update_incremental(refresh_days_back=1)
    print(f"  {len(universe):,} tickers")

    p = load_single_preset(args.config, tier=args.tier)
    signals = scan_latest(universe, p)

    if signals.empty:
        print("\n  no signals today.")
        return 0

    as_of = signals["Date"].iloc[0]
    is_fallback = (
        bool(signals["_IsFallback"].iloc[0]) if "_IsFallback" in signals.columns else False
    )
    header = f"=== {as_of.date()} signals (top {len(signals)})"
    if is_fallback:
        header += "  [FALLBACK — strict Mom20 empty, using loose set]"
    print(f"\n  {header} ===")

    for _, r in signals.iterrows():
        pv = r.get("PrevTradingValue", 0) or 0
        fb = " *" if r.get("_IsFallback", False) else "  "
        print(
            f"  {r['Ticker']:>7} {r['Name'][:14]:<14}{fb} "
            f"Gap {r['Gap']*100:>+6.2f}%  "
            f"Mom20 {r['Mom20']*100:>+7.2f}%  "
            f"PrevVol {r['PrevVolRatio20']:>4.2f}x  "
            f"prevTV {pv/1e8:>6.1f}억  "
            f"prevC {int(r['PrevClose']):>7,}  "
            f"open {int(r['Open']):>7,}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
