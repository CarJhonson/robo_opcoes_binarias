from __future__ import annotations

from collections.abc import Iterable, Sequence
import math


def rsi(closes: Iterable[float], period: int = 14) -> float | None:
    closes_list = list(closes)
    if period <= 0:
        raise ValueError("period must be > 0")
    if len(closes_list) < period + 1:
        return None

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        delta = closes_list[i] - closes_list[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses += -delta

    avg_gain = gains / period
    avg_loss = losses / period

    for i in range(period + 1, len(closes_list)):
        delta = closes_list[i] - closes_list[i - 1]
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def sma(values: Sequence[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    window = 0.0
    for i, v in enumerate(values):
        window += float(v)
        if i >= period:
            window -= float(values[i - period])
        if i + 1 >= period:
            out[i] = window / float(period)
    return out


def stdev_population(values: Sequence[float], period: int) -> list[float | None]:
    """Desvio amostral alinhado ao iBands do MT (population / N)."""
    out: list[float | None] = [None] * len(values)
    if period <= 1 or len(values) < period:
        return out
    for i in range(period - 1, len(values)):
        chunk = [float(values[j]) for j in range(i - period + 1, i + 1)]
        mean = sum(chunk) / float(period)
        var = sum((x - mean) ** 2 for x in chunk) / float(period)
        out[i] = math.sqrt(max(0.0, var))
    return out


def bollinger_bands(
    closes: Sequence[float],
    *,
    period: int = 20,
    deviation: float = 2.0,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    mid = sma(closes, period)
    sd = stdev_population(closes, period)
    upper: list[float | None] = [None] * len(closes)
    lower: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if mid[i] is None or sd[i] is None:
            continue
        upper[i] = float(mid[i]) + float(deviation) * float(sd[i])
        lower[i] = float(mid[i]) - float(deviation) * float(sd[i])
    return upper, mid, lower


def ema(closes: Sequence[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if period <= 0 or not closes:
        return out
    alpha = 2.0 / (float(period) + 1.0)
    seed = 0.0
    for i in range(min(period, len(closes))):
        seed += float(closes[i])
        if i + 1 == period:
            out[i] = seed / float(period)
    if out[period - 1] is None and len(closes) >= period:
        out[period - 1] = seed / float(period)
    start = period - 1
    if start < 0 or out[start] is None:
        return out
    prev = float(out[start])
    for i in range(start + 1, len(closes)):
        prev = alpha * float(closes[i]) + (1.0 - alpha) * prev
        out[i] = prev
    return out


def guess_point_size(price: float) -> float:
    p = abs(float(price or 0.0))
    if p <= 0:
        return 0.00001
    if p >= 200:
        return 0.01
    if p >= 20:
        return 0.001
    if p >= 2:
        return 0.0001
    return 0.00001

