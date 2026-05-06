"""
Feature engineering — derive per-ticker features from daily OHLCV.

All features use `shift(1)` of the input series so that nothing the strategy
sees on day t depends on data from day t. The only forward shift is `NextOpen`,
which is the realised exit price for the overnight strategy and is *never*
used as an input feature.
"""

from __future__ import annotations

import pandas as pd

FEATURE_COLUMNS = (
    "Open",
    "Close",
    "PrevClose",
    "Gap",
    "NextOpen",
    "PrevVolRatio20",
    "PrevTradingValue",
    "Mom20",
)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Single ticker daily OHLCV → feature DataFrame.

    Parameters
    ----------
    df : DataFrame
        Must contain columns: Open, Close, Volume, TradingValue.
        Index is the trading date (ascending).

    Returns
    -------
    DataFrame indexed by date with FEATURE_COLUMNS.
    """
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()

    close = df["Close"]
    open_ = df["Open"]
    prev_close = close.shift(1)
    vol = df["Volume"]

    return pd.DataFrame(
        {
            "Open": open_,
            "Close": close,
            "PrevClose": prev_close,
            "Gap": open_ / prev_close - 1,
            "NextOpen": open_.shift(-1),  # realised exit; never an input feature
            "PrevVolRatio20": vol.shift(1) / vol.rolling(20).mean().shift(1),
            "PrevTradingValue": df["TradingValue"].shift(1),
            "Mom20": prev_close / close.shift(21) - 1,
        },
        index=df.index,
    )


def build_features_universe(
    universe: dict[str, pd.DataFrame],
    min_rows: int = 70,
    delist_threshold_days: int = 30,
) -> dict[str, pd.DataFrame]:
    """
    Compute features for every ticker in a universe dict.

    Tickers whose last bar is `delist_threshold_days+` behind the universe-wide
    last bar are flagged `_IsDelist=True` on their final row. The signal layer
    treats these as a -100% loss (forced exit at zero) instead of dropping them
    silently — this prevents survivorship bias.
    """
    if not universe:
        return {}
    universe_last = max(df.index.max() for df in universe.values())
    out = {}
    for ticker, df in universe.items():
        if len(df) < min_rows:
            continue
        feat = build_features(df)
        if "Name" in df.columns:
            feat["Name"] = df["Name"].iloc[-1]
        if "Market" in df.columns:
            feat["Market"] = df["Market"].iloc[-1]
        feat["_IsDelist"] = False
        ticker_last = feat.index.max()
        if (universe_last - ticker_last).days >= delist_threshold_days:
            feat.loc[ticker_last, "_IsDelist"] = True
        out[ticker] = feat
    return out
