# Architecture

> Skeleton — full content added in a follow-up step.

## Three-layer design
TODO: Strategy → Allocator → Executor, each with an ABC. Diagram pending.

## Strategy layer
TODO: `SignalGenerator` ABC + `GapReboundSignalGen`. Pure feature engineering in `strategy/features.py`, filter + score in `strategy/signals.py`.

## Allocator layer
TODO: `OrderIntent` dataclass, `bucket_allocation`, `allocate_tiered` with spillover. Two sizing modes (equal-weight / liquidity-first).

## Execution layer
TODO: `Executor` ABC + `BacktestExecutor`. Live executor (KIS REST) deferred to v0.2.0.

## Data layer
TODO: Pykrx primary / Naver fallback, single cached pickle, incremental refresh.

## Why this split
TODO: same engine drives backtest, scan, and (future) live trading by swapping only the executor.
