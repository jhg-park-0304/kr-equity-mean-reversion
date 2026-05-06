# config/

Strategy configuration lives here. The committed `*.example.yaml` files
fully reproduce the headline metrics; the `*.yaml` files (no `example`
suffix) are gitignored and are where private tuning lives.

## Files

| File | Tracked? | Purpose |
|---|---|---|
| `strategy.example.yaml` | yes | KR canonical config. Running any script against this reproduces the README headline numbers (Sharpe 2.53 / 2.70 / 2.10). |
| `strategy.tse.example.yaml` | yes | Tokyo Stock Exchange prototype config. Same schema, JP-tuned (`scoring.variant: gap_only`). See [docs/cross_market.md](../docs/cross_market.md). |
| `strategy.yaml` | **no** — gitignored | Your private tuning. Never committed; never leaves your machine. |
| `strategy.*.yaml` (any other) | **no** — gitignored | Any other private variants you create. |

## Public vs private — alpha policy

This repository ships under an **infrastructure-public, parameters-public,
tuning-private** model. The committed `strategy.example.yaml` contains
every value needed to regenerate the headline backtest — gap range,
momentum filter, top-N, fee, capital, bucket caps, intraday stop, fallback
logic. There is no watered-down public version. Whatever further tuning
a user does on top of this baseline is their own work and lives in
`strategy.yaml`, which `.gitignore` keeps off git.

## Workflow

```bash
cp config/strategy.example.yaml config/strategy.yaml
# edit config/strategy.yaml — gitignored
python scripts/backtest_tiered.py --config config/strategy.yaml
```

## How `--config` works

Every CLI in `scripts/` accepts a `--config <path>` flag. The flag is
passed to `kr_equity_mr.utils.config_loader.load_tiered_config`, which
parses the YAML into a frozen `TieredConfig` dataclass and a per-tier
`StrategyParams` dict. The dataclasses are immutable for the duration of
the run, so a config file fully determines a backtest's output.

## Schema

Top-level keys: `universe`, `scoring`, `execution`, `allocation`, `tiers`.
The canonical loader is in
[`src/kr_equity_mr/utils/config_loader.py`](../src/kr_equity_mr/utils/config_loader.py)
— inspect it for the exhaustive field list and accepted value ranges.

## Warning — tuning breaks the canonical reproduction test

`tests/test_metrics.py::test_canonical_metrics_match_targets` runs the
backtest against `config/strategy.example.yaml` and asserts Sharpe 2.53 /
2.70 / 2.10 within ±0.05. If you edit `strategy.example.yaml` directly,
this test will fail. That is expected — pin the new numbers in the test
when you intentionally change the canonical config, or work in your
private `strategy.yaml` and leave the example file untouched.
