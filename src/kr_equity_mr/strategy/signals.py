"""
Signal generation.

`SignalGenerator` ABC lets the strategy be swapped without touching the
backtest engine or executor. `GapReboundSignalGen` is the canonical
implementation — gap-down rebound on KOSPI/KOSDAQ.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from kr_equity_mr.strategy.features import build_features_universe
from kr_equity_mr.strategy.params import StrategyParams


class SignalGenerator(ABC):
    """Strategy interface — same contract for backtest and live scan."""

    @abstractmethod
    def generate_events(self, universe: dict) -> pd.DataFrame:
        """Whole-period signal events: (Date, Ticker, features, Score, Return)."""

    @abstractmethod
    def scan(self, universe: dict, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
        """Top-N signals as of a single date (default: latest)."""


# ──────────────────────────────────────────────────────────────────
# Pure helpers — filter & score
# ──────────────────────────────────────────────────────────────────


def filter_mask(df: pd.DataFrame, p: StrategyParams, require_next_open: bool = True) -> pd.Series:
    """
    Boolean mask for entry conditions on a feature DataFrame.

    Rows flagged `_IsFallback=True` are exempt from the Mom20 filter.
    Rows flagged `_IsDelist=True` pass even if NextOpen is missing — the
    signal layer then forces Return=-1 for these (no survivorship bias).
    """
    m = (
        (df["Gap"] >= p.gap_min)
        & (df["Gap"] <= p.gap_max)
        & (df["PrevVolRatio20"] < p.prev_vol_ratio_max)
        & (df["Open"] > 0)
    )
    mom20_ok = df["Mom20"] <= p.mom20_max
    if "_IsFallback" in df.columns:
        mom20_ok = mom20_ok | df["_IsFallback"].astype(bool)
    m &= mom20_ok

    if require_next_open:
        next_open_ok = df["NextOpen"].notna() & (df["NextOpen"] > 0)
        if "_IsDelist" in df.columns:
            next_open_ok = next_open_ok | df["_IsDelist"].astype(bool)
        m &= next_open_ok
    if p.min_prev_trading_value > 0:
        m &= df["PrevTradingValue"] >= p.min_prev_trading_value
    if p.min_price > 0:
        m &= df["PrevClose"] >= p.min_price
    return m


def _neg_z(s: pd.Series) -> pd.Series:
    return -(s - s.mean()) / (s.std() + 1e-9)


def _pos_z(s: pd.Series) -> pd.Series:
    return (s - s.mean()) / (s.std() + 1e-9)


SCORE_VARIANTS = {
    "gap_mom": lambda e: _neg_z(e["Gap"]) + _neg_z(e["Mom20"]),
    "gap_mom_tv": lambda e: _neg_z(e["Gap"]) + _neg_z(e["Mom20"]) + _pos_z(e["PrevTradingValue"]),
    "gap_tv": lambda e: _neg_z(e["Gap"]) + _pos_z(e["PrevTradingValue"]),
    "gap_only": lambda e: _neg_z(e["Gap"]),
    "tv_only": lambda e: _pos_z(e["PrevTradingValue"]),
    "mom_only": lambda e: _neg_z(e["Mom20"]),
}


def composite_score(events: pd.DataFrame, variant: str = "gap_mom") -> pd.Series:
    """Daily cross-sectional score. Higher = stronger entry signal."""
    if variant not in SCORE_VARIANTS:
        raise ValueError(f"Unknown variant '{variant}'. Available: {list(SCORE_VARIANTS)}")
    return SCORE_VARIANTS[variant](events)


# ──────────────────────────────────────────────────────────────────
# GapReboundSignalGen — canonical strategy
# ──────────────────────────────────────────────────────────────────


class GapReboundSignalGen(SignalGenerator):
    """Gap-down rebound: long the open when prior-day momentum is weak."""

    def __init__(self, params: StrategyParams, score_variant: str = "gap_mom"):
        self.p = params
        self.score_variant = score_variant

    def _generate_raw(self, universe: dict, params: StrategyParams) -> pd.DataFrame:
        """Filter + Return + meta. Score and `_IsFallback` are added by caller.

        Delisted rows force Return=-1. Intraday-stop rewrites NextOpen and
        Return for triggered rows (close-out at the close instead of next open).
        """
        feats = build_features_universe(universe)
        frames = []
        for ticker, feat in feats.items():
            mask = filter_mask(feat, params, require_next_open=True)
            if not mask.any():
                continue
            sub = feat.loc[mask].copy()
            sub["Ticker"] = ticker
            if "Name" not in sub.columns:
                sub["Name"] = ticker
            if "Market" not in sub.columns:
                sub["Market"] = ""
            sub["Return"] = sub["NextOpen"] / sub["Open"] - 1 - params.cost_roundtrip
            is_delist = sub.get("_IsDelist", pd.Series(False, index=sub.index)).astype(bool)
            if params.intraday_stop > 0 and "Close" in sub.columns:
                triggered = (
                    (sub["Close"] <= sub["Open"] * (1 - params.intraday_stop))
                    & ~is_delist
                    & sub["Close"].notna()
                )
                if triggered.any():
                    sub.loc[triggered, "NextOpen"] = sub.loc[triggered, "Close"]
                    sub.loc[triggered, "Return"] = (
                        sub.loc[triggered, "Close"] / sub.loc[triggered, "Open"]
                        - 1
                        - params.cost_roundtrip
                    )
            if is_delist.any():
                sub.loc[is_delist, "Return"] = -1.0
                sub.loc[is_delist & sub["NextOpen"].isna(), "NextOpen"] = 0.0
            frames.append(sub.reset_index().rename(columns={"날짜": "Date"}))
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)

    def generate_events(self, universe: dict) -> pd.DataFrame:
        """
        All signal events across the full backtest window.

        Adds Score (cross-sectional, daily-rebased) and `_IsFallback` flags.
        If `fallback_enabled`, days with no strict-Mom20 signal use the loose
        signals as fallback.
        """
        if not self.p.fallback_enabled:
            events = self._generate_raw(universe, self.p)
            if events.empty:
                return events
            events["Score"] = composite_score(events, self.score_variant)
            events["_IsFallback"] = False
            return events

        from dataclasses import replace

        loose_p = replace(self.p, mom20_max=float("inf"))
        loose = self._generate_raw(universe, loose_p)
        if loose.empty:
            return loose
        loose["Score"] = composite_score(loose, self.score_variant)

        is_strict = loose["Mom20"] <= self.p.mom20_max
        strict_dates = set(loose.loc[is_strict, "Date"].dt.date.unique())
        is_strict_day_col = loose["Date"].dt.date.isin(strict_dates)

        keep = is_strict | (~is_strict_day_col)
        filtered = loose.loc[keep].copy()
        filtered["_IsFallback"] = filtered["Mom20"] > self.p.mom20_max
        return filtered.reset_index(drop=True)

    def scan(self, universe: dict, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
        """
        Top-N entry signals on `as_of` (default: latest data point).
        """
        strict_signals = self._scan_with(universe, as_of, self.p)
        if not strict_signals.empty or not self.p.fallback_enabled:
            if not strict_signals.empty:
                strict_signals["_IsFallback"] = False
            return strict_signals

        from dataclasses import replace

        loose_p = replace(self.p, mom20_max=float("inf"))
        loose_signals = self._scan_with(universe, as_of, loose_p)
        if not loose_signals.empty:
            loose_signals["_IsFallback"] = True
        return loose_signals

    def _scan_with(
        self, universe: dict, as_of: pd.Timestamp | None, params: StrategyParams
    ) -> pd.DataFrame:
        feats = build_features_universe(universe)
        if as_of is None:
            as_of = max(f.index.max() for f in feats.values())
        as_of = pd.Timestamp(as_of).normalize()

        rows = []
        for ticker, feat in feats.items():
            if as_of not in feat.index:
                continue
            today = feat.loc[as_of]
            if not (
                params.gap_min <= today["Gap"] <= params.gap_max
                and today["Mom20"] <= params.mom20_max
                and today["PrevVolRatio20"] < params.prev_vol_ratio_max
                and today["Open"] > 0
            ):
                continue
            if params.min_prev_trading_value > 0 and (
                pd.isna(today["PrevTradingValue"])
                or today["PrevTradingValue"] < params.min_prev_trading_value
            ):
                continue
            if params.min_price > 0 and (
                pd.isna(today["PrevClose"]) or today["PrevClose"] < params.min_price
            ):
                continue
            rows.append(
                {
                    "Date": as_of,
                    "Ticker": ticker,
                    "Name": (
                        feat.get("Name", ticker)
                        if isinstance(feat.get("Name"), str)
                        else today.get("Name", ticker)
                    ),
                    "Market": feat["Market"].iloc[-1] if "Market" in feat.columns else "",
                    "PrevClose": today["PrevClose"],
                    "Open": today["Open"],
                    "Gap": today["Gap"],
                    "Mom20": today["Mom20"],
                    "PrevVolRatio20": today["PrevVolRatio20"],
                    "PrevTradingValue": today["PrevTradingValue"],
                }
            )

        if not rows:
            return pd.DataFrame()
        out = pd.DataFrame(rows)
        out["Score"] = composite_score(out, self.score_variant)
        return (
            out.sort_values("Score", ascending=False)
            .head(params.max_positions)
            .reset_index(drop=True)
        )
