# Methodology

## 1. Overview

This document describes how the KR equity overnight mean-reversion engine is
constructed and validated. The strategy itself is unremarkable — gap-down
filter plus weak prior-day momentum, hold one trading day. What matters for
evaluation is whether the headline numbers in the README survive the standard
checks for look-ahead bias, survivorship bias, fee realism, and capacity. This
document walks through each control and points at the code that enforces it.

## 2. Look-ahead bias control

Every feature used in the entry decision on day `t` depends only on data from
days `t-22 .. t-1`. The single forward-shift in the codebase produces the
realised exit price on day `t+1`, which is recorded for return calculation but
never read by the entry filter or the score.

Concretely, in [`src/kr_equity_mr/strategy/features.py`](../src/kr_equity_mr/strategy/features.py):

| Feature | Construction | File:line |
|---|---|---|
| `PrevClose` | `close.shift(1)` | features.py:45 |
| `Gap` | `open_ / prev_close - 1` (open is day-`t`, prev_close is day-`t-1`) | features.py:53 |
| `PrevVolRatio20` | `vol.shift(1) / vol.rolling(20).mean().shift(1)` | features.py:55 |
| `PrevTradingValue` | `TradingValue.shift(1)` | features.py:56 |
| `Mom20` | `prev_close / close.shift(21) - 1` | features.py:57 |
| `NextOpen` | `open_.shift(-1)` — exit only, never an input | features.py:54 |

The `NextOpen` column is the only forward shift. It feeds the `Return`
calculation in `signals.py:122`:

```python
sub["Return"] = sub["NextOpen"] / sub["Open"] - 1 - params.cost_roundtrip
```

This is not look-ahead because the entry decision on day `t` is locked
*before* `NextOpen` exists in the data. The role of `NextOpen` is the same as
filling in the realised return after a live trade closes the next morning —
it's the outcome, not an input.

This claim is enforced by two tests in
[`tests/test_no_lookahead.py`](../tests/test_no_lookahead.py):

- `test_features_only_use_prior_data` (line 15) builds features twice: once
  on the full series, once on data truncated at row `i`. It asserts that for
  every row `i ∈ [25, n-2]` and every input feature (everything except
  `NextOpen`), the values match. If any feature ever depended on row `i+k`
  for `k > 0`, this test would fail.
- `test_only_nextopen_uses_forward_shift` (line 52) statically parses the
  features module's AST, finds every `.shift(<negative>)` call, and asserts
  the line is assigning to a column named `NextOpen`. Any future commit that
  introduces a forward shift on a feature column will break CI.

### Subtle places look-ahead could sneak in, and how each is handled

- **Universe construction.** The cached universe pickle records OHLCV for
  every ticker that was ever listed during the window. The strategy does not
  re-construct the eligible universe per day — it filters per-row using
  prior-day fields (`PrevClose`, `PrevTradingValue`). A ticker that doesn't
  yet trade on day `t` simply has no rows in the universe data on day `t`, so
  it cannot be selected. There is no separate "today's universe" lookup that
  could leak future listing information.
- **Delisting events.** See §3.
- **Dividend / split adjustments.** OHLCV from `pykrx` is corporate-action
  adjusted at fetch time, which means historical prices are restated when a
  split occurs. This is a known minor look-ahead — a 1-for-2 split in 2023
  rewrites 2022 prices. We accept this because (a) it affects gap and Mom20
  only marginally, (b) the alternative (un-adjusted prices) introduces
  worse artefacts at the split boundary, and (c) restated splits are
  publicly known and so do not represent strategy-relevant private
  information at any past date.

## 3. Survivorship bias control

Equity strategies that drop delisted tickers from history overstate returns
because the ex-post survivors are exactly the ones that didn't go bankrupt.
The engine treats delistings explicitly.

When the universe is loaded, `build_features_universe` in
[`features.py:60`](../src/kr_equity_mr/strategy/features.py) flags any ticker
whose last bar is more than `delist_threshold_days = 30` calendar days behind
the universe-wide last bar (`features.py:88-91`). Such rows have
`_IsDelist = True` on their final row.

The signal layer ([`signals.py:57`](../src/kr_equity_mr/strategy/signals.py))
then lets these rows pass the entry filter even when `NextOpen` is `NaN` (no
day after exists). The return is forced to `-1.0` (total loss) on these
trades — a conservative assumption that the position cannot be exited at
the suspended price.

