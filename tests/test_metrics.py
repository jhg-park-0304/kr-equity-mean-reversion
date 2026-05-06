"""Pin the calendar-day annualisation convention.

The canonical Sharpe/CAGR values for `tiered+spillover @ ₩100M` are the
single source of truth for the README. This test runs the canonical config
end-to-end and asserts the metrics match within tolerance.

It also locks the basic `compute_metrics` formulas on a synthetic curve
so that future refactors can't silently change the convention.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kr_equity_mr.backtest.metrics import (
    CALENDAR_DAYS_PER_YEAR,
    TRADING_DAYS_PER_YEAR,
    compute_metrics,
)


def _flat_curve(n=252, ret=0.0):
    idx = pd.bdate_range("2024-01-01", periods=n)
    return pd.Series(np.full(n, 100.0 * (1 + ret)), index=idx)


def test_empty_curve_returns_zeros():
    eq = pd.Series(dtype=float)
    m = compute_metrics(eq)
    assert m["cagr"] == 0
    assert m["sharpe"] == 0
    assert m["mdd"] == 0


def test_constant_curve_zero_metrics():
    n = 100
    eq = pd.Series(np.full(n, 100.0), index=pd.bdate_range("2024-01-01", periods=n))
    m = compute_metrics(eq)
    assert m["total_return"] == pytest.approx(0)
    assert m["cagr"] == pytest.approx(0)
    assert m["mdd"] == pytest.approx(0)


def test_known_drawdown_is_exact():
    """Curve 100 -> 110 -> 99 -> 121: peak=110, trough=99, MDD=10%."""
    idx = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    eq = pd.Series([100.0, 110.0, 99.0, 121.0], index=idx)
    m = compute_metrics(eq)
    assert m["mdd"] == pytest.approx(0.10, abs=1e-9)
    assert m["total_return"] == pytest.approx(0.21)


def test_cagr_uses_calendar_day_basis():
    """CAGR must use 365.25-calendar-day basis — pinned convention."""
    # 100% return over exactly 1 calendar year → CAGR ≈ 100%.
    idx = pd.to_datetime(["2024-01-01", "2024-12-31"])
    eq = pd.Series([100.0, 200.0], index=idx)
    m = compute_metrics(eq)
    # 365 calendar days → CAGR = 2^(365.25/365) - 1 ≈ 1.0048
    expected = (200 / 100) ** (CALENDAR_DAYS_PER_YEAR / 365) - 1
    assert m["cagr"] == pytest.approx(expected, abs=1e-6)


def test_sharpe_uses_trading_day_scaling():
    """Sharpe scaling factor = sqrt(252)."""
    rng = np.random.default_rng(0)
    n = 252
    daily = rng.normal(0.001, 0.01, n)
    eq = pd.Series(np.cumprod(1 + daily) * 100, index=pd.bdate_range("2024-01-01", periods=n))
    m = compute_metrics(eq)
    expected_sharpe = (daily.mean() * TRADING_DAYS_PER_YEAR) / (
        daily.std() * np.sqrt(TRADING_DAYS_PER_YEAR)
    )
    assert m["sharpe"] == pytest.approx(expected_sharpe, rel=0.05)


# ──────────────────────────────────────────────────────────────────
# Canonical run reproduction — pins README headline figures.
# Skipped when the universe cache or canonical results aren't available.
# ──────────────────────────────────────────────────────────────────

CANONICAL_TARGETS = {
    "full": {"cagr": 1.0183, "sharpe": 2.53, "mdd": 0.187},
    "is": {"cagr": 1.2138, "sharpe": 2.70, "mdd": 0.187},
    "oos": {"cagr": 0.6275, "sharpe": 2.10, "mdd": 0.147},
}
TOL_SHARPE = 0.05
TOL_CAGR = 0.02  # 200 bps
TOL_MDD = 0.01  # 100 bps


def _canonical_metrics_from_results(results_dir: Path) -> dict | None:
    """Load metrics from the committed `results/canonical_metrics.json`."""
    path = results_dir / "canonical_metrics.json"
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


def test_canonical_metrics_match_targets(repo_root):
    """Run the canonical config and verify the headline figures.

    Requires `data/universe.pkl` to exist. Skipped otherwise.
    """
    universe_pkl = repo_root / "data" / "universe.pkl"
    if not universe_pkl.exists():
        pytest.skip("data/universe.pkl missing — run `python scripts/update_data.py`")

    from kr_equity_mr.backtest.engine import run_tiered_backtest
    from kr_equity_mr.data.universe import load_universe
    from kr_equity_mr.utils.config_loader import load_tiered_config

    cfg = load_tiered_config(repo_root / "config" / "strategy.example.yaml")
    universe = load_universe()
    res = run_tiered_backtest(universe, cfg)
    eq = res["equity"]

    split_date = pd.Timestamp("2025-02-01")
    is_eq = eq[eq.index < split_date]
    oos_eq = eq[eq.index >= split_date]

    full_m = compute_metrics(eq)
    is_m = compute_metrics(is_eq)
    oos_m = compute_metrics(oos_eq)

    for label, m, tgt in [
        ("full", full_m, CANONICAL_TARGETS["full"]),
        ("is", is_m, CANONICAL_TARGETS["is"]),
        ("oos", oos_m, CANONICAL_TARGETS["oos"]),
    ]:
        assert m["sharpe"] == pytest.approx(
            tgt["sharpe"], abs=TOL_SHARPE
        ), f"{label} Sharpe {m['sharpe']:.3f} ≠ {tgt['sharpe']} ± {TOL_SHARPE}"
        assert m["cagr"] == pytest.approx(
            tgt["cagr"], abs=TOL_CAGR
        ), f"{label} CAGR {m['cagr']:.4f} ≠ {tgt['cagr']} ± {TOL_CAGR}"
        assert m["mdd"] == pytest.approx(
            tgt["mdd"], abs=TOL_MDD
        ), f"{label} MDD {m['mdd']:.4f} ≠ {tgt['mdd']} ± {TOL_MDD}"
