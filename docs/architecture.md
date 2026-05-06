# Architecture

## 1. Overview

The engine is split into three layers: **signal generation**, **portfolio
construction**, and **execution**. Each layer has a small public surface,
depends only on layers below it, and is testable in isolation. The two
abstract base classes — `SignalGenerator` and `Executor` — exist so the
backtest path and a future live-trading path share the same engine code,
swapping only what changes (data feed, broker). New strategies and new
markets plug in by adding files; existing files do not need to be
modified (open/closed in practice, not just on paper).

## 2. Module map

```
src/kr_equity_mr/
├── strategy/
│   ├── params.py        — StrategyParams + TieredConfig dataclasses
│   ├── features.py      — build_features (Gap, Mom20, PrevVolRatio20, NextOpen)
│   ├── signals.py       — SignalGenerator ABC + GapReboundSignalGen + filter_mask + scoring
│   └── allocator.py     — OrderIntent + bucket_allocation + size_positions + allocate_tiered
├── execution/
│   ├── abc.py           — Executor ABC + Fill / Position / TradeRecord dataclasses
│   └── backtest.py      — BacktestExecutor (in-memory broker for backtest)
├── data/
│   ├── universe.py      — load_universe (cache-first, builds via source if missing)
│   ├── pykrx_source.py  — primary OHLCV fetcher (pykrx; per-ticker, paginated)
│   └── naver_source.py  — fallback OHLCV fetcher (Naver Finance) + incremental refresh
├── backtest/
│   ├── engine.py        — run_preset_backtest, run_tiered_backtest, scan_latest
│   └── metrics.py       — compute_metrics (CAGR, Sharpe, MDD, Calmar; calendar-day basis)
└── utils/
    ├── paths.py         — ROOT, DATA_DIR, RESULTS_DIR, UNIVERSE_CACHE
    └── config_loader.py — YAML → StrategyParams / TieredConfig
```

CLIs live under [`scripts/`](../scripts/): `backtest.py` (single-tier),
`backtest_tiered.py` (the canonical entry point), `scan_today.py` (live
top-N for the current date), `update_data.py` (refresh universe cache),
`build_results.py` (regenerate the committed `results/` artifacts).

## 3. Data flow

A single `python scripts/backtest_tiered.py --config config/strategy.example.yaml`
run is the following sequence:

1. **Config load.** YAML → `TieredConfig`. Per-tier `StrategyParams` are
   dataclasses; the top-level `TieredConfig` carries allocation rules,
   bucket caps, cost, and the chosen score variant.
   `utils/config_loader.py:load_tiered_config`.
2. **Universe load.** Cached pickle at `data/universe.pkl` is read; if
   missing, the data source is invoked. `data/universe.py:load_universe`.
3. **Feature engineering.** `build_features_universe` iterates tickers
   and applies `build_features`, producing per-ticker DataFrames with
   `Gap, Mom20, PrevVolRatio20, PrevTradingValue, NextOpen` (all
   `shift(1)`-derived except `NextOpen` which is the realised exit).
   Delisting marker `_IsDelist` is set on the final row of any ticker
   whose data ends ≥30 calendar days before universe end.
   `strategy/features.py:26, 63`.
4. **Signal extraction.** `GapReboundSignalGen.generate_events` builds the
   loose pool, applies `filter_mask` per row, computes Return (with
   round-trip cost subtracted), and assigns a cross-sectional Score per
   day. `strategy/signals.py:97-194`.
5. **Daily allocation.** For each trading day, `allocate_tiered` partitions
   the available cash into small/medium/large buckets per
   `bucket_allocation`, picks the top-N per bucket using each tier's
   filter, sizes positions (equal-weight under the per-tier `max_weight`
   cap), and routes leftover medium/large capital back to small if
   spillover is enabled. `strategy/allocator.py:155-218`.
6. **Round-trip simulation.** Each `OrderIntent` is handed to
   `BacktestExecutor.execute_round_trip`, which credits PnL = `shares ×
   open × expected_return` to cash. `execution/backtest.py:65-97`.
   Intraday-stop trades have already had their `NextOpen` rewritten to
   the day's close at the signal stage (`signals.py:128-138`), so the
   round-trip math is identical regardless of exit timing.
7. **Aggregation.** Per-day cash is recorded to the equity series; trades
   are flattened into a DataFrame.
8. **Metrics.** `compute_metrics` computes CAGR, Sharpe, MDD, and Calmar
   on calendar-day basis. `backtest/metrics.py:22`.

The same path with `run_preset_backtest` instead of `run_tiered_backtest`
runs a single tier with no spillover; `scan_latest` runs only step 3 + a
top-N pick on a single date for live scanning.

## 4. Key abstractions

