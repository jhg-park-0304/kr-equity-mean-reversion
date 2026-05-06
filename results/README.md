# results/

Committed canonical artifacts from the headline backtest. Everything here
is **backtest output**, never live trading data — the BacktestExecutor in
`src/kr_equity_mr/execution/backtest.py` is an in-memory broker that has
no network or account connectivity.

## Files

| File | Description |
|---|---|
| `equity_curve.png`        | README hero image. 1800×900 px, 150 DPI, white background, English labels, IS/OOS split marked at 2025-02-03 with the OOS window shaded. |
| `drawdown.png`            | Companion drawdown chart over the same window, same style. |
| `canonical_metrics.json`  | Pinned headline metrics block: CAGR, Sharpe, MDD, Calmar, profit factor, win rate, trade count, period dates — split into `full` / `is` / `oos` keys. Single source of truth for the README numbers. |
| `canonical_equity.csv`    | Daily portfolio value series (`date, capital_krw`) for the canonical run. Used to render the two PNGs. |
| `canonical_trades.csv`    | Sanitised trade log — 4,520 rows, 13 columns. **No absolute KRW values.** PnL is expressed as `return_pct` only. |

## Trade log columns (`canonical_trades.csv`)

| Column          | Meaning |
|---|---|
| `trade_id`      | 1-based row counter, monotonic over the full window. |
| `ticker`        | 6-digit KRX code (zero-padded). Public market data identifier; no account-level info. |
| `market`        | `KOSPI` or `KOSDAQ`. |
| `bucket`        | `small` / `medium` / `large` / `medium→small` / `large→small` — which tier (or spillover route) selected this trade. |
| `entry_date`    | Date the position was opened at the day's open auction. |
| `exit_date`     | Date the position was closed. Equal to `entry_date` for intraday-stop exits, equal to next business day for next-open exits. |
| `holding_days`  | `0` for intraday-stop exits, `1` for next-open exits. |
| `entry_price`   | Open price on `entry_date` (KRW). |
| `exit_price`    | Realised exit price (KRW) — either the next-day open or the close that triggered the intraday stop. |
| `return_pct`    | Net round-trip return in percent, **after** the 35 bps cost. |
| `gap_pct`       | Day's open-vs-prev-close gap in percent. The signal that triggered the entry. |
| `mom20_pct`     | 20-day prior-close momentum at entry, in percent. |
| `score`         | Cross-sectional score on entry day. Higher = stronger signal. Variant is per the config's `scoring.variant`. |

There are no KRW absolute columns (no `cost_krw`, no `pnl_krw`, no
account balance). The trade log is intended for performance attribution
and signal analysis, not portfolio reconstruction.

## Provenance

```bash
python scripts/build_results.py
```

This script runs the canonical tiered backtest end-to-end against
`config/strategy.example.yaml` and writes every file in this directory
deterministically. The committed snapshots match the metrics pinned by
`tests/test_metrics.py::test_canonical_metrics_match_targets`.

## Reproducibility

To regenerate from scratch:

1. `python scripts/update_data.py` — refresh `data/universe.pkl` (network bound, ~5 min)
2. `python scripts/build_results.py` — re-run backtest + re-render charts

The universe pickle is gitignored (~180 MB); only the small artifacts in
this folder ship in the repository.
