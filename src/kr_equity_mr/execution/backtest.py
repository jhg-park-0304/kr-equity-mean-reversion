"""
BacktestExecutor — executes OrderIntents against historical OHLCV.

Implements `Executor` ABC. For the overnight strategy the round-trip happens
in a single call (`execute_round_trip`) since entry and exit are both deterministic
from `OrderIntent`.
"""

from __future__ import annotations

from kr_equity_mr.execution.abc import Executor, Fill, Position, TradeRecord
from kr_equity_mr.strategy.allocator import OrderIntent


class BacktestExecutor(Executor):
    """In-memory broker. Always fills at the requested price (slippage is
    folded into `OrderIntent.expected_return` via `cost_roundtrip`)."""

    def __init__(self, initial_cash: float):
        self._cash = float(initial_cash)
        self._positions: dict[str, Position] = {}
        self.fills: list[Fill] = []
        self.trades: list[TradeRecord] = []

    @property
    def cash(self) -> float:
        return self._cash

    @property
    def equity(self) -> float:
        market_val = sum(p.shares * p.avg_buy_price for p in self._positions.values())
        return self._cash + market_val

    def positions(self) -> dict[str, Position]:
        return dict(self._positions)

    def submit_buy(self, ticker: str, shares: int, price: float, timestamp: str) -> Fill:
        cost = shares * price
        self._cash -= cost
        self._positions[ticker] = Position(ticker, shares, price, timestamp)
        fill = Fill(ticker, "BUY", shares, price, cost, timestamp)
        self.fills.append(fill)
        return fill

    def submit_sell(self, ticker: str, shares: int, price: float, timestamp: str) -> Fill:
        proceeds = shares * price
        self._cash += proceeds
        if ticker in self._positions:
            del self._positions[ticker]
        fill = Fill(ticker, "SELL", shares, price, proceeds, timestamp)
        self.fills.append(fill)
        return fill

    def execute_round_trip(self, intent: OrderIntent, trade_date: str) -> TradeRecord:
        """
        Backtest fast-path: buy + next-day sell in one accounting step.

        `expected_return` already has the round-trip cost subtracted, so PnL
        is just `cost * expected_return`. Only cash is moved (the brief
        position state mid-round-trip is irrelevant for end-of-day equity).
        """
        pnl = intent.shares * intent.buy_price * intent.expected_return
        self._cash += pnl
        trade = TradeRecord(
            trade_date=trade_date,
            ticker=intent.ticker,
            name=intent.name,
            market=intent.market,
            bucket=intent.bucket,
            score=intent.score,
            gap=intent.gap,
            mom20=intent.mom20,
            open_price=intent.buy_price,
            next_open=intent.expected_sell_price,
            shares=intent.shares,
            cost_krw=intent.shares * intent.buy_price,
            pnl_krw=pnl,
            return_pct=intent.expected_return,
        )
        self.trades.append(trade)
        return trade
