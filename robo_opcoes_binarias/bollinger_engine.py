"""Núcleo Bollinger + padrões (port do Expert_BollingerCandles_Bridge)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .indicators import bollinger_bands, ema, guess_point_size, rsi

SignalMode = Literal[
    "touch",
    "touch_rsi",
    "touch_pattern",
    "touch_rsi_pattern",
]


@dataclass
class OhlcBar:
    ts: float  # epoch open time
    open: float
    high: float
    low: float
    close: float


@dataclass
class BollingerParams:
    period: int = 20
    deviation: float = 2.0
    signal_mode: SignalMode = "touch_pattern"
    near_tolerance_points: int = 5
    min_penetration_points: int = 20
    require_close_inside: bool = True
    touch_memory_bars: int = 2
    cooldown_enabled: bool = True
    cooldown_minutes: int = 15
    use_rsi: bool = False
    rsi_period: int = 19
    rsi_oversold: float = 28.0
    rsi_overbought: float = 72.0
    use_ema_trend: bool = True
    ema_period: int = 50
    ema_lookback: int = 40
    min_body_points: float = 8.0
    max_doji_body_points: float = 3.0
    hammer_wick_ratio: float = 2.0
    opposite_wick_max: float = 0.7
    enable_bullish_engulfing: bool = True
    enable_bearish_engulfing: bool = True
    enable_harami_alta: bool = True
    enable_harami_baixa: bool = True
    enable_hammer: bool = True
    enable_shooting_star: bool = True
    enable_doji: bool = True
    enable_piercing: bool = True
    enable_dark_cloud: bool = True
    enable_morning_star: bool = True
    enable_evening_star: bool = True
    invert_direction: bool = False


@dataclass
class BollingerSignal:
    direction: str  # call | put
    pattern: str
    band_price: float
    touch_bar_ts: float
    signal_bar_ts: float
    candle_open: float  # open da vela de entrada (ativa)
    anchor_price: float


@dataclass
class _TouchState:
    active: bool = False
    bars_left: int = 0
    band_price: float = 0.0
    bar_ts: float = 0.0


@dataclass
class BollingerSymbolEngine:
    symbol: str
    params: BollingerParams = field(default_factory=BollingerParams)
    _lower: _TouchState = field(default_factory=_TouchState)
    _upper: _TouchState = field(default_factory=_TouchState)
    _last_closed_ts: float = 0.0
    _last_signal_bar_ts: float = 0.0
    _last_emit_monotonic: float = 0.0

    def on_closed_bars(self, bars: list[OhlcBar], *, now_monotonic: float) -> BollingerSignal | None:
        """Analisa o último candle fechado. `bars` em ordem cronológica (sem a vela formando)."""
        need = max(10, int(self.params.period) + 5, int(self.params.ema_period) + int(self.params.ema_lookback) + 2)
        if len(bars) < need:
            return None
        closed = bars[-1]
        if closed.ts <= 0:
            return None
        if self._last_closed_ts and float(closed.ts) <= float(self._last_closed_ts):
            return None

        # Envelhece memória de toque a cada novo fechamento
        self._age_touches()
        self._last_closed_ts = float(closed.ts)

        if self._last_signal_bar_ts and float(closed.ts) == float(self._last_signal_bar_ts):
            return None

        closes = [float(b.close) for b in bars]
        upper_s, _mid_s, lower_s = bollinger_bands(
            closes, period=int(self.params.period), deviation=float(self.params.deviation)
        )
        idx = len(bars) - 1
        upper = upper_s[idx]
        lower = lower_s[idx]
        if upper is None or lower is None or upper <= 0 or lower <= 0:
            return None

        point = guess_point_size(float(closed.close))
        touched_lower = self._touches_lower(bars[idx], float(lower), point)
        touched_upper = self._touches_upper(bars[idx], float(upper), point)

        if touched_lower:
            self._lower = _TouchState(
                active=True,
                bars_left=max(1, int(self.params.touch_memory_bars)),
                band_price=float(lower),
                bar_ts=float(closed.ts),
            )
        if touched_upper:
            self._upper = _TouchState(
                active=True,
                bars_left=max(1, int(self.params.touch_memory_bars)),
                band_price=float(upper),
                bar_ts=float(closed.ts),
            )

        mode = str(self.params.signal_mode or "touch_rsi_pattern").strip().lower()
        sig: BollingerSignal | None = None

        if mode in {"touch", "touch_rsi"}:
            pattern = "touch" if mode == "touch" else "rsi"
            if (
                touched_lower
                and self._trend_allows("call", bars)
                and self._mode_allows("call", closes)
            ):
                sig = self._build("call", pattern, float(lower), float(closed.ts), closed)
            elif (
                touched_upper
                and self._trend_allows("put", bars)
                and self._mode_allows("put", closes)
            ):
                sig = self._build("put", pattern, float(upper), float(closed.ts), closed)
        else:
            # touch_pattern | touch_rsi_pattern
            pattern_out: list[str] = []
            if (
                self._lower.active
                and self._trend_allows("call", bars)
                and self._is_bullish(bars, pattern_out)
                and self._mode_allows("call", closes)
            ):
                pattern = pattern_out[0] if pattern_out else "pattern"
                sig = self._build(
                    "call",
                    pattern,
                    float(self._lower.band_price or lower),
                    float(self._lower.bar_ts or closed.ts),
                    closed,
                )
            else:
                pattern_out = []
                if (
                    self._upper.active
                    and self._trend_allows("put", bars)
                    and self._is_bearish(bars, pattern_out)
                    and self._mode_allows("put", closes)
                ):
                    pattern = pattern_out[0] if pattern_out else "pattern"
                    sig = self._build(
                        "put",
                        pattern,
                        float(self._upper.band_price or upper),
                        float(self._upper.bar_ts or closed.ts),
                        closed,
                    )

        if sig is None:
            return None

        if self.params.cooldown_enabled and self._last_emit_monotonic > 0:
            wait_s = max(0, int(self.params.cooldown_minutes)) * 60
            if wait_s > 0 and (now_monotonic - self._last_emit_monotonic) < wait_s:
                return None

        if self.params.invert_direction:
            sig.direction = "put" if sig.direction == "call" else "call"

        # Limpa memória do lado disparado
        if sig.direction == "call":
            self._lower = _TouchState()
        else:
            self._upper = _TouchState()

        self._last_signal_bar_ts = float(closed.ts)
        self._last_emit_monotonic = float(now_monotonic)
        # candle_open: abertura da vela ATIVA (próxima) — se não houver, usa close do sinal
        # O caller pode sobrescrever com open da vela formando.
        return sig

    def _build(
        self, direction: str, pattern: str, band: float, touch_ts: float, closed: OhlcBar
    ) -> BollingerSignal:
        return BollingerSignal(
            direction=direction,
            pattern=pattern,
            band_price=float(band),
            touch_bar_ts=float(touch_ts),
            signal_bar_ts=float(closed.ts),
            candle_open=float(closed.close),  # placeholder; analyzer seta open da vela atual
            anchor_price=float(closed.low if direction == "call" else closed.high),
        )

    def _age_touches(self) -> None:
        if self._lower.active:
            self._lower.bars_left -= 1
            if self._lower.bars_left <= 0:
                self._lower = _TouchState()
        if self._upper.active:
            self._upper.bars_left -= 1
            if self._upper.bars_left <= 0:
                self._upper = _TouchState()

    def _touches_lower(self, bar: OhlcBar, lower: float, point: float) -> bool:
        near = max(0, int(self.params.near_tolerance_points)) * point
        pen = max(0, int(self.params.min_penetration_points)) * point
        if float(bar.low) > (lower + near):
            return False
        if pen > 0.0 and float(bar.low) > (lower - pen):
            return False
        if self.params.require_close_inside and float(bar.close) < lower:
            return False
        return True

    def _touches_upper(self, bar: OhlcBar, upper: float, point: float) -> bool:
        near = max(0, int(self.params.near_tolerance_points)) * point
        pen = max(0, int(self.params.min_penetration_points)) * point
        if float(bar.high) < (upper - near):
            return False
        if pen > 0.0 and float(bar.high) < (upper + pen):
            return False
        if self.params.require_close_inside and float(bar.close) > upper:
            return False
        return True

    def _mode_allows(self, direction: str, closes: list[float]) -> bool:
        mode = str(self.params.signal_mode or "").strip().lower()
        needs_rsi = mode in {"touch_rsi", "touch_rsi_pattern"}
        if not needs_rsi:
            return True
        if not self.params.use_rsi:
            return True
        val = rsi(closes, period=int(self.params.rsi_period))
        if val is None:
            return False
        if direction == "call":
            return float(val) <= float(self.params.rsi_oversold)
        return float(val) >= float(self.params.rsi_overbought)

    def _trend_allows(self, direction: str, bars: list[OhlcBar]) -> bool:
        if not self.params.use_ema_trend:
            return True
        closes = [float(b.close) for b in bars]
        period = max(2, int(self.params.ema_period))
        lookback = max(1, int(self.params.ema_lookback))
        series = ema(closes, period)
        idx = len(closes) - 1
        prev_i = idx - lookback
        if prev_i < 0 or series[idx] is None or series[prev_i] is None:
            return True
        slow_now = float(series[idx])
        slow_prev = float(series[prev_i])
        close_now = float(closes[idx])
        slope = slow_now - slow_prev
        if close_now > slow_now and slope >= 0.0:
            trend = 1
        elif close_now < slow_now and slope <= 0.0:
            trend = -1
        else:
            return True
        if direction == "call":
            return trend > 0
        return trend < 0

    def _point(self, bars: list[OhlcBar]) -> float:
        return guess_point_size(float(bars[-1].close))

    def _body_points(self, bar: OhlcBar, point: float) -> float:
        return abs(float(bar.close) - float(bar.open)) / point

    def _body_size(self, bar: OhlcBar) -> float:
        return abs(float(bar.close) - float(bar.open))

    def _upper_wick(self, bar: OhlcBar) -> float:
        top = max(float(bar.open), float(bar.close))
        return max(0.0, float(bar.high) - top)

    def _lower_wick(self, bar: OhlcBar) -> float:
        bottom = min(float(bar.open), float(bar.close))
        return max(0.0, bottom - float(bar.low))

    def _is_bullish(self, bars: list[OhlcBar], pattern_out: list[str]) -> bool:
        p = self.params
        point = self._point(bars)
        i = len(bars) - 1
        cur = bars[i]
        if p.enable_bullish_engulfing and i >= 1 and self._bullish_engulfing(bars[i], bars[i - 1], point):
            pattern_out.append("bullish_engulfing")
            return True
        if p.enable_harami_alta and i >= 1 and self._harami_alta(bars[i], bars[i - 1], point):
            pattern_out.append("harami_alta")
            return True
        if p.enable_piercing and i >= 1 and self._piercing(bars[i], bars[i - 1], point):
            pattern_out.append("piercing_line")
            return True
        if p.enable_morning_star and i >= 2 and self._morning_star(bars[i], bars[i - 1], bars[i - 2], point):
            pattern_out.append("morning_star")
            return True
        if p.enable_hammer and self._hammer(cur, point):
            pattern_out.append("hammer")
            return True
        if p.enable_doji and self._doji(cur, point):
            pattern_out.append("doji")
            return True
        return False

    def _is_bearish(self, bars: list[OhlcBar], pattern_out: list[str]) -> bool:
        p = self.params
        point = self._point(bars)
        i = len(bars) - 1
        cur = bars[i]
        if p.enable_bearish_engulfing and i >= 1 and self._bearish_engulfing(bars[i], bars[i - 1], point):
            pattern_out.append("bearish_engulfing")
            return True
        if p.enable_harami_baixa and i >= 1 and self._harami_baixa(bars[i], bars[i - 1], point):
            pattern_out.append("harami_baixa")
            return True
        if p.enable_dark_cloud and i >= 1 and self._dark_cloud(bars[i], bars[i - 1], point):
            pattern_out.append("dark_cloud_cover")
            return True
        if p.enable_evening_star and i >= 2 and self._evening_star(bars[i], bars[i - 1], bars[i - 2], point):
            pattern_out.append("evening_star")
            return True
        if p.enable_shooting_star and self._shooting_star(cur, point):
            pattern_out.append("shooting_star")
            return True
        if p.enable_doji and self._doji(cur, point):
            pattern_out.append("doji")
            return True
        return False

    def _bullish_engulfing(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close <= c1.open or c2.close >= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        return c1.open <= c2.close and c1.close >= c2.open

    def _bearish_engulfing(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close >= c1.open or c2.close <= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        return c1.open >= c2.close and c1.close <= c2.open

    def _harami_alta(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close <= c1.open or c2.close >= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        prev_hi, prev_lo = max(c2.open, c2.close), min(c2.open, c2.close)
        cur_hi, cur_lo = max(c1.open, c1.close), min(c1.open, c1.close)
        return cur_hi <= prev_hi and cur_lo >= prev_lo

    def _harami_baixa(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close >= c1.open or c2.close <= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        prev_hi, prev_lo = max(c2.open, c2.close), min(c2.open, c2.close)
        cur_hi, cur_lo = max(c1.open, c1.close), min(c1.open, c1.close)
        return cur_hi <= prev_hi and cur_lo >= prev_lo

    def _hammer(self, bar: OhlcBar, point: float) -> bool:
        body = self._body_size(bar)
        if body < self.params.min_body_points * point:
            return False
        return (
            self._lower_wick(bar) >= body * self.params.hammer_wick_ratio
            and self._upper_wick(bar) <= body * self.params.opposite_wick_max
        )

    def _shooting_star(self, bar: OhlcBar, point: float) -> bool:
        body = self._body_size(bar)
        if body < self.params.min_body_points * point:
            return False
        return (
            self._upper_wick(bar) >= body * self.params.hammer_wick_ratio
            and self._lower_wick(bar) <= body * self.params.opposite_wick_max
        )

    def _doji(self, bar: OhlcBar, point: float) -> bool:
        if self._body_points(bar, point) > max(0.0, self.params.max_doji_body_points):
            return False
        rng = (float(bar.high) - float(bar.low)) / point
        return rng > self._body_points(bar, point)

    def _piercing(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close <= c1.open or c2.close >= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        mid = (c2.open + c2.close) * 0.5
        if c1.close <= mid or c1.close >= c2.open or c1.open > c2.close:
            return False
        return True

    def _dark_cloud(self, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        if c1.close >= c1.open or c2.close <= c2.open:
            return False
        if self._body_points(c1, point) < self.params.min_body_points:
            return False
        if self._body_points(c2, point) < self.params.min_body_points:
            return False
        mid = (c2.open + c2.close) * 0.5
        if c1.close >= mid or c1.close <= c2.open or c1.open < c2.close:
            return False
        return True

    def _morning_star(self, c0: OhlcBar, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        body0 = self._body_points(c0, point)
        body1 = self._body_points(c1, point)
        body2 = self._body_points(c2, point)
        small = max(self.params.max_doji_body_points * 2.0, self.params.min_body_points * 0.6)
        if c0.close <= c0.open or c2.close >= c2.open:
            return False
        if body0 < self.params.min_body_points or body2 < self.params.min_body_points:
            return False
        if body1 > small:
            return False
        if min(c1.open, c1.close) > c2.close:
            return False
        if c0.close <= ((c2.open + c2.close) * 0.5):
            return False
        return True

    def _evening_star(self, c0: OhlcBar, c1: OhlcBar, c2: OhlcBar, point: float) -> bool:
        body0 = self._body_points(c0, point)
        body1 = self._body_points(c1, point)
        body2 = self._body_points(c2, point)
        small = max(self.params.max_doji_body_points * 2.0, self.params.min_body_points * 0.6)
        if c0.close >= c0.open or c2.close <= c2.open:
            return False
        if body0 < self.params.min_body_points or body2 < self.params.min_body_points:
            return False
        if body1 > small:
            return False
        if max(c1.open, c1.close) < c2.close:
            return False
        if c0.close >= ((c2.open + c2.close) * 0.5):
            return False
        return True
