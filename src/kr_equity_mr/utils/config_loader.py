"""Load `StrategyParams` / `TieredConfig` from YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from kr_equity_mr.strategy.params import StrategyParams, TieredConfig


def _params_from_dict(
    d: dict[str, Any],
    *,
    cost_roundtrip: float,
    score_variant: str,
    initial_capital: float | None = None,
) -> StrategyParams:
    """Build a StrategyParams from a YAML tier dict + shared defaults."""
    return StrategyParams(
        gap_min=float(d["gap_min"]),
        gap_max=float(d["gap_max"]),
        mom20_max=float(d["momentum_max"]),
        prev_vol_ratio_max=float(d.get("prev_volume_ratio_max", 2.0)),
        min_prev_trading_value=float(d.get("min_prev_trading_value", 0)),
        min_price=float(d.get("min_price", 0)),
        intraday_stop=float(d.get("intraday_stop", 0.0)),
        max_positions=int(d.get("max_positions", 5)),
        max_position_weight=float(d.get("max_position_weight", 0.5)),
        initial_capital=float(
            initial_capital if initial_capital is not None else d.get("initial_capital", 10_000_000)
        ),
        max_pct_of_tv=float(d.get("max_pct_of_tv", 0.0)),
        fallback_enabled=bool(d.get("fallback_enabled", False)),
        score_variant=score_variant,
        cost_roundtrip=cost_roundtrip,
    )


def load_tiered_config(path: str | Path) -> TieredConfig:
    """
    Load a YAML config that defines all 3 tiers + allocation rules.

    Required top-level keys: `allocation`, `tiers` (with small/medium/large),
    `execution`, `scoring`.
    """
    path = Path(path)
    with open(path) as f:
        cfg = yaml.safe_load(f)

    alloc = cfg["allocation"]
    exec_cfg = cfg.get("execution", {})
    scoring_cfg = cfg.get("scoring", {})

    cost_roundtrip = float(exec_cfg.get("cost_roundtrip", 0.0035))
    score_variant = str(scoring_cfg.get("variant", "gap_mom"))
    initial_capital = float(alloc["initial_capital_krw"])
    spillover = bool(alloc.get("spillover", True))
    bucket_caps = {k: float(v) for k, v in alloc["bucket_caps_krw"].items()}

    tiers = {
        name: _params_from_dict(
            d,
            cost_roundtrip=cost_roundtrip,
            score_variant=score_variant,
            initial_capital=initial_capital,
        )
        for name, d in cfg["tiers"].items()
    }

    # Apply per-tier intraday_stop override into the dataclass for the small
    # tier; do the same for the others. (Already handled inside _params_from_dict.)

    return TieredConfig(
        tiers=tiers,
        initial_capital=initial_capital,
        spillover=spillover,
        bucket_caps=bucket_caps,
        cost_roundtrip=cost_roundtrip,
        score_variant=score_variant,
    )


def load_single_preset(path: str | Path, tier: str = "small") -> StrategyParams:
    """Load one tier's params from a tiered YAML — useful for single-preset runs."""
    cfg = load_tiered_config(path)
    if tier not in cfg.tiers:
        raise KeyError(f"Tier '{tier}' not in config; have {list(cfg.tiers)}")
    return cfg.tiers[tier]
