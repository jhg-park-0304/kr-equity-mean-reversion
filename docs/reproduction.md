# Reproduction

> Skeleton — full content added in a follow-up step.

## Quick start

```bash
git clone <this-repo>
cd kr-equity-mean-reversion
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/update_data.py                                      # 5–10 min
python scripts/backtest_tiered.py --config config/strategy.example.yaml
```

Expected last lines:

```
[full] trades  4520 | ... CAGR +101.83% | MDD  18.7% | Sharpe 2.53 | Calmar 5.43
[IS  ] trades  3157 | ... CAGR +121.38% | MDD  18.7% | Sharpe 2.70 | Calmar 6.47
[OOS ] trades  1363 | ... CAGR  +62.75% | MDD  14.7% | Sharpe 2.10 | Calmar 4.26
```

## Verifying canonical metrics

```bash
pytest tests/test_metrics.py::test_canonical_metrics_match_targets
```

Pins Full / IS / OOS Sharpe ratios within ±0.05.

## Private overrides

TODO: explain the `config/strategy.yaml` (gitignored) workflow.

## Regenerating results/

```bash
python scripts/build_results.py
```

Writes `canonical_*.{json,csv}`, `equity_curve.png`, `drawdown.png` under `results/`.
