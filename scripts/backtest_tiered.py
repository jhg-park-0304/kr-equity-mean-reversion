"""
Tiered backtest CLI — three buckets + optional spillover.

Usage:
    python scripts/backtest_tiered.py --config config/strategy.example.yaml
    python scripts/backtest_tiered.py --config config/strategy.example.yaml --no-spillover
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dataclasses import replace  # noqa: E402

from kr_equity_mr.backtest.engine import run_tiered_backtest  # noqa: E402
from kr_equity_mr.backtest.metrics import compute_metrics  # noqa: E402
from kr_equity_mr.data.universe import load_universe  # noqa: E402
from kr_equity_mr.utils.config_loader import load_tiered_config  # noqa: E402
from kr_equity_mr.utils.paths import RESULTS_DIR, UNIVERSE_CACHE  # noqa: E402

SPLIT = pd.Timestamp("2025-02-01")


def report(label: str, eq: pd.Series, n_trades: int):
    if eq.empty or len(eq) < 2:
        print(f"  [{label}] no data")
        return
    m = compute_metrics(eq)
    print(
        f"  [{label}] trades {n_trades:>5} | "
        f"capital {eq.iloc[0]/1e6:>10,.1f}M -> {eq.iloc[-1]/1e6:>10,.1f}M | "
        f"total {m['total_return']*100:>+9.1f}% | "
        f"CAGR {m['cagr']*100:>+7.2f}% | "
        f"MDD {m['mdd']*100:>5.1f}% | "
        f"Sharpe {m['sharpe']:>.2f} | "
        f"Calmar {m['calmar']:>.2f}"
    )


def main():
    parser = argparse.ArgumentParser(description="Tiered + spillover backtest")
    parser.add_argument("--config", required=True, help="Path to strategy YAML")
    parser.add_argument(
        "--no-spillover",
        dest="spillover",
        action="store_false",
        help="Disable spillover (default: enabled per config)",
    )
    parser.add_argument(
        "--capital", type=float, default=None, help="Override initial_capital_krw from config"
    )
    parser.set_defaults(spillover=None)
    args = parser.parse_args()

    print("=" * 80)
    print(f"  Tiered backtest — config={args.config}")
    print("=" * 80)

    cfg = load_tiered_config(args.config)
    if args.spillover is not None:
        cfg = replace(cfg, spillover=args.spillover)
    if args.capital is not None:
        cfg = replace(cfg, initial_capital=float(args.capital))

    spill_tag = "spillover" if cfg.spillover else "no_spillover"
    print(f"  capital  : {cfg.initial_capital:,.0f} KRW [{spill_tag}]")
    print(
        f"  buckets  : "
        f"small ≤{cfg.bucket_caps['small']/1e8:.0f}억, "
        f"medium ≤{cfg.bucket_caps['medium']/1e8:.0f}억, "
        f"large > {(cfg.bucket_caps['small']+cfg.bucket_caps['medium'])/1e8:.0f}억"
    )
    print(f"  cost     : {cfg.cost_roundtrip*100:.2f}% RT")

    if not UNIVERSE_CACHE.exists():
        print(f"\n  Universe cache missing at {UNIVERSE_CACHE}")
        print("  Run `python scripts/update_data.py` first.")
        return 1

    print("\n  loading universe...", flush=True)
    universe = load_universe()
    print(f"  {len(universe):,} tickers")

    print("\n  running...", flush=True)
    result = run_tiered_backtest(universe, cfg)
    eq = result["equity"]
    trades = result["trades"]

    print("\n[trade stats]")
    print(f"  total trades: {len(trades):,}")
    if "Bucket" in trades.columns and len(trades):
        for bucket in ["small", "medium", "medium→small", "large", "large→small"]:
            sub = trades[trades["Bucket"] == bucket]
            if len(sub):
                wr = (sub["PnLKRW"] > 0).mean() * 100
                print(
                    f"  {bucket:>14}: {len(sub):>5} trades, "
                    f"wr {wr:>4.1f}%, "
                    f"avg {sub['ReturnPct'].mean()*100:>+5.2f}%/trade"
                )

    print("\n[performance]")
    report("full", eq, len(trades))
    is_eq = eq[eq.index < SPLIT]
    oos_eq = eq[eq.index >= SPLIT]
    is_t = trades[pd.to_datetime(trades["TradeDate"]) < SPLIT] if len(trades) else trades
    oos_t = trades[pd.to_datetime(trades["TradeDate"]) >= SPLIT] if len(trades) else trades
    if len(is_eq):
        report("IS  ", is_eq, len(is_t))
    if len(oos_eq):
        report("OOS ", oos_eq, len(oos_t))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tag = "tiered_spill" if cfg.spillover else "tiered"
    if not eq.empty:
        eq.to_csv(RESULTS_DIR / f"equity_{tag}.csv", header=["capital_krw"], index_label="date")
    if not trades.empty:
        trades.to_csv(RESULTS_DIR / f"trades_{tag}.csv", index=False, encoding="utf-8-sig")
    print(f"\n  saved: results/equity_{tag}.csv, results/trades_{tag}.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
