"""
Backtest engine — orchestrates SignalGenerator + Allocator + Executor.

Three entry points:
  * `run_preset_backtest` — single-tier backtest
  * `run_tiered_backtest` — three-bucket backtest with optional spillover
  * `scan_latest`         — top-N signals for a single date (live use)
"""

from __future__ import annotations

import pandas as pd

from kr_equity_mr.execution.abc import TradeRecord
from kr_equity_mr.execution.backtest import BacktestExecutor
from kr_equity_mr.strategy.allocator import (
    allocate_single_preset,
    allocate_tiered,
)
from kr_equity_mr.strategy.params import StrategyParams, TieredConfig
from kr_equity_mr.strategy.signals import GapReboundSignalGen


def _to_equity_series(records: list[tuple[pd.Timestamp, float]]) -> pd.Series:
    if not records:
        return pd.Series(dtype=float)
    return pd.Series(
        [c for _, c in records],
        index=[d for d, _ in records],
    ).sort_index()


def _trades_to_df(trades: list[TradeRecord]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "TradeDate": t.trade_date,
                "Ticker": t.ticker,
                "Name": t.name,
                "Market": t.market,
                "Bucket": t.bucket,
                "Score": t.score,
                "Gap": t.gap,
                "Mom20": t.mom20,
                "Open": t.open_price,
                "NextOpen": t.next_open,
                "Shares": t.shares,
                "CostKRW": t.cost_krw,
                "PnLKRW": t.pnl_krw,
                "ReturnPct": t.return_pct,
            }
            for t in trades
        ]
    )


def _iter_days(events: pd.DataFrame):
    events = events.copy()
    events["_DateDate"] = events["Date"].dt.date
    dates = sorted(events["_DateDate"].unique())
    grouped = dict(list(events.groupby("_DateDate")))
    for d in dates:
        yield d, grouped[d]


# ──────────────────────────────────────────────────────────────────
# Single-preset backtest
# ──────────────────────────────────────────────────────────────────


def run_preset_backtest(universe: dict, params: StrategyParams) -> dict:
    """Single-tier full-period backtest."""
    gen = GapReboundSignalGen(params, score_variant=params.score_variant)
    events = gen.generate_events(universe)
    executor = BacktestExecutor(params.initial_capital)

    equity_records: list[tuple[pd.Timestamp, float]] = []
    skipped: list[dict] = []

    if events.empty:
        return {
            "events": events,
            "equity": _to_equity_series(equity_records),
            "selected": pd.DataFrame(),
            "all_trades": pd.DataFrame(),
        }

    for date, day_events in _iter_days(events):
        intents = allocate_single_preset(day_events, executor.cash, params)
        top_n = day_events[
            (day_events["Gap"] >= params.gap_min)
            & (day_events["Gap"] <= params.gap_max)
            & (day_events["Mom20"] <= params.mom20_max)
            & (day_events["PrevVolRatio20"] < params.prev_vol_ratio_max)
        ].nlargest(params.max_positions, "Score")
        intent_tickers = {i.ticker for i in intents}
        for _, row in top_n.iterrows():
            if row["Ticker"] not in intent_tickers:
                skipped.append(
                    {
                        "TradeDate": date,
                        "Ticker": row["Ticker"],
                        "Name": row.get("Name", ""),
                        "Market": row.get("Market", ""),
                        "Score": row["Score"],
                        "Gap": row["Gap"],
                        "Mom20": row["Mom20"],
                        "Open": row["Open"],
                        "NextOpen": row["NextOpen"],
                        "Shares": 0,
                        "CostKRW": 0,
                        "PnLKRW": 0,
                        "ReturnPct": 0,
                        "Weight": min(1.0 / len(top_n), params.max_position_weight),
                        "Skipped": True,
                    }
                )

        for intent in intents:
            executor.execute_round_trip(intent, str(date))

        equity_records.append((pd.Timestamp(date), executor.cash))

    trades_df = _trades_to_df(executor.trades)
    if not trades_df.empty:
        weights = trades_df.groupby("TradeDate")["Ticker"].transform("count")
        trades_df["Weight"] = (1.0 / weights).clip(upper=params.max_position_weight)
        trades_df["Skipped"] = False
        trades_df = trades_df.drop(columns=["Bucket"])

    skipped_df = pd.DataFrame(skipped) if skipped else pd.DataFrame()
    all_trades = (
        pd.concat([trades_df, skipped_df], ignore_index=True) if not skipped_df.empty else trades_df
    )

    selected = trades_df[~trades_df["Skipped"]] if "Skipped" in trades_df.columns else trades_df

    return {
        "events": events,
        "equity": _to_equity_series(equity_records),
        "selected": selected,
        "all_trades": all_trades,
    }


# ──────────────────────────────────────────────────────────────────
# Tiered backtest
# ──────────────────────────────────────────────────────────────────


def run_tiered_backtest(universe: dict, config: TieredConfig) -> dict:
    """Three-bucket backtest with optional spillover."""
    # Loose params for whole-universe event extraction; per-tier filtering
    # happens inside `allocate_tiered`.
    loose = StrategyParams(
        gap_min=-0.29,
        gap_max=-0.01,
        mom20_max=float("inf"),
        prev_vol_ratio_max=float("inf"),
        min_prev_trading_value=0,
        cost_roundtrip=config.cost_roundtrip,
        score_variant=config.score_variant,
    )
    gen = GapReboundSignalGen(loose, score_variant=config.score_variant)
    events = gen.generate_events(universe)
    executor = BacktestExecutor(config.initial_capital)
    equity_records: list[tuple[pd.Timestamp, float]] = []

    if events.empty:
        return {
            "events": events,
            "equity": _to_equity_series(equity_records),
            "trades": pd.DataFrame(),
        }

    for date, day_events in _iter_days(events):
        intents = allocate_tiered(day_events, executor.cash, config)
        for intent in intents:
            executor.execute_round_trip(intent, str(date))
        equity_records.append((pd.Timestamp(date), executor.cash))

    trades_df = _trades_to_df(executor.trades)
    return {
        "events": events,
        "equity": _to_equity_series(equity_records),
        "trades": trades_df,
    }


# ──────────────────────────────────────────────────────────────────
# Live scan
# ──────────────────────────────────────────────────────────────────


def scan_latest(
    universe: dict, params: StrategyParams, as_of: pd.Timestamp | None = None
) -> pd.DataFrame:
    """Top-N entry signals for `as_of` (default: latest universe date)."""
    gen = GapReboundSignalGen(params, score_variant=params.score_variant)
    return gen.scan(universe, as_of=as_of)
