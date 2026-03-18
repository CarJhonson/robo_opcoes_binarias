from __future__ import annotations

import logging
from dataclasses import dataclass

from .broker import Broker, PaperBroker
from .config import BotConfig
from .risk import RiskManager
from .strategy import Strategy
from .types import TradeResult

logger = logging.getLogger("robo.engine")


@dataclass(frozen=True)
class EngineStats:
    trades: int = 0
    wins: int = 0
    losses: int = 0
    profit: float = 0.0


class TradingEngine:
    def __init__(self, broker: Broker, strategy: Strategy, config: BotConfig):
        self._broker = broker
        self._strategy = strategy
        self._config = config
        self._risk = RiskManager(
            initial_stake=config.risk.initial_stake,
            martingale_multiplier=config.risk.martingale_multiplier,
            max_martingale_steps=config.risk.max_martingale_steps,
            stop_loss=config.risk.stop_loss,
            stop_win=config.risk.stop_win,
        )
        self._stats = EngineStats()

    @property
    def stats(self) -> EngineStats:
        return self._stats

    def run_paper(self, max_steps: int | None = None) -> EngineStats:
        if not isinstance(self._broker, PaperBroker):
            raise TypeError("run_paper requer PaperBroker")

        steps = 0
        while True:
            if max_steps is not None and steps >= max_steps:
                break
            if self._risk.should_stop():
                logger.info("Stop atingido. lucro=%.2f", self._risk.state.cumulative_profit)
                break

            candle = self._broker.advance()
            if candle is None:
                break
            steps += 1

            candles = self._broker.get_candles(
                symbol=self._config.symbol,
                timeframe_seconds=self._config.timeframe_seconds,
                limit=self._config.max_candles_buffer,
            )
            signal = self._strategy.on_candles(candles)
            if signal is None:
                continue

            now = self._broker.current_time()
            stake = self._risk.next_stake()
            result = self._broker.place_order(
                symbol=self._config.symbol,
                direction=signal.direction,
                stake=stake,
                duration_seconds=self._config.order_duration_seconds,
                payout=self._config.payout,
                now=now,
            )
            self._apply_result(result)

        return self._stats

    def _apply_result(self, result: TradeResult) -> None:
        trades = self._stats.trades + 1
        wins = self._stats.wins + (1 if result.won else 0)
        losses = self._stats.losses + (0 if result.won else 1)
        profit = self._stats.profit + result.profit
        self._stats = EngineStats(trades=trades, wins=wins, losses=losses, profit=profit)
        self._risk.record_trade(result.profit)

        logger.info(
            "Trade %s %s stake=%.2f profit=%.2f total=%.2f",
            result.order.symbol,
            result.order.direction.value,
            result.order.stake,
            result.profit,
            self._risk.state.cumulative_profit,
        )

