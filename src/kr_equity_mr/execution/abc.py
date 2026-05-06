"""
Executor interface — same contract for backtest and (future) live trading.

Live executor (KIS REST) is deferred to v0.2.0; this v0.1.0 ships the ABC
plus a backtest implementation only.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass
class Fill:
    """Single buy or sell execution."""

    ticker: str
    side: Literal["BUY", "SELL"]
    shares: int
    price: float
    cost_krw: float
    timestamp: str


@dataclass
class Position:
    """Currently held position."""

    ticker: str
    shares: int
    avg_buy_price: float
    opened_at: str


@dataclass
class TradeRecord:
    """Completed round-trip — used for analysis / reporting."""

    trade_date: str
    ticker: str
    name: str
    market: str
    bucket: str
    score: float
    gap: float
    mom20: float
    open_price: float
    next_open: float
    shares: int
    cost_krw: float
    pnl_krw: float
    return_pct: float


class Executor(ABC):
    """Order execution interface."""

    @property
    @abstractmethod
    def cash(self) -> float: ...

    @property
    @abstractmethod
    def equity(self) -> float: ...

    @abstractmethod
    def submit_buy(self, ticker: str, shares: int, price: float, timestamp: str) -> Fill: ...

    @abstractmethod
    def submit_sell(self, ticker: str, shares: int, price: float, timestamp: str) -> Fill: ...

    @abstractmethod
    def positions(self) -> dict[str, Position]: ...
