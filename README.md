# kr-equity-mean-reversion

> Gap-down mean-reversion engine for Korean equities. **Out-of-sample CAGR +62.8%, Sharpe 2.10, MDD 14.7%** on a 14.8-month walk-forward window (Feb 2025 → Apr 2026).

![equity curve](results/equity_curve.png)

## TL;DR

> TODO — 3 bullets:
> - **Strategy.** Long open of gap-down KOSPI/KOSDAQ tickers with weak prior-day momentum; sell next open. Round-trip 0.35%.
> - **Validation.** Walk-forward IS (2022-02 → 2025-01) / OOS (2025-02 → 2026-04). Look-ahead pinned by static AST guard. Survivorship handled via forced -100% on delist.
> - **Production-ready.** Strategy / Allocator / Executor abstractions; same engine drives backtest and (deferred) live KIS execution.

## Strategy

> TODO — plain-English description of the gap + Mom20 filter, score = `-z(Gap) + -z(Mom20)`, 5-position cap, 50% max-position-weight, intraday close-stop, signal-empty fallback. Reference `config/strategy.example.yaml` for the canonical parameter set.

## Validation methodology

> TODO — sub-bullets:
> - Look-ahead control: only `shift(1)` for inputs; `shift(-1)` only for the realised exit. Asserted in `tests/test_no_lookahead.py`.
> - Survivorship: delisted tickers force `Return = -1` (no silent drop).
> - Walk-forward split: `2025-02-01`. IS 35.9 months, OOS 14.8 months.
> - Fees: 0.35% round-trip (commission + tax + slippage).
> - Capacity: small bucket capped at ₩100M; tiered structure with spillover above.
>
> See `docs/methodology.md`.

## Results

| | Full (Feb 2022 – Apr 2026) | IS (Feb 2022 – Jan 2025) | OOS (Feb 2025 – Apr 2026) |
|---|---:|---:|---:|
| **CAGR**         | **+101.8%** | +121.4% | **+62.8%** |
| **Sharpe**       | 2.53 | 2.70 | 2.10 |
| **Max drawdown** | 18.7% | 18.7% | 14.7% |
| **Calmar**       | 5.45 | 6.49 | 4.27 |
| **Profit factor**| 1.53 | 1.47 | 1.60 |
| **Win rate**     | 59.5% | 58.9% | 61.1% |
| **Trades**       | 4,520 | 3,157 | 1,363 |

Generated from `config/strategy.example.yaml` on a ~2,300-ticker KOSPI+KOSDAQ
universe at ₩100M starting capital. Numbers are pinned by
`tests/test_metrics.py::test_canonical_metrics_match_targets`.

## Architecture

> TODO — three-layer diagram + prose:
> - **Strategy** (`SignalGenerator` ABC → `GapReboundSignalGen`)
> - **Allocator** (tiered buckets + spillover, `OrderIntent` handoff)
> - **Executor** (`Executor` ABC → `BacktestExecutor`; live KIS executor deferred to v0.2.0)
>
> Same engine drives backtest and live; only the Executor swaps. See `docs/architecture.md`.

## Reproduction

```bash
pip install -r requirements.txt
python scripts/update_data.py                                      # ~5–10 min
python scripts/backtest_tiered.py --config config/strategy.example.yaml
```

For the canonical numbers + charts:

```bash
python scripts/build_results.py
```

For the test suite (29 tests, including canonical metric pin):

```bash
pytest
```

Full reproduction notes in `docs/reproduction.md`.

## Configuration

`config/strategy.example.yaml` is the only committed config. Copy to
`config/strategy.yaml` (gitignored) for private overrides. The example file
ships with the parameter set that produces the headline numbers above.

## Cross-market portability

The data layer and engine are market-agnostic. `config/strategy.tse.example.yaml`
is a Tokyo Stock Exchange prototype port — backtest only, not live-deployed.
See `docs/cross_market.md` for what generalises and what doesn't.

## Stack

> TODO — bullet list: Python 3.11, pandas/numpy/pyyaml, pykrx (primary) + Naver
> Finance + FinanceDataReader, matplotlib, pytest, ruff/black.

## Limitations & roadmap

> TODO — capacity ceiling at ₩100M for the small bucket; medium/large
> untested in live; live KIS executor deferred to v0.2.0.

## License

MIT — see `LICENSE`.
