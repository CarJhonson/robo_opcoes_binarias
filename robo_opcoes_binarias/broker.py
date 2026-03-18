from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .types import Candle, Direction, Order, TradeResult


class Broker:
    def connect(self) -> None:
        return None

    def get_candles(self, symbol: str, timeframe_seconds: int, limit: int) -> list[Candle]:
        raise NotImplementedError

    def place_order(
        self,
        symbol: str,
        direction: Direction,
        stake: float,
        duration_seconds: int,
        payout: float,
        now: datetime,
    ) -> TradeResult:
        raise NotImplementedError


@dataclass(frozen=True)
class CsvCandleSource:
    csv_path: Path
    time_column: str = "time"
    open_column: str = "open"
    high_column: str = "high"
    low_column: str = "low"
    close_column: str = "close"
    volume_column: str | None = "volume"

    def load(self) -> list[Candle]:
        candles: list[Candle] = []
        with self.csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                t = row.get(self.time_column)
                if t is None:
                    continue
                dt = _parse_datetime(t)
                candles.append(
                    Candle(
                        time=dt,
                        open=float(row[self.open_column]),
                        high=float(row[self.high_column]),
                        low=float(row[self.low_column]),
                        close=float(row[self.close_column]),
                        volume=float(row[self.volume_column]) if self.volume_column and row.get(self.volume_column) else None,
                    )
                )
        candles.sort(key=lambda c: c.time)
        return candles


class PaperBroker(Broker):
    def __init__(self, candles: list[Candle]):
        if not candles:
            raise ValueError("candles vazio")
        self._candles = candles
        self._cursor = 0

    def get_candles(self, symbol: str, timeframe_seconds: int, limit: int) -> list[Candle]:
        start = max(0, self._cursor - limit + 1)
        return self._candles[start : self._cursor + 1]

    def advance(self) -> Candle | None:
        if self._cursor >= len(self._candles) - 1:
            return None
        self._cursor += 1
        return self._candles[self._cursor]

    def current_time(self) -> datetime:
        return self._candles[self._cursor].time

    def place_order(
        self,
        symbol: str,
        direction: Direction,
        stake: float,
        duration_seconds: int,
        payout: float,
        now: datetime,
    ) -> TradeResult:
        order = Order(
            symbol=symbol,
            direction=direction,
            stake=stake,
            duration_seconds=duration_seconds,
            placed_at=now,
        )

        settle_at = now + timedelta(seconds=duration_seconds)
        entry_price = self._candles[self._cursor].close
        settle_index = self._find_time_index(settle_at)
        settle_price = self._candles[settle_index].close

        won = (settle_price > entry_price and direction == Direction.CALL) or (
            settle_price < entry_price and direction == Direction.PUT
        )

        profit = stake * payout if won else -stake
        return TradeResult(
            order=order,
            won=won,
            payout=payout,
            profit=profit,
            settled_at=self._candles[settle_index].time,
        )

    def _find_time_index(self, target: datetime) -> int:
        i = self._cursor
        while i < len(self._candles) - 1 and self._candles[i].time < target:
            i += 1
        return i


def _parse_datetime(value: str) -> datetime:
    v = value.strip()
    try:
        if v.isdigit():
            return datetime.fromtimestamp(int(v), tz=UTC)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:
        return datetime.strptime(v, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)