| Abstraction | File | Concrete impls (v0.1.0) | What changes if swapped |
|---|---|---|---|
| `SignalGenerator` | `strategy/signals.py:19` | `GapReboundSignalGen` | New strategies (e.g., post-earnings drift, intraday VWAP reversion) plug in here without touching the allocator or executor. |
| `Executor` | `execution/abc.py:57` | `BacktestExecutor` | Live trading drops in a real-broker subclass (KIS REST in v0.2.0). The engine code calls only `cash`, `equity`, `submit_buy`, `submit_sell`, `positions`. |
| Allocation policy | `strategy/allocator.py` | `allocate_single_preset`, `allocate_tiered` (with optional spillover) | Replaceable function. New schemes (vol-targeted, risk-parity) add a new function and route through `engine.py`. |
| Sizing mode | `strategy/allocator.py:35-105` | equal-weight (KR), liquidity-first (JP) | Swapped per-call via `max_pct_of_tv` parameter; covers the small-cap KR case and the meta-cap JP case without branching. |

## 5. Configuration

The committed config is [`config/strategy.example.yaml`](../config/strategy.example.yaml).
It defines a `tiered` allocation with three named tiers (small / medium /
large) and the bucket caps that route capital between them. Top-level
keys: `universe`, `scoring`, `execution`, `allocation`, `tiers`.

Loading happens in [`utils/config_loader.py`](../src/kr_equity_mr/utils/config_loader.py):

- `load_tiered_config(path)` → `TieredConfig` (used by `backtest_tiered.py`)
- `load_single_preset(path, tier='small')` → `StrategyParams` (used by
  `backtest.py` and `scan_today.py`)

CLIs accept a `--config <path>` flag; this is the only entry point for
parameter overrides. The dataclasses are frozen, so a config is
immutable for the duration of a run.

**Public vs private split.** The committed `strategy.example.yaml`
contains the configuration that produces the README headline numbers —
gap range, momentum filter, top-N, fee, capital, bucket caps, intraday
stop, and fallback behaviour are all visible. Users running the engine
in production are expected to copy this to `config/strategy.yaml` (which
is gitignored, see `.gitignore`) and edit the tier-specific thresholds
they consider their own edge. The example file is sufficient to
reproduce every published number; it is not a watered-down version.

## 6. Testing strategy

29 tests, all passing on every commit. Coverage is concentrated in the
parts of the engine where a silent regression would be hardest to spot
in a metrics dump.

| File | Tests | What it pins |
|---|---:|---|
| [`tests/test_no_lookahead.py`](../tests/test_no_lookahead.py) | 4 | Feature engineering uses `shift(1)` for inputs and `shift(-1)` only for `NextOpen`. Includes a static AST scan that fails CI if any future commit introduces a forward shift on a feature column. |
| [`tests/test_metrics.py`](../tests/test_metrics.py) | 6 | Calendar-day annualisation convention. `test_canonical_metrics_match_targets` runs the full canonical backtest end-to-end and asserts Sharpe = 2.53 / 2.70 / 2.10 (full / IS / OOS) within ±0.05. This is the centrepiece test — run locally before each release; skipped on CI because the universe pickle (~180 MB) is gitignored. |
| [`tests/test_signal_filter.py`](../tests/test_signal_filter.py) | 9 | `filter_mask` boundary cases: gap range inclusivity, Mom20 cutoff, min-price filter, min-trading-value filter, delist pass-through, fallback exemption. |
| [`tests/test_allocator.py`](../tests/test_allocator.py) | 10 | Bucket allocation arithmetic, equal-weight sizing under `max_weight` cap, integer-shares, zero-share skipping, intent metadata. |

CI runs the lint/format/test triple (ruff + black + pytest) on every
push; the canonical-reproduction test is skipped on CI runners (no
`data/universe.pkl`) and run locally before each release.

## 7. Extension points

- **New strategies.** Subclass `SignalGenerator`, implement
  `generate_events` and `scan`, instantiate it in place of
  `GapReboundSignalGen`. Engine, allocator, and executor are unchanged.
- **New markets.** A new YAML config (the TSE prototype at
  `config/strategy.tse.example.yaml` is the working example) plus, if
  needed, a market-specific data source under `data/`. The strategy and
  engine layers are market-agnostic by construction.
- **New allocation schemes.** Add a function alongside
  `allocate_tiered`; route via `engine.py`. The `OrderIntent` dataclass
  stays the boundary contract.
- **Live execution.** Subclass `Executor` with a real broker client.
  v0.2.0 will ship a KIS REST implementation; the engine itself does
  not change.

## 8. What's not in this repo (v0.1.0 scope)

This repository is **research-and-backtest only**. The following are
intentionally deferred to v0.2.0 and are not present:

- Live execution against a real broker (KIS OAuth, order routing,
  fill polling)
- Telegram / monitoring integrations
- Cron-driven scheduled runs and state checkpointing
- Operational tooling (cancel-all, liquidate-all, account inquiry)

A working live stack exists in private form and is available on
request. The `Executor` ABC and the YAML-driven configuration are the
two interfaces v0.2.0 will plug into; neither is expected to change in
shape between versions.
