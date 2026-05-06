# KR Equity Overnight Mean-Reversion

Vectorized backtest engine and canonical reproduction for an overnight gap mean-reversion strategy on KOSPI + KOSDAQ.

Full-period Sharpe 2.53 | IS 2.70 | OOS 2.10 — reproducible from one command, locked by test.

![Equity curve](results/equity_curve.png)

## Results

| Period | Window | Trades | CAGR | Sharpe | MDD | PF | Win rate |
|---|---|---:|---:|---:|---:|---:|---:|
| Full | Feb 2022 – Apr 2026 (4.2y)   | 4,520 | +101.8% | 2.53 | 18.7% | 1.53 | 59.5% |
| IS   | Feb 2022 – Jan 2025 (35.9mo) | 3,157 | +121.4% | 2.70 | 18.7% | 1.47 | 58.9% |
| OOS  | Feb 2025 – Apr 2026 (14.8mo) | 1,363 |  +62.8% | 2.10 | 14.7% | 1.60 | 61.1% |

These numbers are reproducible from [`config/strategy.example.yaml`](config/strategy.example.yaml) via [`tests/test_metrics.py::test_canonical_metrics_match_targets`](tests/test_metrics.py), which runs the full backtest end-to-end and asserts each Sharpe within ±0.05. The 35 bps round-trip cost is included in every trade — Korean retail-realistic. No parameter retuning happens between the IS and OOS windows; the configuration is frozen.

Methodology — look-ahead control, survivorship handling, fee model, capacity — is in [docs/methodology.md](docs/methodology.md).

## Strategy

Daily long-only on the ~2,300-ticker KOSPI + KOSDAQ universe. The entry filter selects names that gapped down between -15% and -3% on the open and have weak prior 20-day close-to-close momentum. Eligible names are scored by a composite cross-sectional z-score combining gap depth and momentum (`-z(Gap) + -z(Mom20)`), and the top five are bought equal-weight at the open. Positions are held to the next trading day's open and exited there, unless the close on entry day is more than 2% below the open — in which case the close-stop fires and the position is closed at the day's close. Capital flows through three liquidity-keyed buckets (small / medium / large, capped at ₩100M / ₩500M / unbounded) with spillover from the upper buckets back into small when the upper filters return no signal.

## Validation methodology

- **Look-ahead control.** Every entry feature is constructed via `shift(1)` and depends only on data from prior days. The single forward shift in the codebase produces `NextOpen` — the realised exit price — and is never read by the entry filter or the score. A static AST scan in `tests/test_no_lookahead.py` fails CI if any future commit introduces a forward shift on a feature column.
- **Survivorship.** The universe loader flags any ticker whose data ends 30+ calendar days before the universe-wide last bar. Such rows pass the entry filter even when `NextOpen` is missing and have their return forced to -1.0. Delistings cost 100%, not nothing.
- **IS / OOS split.** The split date is `2025-02-01`, hard-coded. IS covers 35.9 months including the late-2022 selloff and the 2024 sideways grind; OOS is 14.8 months of fully out-of-sample evaluation. No model selection conditioned on OOS data.
- **Reproduction.** `pytest tests/test_metrics.py::test_canonical_metrics_match_targets` runs the full backtest and asserts Sharpe 2.53 / 2.70 / 2.10 within ±0.05. The test is run locally before each release and is the gate on the headline numbers; CI runs the rest of the suite (look-ahead, signal-filter, allocator, metrics-without-data) but skips this one because the universe pickle is too large to commit.

Full methodology in [docs/methodology.md](docs/methodology.md).

## Architecture

Three layers, each behind a small public surface:

- **Strategy** — features, filters, scoring. `src/kr_equity_mr/strategy/`
- **Allocation** — bucket sizing with spillover. `src/kr_equity_mr/strategy/allocator.py`
- **Execution** — `Executor` ABC. `BacktestExecutor` is the only concrete implementation in v0.1.0; the live KIS executor is reserved for v0.2.0. `src/kr_equity_mr/execution/`

The engine code (`src/kr_equity_mr/backtest/engine.py`) calls the strategy, allocator, and executor through their public interfaces only. New strategies, new markets, and live trading plug in without modifying the engine.

Module map and data flow in [docs/architecture.md](docs/architecture.md).

## Reproduction

```bash
git clone https://github.com/jhg-park-0304/kr-equity-mean-reversion.git
cd kr-equity-mean-reversion
python -m venv .venv && source .venv/bin/activate && pip install -e . -r requirements-dev.txt
pytest tests/test_metrics.py::test_canonical_metrics_match_targets -v
```

The first run will block on building the universe cache (~5 minutes, network-bound); subsequent runs use the cache and finish in seconds.

Full reproduction guide in [docs/reproduction.md](docs/reproduction.md).

## Cross-market portability

The engine layer was designed market-agnostic. A Tokyo Stock Exchange prototype validates this: the same six engine modules run unchanged against [`config/strategy.tse.example.yaml`](config/strategy.tse.example.yaml) (JP-tuned with `scoring.variant: gap_only`). The TSE work is a prototype — not survivorship-controlled, no JP fee model, no production deployment — and its numbers are not in the headline.

TSE port detail in [docs/cross_market.md](docs/cross_market.md).

## What's not in v0.1.0

This repository is research-and-backtest only. The following are deferred to v0.2.0 and beyond:

- Live execution (KIS OAuth, order routing, fill polling)
- Telegram alerts and monitoring
- Cron-driven scheduled runs and state checkpointing
- Rolling walk-forward (current: single split)

A working live stack exists in private form. Available on request.

## Stack

Python 3.11, pandas, numpy, pykrx, FinanceDataReader, matplotlib, pyyaml, pytest. Full dependencies in [`requirements.txt`](requirements.txt).

## License

MIT. See [LICENSE](LICENSE).

## Contact

**Juhyeong Park** — based in London. Final-year BSc Computer Science with Management, King's College London.

- Email: jhg.park0304@gmail.com
- Open for quant trading, developer, and research internships in 2026.
