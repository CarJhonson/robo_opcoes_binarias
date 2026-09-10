"""Analisa gráficos IQ via API (Bollinger) e emite sinais ARM/EXECUTE ao Copy Trader."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from .bollinger_engine import BollingerParams, BollingerSignal, BollingerSymbolEngine, OhlcBar, SignalMode
from .iq_api_broker import IqApiBroker, normalize_iq_active
from . import iq_chart_status as chart_status

logger = logging.getLogger(__name__)

StopFn = Callable[[], bool]
SignalFn = Callable[[dict], None]


def _tf_to_seconds(tf: str) -> int:
    s = str(tf or "M5").strip().upper().replace(" ", "")
    if s.endswith("M") and s[:-1].isdigit():
        return max(60, int(s[:-1]) * 60)
    if s.isdigit():
        n = int(s)
        if n in (1, 5, 15, 30):
            return n * 60
        if n >= 60:
            return n
    return 300


def _pip_size(symbol: str) -> float:
    compact = "".join(ch for ch in str(symbol or "").upper() if ch.isalnum())
    if compact.endswith("JPY") or "JPY" in compact:
        return 0.01
    return 0.0001


@dataclass
class IqChartAnalyzerConfig:
    timeframe: str = "M5"
    poll_seconds: float = 2.0
    candle_count: int = 140
    assets_csv: str = ""
    assets_auto_otc: bool = True
    assets_scope: str = "all"  # all | otc | non_otc
    refresh_assets_seconds: float = 300.0
    smart_entry_enabled: bool = True
    smart_entry_offset_pips: float = 2.0
    smart_entry_max_wait_seconds: float = 0.0
    smart_entry_poll_seconds: float = 0.25
    bollinger: BollingerParams | None = None


def _normalize_assets_scope(raw: str | None) -> str:
    s = str(raw or "all").strip().lower()
    if s in {"all", "todos", "everything", "market+otc", "all_open"}:
        return "all"
    if s in {"otc", "only_otc", "somente_otc", "otc_only"}:
        return "otc"
    if s in {"non_otc", "no_otc", "sem_otc", "somente_sem_otc", "market", "open"}:
        return "non_otc"
    if s in {"selected", "manual", "csv", "lista", "only_csv", "csv_only", "somente_lista"}:
        return "selected"
    return "all"


def _filter_assets_by_scope(assets: list[str], scope: str) -> list[str]:
    scope_n = _normalize_assets_scope(scope)
    if scope_n == "selected":
        return list(assets)
    out: list[str] = []
    for a in assets:
        is_otc = "OTC" in str(a or "").upper()
        if scope_n == "otc" and not is_otc:
            continue
        if scope_n == "non_otc" and is_otc:
            continue
        out.append(a)
    return out


class IqChartAnalyzer:
    def __init__(
        self,
        broker: IqApiBroker,
        cfg: IqChartAnalyzerConfig,
        *,
        on_whatsapp: Callable[[str], None] | None = None,
    ) -> None:
        self._broker = broker
        self._cfg = cfg
        self._bb = cfg.bollinger or BollingerParams()
        self._engines: dict[str, BollingerSymbolEngine] = {}
        self._assets: list[str] = []
        self._assets_loaded_at = 0.0
        self._size = _tf_to_seconds(cfg.timeframe)
        self._tf_label = str(cfg.timeframe or "M5").strip().upper() or "M5"
        self._on_whatsapp = on_whatsapp
        self._last_heartbeat_monotonic = 0.0
        self._scan_cycles = 0

    def _parse_csv_assets(self) -> list[str]:
        raw = str(self._cfg.assets_csv or "").strip()
        if not raw:
            return []
        out: list[str] = []
        for part in raw.replace(";", ",").split(","):
            a = normalize_iq_active(part.strip())
            if a:
                out.append(a)
        return out

    def refresh_assets(self, *, force: bool = False) -> list[str]:
        now = time.monotonic()
        if (
            not force
            and self._assets
            and (now - self._assets_loaded_at) < float(self._cfg.refresh_assets_seconds or 300)
        ):
            return self._assets

        csv_assets = self._parse_csv_assets()
        scope = _normalize_assets_scope(self._cfg.assets_scope)
        # Escopo "selected" = só a lista CSV (ignora auto-descoberta)
        use_auto = bool(self._cfg.assets_auto_otc) and scope != "selected"
        auto: list[str] = []
        if use_auto:
            try:
                try:
                    chart_status.update_status(
                        phase="scanning",
                        message="Listando ativos abertos na IQ (rápido)…",
                    )
                except Exception:
                    pass
                # Evita get_all_open_time (digitais ~30s+ / pode travar).
                if hasattr(self._broker, "list_open_actives_for_trade"):
                    auto = self._broker.list_open_actives_for_trade(scope=scope if scope != "selected" else "all")
                else:
                    auto = self._broker.list_open_actives(otc_only=(scope == "otc"))
                    auto = _filter_assets_by_scope(auto, scope)
                otc_n = sum(1 for a in auto if "OTC" in a.upper())
                scope_label = {
                    "all": "todos (mercado+OTC)",
                    "otc": "somente OTC",
                    "non_otc": "somente sem OTC",
                    "selected": "somente lista",
                }.get(scope, scope)
                logger.info(
                    "IQ Chart: %d ativos abertos no escopo '%s' (%d OTC + %d mercado).",
                    len(auto),
                    scope_label,
                    otc_n,
                    max(0, len(auto) - otc_n),
                )
            except Exception as e:
                logger.warning("IQ Chart: falha ao listar ativos abertos: %s", e)
                try:
                    chart_status.note_error(f"Falha listando ativos: {e}")
                except Exception:
                    pass

        merged: list[str] = []
        seen: set[str] = set()
        # Em selected, CSV manda (sem filtro otc); nos demais, CSV passa pelo mesmo escopo
        csv_part = csv_assets if scope == "selected" else _filter_assets_by_scope(csv_assets, scope)
        for a in csv_part + auto:
            key = a.upper()
            if key in seen:
                continue
            seen.add(key)
            merged.append(a)

        if not merged:
            if scope == "selected":
                logger.error(
                    "IQ Chart: escopo=somente lista, mas bb_assets_csv está vazio. "
                    "Informe ao menos um ativo (ex.: EURUSD-OTC,GBPUSD-OTC)."
                )
                self._assets = []
                self._assets_loaded_at = now
                return []
            # fallback mínimo conforme escopo
            if scope == "otc":
                merged = ["EURUSD-OTC", "GBPUSD-OTC", "USDJPY-OTC"]
            elif scope == "non_otc":
                merged = ["EURUSD", "GBPUSD", "USDJPY"]
            else:
                merged = ["EURUSD-OTC", "GBPUSD-OTC", "USDJPY-OTC", "EURUSD", "GBPUSD"]
            logger.warning("IQ Chart: nenhum ativo aberto; usando fallback %s", merged)

        self._assets = merged
        self._assets_loaded_at = now
        for a in merged:
            if a not in self._engines:
                self._engines[a] = BollingerSymbolEngine(symbol=a, params=self._bb)
        preview = ", ".join(merged[:12])
        if len(merged) > 12:
            preview += f" … (+{len(merged) - 12})"
        mode_txt = "lista manual" if scope == "selected" else "auto+lista"
        logger.info("IQ Chart: monitorando %d ativo(s) [%s]: %s", len(merged), mode_txt, preview)
        return merged

    def _engine(self, active: str) -> BollingerSymbolEngine:
        if active not in self._engines:
            self._engines[active] = BollingerSymbolEngine(symbol=active, params=self._bb)
        return self._engines[active]

    def scan_once(self, emit_signal: SignalFn) -> None:
        assets = self.refresh_assets()
        self._scan_cycles += 1
        now_m = time.monotonic()
        try:
            chart_status.begin_cycle(cycle=int(self._scan_cycles), assets_total=len(assets))
        except Exception:
            pass
        if self._last_heartbeat_monotonic <= 0 or (now_m - self._last_heartbeat_monotonic) >= 60.0:
            self._last_heartbeat_monotonic = now_m
            logger.info(
                "IQ Chart: varrendo %d ativo(s) | escopo=%s | tf=%s | ciclo=%d | aguardando setup Bollinger…",
                len(assets),
                _normalize_assets_scope(self._cfg.assets_scope),
                self._tf_label,
                int(self._scan_cycles),
            )
        total = len(assets)
        for idx, active in enumerate(assets, start=1):
            try:
                try:
                    chart_status.set_scanning(
                        active,
                        index=idx,
                        total=total,
                        cycle=int(self._scan_cycles),
                    )
                except Exception:
                    pass
                self._scan_asset(active, emit_signal)
            except Exception as e:
                logger.debug("IQ Chart: erro em %s: %s", active, e)
                try:
                    chart_status.note_error(f"{active}: {e}")
                except Exception:
                    pass

    def _scan_asset(self, active: str, emit_signal: SignalFn) -> None:
        rows = self._broker.get_candles(
            active,
            size_seconds=self._size,
            count=int(self._cfg.candle_count),
            prefer_otc=True if "OTC" in active.upper() else None,
            include_current=True,
        )
        if len(rows) < 40:
            return
        # separa vela formando (se houver) das fechadas
        size = float(self._size)
        now = time.time()
        forming = None
        closed_rows = rows
        if now - float(rows[-1]["ts"]) < size - 1.0:
            forming = rows[-1]
            closed_rows = rows[:-1]
        if len(closed_rows) < 40:
            return

        try:
            chart_status.note_asset_scanned(active)
            paper_res = chart_status.settle_paper_if_ready(active, closed_bars=closed_rows)
            if paper_res in {"win", "loss"}:
                logger.info("IQ Chart paper: %s %s", active, paper_res.upper())
        except Exception as e:
            logger.debug("IQ Chart status/paper %s: %s", active, e)

        bars = [
            OhlcBar(
                ts=float(r["ts"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
            )
            for r in closed_rows
        ]
        eng = self._engine(active)
        sig = eng.on_closed_bars(bars, now_monotonic=time.monotonic())
        if sig is None:
            return

        candle_open = float(forming["open"]) if forming else float(sig.candle_open)
        if forming:
            sig.candle_open = candle_open
        entry_bar_ts = float(forming["ts"]) if forming else float(sig.signal_bar_ts)

        logger.info(
            "IQ Chart sinal: %s %s pattern=%s banda=%.5f open=%.5f tf=%s",
            active,
            sig.direction.upper(),
            sig.pattern,
            sig.band_price,
            candle_open,
            self._tf_label,
        )
        signal_key = f"bb_iq_{active}_{sig.direction}_{int(sig.signal_bar_ts)}_{sig.pattern}"
        try:
            chart_status.note_signal(
                active,
                direction=sig.direction,
                pattern=sig.pattern,
                signal_key=signal_key,
                entry_bar_ts=entry_bar_ts,
            )
        except Exception:
            pass
        if self._on_whatsapp is not None:
            try:
                self._on_whatsapp(
                    f"📡 SINAL IQ CHART\nAtivo: {active}\nDireção: {sig.direction.upper()}\n"
                    f"Padrão: {sig.pattern}\nTF: {self._tf_label}\n"
                    f"{'Entrada inteligente: aguardando taxa…' if self._cfg.smart_entry_enabled else 'Executando agora…'}"
                )
            except Exception as e:
                logger.debug("IQ Chart WhatsApp sinal: %s", e)
        self._emit_with_smart_entry(active, sig, emit_signal)

    def _emit_with_smart_entry(self, active: str, sig: BollingerSignal, emit_signal: SignalFn) -> None:
        ts = time.time()
        signal_key = f"bb_iq_{active}_{sig.direction}_{int(sig.signal_bar_ts)}_{sig.pattern}"
        base = {
            "symbol": active,
            "direction": sig.direction,
            "timeframe": self._tf_label,
            "tf": self._tf_label,
            "timestamp": ts,
            "ts": ts,
            "fonte": "bollinger",
            "source": "iq_api_chart",
            "pattern": sig.pattern,
            "band_price": float(sig.band_price),
            "candle_open": float(sig.candle_open),
            "signal_key": signal_key,
            "level_id": f"bb_{sig.pattern}",
        }

        if not self._cfg.smart_entry_enabled:
            payload = dict(base)
            payload["action"] = "execute"
            emit_signal(payload)
            return

        arm = dict(base)
        arm["action"] = "arm"
        emit_signal(arm)

        hit, entry_px = self._wait_smart_entry(active, sig.direction, float(sig.candle_open))
        if hit:
            exe = dict(base)
            exe["action"] = "execute"
            exe["timestamp"] = time.time()
            exe["ts"] = exe["timestamp"]
            if entry_px is not None:
                exe["entry_price"] = float(entry_px)
            emit_signal(exe)
            return

        cancel = dict(base)
        cancel["action"] = "cancel"
        cancel["cancel_reason"] = "smart_entry_timeout"
        cancel["timestamp"] = time.time()
        cancel["ts"] = cancel["timestamp"]
        emit_signal(cancel)

    def _wait_smart_entry(
        self, active: str, direction: str, candle_open: float
    ) -> tuple[bool, float | None]:
        pip = _pip_size(active)
        offset = max(0.0, float(self._cfg.smart_entry_offset_pips or 0.0)) * pip
        direction = str(direction or "").strip().lower()
        if direction == "call":
            target = float(candle_open) - offset
        else:
            target = float(candle_open) + offset

        max_wait = float(self._cfg.smart_entry_max_wait_seconds or 0.0)
        if max_wait <= 0:
            # até o fim da vela atual
            rem = self._size - (time.time() % self._size)
            max_wait = max(5.0, rem - 1.0)
        poll = max(0.1, float(self._cfg.smart_entry_poll_seconds or 0.25))
        deadline = time.monotonic() + max_wait

        logger.info(
            "IQ Chart smart entry: %s %s open=%.5f alvo=%.5f wait<=%.1fs",
            active,
            direction.upper(),
            candle_open,
            target,
            max_wait,
        )
        try:
            chart_status.set_smart_entry(
                active,
                direction=direction,
                message=f"Smart entry {active} {direction.upper()} alvo={target:.5f}",
            )
        except Exception:
            pass
        while time.monotonic() < deadline:
            try:
                px = self._broker.get_price(active, prefer_otc=True if "OTC" in active.upper() else None)
            except Exception:
                px = None
            if px is not None and px > 0:
                if direction == "call" and float(px) <= target:
                    return True, float(px)
                if direction == "put" and float(px) >= target:
                    return True, float(px)
            time.sleep(poll)

        logger.warning("IQ Chart smart entry: timeout %s %s", active, direction)
        return False, None

    def run_forever(self, emit_signal: SignalFn, should_stop: StopFn | None = None) -> None:
        logger.info(
            "IQ Chart Analyzer: iniciado tf=%s poll=%.1fs auto=%s escopo=%s smart_entry=%s",
            self._tf_label,
            float(self._cfg.poll_seconds),
            bool(self._cfg.assets_auto_otc),
            _normalize_assets_scope(self._cfg.assets_scope),
            bool(self._cfg.smart_entry_enabled),
        )
        try:
            chart_status.mark_running(
                tf=self._tf_label,
                scope=_normalize_assets_scope(self._cfg.assets_scope),
                poll_seconds=float(self._cfg.poll_seconds or 2.0),
                message="IQ Chart Analyzer iniciado",
            )
        except Exception:
            pass
        try:
            chart_status.update_status(message="Preparando lista de ativos…")
        except Exception:
            pass
        try:
            assets0 = self.refresh_assets(force=True)
            try:
                chart_status.update_status(
                    message=f"Pronto — {len(assets0)} ativo(s). Iniciando varredura…",
                    assets_total=len(assets0),
                )
            except Exception:
                pass
        except Exception as e:
            logger.error("IQ Chart Analyzer: refresh_assets falhou: %s", e)
            try:
                chart_status.note_error(f"refresh_assets: {e}")
            except Exception:
                pass
        try:
            while True:
                if should_stop is not None:
                    try:
                        if should_stop():
                            logger.info("IQ Chart Analyzer: encerrando (stop).")
                            return
                    except Exception:
                        pass
                try:
                    self.scan_once(emit_signal)
                except Exception as e:
                    logger.error("IQ Chart Analyzer: ciclo falhou: %s", e)
                    try:
                        chart_status.note_error(str(e))
                    except Exception:
                        pass
                time.sleep(max(0.5, float(self._cfg.poll_seconds or 2.0)))
        finally:
            try:
                chart_status.mark_stopped("IQ Chart Analyzer encerrado")
            except Exception:
                pass


def params_from_gui(gui) -> BollingerParams:
    mode_raw = str(getattr(gui, "bb_signal_mode", "touch_pattern") or "touch_pattern").strip().lower()
    mode_map: dict[str, SignalMode] = {
        "touch": "touch",
        "touch_only": "touch",
        "touch_rsi": "touch_rsi",
        "touch_pattern": "touch_pattern",
        "touch_rsi_pattern": "touch_rsi_pattern",
        "0": "touch",
        "1": "touch_rsi",
        "2": "touch_pattern",
        "3": "touch_rsi_pattern",
    }
    mode = mode_map.get(mode_raw, "touch_pattern")
    return BollingerParams(
        period=int(getattr(gui, "bb_period", 20) or 20),
        deviation=float(getattr(gui, "bb_deviation", 2.0) or 2.0),
        signal_mode=mode,
        near_tolerance_points=int(getattr(gui, "bb_near_tolerance_points", 5) or 5),
        min_penetration_points=int(getattr(gui, "bb_min_penetration_points", 20) or 20),
        require_close_inside=bool(getattr(gui, "bb_require_close_inside", True)),
        touch_memory_bars=int(getattr(gui, "bb_touch_memory_bars", 2) or 2),
        cooldown_enabled=bool(getattr(gui, "bb_cooldown_enabled", True)),
        cooldown_minutes=int(getattr(gui, "bb_cooldown_minutes", 15) or 15),
        use_rsi=bool(getattr(gui, "bb_use_rsi", False)),
        rsi_period=int(getattr(gui, "bb_rsi_period", 19) or 19),
        rsi_oversold=float(getattr(gui, "bb_rsi_oversold", 28.0) or 28.0),
        rsi_overbought=float(getattr(gui, "bb_rsi_overbought", 72.0) or 72.0),
        use_ema_trend=bool(getattr(gui, "bb_use_ema", True)),
        ema_period=int(getattr(gui, "bb_ema_period", 50) or 50),
        ema_lookback=int(getattr(gui, "bb_ema_lookback", 40) or 40),
    )


def analyzer_from_config(
    cfg,
    broker: IqApiBroker,
    *,
    on_whatsapp: Callable[[str], None] | None = None,
) -> IqChartAnalyzer:
    gui = getattr(cfg, "gui", None)
    acfg = IqChartAnalyzerConfig(
        timeframe=str(getattr(gui, "bb_timeframe", "M5") or "M5"),
        poll_seconds=float(getattr(gui, "bb_poll_seconds", 2.0) or 2.0),
        candle_count=int(getattr(gui, "bb_candle_count", 140) or 140),
        assets_csv=str(getattr(gui, "bb_assets_csv", "") or ""),
        assets_auto_otc=bool(getattr(gui, "bb_assets_auto_otc", True))
        and _normalize_assets_scope(getattr(gui, "bb_assets_scope", "all")) != "selected",
        assets_scope=_normalize_assets_scope(getattr(gui, "bb_assets_scope", "all")),
        refresh_assets_seconds=float(getattr(gui, "bb_refresh_assets_seconds", 300.0) or 300.0),
        smart_entry_enabled=bool(getattr(gui, "smart_entry_enabled", True)),
        smart_entry_offset_pips=float(getattr(gui, "smart_entry_offset_pips", 1.0) or 1.0),
        smart_entry_max_wait_seconds=float(getattr(gui, "smart_entry_max_wait_seconds", 0.0) or 0.0),
        smart_entry_poll_seconds=float(getattr(gui, "smart_entry_poll_seconds", 0.25) or 0.25),
        bollinger=params_from_gui(gui),
    )
    return IqChartAnalyzer(broker, acfg, on_whatsapp=on_whatsapp)
