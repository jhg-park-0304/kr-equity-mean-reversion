"""
Single-tier backtest CLI.

Usage:
    python scripts/backtest.py --config config/strategy.example.yaml
    python scripts/backtest.py --config config/strategy.example.yaml --tier small
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

# Make `kr_equity_mr` importable when run as a script
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kr_equity_mr.backtest.engine import run_preset_backtest  # noqa: E402
from kr_equity_mr.backtest.metrics import compute_metrics  # noqa: E402
from kr_equity_mr.data.universe import load_universe  # noqa: E402
from kr_equity_mr.utils.config_loader import load_single_preset  # noqa: E402
from kr_equity_mr.utils.paths import RESULTS_DIR, UNIVERSE_CACHE  # noqa: E402

SPLIT = pd.Timestamp("2025-02-01")


def report(label: str, eq: pd.Series, n_trades: int):
    if eq.empty or len(eq) < 2:
        print(f"  [{label}] no data")
        return
    m = compute_metrics(eq)
    print(
        f"  [{label}] trades {n_trades:>5} | "
        f"capital {eq.iloc[0]/1e6:>,.1f}M -> {eq.iloc[-1]/1e6:>,.1f}M | "
        f"total {m['total_return']*100:>+8.1f}% | "
        f"CAGR {m['cagr']*100:>+7.2f}% | "
        f"MDD {m['mdd']*100:>5.1f}% | "
        f"Sharpe {m['sharpe']:>.2f} | "
        f"Calmar {m['calmar']:>.2f}"
    )


def main():
    parser = argparse.ArgumentParser(description="Single-tier gap-rebound backtest")
    parser.add_argument(
        "--config", required=True, help="Path to strategy YAML (see config/strategy.example.yaml)"
    )
    parser.add_argument("--tier", default="small", choices=["small", "medium", "large"])
    args = parser.parse_args()

    print("=" * 70)
    print(f"  Single-tier backtest [tier: {args.tier}]")
    print("=" * 70)

    if not UNIVERSE_CACHE.exists():
        print(f"  Universe cache missing at {UNIVERSE_CACHE}")
        print("  Run `python scripts/update_data.py` first.")
        return 1

    print("  loading universe...", flush=True)
    universe = load_universe()
    print(f"  {len(universe):,} tickers")

    p = load_single_preset(args.config, tier=args.tier)
    print(f"\n  capital  : {p.initial_capital:,.0f} KRW")
    print(
        f"  filters  : Gap [{p.gap_min:.2f}, {p.gap_max:.2f}] | "
        f"Mom20 ≤ {p.mom20_max:.2f} | PrevVol < {p.prev_vol_ratio_max}x"
    )
    if p.min_prev_trading_value > 0:
        print(f"  liquidity: prev TV ≥ {p.min_prev_trading_value/1e8:.0f}억")
    print(f"  cost     : {p.cost_roundtrip*100:.2f}% RT")

    print("\n  running...", flush=True)
    result = run_preset_backtest(universe, p)

    selected = result["selected"]
    print(f"\n  signals : {len(result['events']):,}")
    print(f"  trades  : {len(selected):,}")

    eq = result["equity"]
    print("\n[performance]")
    report("full", eq, len(selected))
    is_eq = eq[eq.index < SPLIT]
    oos_eq = eq[eq.index >= SPLIT]
    is_t = selected[pd.to_datetime(selected["TradeDate"]) < SPLIT] if len(selected) else selected
    oos_t = selected[pd.to_datetime(selected["TradeDate"]) >= SPLIT] if len(selected) else selected
    if len(is_eq):
        report("IS", is_eq, len(is_t))
    if len(oos_eq):
        report("OOS", oos_eq, len(oos_t))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tag = args.tier
    if not eq.empty:
        eq.to_csv(RESULTS_DIR / f"equity_{tag}.csv", header=["capital_krw"], index_label="date")
    if not selected.empty:
        selected.to_csv(RESULTS_DIR / f"trades_{tag}.csv", index=False, encoding="utf-8-sig")
    print(f"\n  saved: results/equity_{tag}.csv, results/trades_{tag}.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
