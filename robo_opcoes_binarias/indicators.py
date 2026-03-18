from __future__ import annotations

from collections.abc import Iterable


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

