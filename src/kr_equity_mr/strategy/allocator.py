"""
Capital allocation.

Sizes positions and routes capital across small/medium/large buckets with
optional spillover. Pure functions — no side effects.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from kr_equity_mr.strategy.params import StrategyParams, TieredConfig
from kr_equity_mr.strategy.signals import filter_mask


@dataclass(frozen=True)
class OrderIntent:
    """A buy intent — hands off to the Executor."""

    ticker: str
    name: str
    market: str
    shares: int
    buy_price: float
    expected_sell_price: float
    expected_return: float
    score: float
    bucket: str
    gap: float
    mom20: float


def size_positions(
    signals: pd.DataFrame,
    bucket_capital: float,
    max_weight: float,
    bucket: str,
    max_pct_of_tv: float = 0.0,
) -> tuple[list[OrderIntent], float]:
    """
    Convert a daily signal frame into OrderIntents.

    Two sizing modes:
      * Equal-weight (max_pct_of_tv == 0): per-ticker = capital * min(1/N, max_weight).
      * Liquidity-first (max_pct_of_tv > 0): per-ticker = min(TV * max_pct_of_tv,
        capital * max_weight, remaining cash); used for low-liquidity markets.
    """
    if signals.empty or bucket_capital <= 0:
        return [], 0.0

    if max_pct_of_tv > 0:
        return _size_liquidity_first(signals, bucket_capital, max_weight, bucket, max_pct_of_tv)
    return _size_equal_weight(signals, bucket_capital, max_weight, bucket)


def _size_equal_weight(signals, bucket_capital, max_weight, bucket):
    n = len(signals)
    weight = min(1.0 / n, max_weight)
    budget_per = bucket_capital * weight

    intents = []
    cost_total = 0.0
    for _, row in signals.iterrows():
        open_px = float(row["Open"])
        if open_px <= 0:
            continue
        shares = int(budget_per // open_px)
        if shares == 0:
            continue
        cost = shares * open_px
        cost_total += cost
        intents.append(_mk_intent(row, open_px, shares, bucket))
    return intents, cost_total


def _size_liquidity_first(signals, bucket_capital, max_weight, bucket, max_pct_of_tv):
    signals_sorted = signals.sort_values("Score", ascending=False)
    weight_cap = bucket_capital * max_weight

    intents = []
    cost_total = 0.0
    remaining = bucket_capital

    for _, row in signals_sorted.iterrows():
        if remaining <= 0:
            break
        open_px = float(row["Open"])
        if open_px <= 0:
            continue
        tv = float(row.get("PrevTradingValue", 0) or 0)
        tv_budget = tv * max_pct_of_tv
        budget = min(tv_budget, weight_cap, remaining)
        if budget <= 0:
            continue
        shares = int(budget // open_px)
        if shares == 0:
            continue
        cost = shares * open_px
        cost_total += cost
        remaining -= cost
        intents.append(_mk_intent(row, open_px, shares, bucket))

    return intents, cost_total


def _mk_intent(row, open_px, shares, bucket):
    return OrderIntent(
        ticker=row["Ticker"],
        name=row.get("Name", row["Ticker"]),
        market=row.get("Market", ""),
        shares=shares,
        buy_price=open_px,
        expected_sell_price=float(row["NextOpen"]),
        expected_return=float(row["Return"]),
        score=float(row["Score"]),
        bucket=bucket,
        gap=float(row["Gap"]),
        mom20=float(row["Mom20"]),
    )


def bucket_allocation(capital: float, bucket_caps: dict[str, float]) -> dict[str, float]:
    """
    Split capital across {small, medium, large} buckets.

    bucket_caps['small']  — first cap (e.g., ₩100M)
    bucket_caps['medium'] — second cap relative to (capital - small_cap)
                            (e.g., ₩500M)
    Anything above (small_cap + medium_cap) goes to `large`.
    """
    small_cap = bucket_caps["small"]
    medium_cap = bucket_caps["medium"]
    small = min(capital, small_cap)
    medium = min(max(capital - small_cap, 0), medium_cap)
    large = max(capital - small_cap - medium_cap, 0)
    return {"small": small, "medium": medium, "large": large}


def allocate_single_preset(
    day_events: pd.DataFrame, capital: float, preset: StrategyParams
) -> list[OrderIntent]:
    """One-tier daily allocation (used by run_preset_backtest)."""
    filtered = day_events[filter_mask(day_events, preset)]
    if filtered.empty:
        return []
    top = filtered.nlargest(preset.max_positions, "Score")
    intents, _ = size_positions(
        top, capital, preset.max_position_weight, bucket="main", max_pct_of_tv=preset.max_pct_of_tv
    )
    return intents


def allocate_tiered(
    day_events: pd.DataFrame, capital: float, config: TieredConfig
) -> list[OrderIntent]:
    """
    Three-bucket allocation with optional spillover.

    Buckets are filtered with their own params; ticker selection is exclusive
    (a ticker picked by `small` is not eligible for `medium` or `large` on the
    same day). With spillover, leftover capital from medium/large that couldn't
    be deployed is routed back to small at rank 6+.
    """
    alloc = bucket_allocation(capital, config.bucket_caps)
    small_p = config.small
    medium_p = config.medium
    large_p = config.large

    taken: set[str] = set()
    all_intents: list[OrderIntent] = []

    # Tier 1: small
    small_df = (
        day_events[filter_mask(day_events, small_p)] if alloc["small"] > 0 else pd.DataFrame()
    )
    if alloc["small"] > 0 and not small_df.empty:
        top = small_df.nlargest(small_p.max_positions, "Score")
        intents, _ = size_positions(top, alloc["small"], small_p.max_position_weight, "small")
        all_intents.extend(intents)
        taken.update(top["Ticker"])

    # Tier 2: medium (+ optional spillover)
    if alloc["medium"] > 0:
        med_df = day_events[filter_mask(day_events, medium_p)]
        med_df = med_df[~med_df["Ticker"].isin(taken)]
        top = med_df.nlargest(medium_p.max_positions, "Score")
        intents, cost = size_positions(top, alloc["medium"], medium_p.max_position_weight, "medium")
        all_intents.extend(intents)
        taken.update(top["Ticker"])

        leftover = alloc["medium"] - cost
        if config.spillover and leftover > 0 and not small_df.empty:
            spill_df = small_df[~small_df["Ticker"].isin(taken)].nlargest(
                small_p.max_positions, "Score"
            )
            spill_intents, _ = size_positions(
                spill_df, leftover, small_p.max_position_weight, "medium→small"
            )
            all_intents.extend(spill_intents)
            taken.update(spill_df["Ticker"])

    # Tier 3: large (+ optional spillover)
    if alloc["large"] > 0:
        lg_df = day_events[filter_mask(day_events, large_p)]
        lg_df = lg_df[~lg_df["Ticker"].isin(taken)]
        top = lg_df.nlargest(large_p.max_positions, "Score")
        intents, cost = size_positions(top, alloc["large"], large_p.max_position_weight, "large")
        all_intents.extend(intents)
        taken.update(top["Ticker"])

        leftover = alloc["large"] - cost
        if config.spillover and leftover > 0 and not small_df.empty:
            spill_df = small_df[~small_df["Ticker"].isin(taken)].nlargest(
                small_p.max_positions, "Score"
            )
            spill_intents, _ = size_positions(
                spill_df, leftover, small_p.max_position_weight, "large→small"
            )
            all_intents.extend(spill_intents)
            taken.update(spill_df["Ticker"])

    return all_intents
