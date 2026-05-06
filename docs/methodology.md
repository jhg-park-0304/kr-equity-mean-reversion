# Methodology

> Skeleton — full content added in a follow-up step.

## Look-ahead control
TODO: explain `shift(1)` discipline for inputs, `shift(-1)` only for the realised exit, AST guard test in `tests/test_no_lookahead.py`.

## Survivorship
TODO: explain delisted-ticker handling (`_IsDelist=True` → forced `Return=-1`) and how it differs from "drop-on-delist" approaches that would over-state returns.

## Walk-forward IS / OOS split
TODO: 2025-02-01 split, IS = 2022-02-04 → 2025-01-31 (35.9 mo), OOS = 2025-02-03 → 2026-04-29 (14.8 mo). Why static rather than rolling.

## Fee model
TODO: 0.35% round-trip — components (commission + tax + slippage) and Korean retail typical.

## Capacity
TODO: small-bucket cap at ₩100M; tiered structure above; spillover policy. Why naive scaling beyond ₩100M underperforms.

## Reproducibility
TODO: `tests/test_metrics.py::test_canonical_metrics_match_targets` pins Sharpe full=2.53 / IS=2.70 / OOS=2.10. Calendar-day annualisation locked.
