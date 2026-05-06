# Cross-market portability — Tokyo Stock Exchange (JP)

> Skeleton — full content added in a follow-up step.

## Status

**Prototype.** v0.1.0 ships KR live deployment only. The TSE config in
`config/strategy.tse.example.yaml` demonstrates that the engine and data layer
are market-agnostic but is not production-validated for live trading.

## What generalises

TODO: data layer (pluggable source), feature engineering (no KRX-specific
assumptions), allocator + executor abstraction.

## What doesn't

TODO: penny-stock cut value (different price scale), liquidity threshold (₩300억
is KRW-specific), fee model (JP retail fees + spread differ from KRW), trading
calendar.

## Why `score_variant: gap_only` for JP

TODO: empirical — `gap_mom` underperformed in JP IS+OOS grids; the momentum
filter that adds edge in KR doesn't survive in JP.

## Reproduction

TODO: data fetcher and how to run with the JP example config.
