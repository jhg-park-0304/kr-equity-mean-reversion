"""Filter logic — boundary cases for `filter_mask`."""

from __future__ import annotations

import numpy as np
import pandas as pd

from kr_equity_mr.strategy.params import StrategyParams
from kr_equity_mr.strategy.signals import filter_mask


def _row(**kw):
    """Return a 1-row DataFrame from kwargs (defaults filled in)."""
    base = dict(
        Gap=-0.05,
        Mom20=-0.10,
        PrevVolRatio20=1.0,
        Open=1000,
        NextOpen=1010,
        PrevTradingValue=1e10,
        PrevClose=1000,
    )
    base.update(kw)
    return pd.DataFrame([base])


def _params(**kw):
    return (
        StrategyParams(**kw) if kw else StrategyParams(gap_min=-0.15, gap_max=-0.03, mom20_max=0.0)
    )


def test_gap_within_range_passes():
    df = pd.concat([_row(Gap=-0.10), _row(Gap=-0.05)], ignore_index=True)
    mask = filter_mask(df, _params())
    assert mask.all()


def test_gap_outside_range_fails():
    # Above max (too small a gap-down) and below min (too big)
    df = pd.concat([_row(Gap=-0.02), _row(Gap=-0.20)], ignore_index=True)
    mask = filter_mask(df, _params())
    assert not mask.any()


def test_gap_inclusive_bounds():
    """gap_min and gap_max are inclusive."""
    df = pd.concat([_row(Gap=-0.15), _row(Gap=-0.03)], ignore_index=True)
    mask = filter_mask(df, _params())
    assert mask.all()


def test_mom20_filter():
    df = pd.concat([_row(Mom20=-0.10), _row(Mom20=0.05)], ignore_index=True)
    mask = filter_mask(df, _params())  # mom20_max default = 0.0
    assert mask.iloc[0]
    assert not mask.iloc[1]


def test_min_price_filter():
    p = StrategyParams(gap_min=-0.15, gap_max=-0.03, mom20_max=0.0, min_price=500)
    df = pd.concat(
        [_row(PrevClose=400), _row(PrevClose=500), _row(PrevClose=600)], ignore_index=True
    )
    mask = filter_mask(df, p)
    assert not mask.iloc[0]
    assert mask.iloc[1]  # boundary inclusive
    assert mask.iloc[2]


def test_min_prev_trading_value_filter():
    p = StrategyParams(gap_min=-0.15, gap_max=-0.03, mom20_max=0.0, min_prev_trading_value=3e10)
    df = pd.concat([_row(PrevTradingValue=2e10), _row(PrevTradingValue=4e10)], ignore_index=True)
    mask = filter_mask(df, p)
    assert not mask.iloc[0]
    assert mask.iloc[1]


def test_delist_passes_with_nan_nextopen():
    """Delisted rows pass even though NextOpen is NaN — they will get
    Return=-1 in the signal layer, which is the survivorship-bias fix."""
    p = _params()
    df = _row(NextOpen=np.nan)
    df["_IsDelist"] = True
    mask = filter_mask(df, p, require_next_open=True)
    assert mask.iloc[0]


def test_non_delist_with_nan_nextopen_fails():
    p = _params()
    df = _row(NextOpen=np.nan)
    df["_IsDelist"] = False
    mask = filter_mask(df, p, require_next_open=True)
    assert not mask.iloc[0]


def test_fallback_exempts_mom20():
    p = _params()
    # Mom20 = +0.05 would normally fail the mom20_max=0 filter
    df = _row(Mom20=0.05)
    df["_IsFallback"] = True
    mask = filter_mask(df, p)
    assert mask.iloc[0]