Caveats:

- Detection is based on data continuity, not on a delisting registry. Tickers
  that simply stopped trading for ≥30 days for any reason (extended trading
  halt, exchange suspension awaiting resolution) are also flagged. We treat
  this as the correct behaviour — the strategy holds these positions through
  the suspension and recovers nothing.
- The 30-day threshold misses very recent delistings (within the last
  month). If a ticker delists on day `T-15` of the backtest and `T` is the
  universe last bar, the heuristic sees only a 15-day gap and does not flag.
  In practice the universe is refreshed incrementally so this only affects a
  thin tail at the right edge.
- The data source (`pykrx` primary, Naver fallback) is not guaranteed to
  retain pre-2020 delistings; we cannot rule out a small residual
  survivorship bias for the earlier IS years. The bias is in the direction
  of overstating returns; we do not correct for it.

## 4. Walk-forward / IS-OOS split

| Period | Window | Calendar months | Trades |
|---|---|---:|---:|
| In-sample (IS)  | 2022-02-04 → 2025-01-31 | 35.9 | 3,157 |
| Out-of-sample (OOS) | 2025-02-03 → 2026-04-29 | 14.8 | 1,363 |

The split date `2025-02-01` is hard-coded in
[`tests/test_metrics.py:124`](../tests/test_metrics.py) and in
[`scripts/backtest_tiered.py:28`](../scripts/backtest_tiered.py). It was
chosen to leave a full 14+ months of fully out-of-sample evaluation while
keeping IS long enough (~3 years, multiple market regimes including the late
2022 selloff and the 2024 sideways grind) for parameter stability checks.

**No parameter retuning between IS and OOS.** The configuration in
`config/strategy.example.yaml` is the same set of values used to produce
both halves of the metrics in the README. There is no model selection step
that conditioned on OOS data.

This is a single-split walk-forward, not a rolling walk-forward. A rolling
window would re-estimate parameters each quarter or month and report
out-of-sample performance from each refit. We did not do this because the
parameters are not optimised in the conventional sense — they are coarse
filter thresholds set from prior literature on overnight reversal and not
gradient-descended on returns. Rolling walk-forward is on the roadmap but
adds little for a strategy whose parameters are not data-fit.

## 5. Fee model

A single 0.35% round-trip cost is subtracted from every trade's return at
[`signals.py:122`](../src/kr_equity_mr/strategy/signals.py) using
`params.cost_roundtrip` ([`params.py:50`](../src/kr_equity_mr/strategy/params.py)).

Breakdown of the 35 bps:

| Component | bps | Notes |
|---|---:|---|
| KRX securities transaction tax | 18 | Sell-side only, applies to the round-trip total |
| Brokerage commission           | 5  | Online-broker tier (mid-2020s); retail-deep tier higher |
| Bid-ask spread + slippage      | 12 | Conservative for liquid names, may understate small caps |

**Slippage assumption.** We model entry at the exact day-`t` open price and
exit at the day-`t+1` open price, with the 12 bps slippage component
absorbing the difference between these reference prices and realistic fills.
There is no separate fill-price simulation. For the small-bucket strategy
(which trades sub-₩100M positions in mid-cap names), this is reasonable.
For positions that approach the per-name volume cap (see §6), realised
slippage on a market-on-open order would exceed the budget.

**Honest caveat.** 0.35% RT is conservative for an institutional desk and
slightly aggressive for pure retail. A retail account with a broker that
charges 15 bps commission per side plus the 18 bps tax would see ~48 bps RT
before slippage. Strategy returns scale roughly linearly with cost in the
gap-rebound regime, so a 13 bps shift moves OOS Sharpe by approximately
0.15. We chose 35 bps because it represents the realistic experience for the
target user (retail trader with a competitive broker, or a small fund) and
because the strategy was tuned at this level.

## 6. Capacity analysis

The headline configuration is ₩100M starting capital with the small bucket
absorbing the entire position sizing (one bucket fully utilised below
₩100M; tiered above). Capacity is bounded by per-name volume participation.

- The strategy targets up to 5 positions per day at 50% max weight per name
  with equal-weighting fallback (`params.py:39-40`); for 5 signals at
  ₩100M, each position is ₩20M.
