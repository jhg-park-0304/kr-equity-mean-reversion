# config/

Strategy configuration files.

## Workflow

1. Copy the example to your private file:
   ```bash
   cp config/strategy.example.yaml config/strategy.yaml
   ```
2. Edit `config/strategy.yaml` with your tunings. It is gitignored — your private
   parameters never leave your machine.
3. Run any script with `--config config/strategy.yaml`.

## Files

| File | Tracked? | Purpose |
|---|---|---|
| `strategy.example.yaml` | yes | Reference KR config matching published metrics |
| `strategy.tse.example.yaml` | yes | Prototype Tokyo Stock Exchange port |
| `strategy.yaml` | **no** (gitignored) | Your private overrides |
| `strategy.*.yaml` (other) | **no** (gitignored) | Any other private variants |

## Schema

See `src/kr_equity_mr/utils/config_loader.py` for the canonical loader. The top-level
keys are: `universe`, `scoring`, `execution`, `allocation`, `tiers`.
