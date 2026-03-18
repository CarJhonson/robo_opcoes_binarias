from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RiskState:
    step: int = 0
    cumulative_profit: float = 0.0


class RiskManager:
    def __init__(
        self,
        initial_stake: float,
        martingale_multiplier: float,
        max_martingale_steps: int,
        stop_loss: float,
        stop_win: float,
    ):
        if initial_stake <= 0:
            raise ValueError("initial_stake must be > 0")
        self._initial_stake = initial_stake
        self._multiplier = martingale_multiplier
        self._max_steps = max_martingale_steps
        self._stop_loss = stop_loss
        self._stop_win = stop_win
        self.state = RiskState()

    def next_stake(self) -> float:
        return self._initial_stake * (self._multiplier ** self.state.step)

    def record_trade(self, profit: float) -> None:
        self.state.cumulative_profit += profit
        if profit < 0:
            self.state.step = min(self.state.step + 1, self._max_steps)
        else:
            self.state.step = 0

    def should_stop(self) -> bool:
        if self._stop_win is not None and self.state.cumulative_profit >= self._stop_win:
            return True
        if self._stop_loss is not None and self.state.cumulative_profit <= -abs(self._stop_loss):
            return True
        return False

