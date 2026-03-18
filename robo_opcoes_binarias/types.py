from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Direction(Enum):
    CALL = "call"
    PUT = "put"


@dataclass(frozen=True)
class Candle:
    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


@dataclass(frozen=True)
class Order:
    symbol: str
    direction: Direction
    stake: float
    duration_seconds: int
    placed_at: datetime


@dataclass(frozen=True)
class TradeResult:
    order: Order
    won: bool
    payout: float
    profit: float
    settled_at: datetime


@dataclass(frozen=True)
class TradeSignal:
    direction: Direction
    reason: str | None = None
