# results/

Committed canonical artifacts from the headline backtest.

| File | What it is |
|---|---|
| `canonical_metrics.json` | Full / IS / OOS metric block (CAGR, Sharpe, MDD, Calmar, win rate, profit factor, trade count, dates). Single source of truth for README numbers. |
| `canonical_equity.csv` | Daily portfolio value (`date, capital_krw`) for the canonical run. Used to render `equity_curve.png` and `drawdown.png`. |
| `canonical_trades.csv` | Sanitised trade log — 4,520 rows. **No absolute KRW values**; PnL is expressed as `return_pct`. Columns: `trade_id, ticker, market, bucket, entry_date, exit_date, holding_days, entry_price, exit_price, return_pct, gap_pct, mom20_pct, score`. |
| `equity_curve.png` | README hero image (1800×900, 150 DPI). |
| `drawdown.png` | Companion drawdown chart. |

## Provenance

These are produced by:

```bash
python scripts/build_results.py
```

The script runs `scripts/backtest_tiered.py --config config/strategy.example.yaml`
end-to-end and emits the artifacts above. The committed copies match the
metrics asserted in `tests/test_metrics.py::test_canonical_metrics_match_targets`.

## Reproducibility

To regenerate from scratch:

1. `python scripts/update_data.py` — refresh `data/universe.pkl`
2. `python scripts/build_results.py` — re-run + re-render

The pickled universe is gitignored; only the artifacts in this folder ship.
