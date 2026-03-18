from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .config import StrategyConfig
from .indicators import rsi
from .types import Candle, Direction, TradeSignal


class Strategy(Protocol):
    def on_candles(self, candles: list[Candle]) -> TradeSignal | None: ...


@dataclass(frozen=True)
class RsiStrategy:
    period: int
    oversold: float
    overbought: float

    def on_candles(self, candles: list[Candle]) -> TradeSignal | None:
        if not candles:
            return None
        closes = [float(c.close) for c in candles]
        value = rsi(closes, period=int(self.period))
        if value is None:
            return None
        if float(value) <= float(self.oversold):
            return TradeSignal(direction=Direction.CALL, reason=f"rsi={value:.2f}<= {self.oversold}")
        if float(value) >= float(self.overbought):
            return TradeSignal(direction=Direction.PUT, reason=f"rsi={value:.2f}>= {self.overbought}")
        return None


def create_strategy(cfg: StrategyConfig) -> Strategy:
    name = str(getattr(cfg, "name", "") or "").strip().lower()
    if name in {"rsi"}:
        return RsiStrategy(
            period=int(getattr(cfg, "rsi_period", 14)),
            oversold=float(getattr(cfg, "oversold", 30.0)),
            overbought=float(getattr(cfg, "overbought", 70.0)),
        )
    raise ValueError(f"Estratégia não suportada: {name or '<vazia>'}")
