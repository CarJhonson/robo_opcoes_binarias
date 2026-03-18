from __future__ import annotations

import unittest

from robo_opcoes_binarias.indicators import rsi


class TestRsi(unittest.TestCase):
    def test_returns_none_with_insufficient_data(self) -> None:
        self.assertIsNone(rsi([1.0, 2.0, 3.0], period=14))

    def test_rsi_increasing_tends_high(self) -> None:
        closes = [float(i) for i in range(1, 40)]
        value = rsi(closes, period=14)
        self.assertIsNotNone(value)
        assert value is not None
        self.assertGreater(value, 70.0)

    def test_rsi_decreasing_tends_low(self) -> None:
        closes = [float(i) for i in range(40, 1, -1)]
        value = rsi(closes, period=14)
        self.assertIsNotNone(value)
        assert value is not None
        self.assertLess(value, 30.0)

