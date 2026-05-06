"""Look-ahead control — guards the most likely silent bug."""

from __future__ import annotations

import ast
import inspect

import numpy as np
import pandas as pd

from kr_equity_mr.strategy import features as feat_mod
from kr_equity_mr.strategy.features import build_features


def test_features_only_use_prior_data(synthetic_ohlcv):
    """For any row i, every feature value depends only on rows 0..i-1.

    Strategy: build features twice — once with full data, once with data
    truncated at row i. Compare row i's features. They must match.
    """
    df = synthetic_ohlcv
    full_feat = build_features(df)

    for i in range(25, len(df) - 1):
        truncated = df.iloc[: i + 1]
        partial_feat = build_features(truncated)

        full_row = full_feat.iloc[i]
        partial_row = partial_feat.iloc[i]

        # All features except NextOpen (which is the realised exit, not an input)
        # must be identical when computed from data up to and including row i.
        for col in [
            "Open",
            "Close",
            "PrevClose",
            "Gap",
            "PrevVolRatio20",
            "PrevTradingValue",
            "Mom20",
        ]:
            full_val = full_row[col]
            partial_val = partial_row[col]
            if pd.isna(full_val) and pd.isna(partial_val):
                continue
            assert np.isclose(full_val, partial_val, equal_nan=True), (
                f"Look-ahead detected at row {i}, column {col}: "
                f"full={full_val} vs partial={partial_val}"
            )


def test_only_nextopen_uses_forward_shift():
    """Static AST scan: every shift() call with a negative value must assign
    to a column named NextOpen. Any other forward shift is a leak."""
    source = inspect.getsource(feat_mod)
    tree = ast.parse(source)

    forward_shifts = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not (isinstance(node.func, ast.Attribute) and node.func.attr == "shift"):
            continue
        # Look for negative integer arg
        if not node.args:
            continue
        arg = node.args[0]
        is_negative = False
        if (
            isinstance(arg, ast.UnaryOp)
            and isinstance(arg.op, ast.USub)
            or isinstance(arg, ast.Constant)
            and isinstance(arg.value, (int, float))
            and arg.value < 0
        ):
            is_negative = True
        if is_negative:
            forward_shifts.append(node.lineno)

    # Find the lines that contain forward shifts
    lines = source.splitlines()
    for lineno in forward_shifts:
        line = lines[lineno - 1]
        assert "NextOpen" in line, (
            f"Forward shift at line {lineno} not assigned to NextOpen: {line!r}\n"
            "Forward shifts (negative shift values) leak future data; the only "
            "valid use in this strategy is computing the realised exit price."
        )


def test_nextopen_at_last_row_is_nan(synthetic_ohlcv):
    """The last row's NextOpen is NaN (no day after — confirms the shift
    didn't accidentally roll values around)."""
    df = synthetic_ohlcv
    feat = build_features(df)
    assert pd.isna(feat["NextOpen"].iloc[-1])


def test_first_rows_have_nan_for_lookback_features(synthetic_ohlcv):
    """PrevClose, Mom20, PrevVolRatio20 are NaN early — confirms the
    backward shifts are real shifts, not silently filled."""
    df = synthetic_ohlcv
    feat = build_features(df)
    assert pd.isna(feat["PrevClose"].iloc[0])
    # Mom20 needs Close[t-22], so first 22 rows are NaN
    assert pd.isna(feat["Mom20"].iloc[20])
    # PrevVolRatio20 needs vol.shift(1) and rolling(20).mean().shift(1)
    assert pd.isna(feat["PrevVolRatio20"].iloc[19])
