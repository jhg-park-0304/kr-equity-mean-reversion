"""Test fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def synthetic_ohlcv() -> pd.DataFrame:
    """60 daily bars with deterministic features (no NaN after warmup)."""
    rng = np.random.default_rng(42)
    n = 60
    dates = pd.bdate_range("2024-01-02", periods=n)
    close = 1000 + np.cumsum(rng.normal(0, 5, n))
    open_ = close + rng.normal(0, 2, n)
    high = np.maximum(open_, close) + np.abs(rng.normal(0, 1, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 1, n))
    vol = rng.integers(10_000, 100_000, n)
    df = pd.DataFrame(
        {
            "Open": open_,
            "High": high,
            "Low": low,
            "Close": close,
            "Volume": vol,
        },
        index=dates,
    )
    df["TradingValue"] = df["Volume"] * df["Close"]
    df.index.name = "Date"
    return df


@pytest.fixture
def repo_root() -> Path:
    return ROOT
