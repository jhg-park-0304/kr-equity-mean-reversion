"""
Generate canonical README artifacts under results/.

Produces:
  results/canonical_metrics.json   — full/IS/OOS metric table
  results/canonical_equity.csv     — daily portfolio value (₩, normalised separately for plot)
  results/canonical_trades.csv     — sanitised trade log (no absolute KRW)
  results/equity_curve.png         — hero image (English labels, ≥150 DPI, 1200×600)
  results/drawdown.png             — companion drawdown chart

Reads from `data/universe.pkl` and `config/strategy.example.yaml`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kr_equity_mr.backtest.engine import run_tiered_backtest  # noqa: E402
from kr_equity_mr.backtest.metrics import compute_metrics  # noqa: E402
from kr_equity_mr.data.universe import load_universe  # noqa: E402
from kr_equity_mr.utils.config_loader import load_tiered_config  # noqa: E402

SPLIT = pd.Timestamp("2025-02-03")  # first OOS bar in canonical run
RESULTS = ROOT / "results"

# Style
plt.rcParams.update(
    {
        "font.size": 14,
        "axes.titlesize": 16,
        "axes.labelsize": 14,
        "xtick.labelsize": 12,
        "ytick.labelsize": 12,
        "legend.fontsize": 12,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.dpi": 150,
    }
)


def trade_stats(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return dict(n=0, win_rate=0.0, avg_ret=0.0, profit_factor=0.0)
    n = len(trades)
    wins = trades["ReturnPct"] > 0
    win_rate = float(wins.mean())
    avg_ret = float(trades["ReturnPct"].mean())
    gp = trades.loc[wins, "PnLKRW"].sum()
    gl = -trades.loc[~wins, "PnLKRW"].sum()
    pf = float(gp / gl) if gl > 0 else float("inf")
    return dict(n=n, win_rate=win_rate, avg_ret=avg_ret, profit_factor=pf)


def metrics_block(equity: pd.Series, trades: pd.DataFrame) -> dict:
    m = compute_metrics(equity)
    t = trade_stats(trades)
    return {
        "cagr": m["cagr"],
        "sharpe": m["sharpe"],
        "mdd": m["mdd"],
        "calmar": m["calmar"],
        "total_return": m["total_return"],
        "ann_vol": m["ann_vol"],
        "active_days": m["active_days"],
        "cal_days": m["cal_days"],
        "n_trades": t["n"],
        "win_rate": t["win_rate"],
        "avg_return_per_trade": t["avg_ret"],
        "profit_factor": t["profit_factor"],
        "start_date": str(equity.index[0].date()) if len(equity) else None,
        "end_date": str(equity.index[-1].date()) if len(equity) else None,
        "start_equity_krw": float(equity.iloc[0]) if len(equity) else 0,
        "end_equity_krw": float(equity.iloc[-1]) if len(equity) else 0,
    }


def render_equity_chart(equity: pd.Series, metrics: dict, path: Path):
    norm = equity / equity.iloc[0]
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(
        norm.index, norm.values, lw=1.6, color="#1f4e8e", label="Portfolio value (normalised, log)"
    )
    ax.axvline(
        SPLIT,
        ls="--",
        lw=1.5,
        color="#d62728",
        alpha=0.85,
        label=f"IS / OOS split ({SPLIT.date()})",
    )
    # Lightly shade OOS region
    end_dt = norm.index[-1]
    ax.axvspan(SPLIT, end_dt, color="#ffd966", alpha=0.18, label="Out-of-sample window")
    ax.set_yscale("log")
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative return (× starting capital, log)")
    ax.set_title(
        "KR Equity Overnight Mean-Reversion — Equity Curve " "(Feb 2022 – Apr 2026)",
        pad=12,
    )
    annotation = (
        f"Full Sharpe {metrics['full']['sharpe']:.2f}  |  "
        f"IS {metrics['is']['sharpe']:.2f}  |  "
        f"OOS {metrics['oos']['sharpe']:.2f}\n"
        f"Full CAGR {metrics['full']['cagr']*100:+.1f}%  |  "
        f"OOS CAGR {metrics['oos']['cagr']*100:+.1f}%  |  "
        f"MDD {metrics['full']['mdd']*100:.1f}%"
    )
    ax.text(
        0.012,
        0.97,
        annotation,
        transform=ax.transAxes,
        va="top",
        ha="left",
        fontsize=12,
        family="monospace",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#888", alpha=0.92),
    )
    ax.legend(loc="lower right", framealpha=0.9)
    ax.grid(True, which="both", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def render_drawdown_chart(equity: pd.Series, path: Path):
    peak = equity.cummax()
    dd = (equity - peak) / peak * 100
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.fill_between(dd.index, dd.values, 0, color="#c0392b", alpha=0.55, label="Drawdown")
    ax.axvline(
        SPLIT,
        ls="--",
        lw=1.5,
        color="#1f4e8e",
        alpha=0.85,
        label=f"IS / OOS split ({SPLIT.date()})",
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown (%)")
    ax.set_title("Drawdown — Tiered + Spillover @ ₩100M (Feb 2022 – Apr 2026)", pad=12)
    ax.set_ylim(min(dd.min() * 1.1, -25), 1)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower right", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def sanitise_trades(trades: pd.DataFrame, universe_end: pd.Timestamp) -> pd.DataFrame:
    """
    Public-facing trade log. Drops every absolute-KRW column and any
    field that could correspond to a live account.

    Kept columns:
      trade_id, ticker, market, bucket, entry_date, exit_date, holding_days,
      entry_price, exit_price, return_pct, gap_pct, mom20_pct, score

    `holding_days` is 0 for intraday-stop exits (same-day close) and 1 for
    next-day-open exits. We detect intraday-stop trades by comparing the
    exit price to the entry price: a sufficiently negative gap to be
    consistent with an `intraday_stop = 0.02` threshold means the stop fired.

    Rows whose labelled exit_date falls beyond the universe's last bar are
    dropped — these would correspond to entries on the very last data point
    where the round trip didn't actually complete in the available data.
    """
    if trades.empty:
        return trades.copy()

    df = trades.copy().reset_index(drop=True)

    # Backtest-only sanity guard
    assert "CostKRW" in df.columns, "Expected backtest schema with CostKRW"
    assert "PnLKRW" in df.columns, "Expected backtest schema with PnLKRW"

    entry_dt = pd.to_datetime(df["TradeDate"])

    # Intraday-stop detection: NextOpen was rewritten to Close when the stop
    # fired, so exit_price ≤ entry_price * (1 - intraday_stop_threshold).
    # Use a conservative 1.5% threshold (production stop is 2%; small margin
    # avoids false positives from small-loss next-open exits).
    stop_threshold = 0.015
    intraday_stop_fired = df["NextOpen"] <= df["Open"] * (1 - stop_threshold)
    holding_days = (~intraday_stop_fired).astype(int)
    exit_dt = entry_dt + pd.to_timedelta(holding_days, unit="D")
    # Bump non-stop exits to next business day if landed on weekend
    weekend_mask = (~intraday_stop_fired) & (exit_dt.dt.dayofweek >= 5)
    exit_dt = exit_dt.where(~weekend_mask, entry_dt + pd.tseries.offsets.BDay(1))

    out = pd.DataFrame(
        {
            "trade_id": range(1, len(df) + 1),
            "ticker": df["Ticker"].astype(str).str.zfill(6),
            "market": df["Market"],
            "bucket": df["Bucket"],
            "entry_date": entry_dt.dt.date,
            "exit_date": exit_dt.dt.date,
            "holding_days": holding_days.values,
            "entry_price": df["Open"].round(2),
            "exit_price": df["NextOpen"].round(2),
            "return_pct": (df["ReturnPct"] * 100).round(4),
            "gap_pct": (df["Gap"] * 100).round(4),
            "mom20_pct": (df["Mom20"] * 100).round(4),
            "score": df["Score"].round(4),
        }
    )

    # Drop rows whose exit lands beyond available data
    out = out[pd.to_datetime(out["exit_date"]) <= universe_end].copy()
    out["trade_id"] = range(1, len(out) + 1)  # renumber after filtering
    return out


def main():
    print("Loading universe…", flush=True)
    universe = load_universe()
    print(f"  {len(universe):,} tickers")

    cfg = load_tiered_config(ROOT / "config" / "strategy.example.yaml")

    print("Running canonical backtest…", flush=True)
    res = run_tiered_backtest(universe, cfg)
    eq = res["equity"]
    trades = res["trades"]
    print(f"  {len(trades):,} trades; equity {eq.iloc[0]/1e6:,.1f}M -> " f"{eq.iloc[-1]/1e6:,.1f}M")

    is_eq = eq[eq.index < SPLIT]
    oos_eq = eq[eq.index >= SPLIT]
    is_t = trades[pd.to_datetime(trades["TradeDate"]) < SPLIT]
    oos_t = trades[pd.to_datetime(trades["TradeDate"]) >= SPLIT]

    metrics = {
        "config": str((ROOT / "config" / "strategy.example.yaml").name),
        "split_date": str(SPLIT.date()),
        "full": metrics_block(eq, trades),
        "is": metrics_block(is_eq, is_t),
        "oos": metrics_block(oos_eq, oos_t),
    }

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "canonical_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2, default=str)

    eq.to_csv(RESULTS / "canonical_equity.csv", header=["capital_krw"], index_label="date")

    universe_end = max(df.index.max() for df in universe.values())
    san = sanitise_trades(trades, universe_end=universe_end)
    san.to_csv(RESULTS / "canonical_trades.csv", index=False)
    print(
        f"  trades sanitised: {len(san):,} rows "
        f"({len(trades) - len(san)} dropped, exit beyond data); "
        f"columns = {list(san.columns)}"
    )

    print("Rendering charts…")
    render_equity_chart(eq, metrics, RESULTS / "equity_curve.png")
    render_drawdown_chart(eq, RESULTS / "drawdown.png")

    print("\nWrote:")
    for p in [
        "canonical_metrics.json",
        "canonical_equity.csv",
        "canonical_trades.csv",
        "equity_curve.png",
        "drawdown.png",
    ]:
        size = (RESULTS / p).stat().st_size
        print(f"  results/{p:<28} ({size/1024:.1f} KB)")

    print("\nHeadline metrics:")
    for label in ["full", "is", "oos"]:
        m = metrics[label]
        print(
            f"  {label:<5}: CAGR {m['cagr']*100:+7.2f}%  "
            f"Sharpe {m['sharpe']:.2f}  "
            f"MDD {m['mdd']*100:5.1f}%  "
            f"trades {m['n_trades']:>5}  "
            f"WR {m['win_rate']*100:.1f}%  "
            f"PF {m['profit_factor']:.2f}"
        )


if __name__ == "__main__":
    main()
