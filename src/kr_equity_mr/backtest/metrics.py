"""
Performance metrics — CAGR / Sharpe / MDD / Calmar.

Annualisation convention (locked in by `tests/test_metrics.py`):
  * CAGR uses calendar-day denominator: ``(end/start) ** (365.25 / cal_days) - 1``.
  * Sharpe uses 252 trading days for daily-to-annual variance scaling.

This single convention replaces the two-mode `compute_metrics` in the legacy
codebase that produced 635% vs 581% on the same equity curve depending on
which flag the caller passed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252
CALENDAR_DAYS_PER_YEAR = 365.25


def compute_metrics(equity: pd.Series) -> dict:
    """
    Compute performance metrics from a daily equity curve.

    Parameters
    ----------
    equity : pd.Series
        DatetimeIndex; values = cash + holdings on each day.

    Returns
    -------
    dict with keys:
        total_return, cagr, sharpe, mdd, calmar, ann_vol,
        active_days, cal_days
    """
    if equity.empty or len(equity) < 2:
        return _empty()

    eq = equity.sort_index()
    daily_ret = eq.pct_change().dropna()

    total_return = eq.iloc[-1] / eq.iloc[0] - 1

    # CAGR — calendar-day basis (industry standard)
    cal_days = (eq.index[-1] - eq.index[0]).days
    if cal_days <= 0:
        cagr = 0.0
    else:
        cagr = (eq.iloc[-1] / eq.iloc[0]) ** (CALENDAR_DAYS_PER_YEAR / cal_days) - 1

    # Sharpe — daily mean & vol scaled by sqrt(252) and 252 respectively
    daily_std = daily_ret.std()
    ann_vol = daily_std * np.sqrt(TRADING_DAYS_PER_YEAR) if daily_std > 0 else 0.0
    sharpe = (daily_ret.mean() * TRADING_DAYS_PER_YEAR) / ann_vol if ann_vol > 0 else 0.0

    # MDD
    peak = eq.cummax()
    drawdown = (eq - peak) / peak
    mdd = abs(drawdown.min()) if len(drawdown) else 0.0

    # Calmar
    calmar = cagr / mdd if mdd > 0 else float("inf")

    return {
        "total_return": float(total_return),
        "cagr": float(cagr),
        "mdd": float(mdd),
        "sharpe": float(sharpe),
        "calmar": float(calmar),
        "ann_vol": float(ann_vol),
        "active_days": int(len(eq)),
        "cal_days": int(cal_days),
    }


# Backwards-compat aliases (legacy code paths used `ann_return` instead of `cagr`)
def _empty() -> dict:
    return {k: 0.0 for k in ("total_return", "cagr", "mdd", "sharpe", "calmar", "ann_vol")} | {
        "active_days": 0,
        "cal_days": 0,
    }


def print_metrics(label: str, m: dict, n_trades: int = 0):
    print(
        f"  {label:<14} | trades {n_trades:>5} | "
        f"total {m['total_return']*100:>+8.1f}%  "
        f"CAGR {m['cagr']*100:>+7.2f}%  "
        f"MDD {m['mdd']*100:>5.1f}%  "
        f"Sharpe {m['sharpe']:>.2f}  "
        f"Calmar {m['calmar']:>.2f}"
    )
