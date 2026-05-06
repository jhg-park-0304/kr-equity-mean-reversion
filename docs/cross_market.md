# Cross-market portability — Tokyo Stock Exchange (TSE)

## 1. Overview

The engine layer — features, scoring, allocation, backtest loop — was
designed to be market-agnostic. The Tokyo port exists to validate that
claim. Running the same backtest on TSE required a new YAML config and a
JP universe builder; nothing under `src/kr_equity_mr/strategy/`,
`src/kr_equity_mr/execution/`, or `src/kr_equity_mr/backtest/` was touched.

This is a **prototype**, not a production strategy. The README headline
numbers are KR-only.

## 2. What's the same

Every module below is byte-identical between the KR and JP runs:

- [`src/kr_equity_mr/strategy/features.py`](../src/kr_equity_mr/strategy/features.py)
  — Gap, Mom20, PrevVolRatio20, PrevTradingValue, NextOpen
- [`src/kr_equity_mr/strategy/signals.py`](../src/kr_equity_mr/strategy/signals.py)
  — `SignalGenerator` ABC, `GapReboundSignalGen`, filter mask, scoring
- [`src/kr_equity_mr/strategy/allocator.py`](../src/kr_equity_mr/strategy/allocator.py)
  — bucket allocation, equal-weight + liquidity-first sizing, tiered
    routing with spillover
- [`src/kr_equity_mr/execution/backtest.py`](../src/kr_equity_mr/execution/backtest.py)
  — `BacktestExecutor` (in-memory broker)
- [`src/kr_equity_mr/backtest/engine.py`](../src/kr_equity_mr/backtest/engine.py)
  — `run_preset_backtest`, `run_tiered_backtest`, `scan_latest`
- [`src/kr_equity_mr/backtest/metrics.py`](../src/kr_equity_mr/backtest/metrics.py)
  — CAGR, Sharpe, MDD, Calmar (calendar-day basis)

That list is the entire engine surface. None of it has a market-specific
branch.

## 3. What's different

**Configuration.** [`config/strategy.tse.example.yaml`](../config/strategy.tse.example.yaml)
is the JP-tuned counterpart of `config/strategy.example.yaml`. The
notable difference is the score variant:

```yaml
scoring:
  variant: gap_only       # JP uses gap-only; KR uses gap_mom (composite z-score)
```

Initial JP tests showed Mom20 contributing weaker — and occasionally
adversarial — information beyond what the gap filter already captured,
so the JP config drops it from the score and keeps it as a soft filter.
The KR score variant `gap_mom` (`-z(Gap) + -z(Mom20)`) was
counterproductive on JP in early tests; this is empirical, not a
theoretical claim.

The cost line and execution timing fields are the same shape; values
will diverge in v0.2.1 (see §7).

**Data layer.** A JP universe builder is **not committed** in v0.1.0. The
JP equivalent of `data/universe.pkl` was produced by an experimental
loader that is being rewritten with the same delisting-aware approach as
the KR side. v0.1.0 ships only the config; the loader lands in v0.2.0.

**Universe size.** ~3,750 TSE tickers (Prime + Standard + Growth) versus
~2,300 KOSPI+KOSDAQ. Wider cross-section, tighter per-name liquidity at
the long tail.

## 4. Backtest results (preliminary)

Exploratory backtests on a privately built TSE universe (Feb 2022 →
Apr 2026 window, same as KR) show the engine produces positive
risk-adjusted returns on TSE. Specific Sharpe / CAGR / MDD numbers are
**not published here** because:

- the JP run does not yet use a delisting-aware universe (so survivorship
  is uncontrolled),
- there is no rigorous IS / OOS split or walk-forward,
- the fee model is a KR placeholder (see §5).

Once the v0.2.0 JP loader lands and a clean run is reproducible from the
committed code, JP numbers will be published with the same rigour as the
KR figures: pinned by a canonical-reproduction test, IS/OOS-disclosed,
and tied to a specific YAML config.

## 5. What's not validated

- **No survivorship-controlled JP universe.** The KR loader flags
  delistings via continuity gaps and forces `Return = -1`; the
  experimental JP loader does not. JP backtest returns are therefore
  upward-biased relative to a clean run.
- **No JP-specific fee model.** The 35 bps round-trip in the example
  config is a placeholder copied from KR. Realistic TSE retail costs
  (commission tiers, transfer tax, JPY-denominated slippage) will differ
  on the order of 5–15 bps RT.
- **No capacity analysis for JP names.** The KR numbers come with a
  rough ₩1B participation ceiling (see [methodology](methodology.md));
  no equivalent has been computed for TSE volumes.
- **No production deployment.** No JP brokerage integration is planned
  for v0.2.0; the live execution layer is KIS-only.

## 6. Why this matters

The point of the TSE port is not the JP backtest itself. It is evidence
that the engine's abstractions hold across exchange microstructures
without modification. The same surgery — new config, new universe
loader, engine unchanged — applies to LSE, NYSE, HKEX, or any other
exchange with daily OHLCV data and a roughly comparable open auction.
The work to add a new market is bounded and known: write the loader,
tune the YAML, ship a delisting-aware data path, add a market-specific
fee model, validate.

## 7. Roadmap

- **v0.2.0** — JP universe loader with delisting handling, parity with
  KR data quality. Canonical TSE backtest reproducible from committed
  code.
- **v0.2.1** — TSE-specific fee model, capacity audit, IS/OOS split
  formalised. Headline JP numbers published alongside KR.
- **Beyond v0.2** — rolling walk-forward across both markets;
  TSE-specific feature variants if the signal proves structurally
  different (e.g., closing auction dynamics, JPY-denominated micro-cap
  spreads); LSE / HKEX exploration if the JP work generalises cleanly.
