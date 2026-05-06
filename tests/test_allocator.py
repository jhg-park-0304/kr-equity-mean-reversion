"""Allocator invariants — sizing, bucket caps, spillover."""

from __future__ import annotations

import pandas as pd

from kr_equity_mr.strategy.allocator import (
    bucket_allocation,
    size_positions,
)


def _signals(n=5):
    return pd.DataFrame(
        [
            {
                "Ticker": f"T{i:03d}",
                "Name": f"Name{i}",
                "Market": "KOSPI",
                "Open": 1000.0,
                "NextOpen": 1010.0,
                "Return": 0.01,
                "Score": float(n - i),  # T000 highest score
                "Gap": -0.05,
                "Mom20": -0.10,
                "PrevTradingValue": 1e10,
            }
            for i in range(n)
        ]
    )


def test_bucket_allocation_below_small_cap():
    bc = {"small": 1e8, "medium": 5e8}
    a = bucket_allocation(5e7, bc)
    assert a == {"small": 5e7, "medium": 0, "large": 0}


def test_bucket_allocation_at_small_cap():
    bc = {"small": 1e8, "medium": 5e8}
    a = bucket_allocation(1e8, bc)
    assert a == {"small": 1e8, "medium": 0, "large": 0}


def test_bucket_allocation_within_medium():
    bc = {"small": 1e8, "medium": 5e8}
    a = bucket_allocation(3e8, bc)
    assert a == {"small": 1e8, "medium": 2e8, "large": 0}


def test_bucket_allocation_above_total_caps():
    bc = {"small": 1e8, "medium": 5e8}
    a = bucket_allocation(1e9, bc)
    assert a == {"small": 1e8, "medium": 5e8, "large": 4e8}


def test_size_positions_equal_weight_under_cap():
    """5 signals at 1/N=20% each, well under the 50% cap."""
    sig = _signals(5)
    intents, cost = size_positions(sig, bucket_capital=1e8, max_weight=0.5, bucket="test")
    assert len(intents) == 5
    # Each should buy int(1e8 * 0.2 / 1000) = 20,000 shares
    for it in intents:
        assert it.shares == 20_000
    assert cost == 5 * 20_000 * 1000


def test_size_positions_max_weight_cap_kicks_in():
    """1 signal but capital × 1.0 > capital × 0.5 cap → use cap."""
    sig = _signals(1)
    intents, _ = size_positions(sig, bucket_capital=1e8, max_weight=0.5, bucket="test")
    assert len(intents) == 1
    # Budget = 1e8 * min(1/1, 0.5) = 5e7 → 5e7 / 1000 = 50,000 shares
    assert intents[0].shares == 50_000


def test_size_positions_zero_capital_returns_empty():
    sig = _signals(5)
    intents, cost = size_positions(sig, bucket_capital=0, max_weight=0.5, bucket="test")
    assert intents == []
    assert cost == 0


def test_size_positions_integer_shares_only():
    """Budget that doesn't divide evenly → still integer shares, lower bound."""
    sig = _signals(3)
    # Budget per = 1234 / 3 = 411.33 → at price 100 → 4 shares (411 // 100)
    sig["Open"] = 100.0
    intents, _ = size_positions(sig, bucket_capital=1234, max_weight=0.5, bucket="test")
    # Each tier weight = min(1/3, 0.5) = 0.333... → budget = 411.33
    # int(411.33 / 100) = 4
    for it in intents:
        assert it.shares == 4
        assert isinstance(it.shares, int)


def test_size_positions_skips_zero_share_signals():
    """Price too high to afford 1 share → signal skipped silently."""
    sig = _signals(2)
    sig.loc[0, "Open"] = 1e9  # 1B per share — unaffordable
    sig.loc[1, "Open"] = 100  # affordable
    intents, _ = size_positions(sig, bucket_capital=1e6, max_weight=0.5, bucket="test")
    assert len(intents) == 1
    assert intents[0].ticker == "T001"


def test_size_positions_carries_metadata():
    sig = _signals(2)
    intents, _ = size_positions(sig, bucket_capital=1e8, max_weight=0.5, bucket="small")
    assert all(it.bucket == "small" for it in intents)
    assert intents[0].ticker == "T000"
    assert intents[0].buy_price == 1000.0
    assert intents[0].expected_sell_price == 1010.0
    assert intents[0].expected_return == 0.01