- The mean prior-day trading value of small-bucket signals is approximately
  ₩50–80億 (5-8 billion KRW), based on the canonical run's trade log. A
  ₩20M position is ~0.03% of that ADV — well below any reasonable market
  impact threshold.
- Practical scaling cap: as starting capital grows, position size grows
  linearly until it reaches a meaningful fraction of the target's prior-day
  volume. A common rule of thumb (5% participation) gives a per-name cap
  of ~₩2.5億 for the median small-bucket signal. With 5 names per day,
  that's ~₩12.5億 (₩1.25B) total. The tiered structure with `medium` and
  `large` buckets layered above is intended to push above this by routing
  larger capital into more liquid names with stricter filters
  (`min_prev_trading_value: 30,000,000,000` for medium and large,
  `config/strategy.example.yaml`), but we do not claim those tiers were
  validated to the same standard as the small-bucket headline figure.

We do not model market impact. For capital >> ₩1B the headline numbers
should be treated as upper bounds; we expect realised performance to
degrade.

## 7. Annualisation convention

CAGR is computed on a calendar-day basis:

```
cagr = (end / start) ** (365.25 / cal_days) - 1
```

Sharpe uses the standard daily-to-annual scaling:

```
ann_vol = daily_std * sqrt(252)
sharpe  = (daily_mean * 252) / ann_vol
```

Implementation: [`metrics.py:50, 54-55`](../src/kr_equity_mr/backtest/metrics.py).

Why this matters: a single equity curve produces meaningfully different
headline numbers depending on the convention. The legacy version of this
code supported both calendar-day and active-day annualisation via a flag,
which led to two different reported CAGRs (635% and 581%) for the same
underlying run — see the project's internal history for details. The
calendar-day convention is industry-standard and unambiguous. It is
locked by `tests/test_metrics.py::test_cagr_uses_calendar_day_basis`
(line 58) and by the canonical-reproduction test which pins specific
Sharpe values within ±0.05.

## 8. Known limitations

1. **Single-split walk-forward.** No rolling validation. The 14.8-month OOS
   is a single sample of the strategy's stability through one regime; we
   cannot rule out that the OOS period itself was favourable.
2. **KR-only in production.** The TSE configuration in
   `config/strategy.tse.example.yaml` is a prototype port. Backtest works,
   live trading is not implemented.
3. **Backtest fills at next-day open.** Real fills will deviate. The 12 bps
   slippage component absorbs typical deviation but not extreme cases.
4. **No regime detection.** The strategy holds through every market
   condition, including 2022-Q4 selloff and 2024 lower-vol grind.
   Performance attribution by regime is on the roadmap.
5. **Constant fee model.** Real broker fees have tier breakpoints, and
   slippage scales non-linearly with position size. A more careful production
   model would parameterise both.
6. **Pre-2020 delisting coverage.** The `pykrx` source may not retain all
   pre-2020 delistings. Because the IS window starts in 2022, this is not
   a binding concern, but a longer-history backtest would need to address
   it directly.
7. **Single-strategy.** No regime overlay, no cross-asset hedge, no
   position-level risk model. The MDD numbers reported are realised draws,
   not value-at-risk.

## 9. References

The strategy is a specific instance of the overnight reversal effect, well
documented in the equity microstructure literature.

- Lehmann, B. N. (1990). "Fads, Martingales, and Market Efficiency."
  *Quarterly Journal of Economics*, 105(1), 1–28. — Original short-horizon
  reversal evidence.
- Jegadeesh, N. (1990). "Evidence of Predictable Behavior of Security
  Returns." *Journal of Finance*, 45(3), 881–898. — One-month reversal
  result that anchors most subsequent overnight studies.
- Heston, S. L., Korajczyk, R. A., and Sadka, R. (2010). "Intraday
  Patterns in the Cross-Section of Stock Returns." *Journal of Finance*,
  65(4), 1369–1407. — Documents the open-vs-close return decomposition that
  motivates overnight strategies.

For the KR specifics:

- KRX market data conventions: https://global.krx.co.kr
- `pykrx` documentation: https://github.com/sharebook-kr/pykrx
- Korea Investment & Securities (KIS) OpenAPI:
  https://apiportal.koreainvestment.com — relevant to the v0.2.0 live
  execution layer, not v0.1.0.
