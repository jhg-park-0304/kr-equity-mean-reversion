"""Strategy parameters — `StrategyParams` dataclass + `TieredConfig`.

Loaded from YAML via :func:`kr_equity_mr.utils.config_loader.load_strategy`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StrategyParams:
    """
    Per-tier strategy parameters for the gap-down mean-reversion strategy.

    Entry: same-day open (gap-down filtered).
    Exit:  next-day open  (default), OR end-of-day close if `intraday_stop` triggers.
    Score: see `score_variant` (default: -z(Gap) + -z(Mom20)).
    """

    # Entry filters
    gap_min: float = -0.15
    gap_max: float = -0.03
    mom20_max: float = 0.00
    prev_vol_ratio_max: float = 2.0
    min_prev_trading_value: float = 0.0
    min_price: float = 0.0

    # End-of-day stop. If > 0, positions where Close <= Open*(1-intraday_stop)
    # are exited at the close instead of next-day open.
    intraday_stop: float = 0.0

    # Portfolio
    max_positions: int = 5
    max_position_weight: float = 0.5
    initial_capital: float = 10_000_000.0

    # Liquidity-aware sizing (JP). 0 disables (KR default).
    max_pct_of_tv: float = 0.0

    # Variant A: empty-day fallback (drop Mom20 filter on signal-empty days).
    fallback_enabled: bool = False

    # Scoring
    score_col: str = "Score"
    score_ascending: bool = False
    score_variant: str = "gap_mom"

    # Cost
    cost_roundtrip: float = 0.0035


@dataclass(frozen=True)
class TieredConfig:
    """
    Top-level configuration for a tiered backtest.

    Holds per-tier parameters + bucket allocation rules + spillover policy.
    """

    tiers: dict[str, StrategyParams]
    initial_capital: float
    spillover: bool
    bucket_caps: dict[str, float]
    cost_roundtrip: float
    score_variant: str

    @property
    def small(self) -> StrategyParams:
        return self.tiers["small"]

    @property
    def medium(self) -> StrategyParams:
        return self.tiers["medium"]

    @property
    def large(self) -> StrategyParams:
        return self.tiers["large"]
