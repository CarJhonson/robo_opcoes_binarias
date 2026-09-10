from __future__ import annotations

import datetime
import json
import logging
import os
import re
import threading
import time
import winsound
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .config import ApiTriggerConfig, BotConfig, GuiConfig, GuiMultiAssetConfig, Point, Rect
from .screen_capture import ScreenCapturer
from .vision import analyze_frame
from .win_input import (
    activate_window,
    emergency_stop_pressed,
    find_window_rect,
    find_window_hwnds,
    left_click,
    move_mouse,
    mouse_wheel,
    send_backspace,
    send_ctrl_a,
    send_delete,
    send_down,
    send_enter,
    send_escape,
    type_text,
)

logger = logging.getLogger("robo.gui")

_EMERGENCY_STOP = threading.Event()
_CLICK_DELAY_SECONDS = 0.0

_MARKET_HOURS = {
    "EUR/USD": {
        "mon_thu": [("00:00", "17:00"), ("22:00", "24:00")],
        "fri_close": "15:30",
        "sun_open": "22:00",
    },
    "EUR/JPY": {
        "mon_thu": [("00:00", "17:00"), ("22:00", "24:00")],
        "fri_close": "15:30",
        "sun_open": "22:00",
    },
    "NZD/CAD": {
        "mon_thu": [("00:00", "14:00"), ("22:00", "24:00")],
        "fri_close": "11:00",
        "sun_open": "22:00",
    },
    "USD/JPY": {
        "mon_thu": [("00:00", "14:00"), ("23:00", "24:00")],
        "fri_close": "14:00",
        "sun_open": "23:00",
    },
    "EUR/AUD": {"mon_thu": [("00:00", "16:00")], "fri_close": "14:00", "sun_open": None},
    "EUR/NZD": {"mon_thu": [("00:00", "16:00")], "fri_close": "14:00", "sun_open": None},
    "GBP/AUD": {"mon_thu": [("00:00", "16:00")], "fri_close": "14:00", "sun_open": None},
    "GBP/NZD": {"mon_thu": [("00:00", "16:00")], "fri_close": "14:00", "sun_open": None},
    "GBP/CHF": {"mon_thu": [("00:00", "16:00")], "fri_close": "14:00", "sun_open": None},
    "AUD/USD": {
        "mon_thu": [("02:00", "06:00"), ("09:30", "15:00")],
        "fri_close": "15:00",
        "sun_open": None,
    },
    "GBP/JPY": {"mon_thu": [("02:00", "17:00")], "fri_close": "15:30", "sun_open": None},
    "BTC/USD": {"mon_thu": [("02:00", "14:00")], "fri_close": "14:00", "sun_open": None},
    "GBP/USD": {"mon_thu": [("03:00", "17:00")], "fri_close": "15:30", "sun_open": None},
    "USD/CAD": {"mon_thu": [("03:00", "15:00")], "fri_close": "15:00", "sun_open": None},
    "USD/CHF": {"mon_thu": [("10:00", "14:00")], "fri_close": "14:00", "sun_open": None},
    "EUR/GBP": {"mon_thu": [("03:00", "13:00")], "fri_close": "13:00", "sun_open": None},
    "EUR/CAD": {"mon_thu": [("04:00", "16:00")], "fri_close": "16:00", "sun_open": None},
    "GBP/CAD": {"mon_thu": [("05:00", "16:00")], "fri_close": "16:00", "sun_open": None},
    "AUD/JPY": {"mon_thu": [("07:00", "12:00")], "fri_close": "12:00", "sun_open": None},
    "AUD/CAD": {"mon_thu": [("08:00", "13:00")], "fri_close": "13:00", "sun_open": None},
    "CAD/JPY": {"mon_thu": [("09:00", "14:00")], "fri_close": "14:00", "sun_open": None},
}


def _parse_hhmm_to_minutes(v: str) -> int | None:
    s = str(v or "").strip()
    if not s:
        return None
    parts = s.split(":")
    if len(parts) != 2:
        return None
    try:
        hh = int(parts[0])
        mm = int(parts[1])
    except Exception:
        return None
    if hh == 24 and mm == 0:
        return 24 * 60
    if hh < 0 or hh > 23 or mm < 0 or mm > 59:
        return None
    return hh * 60 + mm


def _normalize_market_symbol(symbol: str) -> str:
    s = str(symbol or "").strip().upper().replace(" ", "")
    if not s:
        return ""
    s = s.replace("-", "/")
    if "/" in s:
        parts = [p for p in s.split("/") if p]
        if len(parts) == 2:
            return f"{parts[0]}/{parts[1]}"
        return s
    if len(s) == 6 and s.isalpha():
        return f"{s[:3]}/{s[3:]}"
    return s


def _market_intervals_week(symbol_norm: str) -> list[tuple[int, int]]:
    cfg = _MARKET_HOURS.get(symbol_norm)
    if not isinstance(cfg, dict):
        return []
    mon_thu = cfg.get("mon_thu") or []
    fri_close = cfg.get("fri_close")
    sun_open = cfg.get("sun_open")

    windows: list[tuple[int, int]] = []

    def _add_day_windows(day_idx: int, base_windows: list[tuple[str, str]]) -> None:
        for a, b in base_windows:
            sa = _parse_hhmm_to_minutes(a)
            sb = _parse_hhmm_to_minutes(b)
            if sa is None or sb is None:
                continue
            if sb <= sa:
                continue
            start = day_idx * 1440 + sa
            end = day_idx * 1440 + sb
            windows.append((int(start), int(end)))

    base_windows = [(str(a), str(b)) for (a, b) in mon_thu if isinstance(a, str) and isinstance(b, str)]
    for d in (0, 1, 2, 3):
        _add_day_windows(d, base_windows)

    if isinstance(fri_close, str) and fri_close.strip():
        close_m = _parse_hhmm_to_minutes(fri_close)
    else:
        close_m = None
    if close_m is not None:
        for a, b in base_windows:
            sa = _parse_hhmm_to_minutes(a)
            sb = _parse_hhmm_to_minutes(b)
            if sa is None or sb is None:
                continue
            if sa >= close_m:
                continue
            end_m = min(sb, close_m)
            if end_m <= sa:
                continue
            windows.append((4 * 1440 + sa, 4 * 1440 + end_m))

    if isinstance(sun_open, str) and sun_open.strip():
        so = _parse_hhmm_to_minutes(sun_open)
    else:
        so = None
    if so is not None:
        windows.append((6 * 1440 + so, 7 * 1440))

    windows.sort(key=lambda x: (x[0], x[1]))
    merged: list[tuple[int, int]] = []
    for a, b in windows:
        if not merged:
            merged.append((a, b))
            continue
        la, lb = merged[-1]
        if a <= lb:
            merged[-1] = (la, max(lb, b))
        else:
            merged.append((a, b))
    return merged


def _market_status(symbol: str, now: datetime.datetime | None = None) -> dict:
    symbol_norm = _normalize_market_symbol(symbol)
    if not symbol_norm:
        return {"symbol": symbol_norm, "known": False, "is_open": True}
    intervals = _market_intervals_week(symbol_norm)
    if not intervals:
        return {"symbol": symbol_norm, "known": False, "is_open": True}
    n = now or datetime.datetime.now()
    weekday = int(n.weekday())
    minute_of_day = int(n.hour) * 60 + int(n.minute)
    now_wm = weekday * 1440 + minute_of_day
    week = 7 * 1440
    intervals2 = intervals + [(a + week, b + week) for (a, b) in intervals]
    intervals2.sort(key=lambda x: (x[0], x[1]))

    cur_idx = None
    for i, (a, b) in enumerate(intervals2):
        if a <= now_wm < b:
            cur_idx = i
            break
    if cur_idx is None:
        next_open = None
        for a, _ in intervals2:
            if a > now_wm:
                next_open = a
                break
        return {
            "symbol": symbol_norm,
            "known": True,
            "is_open": False,
            "minutes_to_close": None,
            "minutes_to_open": (None if next_open is None else int(next_open - now_wm)),
            "now_local": n.isoformat(timespec="seconds"),
        }
    _, cur_end = intervals2[cur_idx]
    seg_end = int(cur_end)
    j = cur_idx + 1
    while j < len(intervals2):
        na, nb = intervals2[j]
        if int(na) != int(seg_end):
            break
        seg_end = int(nb)
        j += 1
    return {
        "symbol": symbol_norm,
        "known": True,
        "is_open": True,
        "minutes_to_close": int(seg_end - now_wm),
        "minutes_to_open": 0,
        "now_local": n.isoformat(timespec="seconds"),
    }


def request_emergency_stop() -> None:
    _EMERGENCY_STOP.set()


def emergency_stop_requested() -> bool:
    return bool(_EMERGENCY_STOP.is_set())


def clear_emergency_stop() -> None:
    _EMERGENCY_STOP.clear()


class IqOptionGuiBot:
    def __init__(self, config: BotConfig, dry_run: bool = False, disable_alerts: bool = False):
        self._cfg = config
        if bool(disable_alerts):
            from dataclasses import replace

            self._gui = replace(config.gui, alerts_enabled=False, alerts_trade_only_when_alerted=False)
        else:
            self._gui = config.gui
        self._dry_run = dry_run
        self._capturer: ScreenCapturer | None = None
        self._ui_capturer: ScreenCapturer | None = None
        self._window_rel_ready = False
        self._rel_roi: tuple[int, int, int, int] | None = None
        self._rel_grid_roi: tuple[int, int, int, int] | None = None
        self._rel_alerts_roi: tuple[int, int, int, int] | None = None
        self._rel_invest_click: tuple[int, int] | None = None
        self._rel_expiry_click: tuple[int, int] | None = None
        self._rel_expiry_options: dict[int, tuple[int, int]] | None = None
        self._rel_call_click: tuple[int, int] | None = None
        self._rel_put_click: tuple[int, int] | None = None
        self._rel_options_plus_click: tuple[int, int] | None = None
        self._rel_asset_search_click: tuple[int, int] | None = None
        self._rel_asset_input_click: tuple[int, int] | None = None
        self._rel_asset_options_click: tuple[int, int] | None = None
        self._rel_asset_digital_click: tuple[int, int] | None = None
        self._rel_asset_binary_click: tuple[int, int] | None = None
        self._rel_asset_watchlist_click: tuple[int, int] | None = None
        self._rel_asset_first_result_click: tuple[int, int] | None = None
        self._rel_asset_second_result_click: tuple[int, int] | None = None
        self._rel_trading_history_click: tuple[int, int] | None = None
        self._rel_notification_close_click: tuple[int, int] | None = None
        self._rel_window_size: tuple[int, int] | None = None
        self._prev_price_y: int | None = None
        self._last_support_y: int | None = None
        self._last_resistance_y: int | None = None
        self._fired_support_y: int | None = None
        self._fired_resistance_y: int | None = None
        self._last_trade_at = 0.0
        self._trade_lock_until = 0.0
        self._alert_trade_until = 0.0
        self._last_alert_click_at = 0.0
        self._last_alert_card_rect: Rect | None = None
        self._last_alert_open_pt: Point | None = None
        self._last_alert_open_pt_at = 0.0
        self._iq_api = None
        self._iq_api_streams: set[str] = set()
        self._iq_last_tick_at: dict[str, float] = {}
        self._last_api_no_price_at: dict[str, float] = {}
        self._last_api_price_log_at: dict[str, float] = {}
        self._last_api_snapshot_log_at = 0.0
        self._api_backoff_until: dict[str, float] = {}
        self._twelvedata_ws = None
        self._twelvedata_ws_thread: threading.Thread | None = None
        self._twelvedata_ws_open_event: threading.Event | None = None
        self._twelvedata_ws_lock = threading.Lock()
        self._twelvedata_prices: dict[str, float] = {}
        self._twelvedata_subscribed: set[str] = set()
        self._twelvedata_subscribe_at: dict[str, float] = {}
        self._twelvedata_last_tick_at: dict[str, float] = {}
        self._twelvedata_last_tick_log_at: dict[str, float] = {}
        self._twelvedata_rest_last_fetch_at: dict[str, float] = {}
        self._twelvedata_rest_last_log_at: dict[str, float] = {}
        self._twelvedata_rest_last_err_log_at: dict[str, float] = {}
        self._twelvedata_last_heartbeat_at = 0.0
        self._finnhub_ws = None
        self._finnhub_ws_thread: threading.Thread | None = None
        self._finnhub_ws_open_event: threading.Event | None = None
        self._finnhub_ws_lock = threading.Lock()
        self._finnhub_prices: dict[str, float] = {}
        self._finnhub_subscribed: set[str] = set()
        self._finnhub_subscribe_at: dict[str, float] = {}
        self._finnhub_last_tick_at: dict[str, float] = {}
        self._finnhub_last_tick_log_at: dict[str, float] = {}
        self._finnhub_rest_last_fetch_at: dict[str, float] = {}
        self._finnhub_rest_last_log_at: dict[str, float] = {}
        self._finnhub_rest_last_err_log_at: dict[str, float] = {}
        self._emergency_thread: threading.Thread | None = None
        global _CLICK_DELAY_SECONDS
        try:
            _CLICK_DELAY_SECONDS = max(0.0, float(getattr(self._gui, "click_delay_seconds", 0.0) or 0.0))
        except Exception:
            _CLICK_DELAY_SECONDS = 0.0
        self._dotenv_loaded = False
        self._tesseract_checked = False
        self._tesseract_ok = False
        self._last_tesseract_warn_at = 0.0
        from collections import deque

        self._panel_thread: threading.Thread | None = None
        self._panel_stop_evt = threading.Event()
        self._panel_q = deque()
        self._panel_q_cond = threading.Condition()
        self._panel_last_levels_fetch_at = 0.0
        self._panel_levels_cache: list[dict] = []
        self._panel_triggers_cache: list[dict] = []
        self._panel_assets_cache: list[dict] = []
        self._panel_last_price_emit_at: dict[str, float] = {}
        self._panel_last_http_err_at = 0.0
        self._last_open_asset_status: dict[str, object] = {}

    def _ensure_emergency_stop(self) -> None:
        if _EMERGENCY_STOP.is_set():
            raise KeyboardInterrupt()
        th = self._emergency_thread
        if th is not None and th.is_alive():
            return

        def _run() -> None:
            last_log = 0.0
            while not _EMERGENCY_STOP.is_set():
                if emergency_stop_pressed():
                    request_emergency_stop()
                    now = time.monotonic()
                    if now - last_log >= 1.0:
                        last_log = now
                        logger.warning("Parada de emergência acionada (F12 ou Ctrl+Alt+Q).")
                    try:
                        send_escape()
                    except Exception:
                        pass
                    break
                time.sleep(0.05)

        self._emergency_thread = threading.Thread(target=_run, daemon=True, name="emergency-stop")
        self._emergency_thread.start()

    def _try_load_dotenv(self, dotenv_path: str = ".env") -> None:
        if self._dotenv_loaded:
            return
        self._dotenv_loaded = True

        path = str(dotenv_path or "").strip()
        if not path:
            return
        if not os.path.exists(path):
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
        except Exception:
            return

        for raw in lines:
            line = str(raw).strip()
            if not line or line.startswith("#"):
                continue
            if line.lower().startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            key = k.strip()
            if not key:
                continue
            val = v.strip()
            if val and ((val[0] == val[-1]) and val[0] in {"'", '"'}):
                val = val[1:-1]
            if key and val:
                # Sempre define se tiver valor no .env, mesmo que esteja vazio no environ
                if not os.environ.get(key):
                    os.environ[key] = val

    def _panel_cfg(self):
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        panel = getattr(api_cfg, "panel", None)
        if panel is None:
            return None
        if not bool(getattr(panel, "enabled", False)):
            return None
        base_url = str(getattr(panel, "base_url", "") or "").strip()
        if not base_url:
            return None
        return panel

    def _panel_fetch_remote_config_enabled(self) -> bool:
        panel = self._panel_cfg()
        if panel is None:
            return False
        return bool(getattr(panel, "fetch_remote_config", False))

    def _panel_send_price_events(self) -> bool:
        panel = self._panel_cfg()
        if panel is None:
            return False
        return bool(getattr(panel, "send_price_events", False))

    def _panel_send_verbose_events(self) -> bool:
        panel = self._panel_cfg()
        if panel is None:
            return False
        return bool(getattr(panel, "send_verbose_events", False))

    def _panel_api_key(self) -> str:
        panel = self._panel_cfg()
        if panel is None:
            return ""
        key_env_raw = str(getattr(panel, "api_key_env", "ROBO_PANEL_API_KEY") or "ROBO_PANEL_API_KEY").strip()
        robot_id = self._panel_robot_id()
        robot_sfx = "".join(ch for ch in str(robot_id).upper() if ch.isalnum() or ch == "_")
        candidates = [key_env_raw]
        if robot_sfx:
            candidates.insert(0, f"{key_env_raw}_{robot_sfx}")
        candidates.append("ROBO_PANEL_API_KEY")
        v = ""
        for env_name in candidates:
            vv = str(os.environ.get(env_name, "") or "").strip()
            if vv:
                v = vv
                break
        if (not v) and (not self._dotenv_loaded):
            self._try_load_dotenv(".env")
            for env_name in candidates:
                vv = str(os.environ.get(env_name, "") or "").strip()
                if vv:
                    v = vv
                    break
        if v:
            mask = f"{v[:4]}...{v[-4:]}" if len(v) > 10 else "***"
            logger.debug("Painel API Key carregada: %s (len=%d)", mask, len(v))
        else:
            logger.warning("Painel API Key não encontrada em %s", candidates)
        return v

    def _panel_base_url(self) -> str:
        panel = self._panel_cfg()
        if panel is None:
            return ""
        return str(getattr(panel, "base_url", "") or "").strip().rstrip("/")

    def _panel_robot_id(self) -> str:
        panel = self._panel_cfg()
        if panel is None:
            return ""
        return str(getattr(panel, "robot_id", "default") or "default").strip()

    def restart_iq_option(self) -> bool:
        """Encerra e reinicia o processo da IQ Option."""
        logger.info("Solicitada reinicialização da IQ Option...")
        
        # 1. Encontrar o executável (geralmente IQ Option.exe)
        # Vamos tentar descobrir o path pelo processo rodando
        import subprocess
        
        # Lista de possíveis nomes de executáveis
        exe_names = ["IQ Option.exe", "IQOption.exe"]
        
        # Tenta matar os processos
        killed = False
        for name in exe_names:
            try:
                # taskkill /F /IM "IQ Option.exe"
                subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True, check=False)
                killed = True
            except Exception:
                pass
        
        if not killed:
            logger.warning("Nenhum processo da IQ Option encontrado para encerrar.")
        else:
            logger.info("Processos da IQ Option encerrados.")
            time.sleep(2.0)

        # 2. Tentar reiniciar. 
        # Como não sabemos o path exato, uma abordagem comum é usar o comando 'start' 
        # que procura no registro ou usar caminhos padrões.
        # Outra opção é o usuário ter o path no config, mas vamos tentar o mais comum:
        
        potential_paths = [
            os.path.expandvars(r"%LOCALAPPDATA%\IQ Option\IQ Option.exe"),
            os.path.expandvars(r"%PROGRAMFILES%\IQ Option\IQ Option.exe"),
            os.path.expandvars(r"%PROGRAMFILES(X86)%\IQ Option\IQ Option.exe"),
        ]
        
        started = False
        for path in potential_paths:
            if os.path.exists(path):
                try:
                    logger.info("Iniciando IQ Option de: %s", path)
                    subprocess.Popen([path], cwd=os.path.dirname(path), start_new_session=True)
                    started = True
                    break
                except Exception as e:
                    logger.error("Erro ao iniciar IQ Option de %s: %s", path, e)
        
        if not started:
            # Tenta via comando shell 'start' que pode resolver o atalho
            try:
                logger.info("Tentando iniciar via comando 'start'...")
                subprocess.run("start \"\" \"IQ Option\"", shell=True, check=False)
                started = True
            except Exception:
                pass
                
        if started:
            logger.info("Comando de inicialização enviado com sucesso.")
            return True
        else:
            logger.error("Não foi possível localizar o executável da IQ Option para reiniciar.")
            return False

    def _panel_start(self) -> None:
        if self._panel_cfg() is None:
            return
        th = self._panel_thread
        if th is not None and th.is_alive():
            return

        def _worker() -> None:
            while not self._panel_stop_evt.is_set():
                item = None
                with self._panel_q_cond:
                    if not self._panel_q:
                        self._panel_q_cond.wait(timeout=0.25)
                    if self._panel_q:
                        item = self._panel_q.popleft()
                if item is None:
                    continue
                ev_type, payload = item
                try:
                    self._panel_post_event(str(ev_type), payload)
                except Exception as e:
                    self._panel_log_http_error("POST", "events", e)

        self._panel_thread = threading.Thread(target=_worker, daemon=True, name="panel-events")
        self._panel_thread.start()

    def _panel_log_http_error(self, method: str, kind: str, err: Exception, url: str | None = None, body: bytes | None = None, code: int | None = None) -> None:
        now = time.monotonic()
        if now - float(self._panel_last_http_err_at) < 5.0:
            return
        self._panel_last_http_err_at = now
        u = str(url or "").strip()
        msg = str(err)
        if body is not None:
            try:
                btxt = body.decode("utf-8", errors="ignore")
            except Exception:
                btxt = ""
            btxt = btxt.strip().replace("\n", " ")
        else:
            btxt = ""
        if code is not None:
            logger.warning("Painel HTTP erro: %s %s code=%s url=%s err=%s body=%s", str(method), str(kind), int(code), u, msg, btxt[:350])
        else:
            logger.warning("Painel HTTP erro: %s %s url=%s err=%s body=%s", str(method), str(kind), u, msg, btxt[:350])

    def _panel_emit(self, event_type: str, payload: dict) -> None:
        if self._panel_cfg() is None:
            return
        self._panel_start()
        obj = dict(payload or {})
        obj["event_type"] = str(event_type or "")
        obj["robot_id"] = self._panel_robot_id()
        obj["ts"] = time.time()
        obj["dt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._panel_q_cond:
            self._panel_q.append((str(event_type or ""), obj))
            self._panel_q_cond.notify()

    def _panel_post_event(self, event_type: str, payload: dict) -> None:
        panel = self._panel_cfg()
        if panel is None:
            return
        base_url = self._panel_base_url()
        path = str(getattr(panel, "events_path", "/api/robot/events") or "/api/robot/events").strip()
        url = f"{base_url}{path}"
        timeout = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
        key = self._panel_api_key()
        robot_id = self._panel_robot_id()

        import json
        import urllib.error
        import urllib.request

        data = json.dumps(payload or {}).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if robot_id:
            headers["X-Robot-ID"] = str(robot_id)
        req = urllib.request.Request(url, method="POST", data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp.read()
        except urllib.error.HTTPError as e:
            try:
                body = e.read(800)
            except Exception:
                body = None
            self._panel_log_http_error("POST", "events", e, url=url, body=body, code=int(getattr(e, "code", 0) or 0))
            return
        except Exception as e:
            self._panel_log_http_error("POST", "events", e, url=url)
            return

    def _panel_fetch_levels(self) -> list[dict] | None:
        panel = self._panel_cfg()
        if panel is None:
            return None
        base_url = self._panel_base_url()
        path = str(getattr(panel, "levels_path", "/api/robot/levels") or "/api/robot/levels").strip()
        timeout = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
        key = self._panel_api_key()
        robot_id = self._panel_robot_id()

        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        q = urllib.parse.urlencode({"robot_id": robot_id}) if robot_id else ""
        url = f"{base_url}{path}"
        if q:
            url = f"{url}?{q}"
        headers = {"Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if robot_id:
            headers["X-Robot-ID"] = str(robot_id)
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                body = e.read(800)
            except Exception:
                body = None
            self._panel_log_http_error("GET", "levels", e, url=url, body=body, code=int(getattr(e, "code", 0) or 0))
            return None
        except Exception as e:
            self._panel_log_http_error("GET", "levels", e, url=url)
            return None
        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        levels = obj.get("levels") if isinstance(obj, dict) else None
        if not isinstance(levels, list):
            return None
        out: list[dict] = []
        for it in levels:
            if isinstance(it, dict):
                out.append(dict(it))
        return out

    def _panel_fetch_config(self) -> dict | None:
        panel = self._panel_cfg()
        if panel is None:
            return None
        base_url = self._panel_base_url()
        path = str(getattr(panel, "config_path", "/api/robot/config") or "/api/robot/config").strip()
        timeout = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
        key = self._panel_api_key()
        robot_id = self._panel_robot_id()

        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        q = urllib.parse.urlencode({"robot_id": robot_id}) if robot_id else ""
        url = f"{base_url}{path}"
        if q:
            url = f"{url}?{q}"
        headers = {"Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if robot_id:
            headers["X-Robot-ID"] = str(robot_id)
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                body = e.read(800)
            except Exception:
                body = None
            self._panel_log_http_error("GET", "config", e, url=url, body=body, code=int(getattr(e, "code", 0) or 0))
            return None
        except Exception as e:
            self._panel_log_http_error("GET", "config", e, url=url)
            return None
        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        return obj if isinstance(obj, dict) else None

    def _panel_fetch_signal_result(
        self,
        trade_id: str,
        signal_key: str,
        signal_ts: float | None = None,
    ) -> dict | None:
        panel = self._panel_cfg()
        if panel is None:
            return None
        trade_id_txt = str(trade_id or "").strip()
        signal_key_txt = str(signal_key or "").strip()
        if not trade_id_txt and not signal_key_txt:
            return None
        base_url = self._panel_base_url()
        path = str(getattr(panel, "signal_result_path", "/api/robot/signals/result") or "/api/robot/signals/result").strip()
        timeout = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
        key = self._panel_api_key()
        robot_id = self._panel_robot_id()

        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        query: dict[str, str] = {}
        if robot_id:
            query["robot_id"] = str(robot_id)
        if trade_id_txt:
            query["trade_id"] = trade_id_txt
        if signal_key_txt:
            query["signal_key"] = signal_key_txt
        if signal_ts is not None:
            try:
                ts_num = float(signal_ts)
                if abs(ts_num - round(ts_num)) < 0.001:
                    query["signal_ts"] = str(int(round(ts_num)))
                else:
                    query["signal_ts"] = str(ts_num)
            except Exception:
                pass

        url = f"{base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        headers = {"Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if robot_id:
            headers["X-Robot-ID"] = str(robot_id)
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                body = e.read(800)
            except Exception:
                body = None
            self._panel_log_http_error("GET", "signal_result", e, url=url, body=body, code=int(getattr(e, "code", 0) or 0))
            return None
        except Exception as e:
            self._panel_log_http_error("GET", "signal_result", e, url=url)
            return None
        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        return obj if isinstance(obj, dict) else None

    def _panel_asset_is_open(self, iq_symbol: str) -> bool | None:
        panel = self._panel_cfg()
        if panel is None:
            return None
        base_url = self._panel_base_url()
        timeout = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
        key = self._panel_api_key()
        robot_id = self._panel_robot_id()

        sym = str(iq_symbol or "").strip()
        if not sym:
            return None

        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        def _extract_is_open(obj: object) -> bool | None:
            if isinstance(obj, dict):
                for k in ("is_open", "open", "active", "tradable", "available"):
                    if k in obj:
                        try:
                            return bool(obj.get(k))
                        except Exception:
                            return None
                status = obj.get("status") if isinstance(obj, dict) else None
                if isinstance(status, str):
                    s = status.strip().lower()
                    if s in {"open", "opened", "aberto"}:
                        return True
                    if s in {"closed", "fechado", "closing"}:
                        return False
                for k in ("asset", "market", "data", "result"):
                    inner = obj.get(k)
                    if isinstance(inner, dict):
                        v = _extract_is_open(inner)
                        if v is not None:
                            return v
            return None

        try:
            logger.info("Painel: consultando status do ativo via config: %s", sym)
            cfg = self._panel_fetch_config()
        except Exception:
            cfg = None
        if isinstance(cfg, dict):
            assets = cfg.get("assets")
            if isinstance(assets, list):
                for it in assets:
                    if not isinstance(it, dict):
                        continue
                    sym_it = str(it.get("iq_symbol") or it.get("symbol") or "").strip()
                    if not sym_it:
                        continue
                    if sym_it.strip().upper() != sym.strip().upper():
                        continue
                    v0 = _extract_is_open(it)
                    if v0 is not None:
                        logger.info("Painel: status via config assets: %s -> %s", sym, "ABERTO" if bool(v0) else "FECHADO")
                        return bool(v0)

        paths = [
            "/api/robot/asset-open",
            "/api/robot/asset-status",
            "/api/robot/market-status",
            "/api/robot/is-asset-open",
            "/api/robot/market/open",
        ]
        qs = {"robot_id": robot_id, "iq_symbol": sym, "symbol": sym}
        q = urllib.parse.urlencode({k: v for k, v in qs.items() if v})

        headers = {"Accept": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if robot_id:
            headers["X-Robot-ID"] = str(robot_id)

        for p in paths:
            url = f"{base_url}{p}"
            if q:
                url = f"{url}?{q}"
            logger.info("Painel: consultando status do ativo: GET %s", str(p))
            req = urllib.request.Request(url, method="GET", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
            except urllib.error.HTTPError as e:
                code = int(getattr(e, "code", 0) or 0)
                if code in {404, 405}:
                    continue
                try:
                    body = e.read(800)
                except Exception:
                    body = None
                self._panel_log_http_error("GET", "asset_is_open", e, url=url, body=body, code=code)
                continue
            except Exception as e:
                self._panel_log_http_error("GET", "asset_is_open", e, url=url)
                continue
            try:
                obj = json.loads(raw.decode("utf-8", errors="ignore"))
            except Exception:
                continue
            v = _extract_is_open(obj)
            if v is not None:
                logger.info("Painel: status via endpoint %s: %s -> %s", str(p), sym, "ABERTO" if bool(v) else "FECHADO")
                return bool(v)

        logger.warning("Painel: não foi possível obter status do ativo (sem endpoint/sem campo is_open). symbol=%s", sym)
        return None

    def _expand_panel_levels_to_triggers(self, levels: list[dict]) -> list[dict]:
        out: list[dict] = []
        for idx, lv in enumerate(levels):
            try:
                iq_symbol = str(lv.get("iq_symbol") or "").strip()
            except Exception:
                iq_symbol = ""
            if not iq_symbol:
                continue
            api_symbol = None
            try:
                api_symbol_raw = str(lv.get("api_symbol") or "").strip()
                api_symbol = api_symbol_raw if api_symbol_raw else None
            except Exception:
                api_symbol = None
            lid = str(lv.get("id") or "").strip()
            if not lid:
                lid = f"panel_level:{idx}:{iq_symbol}"
            once = bool(lv.get("once")) if ("once" in lv) else True
            try:
                cooldown = float(lv.get("cooldown_seconds")) if ("cooldown_seconds" in lv) else 5.0
            except Exception:
                cooldown = 5.0

            if lv.get("buy_price") is not None:
                try:
                    buy_price = float(lv.get("buy_price"))
                except Exception:
                    buy_price = None
                if buy_price is not None:
                    cond = str(lv.get("buy_condition") or "touch").strip() or "touch"
                    out.append(
                        {
                            "id": f"{lid}:buy:{buy_price}",
                            "iq_symbol": iq_symbol,
                            "api_symbol": api_symbol,
                            "direction": "call",
                            "condition": cond,
                            "target_price": float(buy_price),
                            "once": bool(once),
                            "cooldown_seconds": float(cooldown),
                        }
                    )

            if lv.get("sell_price") is not None:
                try:
                    sell_price = float(lv.get("sell_price"))
                except Exception:
                    sell_price = None
                if sell_price is not None:
                    cond = str(lv.get("sell_condition") or "touch").strip() or "touch"
                    out.append(
                        {
                            "id": f"{lid}:sell:{sell_price}",
                            "iq_symbol": iq_symbol,
                            "api_symbol": api_symbol,
                            "direction": "put",
                            "condition": cond,
                            "target_price": float(sell_price),
                            "once": bool(once),
                            "cooldown_seconds": float(cooldown),
                        }
                    )
        return out

    def _update_strategy_after_result(
        self, result: str, stake_used: float | None = None, *, is_gale: bool = False
    ) -> None:
        """Atualiza o estado da estratégia após um resultado (win/loss)."""
        _update_strategy_after_result(result, stake_used=stake_used, is_gale=is_gale)

    def _reset_strategy_after_unknown(self) -> None:
        """Reseta a proxima entrada para a mao base quando o resultado nao e confirmado."""
        _reset_strategy_after_unknown()

    def is_market_open(self, symbol: str) -> bool:
        """Verifica se o mercado para o ativo está aberto conforme a tabela interna."""
        status = _market_status(symbol)
        return bool(status.get("is_open", True))

    def _iq_window_title(self) -> str:
        for title in ("iq option", "bullex"):
            try:
                if find_window_rect(title) is not None:
                    return title
            except Exception:
                pass
        return "iq option"

    def _iq_window_rect(self) -> Rect | None:
        r = find_window_rect(self._iq_window_title())
        if r is None:
            return None
        left, top, right, bottom = r
        w = int(right) - int(left)
        h = int(bottom) - int(top)
        if w <= 0 or h <= 0:
            return None
        return Rect(left=int(left), top=int(top), width=int(w), height=int(h))

    def _ensure_window_relative_geometry(self) -> None:
        win = self._iq_window_rect()
        if win is None:
            return

        # Se o tamanho da janela mudou, precisamos recalcular as geometrias relativas
        if self._window_rel_ready and self._rel_window_size is not None:
            if win.width == self._rel_window_size[0] and win.height == self._rel_window_size[1]:
                return
            logger.info("Detectada mudança no tamanho da janela da IQ Option. Recalculando coordenadas relativas...")

        gui = self._gui
        self._rel_window_size = (int(win.width), int(win.height))

        if gui.roi is not None:
            self._rel_roi = (
                int(gui.roi.left) - int(win.left),
                int(gui.roi.top) - int(win.top),
                int(gui.roi.width),
                int(gui.roi.height),
            )
        if getattr(gui, "grid_roi", None) is not None:
            grid_roi = gui.grid_roi
            if grid_roi is not None:
                self._rel_grid_roi = (
                    int(grid_roi.left) - int(win.left),
                    int(grid_roi.top) - int(win.top),
                    int(grid_roi.width),
                    int(grid_roi.height),
                )
        if gui.alerts_roi is not None:
            self._rel_alerts_roi = (
                int(gui.alerts_roi.left) - int(win.left),
                int(gui.alerts_roi.top) - int(win.top),
                int(gui.alerts_roi.width),
                int(gui.alerts_roi.height),
            )

        if gui.invest_click is not None:
            self._rel_invest_click = (int(gui.invest_click.x) - int(win.left), int(gui.invest_click.y) - int(win.top))
        if gui.expiry_click is not None:
            self._rel_expiry_click = (int(gui.expiry_click.x) - int(win.left), int(gui.expiry_click.y) - int(win.top))
        if gui.call_click is not None:
            self._rel_call_click = (int(gui.call_click.x) - int(win.left), int(gui.call_click.y) - int(win.top))
        if gui.put_click is not None:
            self._rel_put_click = (int(gui.put_click.x) - int(win.left), int(gui.put_click.y) - int(win.top))
        if getattr(gui, "options_plus_click", None) is not None:
            pt = gui.options_plus_click
            if pt is not None:
                self._rel_options_plus_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if gui.asset_search_click is not None:
            self._rel_asset_search_click = (
                int(gui.asset_search_click.x) - int(win.left),
                int(gui.asset_search_click.y) - int(win.top),
            )
        if getattr(gui, "asset_input_click", None) is not None:
            pt = gui.asset_input_click
            if pt is not None:
                self._rel_asset_input_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "asset_options_click", None) is not None:
            pt = gui.asset_options_click
            if pt is not None:
                self._rel_asset_options_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "asset_digital_click", None) is not None:
            pt = gui.asset_digital_click
            if pt is not None:
                self._rel_asset_digital_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "asset_binary_click", None) is not None:
            pt = gui.asset_binary_click
            if pt is not None:
                self._rel_asset_binary_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "asset_watchlist_click", None) is not None:
            pt = gui.asset_watchlist_click
            if pt is not None:
                self._rel_asset_watchlist_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if gui.asset_first_result_click is not None:
            self._rel_asset_first_result_click = (
                int(gui.asset_first_result_click.x) - int(win.left),
                int(gui.asset_first_result_click.y) - int(win.top),
            )
        if getattr(gui, "asset_second_result_click", None) is not None:
            pt = gui.asset_second_result_click
            if pt is not None:
                self._rel_asset_second_result_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "trading_history_click", None) is not None:
            pt = gui.trading_history_click
            if pt is not None:
                self._rel_trading_history_click = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
        if getattr(gui, "notification_close_click", None) is not None:
            pt = gui.notification_close_click
            if pt is not None:
                self._rel_notification_close_click = (int(pt.x), int(pt.y))

        if gui.expiry_options:
            rel_opts: dict[int, tuple[int, int]] = {}
            for k, pt in gui.expiry_options.items():
                rel_opts[int(k)] = (int(pt.x) - int(win.left), int(pt.y) - int(win.top))
            self._rel_expiry_options = rel_opts

        self._window_rel_ready = True

    def _ensure_capturers(self) -> tuple[ScreenCapturer, ScreenCapturer]:
        if self._capturer is None:
            self._capturer = ScreenCapturer(self._gui.roi)
        if self._ui_capturer is None:
            self._ui_capturer = ScreenCapturer(None)
        return self._capturer, self._ui_capturer

    def _resolve_history_click_point(self, gui: GuiConfig) -> Point | None:
        pt = getattr(gui, "trading_history_click", None)
        if pt is None:
            return None
        win = self._iq_window_rect()
        if win is not None and self._rel_trading_history_click is not None:
            dx, dy = self._rel_trading_history_click
            return Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))
        if win is not None:
            try:
                if 0 <= int(pt.x) <= int(win.width) and 0 <= int(pt.y) <= int(win.height):
                    return Point(x=int(win.left) + int(pt.x), y=int(win.top) + int(pt.y))
            except Exception:
                pass
        return pt

    def dismiss_notification_cards(self, clicks: int = 5) -> bool:
        pt = getattr(self._gui, "notification_close_click", None)
        if pt is None:
            return False
        win = self._iq_window_rect()
        if win is None:
            logger.warning("Limpeza de cards ignorada: janela da IQ Option/Bullex não encontrada.")
            return False

        if self._rel_notification_close_click is not None:
            dx, dy = self._rel_notification_close_click
            close_pt = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))
        elif 0 <= int(pt.x) <= int(win.width) and 0 <= int(pt.y) <= int(win.height):
            close_pt = Point(x=int(win.left) + int(pt.x), y=int(win.top) + int(pt.y))
        else:
            close_pt = Point(x=int(pt.x), y=int(pt.y))

        try:
            activate_window(self._iq_window_title())
            time.sleep(0.08)
        except Exception:
            pass

        total_clicks = max(1, int(clicks))
        logger.info(
            "Limpando cards de notificações: %d clique(s) no X em x=%d y=%d",
            total_clicks,
            int(close_pt.x),
            int(close_pt.y),
        )
        for _ in range(total_clicks):
            _click(close_pt)
            time.sleep(0.06)
        return True

    def run(self) -> None:
        capturer, ui_capturer = self._ensure_capturers()
        dt = 1.0 / max(1.0, float(self._gui.fps))
        while True:
            self._ensure_emergency_stop()
            start = time.perf_counter()
            if self._gui.alerts_enabled:
                if self._try_open_alert_asset():
                    elapsed = time.perf_counter() - start
                    time.sleep(max(0.0, dt - elapsed))
                    continue
            self._ensure_window_relative_geometry()
            win = self._iq_window_rect()
            if win is not None and self._rel_roi is not None:
                dx, dy, ww, hh = self._rel_roi
                roi = Rect(left=int(win.left) + int(dx), top=int(win.top) + int(dy), width=int(ww), height=int(hh))
                frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
            else:
                frame = capturer.grab_bgr()
            vr = analyze_frame(frame, self._gui)
            self._tick(vr.support_y, vr.resistance_y, vr.price_y)
            elapsed = time.perf_counter() - start
            time.sleep(max(0.0, dt - elapsed))

    def run_api(
        self,
        ping_prices: bool = False,
        ping_interval_seconds: float = 1.0,
        asset_step_delay_seconds: float = 0.0,
        asset_after_open_delay_seconds: float = 0.0,
        touch_timeout_seconds: float = 300.0,
    ) -> None:
        self._run_api_loop(
            notify_only=False,
            ping_prices=bool(ping_prices),
            ping_interval_seconds=float(ping_interval_seconds),
            asset_step_delay_seconds=float(asset_step_delay_seconds),
            asset_after_open_delay_seconds=float(asset_after_open_delay_seconds),
            touch_timeout_seconds=float(touch_timeout_seconds),
        )

    def run_api_notify(self) -> None:
        self._run_api_loop(
            notify_only=True,
            ping_prices=True,
            ping_interval_seconds=1.0,
            asset_step_delay_seconds=0.0,
            asset_after_open_delay_seconds=0.0,
            touch_timeout_seconds=0.0,
        )

    def run_grid4(
        self,
        auto_adjust: bool = False,
        timeout_seconds: float = 0.0,
        log_interval_seconds: float = 1.0,
    ) -> None:
        self._ensure_emergency_stop()
        _, ui_capturer = self._ensure_capturers()
        allow_simul = bool(getattr(self._gui, "grid_allow_simultaneous_trades", False))
        if allow_simul and auto_adjust:
            auto_adjust = False
        dt = 1.0 / max(24.0, float(self._gui.fps) * 4.0)
        min_update_dist = max(0, int(self._gui.line_update_min_distance_px))
        last_log_at = 0.0
        deadline = None if float(timeout_seconds) <= 0.0 else (time.monotonic() + float(timeout_seconds))

        prev_price_y: dict[int, int | None] = {0: None, 1: None, 2: None, 3: None}
        last_support_y: dict[int, int | None] = {0: None, 1: None, 2: None, 3: None}
        last_resistance_y: dict[int, int | None] = {0: None, 1: None, 2: None, 3: None}
        fired_support_y: dict[int, int | None] = {0: None, 1: None, 2: None, 3: None}
        fired_resistance_y: dict[int, int | None] = {0: None, 1: None, 2: None, 3: None}
        last_trade_at: dict[int, float] = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}
        trade_lock_until: dict[int, float] = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}
        last_adjust_at: dict[int, float] = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}

        def _grid_roi_abs() -> Rect | None:
            self._ensure_window_relative_geometry()
            win = self._iq_window_rect()
            grid_roi = getattr(self._gui, "grid_roi", None)
            if win is not None and self._rel_grid_roi is not None:
                dx, dy, ww, hh = self._rel_grid_roi
                return Rect(left=int(win.left) + int(dx), top=int(win.top) + int(dy), width=int(ww), height=int(hh))
            if grid_roi is not None:
                return Rect(left=int(grid_roi.left), top=int(grid_roi.top), width=int(grid_roi.width), height=int(grid_roi.height))
            if self._gui.roi is not None:
                r = self._gui.roi
                return Rect(left=int(r.left), top=int(r.top), width=int(r.width), height=int(r.height))
            return None

        def _quadrants(roi: Rect) -> list[tuple[int, int, int, int, int]]:
            seam = max(0, int(getattr(self._gui, "grid_seam_px", 0) or 0))
            w = int(roi.width)
            h = int(roi.height)
            split_mode = str(getattr(self._gui, "grid_split_mode", "fixed") or "fixed").strip().lower()
            if split_mode not in {"fixed", "auto"}:
                split_mode = "fixed"
            mid_x_cfg = getattr(self._gui, "grid_mid_x_px", None)
            mid_y_cfg = getattr(self._gui, "grid_mid_y_px", None)

            mid_x = int(w // 2)
            mid_y = int(h // 2)
            if mid_x_cfg is not None:
                try:
                    mx = int(mid_x_cfg)
                except Exception:
                    mx = int(w // 2)
                if 0 < int(mx) < int(w):
                    mid_x = int(mx)
            if mid_y_cfg is not None:
                try:
                    my = int(mid_y_cfg)
                except Exception:
                    my = int(h // 2)
                if 0 < int(my) < int(h):
                    mid_y = int(my)
            try:
                import cv2  # type: ignore[import-not-found]
            except Exception:
                cv2 = None  # type: ignore[assignment]
            try:
                import numpy as np  # type: ignore[import-not-found]
            except Exception:
                np = None  # type: ignore[assignment]
            if split_mode == "auto" and mid_x_cfg is None and mid_y_cfg is None and cv2 is not None and np is not None:
                try:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    col_mean = gray.mean(axis=0)
                    row_mean = gray.mean(axis=1)
                    band_x = max(20, int(round(w * 0.18)))
                    band_y = max(20, int(round(h * 0.18)))
                    cx = int(w // 2)
                    cy = int(h // 2)
                    x0s = max(0, cx - band_x)
                    x1s = min(w, cx + band_x)
                    y0s = max(0, cy - band_y)
                    y1s = min(h, cy + band_y)
                    mid_x = int(x0s + int(np.argmin(col_mean[int(x0s) : int(x1s)])))
                    mid_y = int(y0s + int(np.argmin(row_mean[int(y0s) : int(y1s)])))
                except Exception:
                    mid_x = int(w // 2)
                    mid_y = int(h // 2)
            s2 = int(seam // 2)

            def clamp(a: int, lo: int, hi: int) -> int:
                return lo if a < lo else (hi if a > hi else a)

            x0a = 0
            x1a = clamp(mid_x - s2, 1, w)
            x0b = clamp(mid_x + s2, 0, w - 1)
            x1b = w
            y0a = 0
            y1a = clamp(mid_y - s2, 1, h)
            y0b = clamp(mid_y + s2, 0, h - 1)
            y1b = h

            return [
                (0, x0a, y0a, x1a, y1a),
                (1, x0b, y0a, x1b, y1a),
                (2, x0a, y0b, x1a, y1b),
                (3, x0b, y0b, x1b, y1b),
            ]

        def _try_make_lines_visible_in_rect(r: Rect) -> None:
            axis = Point(x=int(r.left + r.width - 8), y=int(r.top + (r.height // 2)))
            center = Point(x=int(r.left + (r.width // 2)), y=int(r.top + (r.height // 2)))
            _click(axis)
            time.sleep(0.04)
            for _ in range(4):
                mouse_wheel(-120)
                time.sleep(0.03)
            _click(center)
            time.sleep(0.04)

        base_rel: dict[str, Point] | None = None
        base_rel_origin: tuple[int, int] | None = None

        def _offset_pt(cell_rect: Rect, kind: str) -> Point:
            kind_norm = str(kind or "").strip().lower()
            if base_rel is not None:
                rel = base_rel.get(kind_norm)
                if rel is not None:
                    return Point(x=int(cell_rect.left) + int(rel.x), y=int(cell_rect.top) + int(rel.y))
            if kind_norm == "invest":
                ox, oy = getattr(self._gui, "grid_invest_offset", (0.78, 0.08))
            elif kind_norm in {"expiry", "expiration"}:
                ox, oy = getattr(self._gui, "grid_expiry_offset", (0.78, 0.14))
            elif kind_norm in {"expiry_option", "expiration_option", "expiryoption"}:
                ox, oy = getattr(self._gui, "grid_expiry_option_offset", (0.70, 0.30))
            elif kind_norm == "call":
                ox, oy = getattr(self._gui, "grid_call_offset", (0.88, 0.62))
            else:
                ox, oy = getattr(self._gui, "grid_put_offset", (0.88, 0.78))
            x = int(cell_rect.left + int(round(float(cell_rect.width) * float(ox))))
            y = int(cell_rect.top + int(round(float(cell_rect.height) * float(oy))))
            return Point(x=int(x), y=int(y))

        def _prepare_cell_trade(cell_rect: Rect) -> None:
            stake_text = _format_stake(self._gui.stake_value)
            select_pt = Point(
                x=int(cell_rect.left + int(round(float(cell_rect.width) * 0.25))),
                y=int(cell_rect.top + int(round(float(cell_rect.height) * 0.35))),
            )
            invest_pt = _offset_pt(cell_rect, "invest")
            expiry_pt = _offset_pt(cell_rect, "expiry")
            option_pt = _offset_pt(cell_rect, "expiry_option")

            _click(select_pt)
            time.sleep(0.06)
            _click(invest_pt)
            time.sleep(0.05)
            send_ctrl_a()
            time.sleep(0.03)
            type_text(stake_text)
            time.sleep(0.05)

            _click(expiry_pt)
            time.sleep(0.20)
            _click(option_pt)
            time.sleep(0.20)

        def _execute_trade_points(
            select_pt: Point,
            invest_pt: Point,
            expiry_pt: Point,
            option_pt: Point,
            click_pt: Point,
        ) -> None:
            stake_text = _format_stake(self._gui.stake_value)
            _click(select_pt)
            time.sleep(0.06)
            _click(invest_pt)
            time.sleep(0.05)
            send_ctrl_a()
            time.sleep(0.03)
            type_text(stake_text)
            time.sleep(0.05)
            _click(expiry_pt)
            time.sleep(0.20)
            _click(option_pt)
            time.sleep(0.20)
            _click(click_pt)

        trade_queue = None
        trade_cond = None
        stop_evt = None
        executor_thread = None
        if allow_simul and (not self._dry_run):
            import threading
            from collections import deque

            trade_queue = deque()
            trade_cond = threading.Condition()
            stop_evt = threading.Event()

            def _executor() -> None:
                assert trade_queue is not None
                assert trade_cond is not None
                assert stop_evt is not None
                while not stop_evt.is_set():
                    req = None
                    with trade_cond:
                        while (not trade_queue) and (not stop_evt.is_set()):
                            trade_cond.wait(timeout=0.2)
                        if stop_evt.is_set():
                            break
                        if trade_queue:
                            req = trade_queue.popleft()
                    if req is None:
                        continue
                    idx, direction, reason, select_pt, invest_pt, expiry_pt, option_pt, click_pt, created_at = req
                    try:
                        logger.debug(
                            "Grid exec: cell=%d direction=%s reason=%s queued_age=%.2fs",
                            int(idx),
                            str(direction),
                            str(reason),
                            float(time.monotonic() - float(created_at)),
                        )
                        _execute_trade_points(select_pt, invest_pt, expiry_pt, option_pt, click_pt)
                    except Exception:
                        logger.exception("Grid exec falhou: cell=%d direction=%s", int(idx), str(direction))

            executor_thread = threading.Thread(target=_executor, name="grid-trade-exec", daemon=True)
            executor_thread.start()

        try:
            while True:
                self._ensure_emergency_stop()
                now = time.monotonic()
                if deadline is not None and now >= float(deadline):
                    return

                roi = _grid_roi_abs()
                if roi is None:
                    raise RuntimeError("grid_roi não configurado (adicione gui.grid_roi no config.toml)")
                if int(roi.width) <= 0 or int(roi.height) <= 0:
                    raise RuntimeError("grid_roi inválido (width/height <= 0)")

                frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
                quads = _quadrants(roi)
                origin_key = (
                    int(roi.left),
                    int(roi.top),
                    int(roi.width),
                    int(roi.height),
                    int(getattr(self._gui, "grid_seam_px", 0) or 0),
                    str(getattr(self._gui, "grid_split_mode", "fixed") or "fixed").strip().lower(),
                    getattr(self._gui, "grid_mid_x_px", None),
                    getattr(self._gui, "grid_mid_y_px", None),
                )
                if base_rel is None or base_rel_origin != origin_key:
                    b_invest = getattr(self._gui, "grid_base_invest_click", None)
                    b_expiry = getattr(self._gui, "grid_base_expiry_click", None)
                    b_opt = getattr(self._gui, "grid_base_expiry_option_click", None)
                    b_call = getattr(self._gui, "grid_base_call_click", None)
                    b_put = getattr(self._gui, "grid_base_put_click", None)

                    def _cell_rect_abs(x0: int, y0: int, x1: int, y1: int) -> Rect:
                        return Rect(
                            left=int(roi.left) + int(x0),
                            top=int(roi.top) + int(y0),
                            width=int(x1 - x0),
                            height=int(y1 - y0),
                        )

                    def _contains(r: Rect, p: Point) -> bool:
                        return (int(r.left) <= int(p.x) < int(r.left + r.width)) and (
                            int(r.top) <= int(p.y) < int(r.top + r.height)
                        )

                    def _find_ref_idx(p: Point | None) -> int | None:
                        if p is None:
                            return None
                        for q_idx, qx0, qy0, qx1, qy1 in quads:
                            rr = _cell_rect_abs(int(qx0), int(qy0), int(qx1), int(qy1))
                            if _contains(rr, p):
                                return int(q_idx)
                        return None

                    ref_candidates = [
                        _find_ref_idx(b_invest),
                        _find_ref_idx(b_expiry),
                        _find_ref_idx(b_opt),
                        _find_ref_idx(b_call),
                        _find_ref_idx(b_put),
                    ]
                    ref_candidates = [c for c in ref_candidates if c is not None]
                    ref_idx = int(ref_candidates[0]) if ref_candidates else 0
                    if ref_candidates:
                        counts: dict[int, int] = {}
                        for c in ref_candidates:
                            counts[int(c)] = int(counts.get(int(c), 0)) + 1
                        ref_idx = max(counts.items(), key=lambda kv: kv[1])[0]

                    ref_rect = None
                    for q_idx, qx0, qy0, qx1, qy1 in quads:
                        if int(q_idx) == int(ref_idx):
                            ref_rect = _cell_rect_abs(int(qx0), int(qy0), int(qx1), int(qy1))
                            break

                    if ref_rect is not None and b_invest is not None and b_expiry is not None and b_opt is not None and b_call is not None and b_put is not None:
                        base_rel = {
                            "invest": Point(x=int(b_invest.x) - int(ref_rect.left), y=int(b_invest.y) - int(ref_rect.top)),
                            "expiry": Point(x=int(b_expiry.x) - int(ref_rect.left), y=int(b_expiry.y) - int(ref_rect.top)),
                            "expiration": Point(x=int(b_expiry.x) - int(ref_rect.left), y=int(b_expiry.y) - int(ref_rect.top)),
                            "expiry_option": Point(x=int(b_opt.x) - int(ref_rect.left), y=int(b_opt.y) - int(ref_rect.top)),
                            "expiration_option": Point(x=int(b_opt.x) - int(ref_rect.left), y=int(b_opt.y) - int(ref_rect.top)),
                            "expiryoption": Point(x=int(b_opt.x) - int(ref_rect.left), y=int(b_opt.y) - int(ref_rect.top)),
                            "call": Point(x=int(b_call.x) - int(ref_rect.left), y=int(b_call.y) - int(ref_rect.top)),
                            "put": Point(x=int(b_put.x) - int(ref_rect.left), y=int(b_put.y) - int(ref_rect.top)),
                        }
                        base_rel_origin = origin_key
                    else:
                        base_rel = None
                        base_rel_origin = origin_key

                for idx, x0, y0, x1, y1 in quads:
                    pad = max(0, int(getattr(self._gui, "grid_cell_padding_px", 0) or 0))
                    sx0 = int(x0) + int(pad)
                    sy0 = int(y0) + int(pad)
                    sx1 = int(x1) - int(pad)
                    sy1 = int(y1) - int(pad)
                    if sx1 <= sx0 or sy1 <= sy0:
                        continue
                    sub = frame[int(sy0) : int(sy1), int(sx0) : int(sx1)]
                    if sub.size <= 0:
                        continue
                    vr = analyze_frame(sub, self._gui)
                    if vr.price_y is None:
                        continue

                    price_y = int(vr.price_y)
                    if vr.support_y is not None:
                        sy = int(vr.support_y)
                        if last_support_y[idx] is None or abs(price_y - sy) >= min_update_dist:
                            last_support_y[idx] = sy
                    if vr.resistance_y is not None:
                        ry = int(vr.resistance_y)
                        if last_resistance_y[idx] is None or abs(price_y - ry) >= min_update_dist:
                            last_resistance_y[idx] = ry

                    if prev_price_y[idx] is None:
                        prev_price_y[idx] = price_y
                        continue

                    action = _decide_action(
                        int(prev_price_y[idx]),
                        price_y,
                        last_support_y[idx],
                        last_resistance_y[idx],
                        tolerance_px=int(self._gui.cross_tolerance_px),
                        require_entry=bool(self._gui.touch_requires_entry),
                    )
                    prev_price_y[idx] = price_y

                    if action is None:
                        if auto_adjust and (last_support_y[idx] is None or last_resistance_y[idx] is None):
                            if now - float(last_adjust_at[idx]) >= 1.0:
                                last_adjust_at[idx] = now
                                cell = Rect(
                                    left=int(roi.left) + int(x0),
                                    top=int(roi.top) + int(y0),
                                    width=int(x1 - x0),
                                    height=int(y1 - y0),
                                )
                                _try_make_lines_visible_in_rect(cell)
                        continue

                    direction, reason = action

                    if bool(self._gui.prevent_overlapping_trades) and now < float(trade_lock_until[idx]):
                        level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                        if str(direction) == "call":
                            ly = last_support_y[idx]
                            if ly is None:
                                continue
                            prev_ly = fired_support_y[idx]
                            if prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                                continue
                            fired_support_y[idx] = int(ly)
                        else:
                            ly = last_resistance_y[idx]
                            if ly is None:
                                continue
                            prev_ly = fired_resistance_y[idx]
                            if prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                                continue
                            fired_resistance_y[idx] = int(ly)
                        action_pt = "COMPRA" if str(direction) == "call" else "VENDA"
                        logger.info("GRID cell=%d %s (%s) motivo=%s IGNORADO (operação em andamento)", int(idx), action_pt, str(direction), str(reason))
                        continue

                    if now - float(last_trade_at[idx]) < float(self._gui.cooldown_seconds):
                        continue

                    level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                    if str(direction) == "call":
                        ly = last_support_y[idx]
                        prev_ly = fired_support_y[idx]
                        if ly is not None and prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                            continue
                        fired_support_y[idx] = ly if ly is not None else fired_support_y[idx]
                    else:
                        ly = last_resistance_y[idx]
                        prev_ly = fired_resistance_y[idx]
                        if ly is not None and prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                            continue
                        fired_resistance_y[idx] = ly if ly is not None else fired_resistance_y[idx]
                    cell_rect = Rect(
                        left=int(roi.left) + int(x0),
                        top=int(roi.top) + int(y0),
                        width=int(x1 - x0),
                        height=int(y1 - y0),
                    )
                    select_pt = Point(
                        x=int(cell_rect.left + int(round(float(cell_rect.width) * 0.25))),
                        y=int(cell_rect.top + int(round(float(cell_rect.height) * 0.35))),
                    )
                    invest_pt = _offset_pt(cell_rect, "invest")
                    expiry_pt = _offset_pt(cell_rect, "expiry")
                    option_pt = _offset_pt(cell_rect, "expiry_option")
                    click_pt = _offset_pt(cell_rect, str(direction))
                    action_pt = "COMPRA" if str(direction) == "call" else "VENDA"
                    logger.info("GRID cell=%d %s (%s) motivo=%s", int(idx), action_pt, str(direction), str(reason))
                    logger.debug(
                        "Grid pontos: cell=%d invest=%s expiry=%s expiry_opt=%s click=%s",
                        int(idx),
                        invest_pt,
                        expiry_pt,
                        option_pt,
                        click_pt,
                    )

                    if self._dry_run:
                        last_trade_at[idx] = now
                        if bool(self._gui.prevent_overlapping_trades):
                            trade_lock_until[idx] = now + float(self._gui.expiry_seconds)
                        continue

                    if allow_simul and trade_queue is not None and trade_cond is not None:
                        last_trade_at[idx] = now
                        if bool(self._gui.prevent_overlapping_trades):
                            trade_lock_until[idx] = now + float(self._gui.expiry_seconds)
                        with trade_cond:
                            trade_queue.append(
                                (
                                    int(idx),
                                    str(direction),
                                    str(reason),
                                    select_pt,
                                    invest_pt,
                                    expiry_pt,
                                    option_pt,
                                    click_pt,
                                    float(now),
                                )
                            )
                            trade_cond.notify()
                        continue

                    _execute_trade_points(select_pt, invest_pt, expiry_pt, option_pt, click_pt)
                    last_trade_at[idx] = now
                    if bool(self._gui.prevent_overlapping_trades):
                        trade_lock_until[idx] = now + float(self._gui.expiry_seconds)

                if now - float(last_log_at) >= max(0.2, float(log_interval_seconds)):
                    last_log_at = now
                    parts: list[str] = []
                    for i in (0, 1, 2, 3):
                        parts.append(
                            f"{i}:p={prev_price_y[i]} s={last_support_y[i]} r={last_resistance_y[i]} lock={'1' if now < float(trade_lock_until[i]) else '0'}"
                        )
                    logger.debug("Grid status: %s", " | ".join(parts))

                time.sleep(dt)
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if trade_cond is not None:
                try:
                    with trade_cond:
                        trade_cond.notify_all()
                except Exception:
                    pass
            if executor_thread is not None:
                try:
                    executor_thread.join(timeout=1.5)
                except Exception:
                    pass

    def run_multi(
        self,
        timeout_seconds: float = 0.0,
    ) -> None:
        self._ensure_emergency_stop()
        _, ui_capturer = self._ensure_capturers()
        assets: list[GuiMultiAssetConfig] = list(getattr(self._gui, "multi_assets", []) or [])
        if not assets:
            raise RuntimeError("gui.multi_assets não configurado (adicione uma lista de ROIs e botões no config.toml)")

        dt = 1.0 / max(24.0, float(self._gui.fps) * float(len(assets)))
        min_update_dist = max(0, int(self._gui.line_update_min_distance_px))
        deadline = None if float(timeout_seconds) <= 0.0 else (time.monotonic() + float(timeout_seconds))

        prev_price_y: dict[int, int | None] = {i: None for i in range(len(assets))}
        last_support_y: dict[int, int | None] = {i: None for i in range(len(assets))}
        last_resistance_y: dict[int, int | None] = {i: None for i in range(len(assets))}
        fired_support_y: dict[int, int | None] = {i: None for i in range(len(assets))}
        fired_resistance_y: dict[int, int | None] = {i: None for i in range(len(assets))}
        last_trade_at: dict[int, float] = {i: 0.0 for i in range(len(assets))}
        trade_lock_until: dict[int, float] = {i: 0.0 for i in range(len(assets))}
        last_warn_at = 0.0

        def _execute_asset_trade(asset: GuiMultiAssetConfig, direction: str) -> None:
            roi = asset.roi
            focus_pt = Point(x=int(roi.left + roi.width // 2), y=int(roi.top + roi.height // 2))
            stake_text = _format_stake(self._gui.stake_value)
            _click(focus_pt)
            time.sleep(0.06)
            _click(asset.invest_click)
            time.sleep(0.05)
            send_ctrl_a()
            time.sleep(0.03)
            type_text(stake_text)
            time.sleep(0.05)
            _click(asset.expiry_click)
            time.sleep(0.20)
            _click(asset.expiry_option_click)
            time.sleep(0.20)
            call_pt = asset.call_click
            put_pt = asset.put_click
            if str(direction) == "call":
                _click(call_pt)
            else:
                _click(put_pt)

        while True:
            self._ensure_emergency_stop()
            now = time.monotonic()
            if deadline is not None and now >= float(deadline):
                return

            any_price = False
            for idx, asset in enumerate(assets):
                roi = asset.roi
                if int(roi.width) <= 0 or int(roi.height) <= 0:
                    continue
                frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
                vr = analyze_frame(frame, self._gui)
                if vr.price_y is None:
                    continue
                any_price = True

                price_y = int(vr.price_y)
                if vr.support_y is not None:
                    sy = int(vr.support_y)
                    if last_support_y[idx] is None or abs(price_y - sy) >= min_update_dist:
                        last_support_y[idx] = sy
                if vr.resistance_y is not None:
                    ry = int(vr.resistance_y)
                    if last_resistance_y[idx] is None or abs(price_y - ry) >= min_update_dist:
                        last_resistance_y[idx] = ry

                if prev_price_y[idx] is None:
                    prev_price_y[idx] = price_y
                    continue
                action = _decide_action(
                    int(prev_price_y[idx]),
                    price_y,
                    last_support_y[idx],
                    last_resistance_y[idx],
                    tolerance_px=int(self._gui.cross_tolerance_px),
                    require_entry=bool(self._gui.touch_requires_entry),
                )
                prev_price_y[idx] = price_y
                if action is None:
                    continue

                direction, reason = action

                if bool(self._gui.prevent_overlapping_trades) and now < float(trade_lock_until[idx]):
                    level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                    if str(direction) == "call":
                        ly = last_support_y[idx]
                        if ly is None:
                            continue
                        prev_ly = fired_support_y[idx]
                        if prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                            continue
                        fired_support_y[idx] = int(ly)
                    else:
                        ly = last_resistance_y[idx]
                        if ly is None:
                            continue
                        prev_ly = fired_resistance_y[idx]
                        if prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                            continue
                        fired_resistance_y[idx] = int(ly)
                    action_pt = "COMPRA" if str(direction) == "call" else "VENDA"
                    nm = str(getattr(asset, "name", "") or "").strip()
                    if nm:
                        logger.info("MULTI idx=%d %s (%s) nome=%s motivo=%s IGNORADO (operação em andamento)", int(idx), action_pt, str(direction), nm, str(reason))
                    else:
                        logger.info("MULTI idx=%d %s (%s) motivo=%s IGNORADO (operação em andamento)", int(idx), action_pt, str(direction), str(reason))
                    continue

                if now - float(last_trade_at[idx]) < float(self._gui.cooldown_seconds):
                    continue

                level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                if str(direction) == "call":
                    ly = last_support_y[idx]
                    prev_ly = fired_support_y[idx]
                    if ly is not None and prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                        continue
                    fired_support_y[idx] = ly if ly is not None else fired_support_y[idx]
                else:
                    ly = last_resistance_y[idx]
                    prev_ly = fired_resistance_y[idx]
                    if ly is not None and prev_ly is not None and abs(int(ly) - int(prev_ly)) <= level_lock_dist:
                        continue
                    fired_resistance_y[idx] = ly if ly is not None else fired_resistance_y[idx]
                action_pt = "COMPRA" if str(direction) == "call" else "VENDA"
                nm = str(getattr(asset, "name", "") or "").strip()
                if nm:
                    logger.info("MULTI idx=%d %s (%s) nome=%s motivo=%s", int(idx), action_pt, str(direction), nm, str(reason))
                else:
                    logger.info("MULTI idx=%d %s (%s) motivo=%s", int(idx), action_pt, str(direction), str(reason))

                last_trade_at[idx] = now
                if bool(self._gui.prevent_overlapping_trades):
                    trade_lock_until[idx] = now + float(self._gui.expiry_seconds)
                if self._dry_run:
                    continue

                try:
                    _execute_asset_trade(asset, str(direction))
                except Exception:
                    logger.exception("Falha ao executar trade MULTI idx=%d direction=%s", int(idx), str(direction))

            if (not any_price) and (now - float(last_warn_at) >= 8.0):
                last_warn_at = now
                logger.warning(
                    "MULTI: sem preço detectado em nenhuma ROI. Ajuste gui.price_hsv_* / gui.min_row_coverage "
                    "ou ative gui.price_from_resistance_mask=true."
                )

            time.sleep(dt)

    def _norm_asset_text(self, s: str) -> str:
        return "".join(ch for ch in str(s or "").upper() if ch.isalnum())

    def _set_last_open_asset_status(self, **kwargs: object) -> None:
        status = dict(self._last_open_asset_status)
        status.update(kwargs)
        self._last_open_asset_status = status

    def get_last_open_asset_status(self) -> dict[str, object]:
        return dict(self._last_open_asset_status)

    def _fetch_remote_config(self) -> dict | None:
        """Busca as configurações do robô (ativos, níveis, ws_config, price_config) no painel."""
        if not self._cfg.api.panel.enabled or not self._cfg.api.panel.base_url:
            return None
            
        try:
            import requests
            url = f"{self._cfg.api.panel.base_url.rstrip('/')}/api/robot/config"
            headers = {"Accept": "application/json"}
            
            # Tenta carregar a API Key do ambiente
            api_key = self._panel_api_key()
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            
            payload = {"robot_id": self._panel_robot_id()}
            res = requests.get(url, params=payload, headers=headers, timeout=5.0)
            
            if res.status_code == 200:
                data = res.json()
                logger.info("Configurações remotas carregadas com sucesso.")
                
                # Se houver price_config, injeta no environ para o monitor de preços
                price_cfg = data.get("price_config")
                if isinstance(price_cfg, dict):
                    provider = price_cfg.get("provider")
                    api_key_price = price_cfg.get("api_key")
                    
                    if provider:
                        os.environ["ROBO_PRICE_PROVIDER"] = str(provider)
                        logger.info("Provedor de preços remoto configurado: %s", provider)
                    
                    if api_key_price:
                        # Se o provedor for finnhub, define a chave específica
                        if str(provider).lower() == "finnhub":
                            os.environ["FINNHUB_API_KEY"] = str(api_key_price)
                        # Define também uma chave genérica
                        os.environ["ROBO_PRICE_API_KEY"] = str(api_key_price)
                        logger.info("API Key de preços remota configurada.")
                
                return data
            else:
                logger.error("Erro ao buscar configurações remotas (HTTP %d): %s", res.status_code, res.text)
        except Exception as e:
            logger.error("Erro de conexão ao buscar configurações remotas: %s", e)
        return None

    def _check_license(self) -> bool:
        """Verifica se a licença do robot_id está ativa no painel."""
        if not self._cfg.api.panel.enabled or not self._cfg.api.panel.base_url:
            return True # Se não tem painel, assume que não precisa de licença
            
        try:
            import requests
            url = f"{self._cfg.api.panel.base_url.rstrip('/')}{self._cfg.api.panel.license_path}"
            payload = {"robot_id": self._cfg.api.panel.robot_id}
            headers = {}
            key_env = self._cfg.api.panel.api_key_env
            if key_env:
                api_key = os.environ.get(key_env, "").strip()
                if api_key:
                    headers["Authorization"] = f"Bearer {api_key}"
            
            res = requests.post(url, json=payload, headers=headers, timeout=5.0)
            if res.status_code == 200:
                data = res.json()
                if data.get("active") is True:
                    return True
                else:
                    logger.error("Licença INVÁLIDA para o robot_id: %s. Motivo: %s", 
                                 self._cfg.api.panel.robot_id, data.get("message", "Desativada"))
            else:
                logger.error("Erro ao verificar licença (HTTP %d): %s", res.status_code, res.text)
        except Exception as e:
            logger.error("Erro de conexão ao verificar licença: %s", e)
            
        # Se falhar a conexão ou licença for inválida, toca o bipe duplo
        try:
            winsound.Beep(1000, 200)
            time.sleep(0.1)
            winsound.Beep(1000, 200)
        except Exception:
            pass
            
        return False

    def _read_window_asset_text(self) -> tuple[str, str]:
        try:
            import cv2  # type: ignore[import-not-found]
        except Exception:
            return "", ""
        try:
            import numpy as np  # type: ignore[import-not-found]
        except Exception:
            np = None  # type: ignore[assignment]
        try:
            import pytesseract  # type: ignore[import-not-found]
        except Exception:
            return "", ""

        try:
            pytesseract.pytesseract.tesseract_cmd = str(self._gui.tesseract_cmd)
        except Exception:
            pass
        if not bool(self._tesseract_checked):
            self._tesseract_checked = True
            try:
                _ = pytesseract.get_tesseract_version()
                self._tesseract_ok = True
            except Exception:
                self._tesseract_ok = False
        if not bool(self._tesseract_ok):
            now = time.monotonic()
            if now - float(self._last_tesseract_warn_at) >= 30.0:
                self._last_tesseract_warn_at = now
                logger.warning(
                    "Tesseract não disponível (gui.tesseract_cmd=%s). Confirmação de ativo pode falhar.",
                    str(self._gui.tesseract_cmd),
                )
            return "", ""

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is None:
            return "", ""

        def _ocr_best(img_bgr) -> tuple[str, str]:
            h2, w2 = img_bgr.shape[:2]
            if h2 <= 0 or w2 <= 0:
                return "", ""
            crops2: list[tuple[int, int, int, int]] = [
                (0, 0, min(w2, int(round(w2 * 0.55))), min(h2, int(round(h2 * 0.55)))),
                (0, 0, min(w2, int(round(w2 * 0.40))), min(h2, int(round(h2 * 0.40)))),
            ]
            best_txt2 = ""
            best_norm2 = ""
            for x0, y0, x1, y1 in crops2:
                if x1 <= x0 or y1 <= y0:
                    continue
                crop2 = img_bgr[int(y0) : int(y1), int(x0) : int(x1)]
                if getattr(crop2, "size", 0) == 0:
                    continue
                gray = cv2.cvtColor(crop2, cv2.COLOR_BGR2GRAY)
                gray2 = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_LINEAR)
                _, th = cv2.threshold(gray2, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                inv = 255 - th
                th = cv2.GaussianBlur(th, (3, 3), 0)
                inv = cv2.GaussianBlur(inv, (3, 3), 0)
                for img in (inv, th, gray2):
                    for psm in (7, 6, 11):
                        try:
                            t1 = pytesseract.image_to_string(img, config=f"--psm {int(psm)} -l eng")
                        except Exception:
                            t1 = ""
                        t1 = str(t1 or "").strip()
                        if not t1:
                            continue
                        n1 = self._norm_asset_text(t1)
                        if n1:
                            n1 = (
                                n1.replace("0", "O")
                                .replace("1", "I")
                                .replace("5", "S")
                                .replace("8", "B")
                            )
                        if len(n1) > len(best_norm2):
                            best_txt2 = t1
                            best_norm2 = n1
            return best_txt2, best_norm2

        if np is not None:
            try:
                tab_h = int(max(70, min(160, round(int(win.height) * 0.12))))
                tab_rect = Rect(left=int(win.left), top=int(win.top), width=int(win.width), height=int(tab_h))
                tab_bgr, _, _ = ui_capturer.grab_bgr_with_origin(tab_rect)
                th, tw = tab_bgr.shape[:2]
                if th > 0 and tw > 0:
                    hsv = cv2.cvtColor(tab_bgr, cv2.COLOR_BGR2HSV)
                    lower = np.array([5, 90, 120], dtype=np.uint8)
                    upper = np.array([30, 255, 255], dtype=np.uint8)
                    mask = cv2.inRange(hsv, lower, upper)
                    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
                    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    best = None
                    best_score = -1.0
                    for c in cnts:
                        x, y, w3, h3 = cv2.boundingRect(c)
                        if w3 < 30 or h3 < 2:
                            continue
                        if y < int(th * 0.35):
                            continue
                        score = float(w3) + float(y) * 0.1
                        if score > best_score:
                            best_score = score
                            best = (x, y, w3, h3)
                    if best is not None:
                        x, y, w3, h3 = best
                        x0 = max(0, int(x) - 10)
                        x1 = min(tw, int(x) + int(w3) + 10)
                        y1 = min(th, int(y) + int(h3) + 4)
                        y0 = max(0, int(y) - 70)
                        tab_crop = tab_bgr[y0:y1, x0:x1]
                        if tab_crop.shape[1] > 40:
                            tab_crop = tab_crop[:, 28:]
                        ttxt, tnorm = _ocr_best(tab_crop)
                        if tnorm:
                            return ttxt, tnorm
            except Exception:
                pass

        grab_rect = win
        if self._rel_roi is not None:
            try:
                dx, dy, ww, hh = self._rel_roi
                header_h = min(int(hh), max(90, int(round(int(hh) * 0.30))))
                grab_rect = Rect(
                    left=int(win.left) + int(dx),
                    top=int(win.top) + int(dy),
                    width=int(ww),
                    height=int(header_h),
                )
            except Exception:
                grab_rect = win

        bgr, _, _ = ui_capturer.grab_bgr_with_origin(grab_rect)
        return _ocr_best(bgr)

    def _wait_asset_selected(self, iq_symbol: str, timeout_seconds: float = 5.0) -> bool:
        """Aguarda confirmação OCR do ativo e bloqueia se for OTC por engano."""
        # Limpa o símbolo esperado (ex: EURJPY)
        want = self._clean_ocr_asset_name(iq_symbol)
        if not want:
            return False
            
        is_expected_otc = "OTC" in iq_symbol.upper()
        deadline = time.monotonic() + float(timeout_seconds)
        
        while time.monotonic() < deadline:
            # Usa a nossa função de OCR melhorada (que já faz 3 passagens e limpa o texto)
            current_name_raw = self._get_active_asset_name()
            if not current_name_raw:
                time.sleep(0.3)
                continue
                
            # O nome já vem limpo de _get_active_asset_name, mas vamos garantir
            current_name = self._clean_ocr_asset_name(current_name_raw)
            is_current_otc = "OTC" in current_name_raw.upper()
            
            # Se o status de OTC não bate, aborta na hora (Proteção principal)
            if is_expected_otc != is_current_otc:
                logger.error("ERRO CRÍTICO: Conflito de OTC! Sinal pediu %s mas o robô abriu %s. ABORTANDO TRADE.", iq_symbol, current_name_raw)
                return False
            
            # Se o status de OTC bate, vamos ser flexíveis com o nome (como solicitado pelo usuário)
            if self._ocr_asset_symbols_match(want, current_name, current_name_raw):
                logger.info("OK: Ativo confirmado (Fuzzy OCR): %s (OTC: %s)", current_name, is_current_otc)
                return True
            # 1. Verifica se um está contido no outro
            if want in current_name or current_name in want:
                logger.info("OK: Ativo confirmado (Contido): %s (OTC: %s)", current_name, is_current_otc)
                return True
            
            # 2. Verifica se as moedas do par estão presentes (independente da ordem)
            # Ex: NZDCAD vs CADNZD
            common_letters = len(set(want) & set(current_name))
            if common_letters >= 5: # Para um par de 6 letras, 5 letras em comum é muito provável ser o mesmo
                logger.info("OK: Ativo confirmado (Similaridade Alta): %s (OTC: %s)", current_name, is_current_otc)
                return True
            
            # 3. Caso especial: se o sinal tem 6 letras (par de moedas) e o lido tem as mesmas letras
            if len(want) == 6 and len(current_name) >= 6:
                set_want = set(want)
                set_curr = set(current_name)
                if set_want.issubset(set_curr) or set_curr.issubset(set_want):
                    logger.info("OK: Ativo confirmado (Letras batem): %s (OTC: %s)", current_name, is_current_otc)
                    return True
            
            # Se não bateu nem o básico, talvez ainda esteja carregando ou é outro par mesmo
            logger.warning("Ativo na tela (%s) ainda não parece ser o solicitado (%s). Tentando novamente...", current_name, want)
            
            time.sleep(0.3)
            
        logger.warning("Timeout aguardando confirmação OCR para: %s (Visto: %s)", iq_symbol, current_name if 'current_name' in locals() else "nada")
        return False

    def _grab_frame_for_vision(self):
        capturer, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None and self._rel_roi is not None:
            dx, dy, ww, hh = self._rel_roi
            roi = Rect(left=int(win.left) + int(dx), top=int(win.top) + int(dy), width=int(ww), height=int(hh))
            frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
            return frame
        return capturer.grab_bgr()

    def _chart_focus_points(self) -> tuple[Point, Point] | None:
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is None:
            return None
        if self._rel_roi is not None:
            dx, dy, ww, hh = self._rel_roi
            left = int(win.left) + int(dx)
            top = int(win.top) + int(dy)
            center = Point(x=int(left + int(ww) // 2), y=int(top + int(hh) // 2))
            axis = Point(x=int(left + int(ww) - 8), y=int(top + int(hh) // 2))
            return center, axis
        center = Point(x=int(win.left + int(win.width) // 2), y=int(win.top + int(win.height) // 2))
        axis = Point(x=int(win.left + int(win.width) - 30), y=int(win.top + int(win.height) // 2))
        return center, axis

    def _try_make_lines_visible(self) -> None:
        pts = self._chart_focus_points()
        if pts is None:
            return
        center, axis = pts
        _click(axis)
        time.sleep(0.04)
        for _ in range(4):
            mouse_wheel(-120)
            time.sleep(0.03)
        _click(center)
        time.sleep(0.04)

    def _wait_for_visual_touch(
        self,
        direction: str,
        timeout_seconds: float = 20.0,
        require_entry_override: bool | None = None,
    ) -> bool:
        direction_norm = str(direction or "").strip().lower()
        if direction_norm not in {"call", "put"}:
            return False

        tolerance_px = int(self._gui.cross_tolerance_px)
        require_entry = bool(require_entry_override) if require_entry_override is not None else bool(self._gui.touch_requires_entry)
        min_update_dist = max(0, int(self._gui.line_update_min_distance_px))
        dt = 1.0 / max(24.0, float(self._gui.fps) * 4.0)

        deadline = time.monotonic() + float(timeout_seconds)
        last_support_y: int | None = None
        last_resistance_y: int | None = None
        was_inside: bool | None = None
        last_adjust_at = 0.0
        adjust_count = 0
        max_adjusts = 3
        stable_line_count = 0
        stable_line_y: int | None = None

        while time.monotonic() < deadline:
            self._ensure_emergency_stop()
            frame = self._grab_frame_for_vision()
            vr = analyze_frame(frame, self._gui)
            if vr.price_y is None:
                time.sleep(dt)
                continue

            price_y = int(vr.price_y)
            if vr.support_y is not None:
                sy = int(vr.support_y)
                if last_support_y is None or abs(price_y - sy) >= min_update_dist:
                    last_support_y = sy
            if vr.resistance_y is not None:
                ry = int(vr.resistance_y)
                if last_resistance_y is None or abs(price_y - ry) >= min_update_dist:
                    last_resistance_y = ry

            line_y = last_support_y if direction_norm == "call" else last_resistance_y
            if line_y is None:
                now = time.monotonic()
                if now - float(last_adjust_at) >= 0.8 and int(adjust_count) < int(max_adjusts):
                    last_adjust_at = now
                    adjust_count += 1
                    self._try_make_lines_visible()
                stable_line_count = 0
                stable_line_y = None
                time.sleep(dt)
                continue
            if stable_line_y is None:
                stable_line_y = int(line_y)
                stable_line_count = 1
            else:
                if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                    stable_line_count += 1
                else:
                    stable_line_y = int(line_y)
                    stable_line_count = 1
            if stable_line_count < 2:
                time.sleep(dt)
                continue

            inside = abs(int(price_y) - int(line_y)) <= tolerance_px
            if require_entry:
                if was_inside is None:
                    was_inside = inside
                elif inside and (not was_inside):
                    return True
                was_inside = inside
            else:
                if inside:
                    return True

            time.sleep(dt)

        return False

    def _resolve_price_provider(self) -> str:
        v = str(os.environ.get("ROBO_PRICE_PROVIDER") or os.environ.get("API_PRICE_PROVIDER") or "").strip()
        if not v and not self._dotenv_loaded:
            self._try_load_dotenv(".env")
            v = str(os.environ.get("ROBO_PRICE_PROVIDER") or os.environ.get("API_PRICE_PROVIDER") or "").strip()
        if v:
            return v.lower()
        api_cfg = getattr(self._cfg, "api", None)
        price_cfg = getattr(api_cfg, "price", None) if api_cfg is not None else None
        return str(getattr(price_cfg, "provider", "http") or "http").strip().lower()

    def _normalize_twelvedata_symbol(self, symbol: str) -> str:
        s = str(symbol or "").strip().upper().replace(" ", "")
        if not s:
            return ""
        if "/" in s:
            parts = [p for p in s.split("/") if p]
            if len(parts) == 2:
                return f"{parts[0]}/{parts[1]}"
            return s
        if len(s) == 6 and s.isalpha():
            return f"{s[:3]}/{s[3:]}"
        return s

    def _normalize_yahoo_ticker(self, symbol: str) -> str:
        t = str(symbol or "").strip().upper().replace(" ", "")
        if not t:
            return ""
        if "/" in t:
            parts = [p for p in t.split("/") if p]
            if len(parts) == 2:
                base, quote = parts[0], parts[1]
                crypto = {
                    "BTC",
                    "ETH",
                    "LTC",
                    "XRP",
                    "BCH",
                    "ADA",
                    "SOL",
                    "DOGE",
                    "DOT",
                    "BNB",
                    "AVAX",
                    "LINK",
                    "TRX",
                    "XLM",
                    "UNI",
                }
                if base in crypto or quote in crypto:
                    t = f"{base}-{quote}"
                else:
                    t = f"{base}{quote}"
        if t and ("=" not in t) and ("^" not in t) and ("-" not in t):
            t = f"{t}=X"
        return t

    def _format_api_price(self, p: float | None) -> str:
        if p is None:
            return "N/A"
        try:
            v = float(p)
        except Exception:
            return "N/A"
        av = abs(v)
        if av >= 1000.0:
            return f"{v:.2f}"
        elif av >= 100.0:
            return f"{v:.3f}"
        return f"{v:.6f}"

    def _fetch_prices_from_yahoo(self, symbols: list[str]) -> dict[str, float] | None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        price_cfg = api_cfg.price

        try:
            import concurrent.futures
            import json
            import urllib.error
            import urllib.parse
            import urllib.request
        except Exception:
            return None

        out: dict[str, float] = {}
        ticker_by_symbol: dict[str, str] = {}
        for s in symbols:
            t = self._normalize_yahoo_ticker(s)
            if t:
                ticker_by_symbol[str(s)] = t

        def _fetch_one(src_symbol: str) -> float | None:
            ticker = ticker_by_symbol.get(src_symbol) or ""
            if not ticker:
                return None
            url = "https://query1.finance.yahoo.com/v8/finance/chart/{t}".format(
                t=urllib.parse.quote(ticker, safe="")
            )
            url = f"{url}?interval=1m&range=1d"
            try:
                req = urllib.request.Request(
                    url,
                    method="GET",
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Accept": "application/json,text/plain,*/*",
                    },
                )
                with urllib.request.urlopen(req, timeout=float(price_cfg.timeout_seconds)) as resp:
                    raw = resp.read()
            except urllib.error.HTTPError as e:
                try:
                    code = int(getattr(e, "code", 0) or 0)
                except Exception:
                    code = 0
                if code == 429:
                    now = time.monotonic()
                    self._api_backoff_until[f"yahoo:{src_symbol}"] = now + 30.0
                    logger.warning("Yahoo rate limit (429) em %s, aguardando 30s", str(src_symbol))
                return None
            except Exception:
                return None

            try:
                obj = json.loads(raw.decode("utf-8", errors="ignore"))
            except Exception:
                return None
            closes = self._json_path_get(obj, "chart.result.0.indicators.quote.0.close")
            if isinstance(closes, list) and closes:
                for it in reversed(closes):
                    if it is None:
                        continue
                    try:
                        return float(it)  # type: ignore[arg-type]
                    except Exception:
                        continue
            meta = self._json_path_get(obj, "chart.result.0.meta")
            closes = self._json_path_get(obj, "chart.result.0.indicators.quote.0.close")
            if isinstance(closes, list) and closes:
                for it in reversed(closes):
                    if it is None:
                        continue
                    try:
                        return float(it)  # type: ignore[arg-type]
                    except Exception:
                        continue
            if isinstance(meta, dict) and "regularMarketPrice" in meta:
                try:
                    return float(meta["regularMarketPrice"])  # type: ignore[arg-type]
                except Exception:
                    return None
            return None

        max_workers = max(2, min(8, int(getattr(price_cfg, "yahoo_max_workers", 6) or 6)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
            futs = {ex.submit(_fetch_one, s): s for s in ticker_by_symbol.keys()}
            for fut in concurrent.futures.as_completed(futs):
                src = futs.get(fut) or ""
                try:
                    px = fut.result()
                except Exception:
                    px = None
                if src and px is not None:
                    out[src] = float(px)
        return out

    def _run_api_loop(
        self,
        notify_only: bool,
        ping_prices: bool,
        ping_interval_seconds: float,
        asset_step_delay_seconds: float,
        asset_after_open_delay_seconds: float,
        touch_timeout_seconds: float,
    ) -> None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None or api_cfg.price is None or not bool(api_cfg.price.enabled):
            raise RuntimeError("api.price.enabled precisa estar true no config.toml")

        provider = self._resolve_price_provider()
        dt = max(0.05, float(api_cfg.price.poll_interval_seconds))
        effective_poll = float(api_cfg.price.poll_interval_seconds)
        if provider in {"yahoo", "yahoo_finance", "yahoo-finance", "yf"}:
            effective_poll = max(effective_poll, 2.0)
        base_triggers = list(api_cfg.triggers)
        base_levels = list(getattr(api_cfg, "levels", []) or [])
        fired: set[str] = set()
        last_fire_at: dict[str, float] = {}
        last_fetch_at: dict[str, float] = {}
        last_price: dict[str, float] = {}
        prev_price: dict[str, float] = {}
        pending_trades: list[dict] = []
        ping_enabled = bool(ping_prices) and float(ping_interval_seconds) > 0.0
        ping_dt = max(0.1, float(ping_interval_seconds))
        last_ping_at = 0.0
        last_ping_price: dict[str, float] = {}
        last_panel_ping_at = 0.0

        while True:
            self._ensure_emergency_stop()
            start = time.perf_counter()
            now = time.monotonic()

            panel = self._panel_cfg()
            fetch_remote = (panel is not None) and self._panel_fetch_remote_config_enabled()
            if fetch_remote:
                poll_dt = float(getattr(panel, "levels_poll_interval_seconds", 2.0) or 2.0)
                if now - float(self._panel_last_levels_fetch_at) >= max(0.25, poll_dt) or not self._panel_levels_cache:
                    self._panel_last_levels_fetch_at = now
                    try:
                        cfg = self._panel_fetch_config()
                    except Exception:
                        cfg = None
                    levels = None
                    assets = None
                    if isinstance(cfg, dict):
                        levels = cfg.get("levels")
                        assets = cfg.get("assets")
                    if isinstance(levels, list):
                        lv = [dict(it) for it in levels if isinstance(it, dict)]
                    else:
                        try:
                            lv = self._panel_fetch_levels()
                        except Exception:
                            lv = None
                    if lv is not None:
                        self._panel_levels_cache = lv
                        self._panel_triggers_cache = self._expand_panel_levels_to_triggers(lv)
                    if isinstance(assets, list):
                        self._panel_assets_cache = [dict(it) for it in assets if isinstance(it, dict)]

            panel_triggers: list[ApiTriggerConfig] = []
            if fetch_remote and self._panel_triggers_cache:
                for it in self._panel_triggers_cache:
                    try:
                        panel_triggers.append(
                            ApiTriggerConfig(
                                id=str(it.get("id") or "").strip(),
                                iq_symbol=str(it.get("iq_symbol") or "").strip(),
                                api_symbol=(str(it.get("api_symbol") or "").strip() or None),
                                direction=str(it.get("direction") or "").strip(),
                                condition=str(it.get("condition") or "").strip(),
                                target_price=float(it.get("target_price")),
                                once=bool(it.get("once")) if ("once" in it) else True,
                                cooldown_seconds=float(it.get("cooldown_seconds")) if ("cooldown_seconds" in it) else 5.0,
                            )
                        )
                    except Exception:
                        continue
            triggers = [*base_triggers, *panel_triggers]

            watch_symbols: set[str] = set()
            for t in triggers:
                try:
                    watch_symbols.add(str(t.api_symbol or t.iq_symbol))
                except Exception:
                    pass
            for lv in base_levels:
                try:
                    watch_symbols.add(str(getattr(lv, "api_symbol", None) or getattr(lv, "iq_symbol", "")))
                except Exception:
                    pass
            if fetch_remote:
                for lv in self._panel_levels_cache:
                    try:
                        watch_symbols.add(str(lv.get("api_symbol") or lv.get("iq_symbol") or ""))
                    except Exception:
                        pass
                for a in self._panel_assets_cache:
                    try:
                        if ("enabled" in a) and (not bool(a.get("enabled"))):
                            continue
                        watch_symbols.add(str(a.get("api_symbol") or a.get("iq_symbol") or ""))
                    except Exception:
                        pass
            watch_symbols = {str(s).strip() for s in watch_symbols if str(s).strip()}

            if panel is not None and (now - float(last_panel_ping_at) >= 10.0):
                last_panel_ping_at = now
                try:
                    self._panel_emit(
                        "trade_step",
                        {"step": "ping", "mode": "api", "provider": str(provider), "watch_symbols": int(len(watch_symbols))},
                    )
                except Exception:
                    pass

            if not watch_symbols:
                time.sleep(dt)
                continue

            if (not notify_only) and (not triggers):
                time.sleep(dt)
                continue

            if provider in {"yahoo", "yahoo_finance", "yahoo-finance", "yf"}:
                due: list[str] = []
                for api_symbol in sorted(watch_symbols):
                    fetch_at = float(last_fetch_at.get(api_symbol, 0.0))
                    if now - fetch_at >= float(effective_poll) or api_symbol not in last_price:
                        backoff_until = float(self._api_backoff_until.get(f"yahoo:{api_symbol}", 0.0))
                        if now < backoff_until:
                            continue
                        due.append(api_symbol)

                if due:
                    batch = self._fetch_prices_from_yahoo(due) or {}
                    for api_symbol, px in batch.items():
                        if api_symbol in last_price:
                            prev_price[api_symbol] = float(last_price[api_symbol])
                        last_price[api_symbol] = float(px)
                        last_fetch_at[api_symbol] = now
                        if panel is not None and self._panel_send_price_events():
                            last_emit = float(self._panel_last_price_emit_at.get(api_symbol, 0.0))
                            if now - last_emit >= 1.0:
                                self._panel_last_price_emit_at[api_symbol] = now
                                self._panel_emit("price", {"symbol": api_symbol, "price": float(px)})

                    for api_symbol in due:
                        if api_symbol in batch:
                            continue
                        last_warn = float(self._last_api_no_price_at.get(api_symbol, 0.0))
                        if now - last_warn >= 10.0:
                            self._last_api_no_price_at[api_symbol] = now
                            logger.debug("Sem preço da API: symbol=%s provider=%s", api_symbol, provider)

                if notify_only:
                    if now - float(self._last_api_snapshot_log_at) >= 1.0:
                        self._last_api_snapshot_log_at = now
                        parts = [f"{s}={self._format_api_price(last_price.get(s))}" for s in sorted(watch_symbols)]
                        logger.info("API preços: provider=%s %s", provider, " ".join(parts))
            else:
                for api_symbol in sorted(watch_symbols):
                    fetch_at = float(last_fetch_at.get(api_symbol, 0.0))
                    if now - fetch_at >= float(effective_poll) or api_symbol not in last_price:
                        backoff_key = f"{provider}:{api_symbol}"
                        backoff_until = float(self._api_backoff_until.get(backoff_key, 0.0))
                        if now < backoff_until:
                            continue
                        px = self._fetch_price_from_api(api_symbol)
                        if px is not None:
                            if api_symbol in last_price:
                                prev_price[api_symbol] = float(last_price[api_symbol])
                            last_price[api_symbol] = float(px)
                            last_fetch_at[api_symbol] = now
                            if panel is not None and self._panel_send_price_events():
                                last_emit = float(self._panel_last_price_emit_at.get(api_symbol, 0.0))
                                if now - last_emit >= 1.0:
                                    self._panel_last_price_emit_at[api_symbol] = now
                                    self._panel_emit("price", {"symbol": api_symbol, "price": float(px)})
                            if notify_only:
                                log_key = f"{provider}:{api_symbol}"
                                last_plog = float(self._last_api_price_log_at.get(log_key, 0.0))
                                if now - last_plog >= 2.0:
                                    self._last_api_price_log_at[log_key] = now
                                    logger.info(
                                        "API preço: symbol=%s provider=%s price=%s", api_symbol, provider, float(px)
                                    )
                        else:
                            last_warn = float(self._last_api_no_price_at.get(api_symbol, 0.0))
                            if now - last_warn >= 10.0:
                                if provider in {"twelvedata", "twelve_data", "twelve-data", "td"}:
                                    sub_at = float(self._twelvedata_subscribe_at.get(api_symbol, 0.0))
                                    if sub_at and (now - sub_at) < 6.0:
                                        continue
                                if provider in {"finnhub"}:
                                    sub_at = float(self._finnhub_subscribe_at.get(api_symbol, 0.0))
                                    if sub_at and (now - sub_at) < 6.0:
                                        continue
                                self._last_api_no_price_at[api_symbol] = now
                                logger.debug(
                                    "Sem preço da API: symbol=%s provider=%s (verifique url_template/json_path ou credenciais/env)",
                                    api_symbol,
                                    provider,
                                )

            if ping_enabled and (now - float(last_ping_at) >= float(ping_dt)):
                last_ping_at = now
                parts: list[str] = []
                for s in sorted(watch_symbols):
                    px = last_price.get(s)
                    prevp = last_ping_price.get(s)
                    if px is not None:
                        last_ping_price[s] = float(px)
                    delta = (float(px) - float(prevp)) if (px is not None and prevp is not None) else None
                    fetch_age = now - float(last_fetch_at.get(s, 0.0))
                    tick_age = None
                    if provider in {"twelvedata", "twelve_data", "twelve-data", "td"}:
                        tick_at = float(self._twelvedata_last_tick_at.get(s, 0.0))
                        if tick_at > 0.0:
                            tick_age = now - tick_at
                    if provider in {"finnhub"}:
                        tick_at = float(self._finnhub_last_tick_at.get(s, 0.0))
                        if tick_at > 0.0:
                            tick_age = now - tick_at
                    if provider in {"iq", "iqoption", "iq_option"}:
                        tick_at = float(self._iq_last_tick_at.get("".join(ch for ch in str(s).upper() if ch.isalnum()), 0.0))
                        if tick_at > 0.0:
                            tick_age = now - tick_at

                    ptxt = self._format_api_price(px)
                    dtxt = ("N/A" if delta is None else f"{delta:+.6f}")
                    if tick_age is None:
                        parts.append(f"{s}={ptxt} d{dtxt} age={fetch_age:.2f}s")
                    else:
                        parts.append(f"{s}={ptxt} d{dtxt} age={fetch_age:.2f}s tick_age={tick_age:.2f}s")
                logger.info("API ping: provider=%s %s", provider, " ".join(parts))

            if pending_trades:
                done: list[dict] = []
                for tr in pending_trades:
                    try:
                        exp_at = float(tr.get("expiry_at_monotonic") or 0.0)
                    except Exception:
                        exp_at = 0.0
                    if exp_at <= 0.0 or now < exp_at:
                        continue
                    api_symbol = str(tr.get("api_symbol") or "")
                    entry_price = tr.get("entry_price")
                    if not api_symbol or entry_price is None:
                        done.append(tr)
                        continue
                    px = last_price.get(api_symbol)
                    if px is None and (now - exp_at) < 10.0:
                        continue
                    if px is None:
                        done.append(tr)
                        continue
                    direction = str(tr.get("direction") or "").lower()
                    result = "draw"
                    try:
                        if float(px) > float(entry_price):
                            result = "win" if direction == "call" else "loss"
                        elif float(px) < float(entry_price):
                            result = "loss" if direction == "call" else "win"
                    except Exception:
                        result = "draw"
                    stake = float(getattr(self._gui, "stake_value", 0.0) or 0.0)
                    payout = float(getattr(self._cfg, "payout", 0.85) or 0.85)
                    profit = 0.0
                    if result == "win":
                        profit = stake * payout
                    elif result == "loss":
                        profit = -stake
                    tr_out = dict(tr)
                    tr_out["close_price"] = float(px)
                    tr_out["result"] = str(result)
                    tr_out["profit_estimate"] = float(profit)
                    if panel is not None:
                        self._panel_emit("trade_result", tr_out)
                    done.append(tr)
                if done:
                    pending_trades = [t for t in pending_trades if t not in done]

            for t in triggers:
                tid = str(getattr(t, "id", "") or "").strip()
                if not tid:
                    continue
                if bool(t.once) and tid in fired:
                    continue
                if now - float(last_fire_at.get(tid, 0.0)) < float(t.cooldown_seconds):
                    continue
                if (not notify_only) and (not self._dry_run):
                    if now - float(self._last_trade_at) < float(self._gui.cooldown_seconds):
                        continue
                    locked = bool(self._gui.prevent_overlapping_trades) and now < float(self._trade_lock_until)
                else:
                    locked = False

                api_symbol = str(t.api_symbol or t.iq_symbol)
                px = last_price.get(api_symbol)
                if px is None:
                    continue

                pprev = prev_price.get(api_symbol)
                if not self._trigger_match(pprev, float(px), str(t.condition), float(t.target_price), float(api_cfg.price.touch_tolerance)):
                    continue

                logger.info(
                    "API sinal: iq_symbol=%s api_symbol=%s direction=%s condition=%s target=%s price=%s",
                    t.iq_symbol,
                    api_symbol,
                    t.direction,
                    t.condition,
                    self._format_api_price(float(t.target_price)),
                    self._format_api_price(float(px)),
                )
                if locked:
                    fired.add(tid)
                    last_fire_at[tid] = now
                    logger.info("API sinal IGNORADO (operação em andamento): trigger_id=%s", tid)
                    continue
                if panel is not None and self._panel_send_verbose_events():
                    self._panel_emit(
                        "trigger_hit",
                        {
                            "trigger_id": tid,
                            "iq_symbol": str(t.iq_symbol),
                            "api_symbol": api_symbol,
                            "direction": str(t.direction),
                            "condition": str(t.condition),
                            "target_price": float(t.target_price),
                            "price": float(px),
                        },
                    )

                if notify_only:
                    last_fire_at[tid] = time.monotonic()
                    if bool(t.once):
                        fired.add(tid)
                    continue

                last_fire_at[tid] = time.monotonic()

                executed = False
                if not self._dry_run:
                    logger.info(
                        "API execução: sinal da API em ativo=%s preço=%s (alvo=%s) -> %s",
                        t.iq_symbol,
                        self._format_api_price(float(px)),
                        self._format_api_price(float(t.target_price)),
                        str(t.direction).upper(),
                    )
                    ms = _market_status(api_symbol)
                    if bool(ms.get("known")):
                        is_open = bool(ms.get("is_open"))
                        mtc = ms.get("minutes_to_close")
                        if (not is_open) or (isinstance(mtc, int) and int(mtc) <= 5):
                            reason = "market_closed" if (not is_open) else "market_closing_soon"
                            logger.warning(
                                "Trade bloqueado (%s): symbol=%s now=%s mtc=%s mto=%s",
                                reason,
                                str(ms.get("symbol") or api_symbol),
                                str(ms.get("now_local") or ""),
                                str(ms.get("minutes_to_close")),
                                str(ms.get("minutes_to_open")),
                            )
                            if panel is not None:
                                self._panel_emit(
                                    "trade_blocked",
                                    {
                                        "trigger_id": tid,
                                        "iq_symbol": str(t.iq_symbol),
                                        "api_symbol": api_symbol,
                                        "direction": str(t.direction).lower(),
                                        "reason": reason,
                                        "market": ms,
                                    },
                                )
                            continue
                    tradable_iq_symbols = {
                        str(x.iq_symbol or "").strip() for x in triggers if str(x.iq_symbol or "").strip()
                    }
                    single_iq_symbol = next(iter(tradable_iq_symbols)) if len(tradable_iq_symbols) == 1 else None
                    can_skip_asset_switch = (self._gui.asset_search_click is None) and (single_iq_symbol is not None)
                    if can_skip_asset_switch:
                        logger.warning(
                            "Ignorando troca de ativo (gui.asset_search_click/asset_first_result_click não configurados). "
                            "Assumindo ativo já selecionado: %s",
                            single_iq_symbol,
                        )
                    else:
                        logger.info("API execução: abrindo ativo na IQ: %s", str(t.iq_symbol))
                    if panel is not None and self._panel_send_verbose_events():
                        self._panel_emit(
                            "trade_step",
                            {"trigger_id": tid, "step": "open_asset", "iq_symbol": str(t.iq_symbol), "api_symbol": api_symbol},
                        )
                    try:
                        step_delay = None
                        base_sd = float(asset_step_delay_seconds)
                        if base_sd <= 0.0:
                            try:
                                base_sd = float(getattr(self._gui, "click_delay_seconds", 0.0) or 0.0)
                            except Exception:
                                base_sd = 0.0
                        if base_sd > 0.0:
                            step_delay = float(base_sd)
                        stage_delay = None
                        if base_sd > 0.0:
                            stage_delay = max(0.20, float(base_sd) * 2.50)
                        ok_open = self._open_asset(t.iq_symbol, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay)
                        if not ok_open:
                            logger.warning("API execução: ativo fechado/indisponível na lista: %s", str(t.iq_symbol))
                            last_fire_at[tid] = time.monotonic()
                            continue
                    except Exception:
                        logger.exception("API execução: falha ao abrir/confirmar ativo na IQ: %s", str(t.iq_symbol))
                        last_fire_at[tid] = time.monotonic()
                        continue
                    self._prev_price_y = None
                    self._last_support_y = None
                    self._last_resistance_y = None
                    self._try_make_lines_visible()
                    if float(asset_after_open_delay_seconds) > 0.0:
                        time.sleep(float(asset_after_open_delay_seconds))
                    logger.info(
                        "API execução: aguardando toque visual na linha (%s) antes do clique",
                        ("verde/compra" if str(t.direction).lower() == "call" else "roxa/venda"),
                    )
                    if panel is not None and self._panel_send_verbose_events():
                        self._panel_emit(
                            "trade_step",
                            {"trigger_id": tid, "step": "wait_visual_touch", "iq_symbol": str(t.iq_symbol), "api_symbol": api_symbol},
                        )
                    wait_timeout = float(touch_timeout_seconds) if float(touch_timeout_seconds) > 0.0 else 300.0
                    if self._wait_for_visual_touch(str(t.direction), timeout_seconds=wait_timeout, require_entry_override=True):
                        logger.info(
                            "API execução: toque visual confirmado, clicando %s",
                            ("HIGHER" if str(t.direction).lower() == "call" else "LOWER"),
                        )
                        if panel is not None and self._panel_send_verbose_events():
                            self._panel_emit(
                                "trade_step",
                                {"trigger_id": tid, "step": "click_trade", "iq_symbol": str(t.iq_symbol), "api_symbol": api_symbol},
                            )
                        self._execute_trade(str(t.direction))
                        executed = True
                        now2 = time.monotonic()
                        self._last_trade_at = now2
                        if self._gui.prevent_overlapping_trades:
                            self._trade_lock_until = now2 + float(self._gui.expiry_seconds)
                        tr_id = f"{tid}:{int(time.time() * 1000)}"
                        try:
                            entry_px = float(px)
                        except Exception:
                            entry_px = None
                        if entry_px is not None:
                            tr = {
                                "trade_id": tr_id,
                                "trigger_id": tid,
                                "iq_symbol": str(t.iq_symbol),
                                "api_symbol": api_symbol,
                                "direction": str(t.direction).lower(),
                                "entry_price": float(entry_px),
                                "entry_at_epoch": time.time(),
                                "expiry_seconds": float(self._gui.expiry_seconds),
                                "expiry_at_monotonic": now2 + float(self._gui.expiry_seconds),
                            }
                            pending_trades.append(tr)
                            if panel is not None:
                                self._panel_emit("trade_started", dict(tr))
                    else:
                        logger.warning("API execução: toque visual não confirmado a tempo; trade ignorado")
                else:
                    executed = True
                if executed and bool(t.once):
                    fired.add(tid)

            elapsed = time.perf_counter() - start
            time.sleep(max(0.0, dt - elapsed))

    def _clean_ocr_asset_name(self, text: str) -> str:
        """Limpa o texto do OCR removendo artefatos e corrigindo erros comuns."""
        if not text:
            return ""
        
        # Converte para maiúsculas e remove espaços e barras
        s = text.upper().replace(" ", "").replace("/", "").replace("\\", "").replace("-", "")
        
        # Remove caracteres que não são letras ou números (limpa símbolos como :, @, ~, etc)
        import re
        s = re.sub(r'[^A-Z0-9]', '', s)
        
        # Correções de erros comuns de OCR em pares de moedas
        replacements = {
            "ORJPY": "EURJPY", "ORUSD": "EURUSD", "ORGBP": "EURGBP",
            "7DJPY": "USDJPY", "7DUSD": "USDUSD", "VSD": "USD",
            "7D": "USD", # Frequente quando a bandeira dos EUA interfere
            "0UR": "EUR", "OUR": "EUR",
            "EUIR": "EUR", "EU1R": "EUR", "EUJR": "EUR",
            "IPY": "JPY", "JPV": "JPY",
            "BTG": "BTC",
        }
        
        for old, new in replacements.items():
            if old in s:
                s = s.replace(old, new)

        # Remove lixo inicial comum antes de moedas (ex.: YEURNZD -> EURNZD).
        s = re.sub(r"^[YI17L]+(?=(EUR|USD|GBP|AUD|NZD|CAD|CHF|JPY|BTC))", "", s)
        
        currencies = ["USD", "EUR", "JPY", "GBP", "CAD", "CHF", "AUD", "NZD", "BTC", "ETH", "LTC"]
        hits: list[tuple[int, str]] = []
        for c in currencies:
            try:
                pos = s.find(c)
            except Exception:
                pos = -1
            if pos >= 0:
                hits.append((int(pos), str(c)))
        if len(hits) >= 2:
            hits.sort(key=lambda x: x[0])
            uniq: list[str] = []
            for _, code in hits:
                if code not in uniq:
                    uniq.append(code)
                if len(uniq) >= 2:
                    break
            if len(uniq) >= 2:
                return "".join(uniq)

        pair_match = re.match(r"^([A-Z]{6,7})", s)
        if pair_match is not None:
            return str(pair_match.group(1) or "")
        
        return s

    @staticmethod
    def _levenshtein_distance(a: str, b: str) -> int:
        left = str(a or "")
        right = str(b or "")
        if left == right:
            return 0
        if not left:
            return len(right)
        if not right:
            return len(left)
        prev = list(range(len(right) + 1))
        for i, ch_left in enumerate(left, start=1):
            curr = [i]
            for j, ch_right in enumerate(right, start=1):
                cost = 0 if ch_left == ch_right else 1
                curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
            prev = curr
        return int(prev[-1])

    def _symbols_match_fuzzy(self, expected: str, candidate: str) -> bool:
        exp = self._clean_ocr_asset_name(expected)[:7]
        cand = self._clean_ocr_asset_name(candidate)[:7]
        if not exp or not cand:
            return False
        if exp == cand:
            return True
        if exp in cand or cand in exp:
            return True
        exp6 = exp[:6]
        cand6 = cand[:6]
        if len(exp6) == 6 and len(cand6) >= 6:
            cand6 = cand6[:6]
            if exp6 == cand6:
                return True
            # OCR costuma trocar Z/D no ultimo caractere do par.
            if exp6[:5] == cand6[:5] and {exp6[5], cand6[5]} <= {"Z", "D"}:
                return True
            if self._levenshtein_distance(exp6, cand6) <= 1:
                return True
        return False

    def _ocr_asset_symbols_match(self, expected: str, ocr_clean: str, ocr_raw: str = "") -> bool:
        exp = self._clean_ocr_asset_name(expected)
        if not exp or len(exp) < 6:
            return False
        candidates: list[str] = []
        for source in (ocr_clean, ocr_raw):
            text = str(source or "")
            if not text.strip():
                continue
            cleaned = self._clean_ocr_asset_name(text)
            if cleaned:
                candidates.append(cleaned)
            compact = re.sub(r"[^A-Z0-9]", "", text.upper())
            if compact:
                stripped = re.sub(r"^[YI17L]+(?=(EUR|USD|GBP|AUD|NZD|CAD|CHF|JPY|BTC))", "", compact)
                if stripped:
                    candidates.append(self._clean_ocr_asset_name(stripped))
                for start in range(0, max(1, len(compact) - 5)):
                    for length in (6, 7):
                        end = start + length
                        if end <= len(compact):
                            candidates.append(compact[start:end])
        seen: set[str] = set()
        for cand in candidates:
            token = str(cand or "").upper()
            if not token or token in seen:
                continue
            seen.add(token)
            if self._symbols_match_fuzzy(exp, token):
                return True
        return False

    def _get_active_asset_name(self) -> str:
        """Lê o nome do ativo aberto no topo esquerdo via OCR."""
        try:
            # Importações internas para evitar dependência circular
            import pytesseract
            import cv2
            import numpy as np
            from .win_input import activate_window, get_cursor_pos, move_mouse, left_click, send_ctrl_a, send_backspace, send_delete, type_text, send_down, send_enter, send_escape

            win = self._iq_window_rect()
            if win is None:
                return ""

            self._ensure_capturers()
            if self._ui_capturer is None:
                return ""

            roi = self._gui.asset_name_roi
            if not roi or len(roi) != 4:
                # x=210: pula o logo 'iq option' e foca na primeira aba de ativo
                # y=10: altura do topo da aba
                roi = [210, 10, 250, 45] 

            # Pega a imagem e a origem real (left, top) da captura
            screen, screen_left, screen_top = self._ui_capturer.grab_bgr_with_origin(win)
            
            x, y, w, h = roi
            # abs_x/y são coordenadas de tela. Para crop, precisamos de coordenadas relativas à 'screen'
            crop_x = int((win.left + x) - screen_left)
            crop_y = int((win.top + y) - screen_top)
            
            # Garante que o crop esteja dentro dos limites da imagem
            crop_x = max(0, min(crop_x, screen.shape[1] - 1))
            crop_y = max(0, min(crop_y, screen.shape[0] - 1))
            crop_w = min(w, screen.shape[1] - crop_x)
            crop_h = min(h, screen.shape[0] - crop_y)
            
            crop = screen[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]
            
            if crop.size == 0:
                return ""

            # Processamento avançado para OCR do nome do ativo
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            
            # Tenta múltiplos processamentos para maior precisão
            results = []
            
            # 1. Otsu thresholding (bom para fundo escuro)
            _, th1 = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            results.append(255 - th1) # Inverte para preto no branco
            
            # 2. Fixed thresholding
            _, th2 = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
            results.append(255 - th2)
            
            # 3. Escala de cinza simples invertida
            results.append(255 - gray)
            
            text = ""
            forbidden = {
                "OPÇÕES", "MARGEM", "TENDÊNCIAS", "PORTFÓLIO", "HISTÓRICO", "SUPORTE", "BANCA", "TOTAL", "LUCRO", 
                "IQ", "OPTION", "CORRETORA", "BLITZ", "BRASIL", "MUNDIALMENTE", "ESCOLHA", "TRADERS", "GANHADORES", "PERDEDORES"
            }
            
            for process_img in results:
                sf = 3.0
                resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
                
                if self._gui.tesseract_cmd:
                    pytesseract.pytesseract.tesseract_cmd = self._gui.tesseract_cmd
                
                try:
                    res = pytesseract.image_to_string(resized, config='--psm 7').strip()
                    res_upper = res.upper()
                    # Filtra se for muito curto, se for uma palavra de menu lateral ou se parecer resultado de busca (ex: tem %)
                    if len(res) >= 3 and not any(f in res_upper for f in forbidden) and "%" not in res and "~" not in res:
                        text = res
                        break
                except Exception:
                    continue
            
            if not text:
                # Fallback: tenta sem inversão se nada funcionou
                text = pytesseract.image_to_string(cv2.resize(gray, None, fx=3.0, fy=3.0), config='--psm 7').strip()

            if text:
                text = self._clean_ocr_asset_name(text)
                logger.info("OCR Ativo Confirmado (Limpo): %s", text)
            return text
        except Exception as e:
            logger.error("Erro ao ler nome do ativo via OCR: %s", e)
            return ""

    def _grab_relative_roi_bgr(self, roi: list[int] | Rect | None):
        try:
            if roi is None:
                return None
            if isinstance(roi, Rect):
                rel_left = int(roi.left)
                rel_top = int(roi.top)
                rel_width = int(roi.width)
                rel_height = int(roi.height)
            else:
                if len(roi) != 4:
                    return None
                rel_left = int(roi[0])
                rel_top = int(roi[1])
                rel_width = int(roi[2])
                rel_height = int(roi[3])
            if rel_width <= 0 or rel_height <= 0:
                return None
            _, ui_capturer = self._ensure_capturers()
            win = self._iq_window_rect()
            if win is None:
                return None
            screen, screen_left, screen_top = ui_capturer.grab_bgr_with_origin(win)
            crop_x = int((win.left + rel_left) - screen_left)
            crop_y = int((win.top + rel_top) - screen_top)
            crop_x = max(0, min(crop_x, int(screen.shape[1]) - 1))
            crop_y = max(0, min(crop_y, int(screen.shape[0]) - 1))
            crop_w = min(int(rel_width), int(screen.shape[1]) - crop_x)
            crop_h = min(int(rel_height), int(screen.shape[0]) - crop_y)
            if crop_w <= 0 or crop_h <= 0:
                return None
            crop = screen[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w]
            if crop is None or getattr(crop, "size", 0) == 0:
                return None
            return crop.copy()
        except Exception:
            return None

    def _read_search_first_result_status(
        self,
        roi_override: list[int] | Rect | None = None,
        save_debug_images: bool = False,
        symbol_hint: str | None = None,
    ) -> dict[str, object]:
        roi = roi_override or getattr(self._gui, "asset_first_result_roi", None)
        crop = self._grab_relative_roi_bgr(roi)
        if crop is None:
            try:
                if roi is not None and not isinstance(roi, Rect) and len(roi) == 4:
                    _, ui_capturer = self._ensure_capturers()
                    self._ensure_window_relative_geometry()
                    win = self._iq_window_rect()
                    if win is not None:
                        bgr, _, _ = ui_capturer.grab_bgr_with_origin(win)
                    else:
                        bgr, _, _ = ui_capturer.grab_bgr_with_origin()
                    x0, y0, w0, h0 = [int(v) for v in roi]
                    x1 = min(int(bgr.shape[1]), int(x0 + w0))
                    y1 = min(int(bgr.shape[0]), int(y0 + h0))
                    if x0 >= 0 and y0 >= 0 and x1 > x0 and y1 > y0:
                        crop = bgr[y0:y1, x0:x1].copy()
            except Exception:
                crop = None
        if crop is None:
            return {"text": "", "closed": False, "empty": False, "listed": False, "variant": "", "error": "roi_unavailable"}
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
            import pytesseract  # type: ignore[import-not-found]
        except Exception as e:
            return {"text": "", "closed": False, "empty": False, "listed": False, "variant": "", "error": str(e)}

        try:
            pytesseract.pytesseract.tesseract_cmd = str(self._gui.tesseract_cmd)
        except Exception:
            pass

        debug_image_paths: list[str] = []
        debug_prefix = f"iq_first_result_ocr_{int(time.time())}"

        def _save_debug_variant(name: str, img: object) -> None:
            if not save_debug_images:
                return
            try:
                if img is None or getattr(img, "size", 0) == 0:
                    return
                debug_dir = os.path.join(os.getcwd(), "debug_images")
                os.makedirs(debug_dir, exist_ok=True)
                safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name or "").strip())[:60]
                if not safe_name:
                    safe_name = "img"
                file_name = f"{debug_prefix}_{safe_name}.png"
                path = os.path.join(debug_dir, file_name)
                cv2.imwrite(path, img)
                debug_image_paths.append(path)
            except Exception:
                pass

        scan_deadline = time.monotonic() + 1.35
        crops_to_try: list[tuple[str, object]] = [("full", crop)]
        _save_debug_variant("raw_crop", crop)
        try:
            gray_dbg = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            _save_debug_variant("gray", gray_dbg)
            try:
                gray_up_dbg = cv2.resize(gray_dbg, None, fx=6.0, fy=6.0, interpolation=cv2.INTER_CUBIC)
                _save_debug_variant("gray_up", gray_up_dbg)
            except Exception:
                pass
            try:
                clahe_dbg = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray_dbg)
                _save_debug_variant("clahe", clahe_dbg)
            except Exception:
                clahe_dbg = gray_dbg
            try:
                _, otsu_dbg = cv2.threshold(clahe_dbg, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                _save_debug_variant("otsu", otsu_dbg)
                _save_debug_variant("otsu_inv", 255 - otsu_dbg)
            except Exception:
                pass
            try:
                _, fixed_dbg = cv2.threshold(gray_dbg, 180, 255, cv2.THRESH_BINARY)
                _save_debug_variant("fixed_180", fixed_dbg)
                _save_debug_variant("fixed_180_inv", 255 - fixed_dbg)
            except Exception:
                pass
        except Exception:
            pass
        try:
            h, w = crop.shape[:2]
            if h > 0 and w > 0:
                # Foca principalmente na região direita, onde aparecem "Abre", o horário e "Notifique-me".
                crops_to_try.append(("right58", crop[:, max(0, int(w * 0.42)):]))
                crops_to_try.append(("right50", crop[:, max(0, int(w * 0.50)):]))
                crops_to_try.append(("right45_mid", crop[max(0, int(h * 0.08)):min(h, int(h * 0.95)), max(0, int(w * 0.45)):]))
                crops_to_try.append(("notif_band", crop[max(0, int(h * 0.05)):min(h, int(h * 0.70)), max(0, int(w * 0.56)):]))
                crops_to_try.append(("abre_band", crop[max(0, int(h * 0.00)):min(h, int(h * 0.72)), max(0, int(w * 0.42)):min(w, int(w * 0.72))]))
        except Exception:
            pass

        def _normalize_text(txt: str) -> str:
            txt = str(txt or "").upper()
            txt = txt.replace("0", "O")
            txt = txt.replace("1", "I")
            txt = txt.replace("5", "S")
            txt = txt.replace("!", "I")
            txt = txt.replace("|", "I")
            txt = txt.replace("-", " ")
            txt = re.sub(r"[^A-Z0-9:/% ]+", " ", txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            return txt

        def _notify_text_strength(norm_txt: str) -> tuple[int, str]:
            compact = norm_txt.replace(" ", "")
            if not compact:
                return 0, ""
            strong_tokens = (
                "NOTIFIQUE",
                "NOTIFIQUEME",
                "NOTIFIQ",
                "N0TIFIQ",
                "NETTIQUEME",
                "NETIQUEME",
                "NOTIQUEME",
                "MOTIFIQUEME",
            )
            weak_tokens = (
                "NOTIF",
                "OTIFI",
                "TIFIQ",
                "IFIQU",
                "FIQUE",
                "QUEME",
                "MOTIFIQ",
            )
            for token in strong_tokens:
                if token in compact:
                    return 3, f"token_exato:{token}"
            # Tolera OCR ruidoso do "Notifique-me", como NETTIQUEME.
            if "IQUEME" in compact or "TIQUEME" in compact:
                if re.search(r"[ANM][A-Z]{0,5}TIQUEME", compact):
                    return 3, "token_fuzzy:regex_tiqueme"
                fuzzy_prefixes = (
                    "NOT",
                    "NET",
                    "N0T",
                    "MOT",
                    "ANOT",
                    "OTIF",
                    "TTIQ",
                )
                for prefix in fuzzy_prefixes:
                    if prefix in compact:
                        return 3, f"token_fuzzy:{prefix}+TIQUEME"
            hits = 0
            for token in weak_tokens:
                if token in compact:
                    hits += 1
            return hits, ("token_fraco" if hits > 0 else "")

        def _is_notify_text(norm_txt: str) -> bool:
            strength, _ = _notify_text_strength(norm_txt)
            return strength >= 3

        def _abre_marker_reason(compact: str) -> str:
            if "ABREEM" in compact:
                return "abreem"
            # Tolera OCR muito ruim do "Abre em", quando sobra apenas "reem".
            if "REEM" in compact:
                return "reem"
            if "ABRE" in compact:
                return "abre"
            return ""

        def _closed_reason(norm_txt: str) -> str:
            compact = norm_txt.replace(" ", "")
            abre_reason = _abre_marker_reason(compact)
            has_abre = bool(abre_reason)
            has_time = bool(re.search(r"\b\d{1,2}[:]\d{2}\b", norm_txt))
            notify_strength, notify_reason = _notify_text_strength(norm_txt)
            has_notif = notify_strength >= 3
            has_full_notify = any(token in compact for token in ("NOTIFIQUE", "NOTIFIQUEME"))
            if abre_reason == "abreem":
                return abre_reason
            if abre_reason == "reem":
                return abre_reason
            if has_full_notify:
                return "notify_completo"
            if has_notif and has_abre and has_time:
                return f"{notify_reason or 'notify'}+abre+hora"
            if has_notif and has_abre:
                return f"{notify_reason or 'notify'}+abre"
            if has_notif and has_time:
                return f"{notify_reason or 'notify'}+hora"
            return ""

        def _is_closed_text(norm_txt: str) -> bool:
            return bool(_closed_reason(norm_txt))

        def _classify_text(norm_txt: str) -> tuple[bool, bool, bool, bool, str]:
            compact = norm_txt.replace(" ", "")
            has_abre = bool(_abre_marker_reason(compact))
            notify_strength, _ = _notify_text_strength(norm_txt)
            has_notif = notify_strength >= 3
            has_time = bool(re.search(r"\b\d{1,2}[:]\d{2}\b", norm_txt))
            reason = _closed_reason(norm_txt)
            closed = bool(reason)
            return closed, has_abre, has_notif, has_time, reason

        def _listed_text_strength(norm_txt: str) -> int:
            compact = re.sub(r"[^A-Z0-9]", "", str(norm_txt or ""))
            if not compact:
                return 0
            score = 0
            if len(compact) >= 4:
                score += 2
            if len(compact) >= 7:
                score += 2
            if bool(re.search(r"\b\d{1,2}[:]\d{2}\b", str(norm_txt or ""))):
                score += 2
            if "%" in str(norm_txt or ""):
                score += 1
            if bool(re.search(r"\d", compact)):
                score += 1
            if _abre_marker_reason(compact) or "NOTIFI" in compact:
                score += 3
            return score

        def _matches_symbol_hint(norm_txt: str, hint_txt: str | None) -> bool:
            compact_hint = re.sub(r"[^A-Z0-9]", "", str(hint_txt or "").upper())
            compact_txt = re.sub(r"[^A-Z0-9]", "", str(norm_txt or "").upper())
            if len(compact_hint) < 3 or len(compact_txt) < 2:
                return False
            matched = 0
            pos = 0
            for ch in compact_txt:
                next_pos = compact_hint.find(ch, pos)
                if next_pos < 0:
                    continue
                matched += 1
                pos = next_pos + 1
            return matched >= min(3, len(compact_txt))

        def _score_text(norm_txt: str) -> tuple[int, bool, str]:
            closed_detected, has_abre, has_notif, has_time, closed_reason = _classify_text(norm_txt)
            score = len(norm_txt)
            if has_abre:
                score += 40
            if has_notif:
                score += 120
            if has_time:
                score += 35
            if closed_detected:
                score += 1000
            return score, closed_detected, closed_reason

        def _looks_like_notify_visual(img_bgr: object) -> bool:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return False
                gray_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                h_local, w_local = gray_local.shape[:2]
                # ROIs muito estreitas geram falso positivo em icones como ? e estrela.
                if h_local < 24 or w_local < 110:
                    return False
                up = cv2.resize(gray_local, None, fx=6.0, fy=6.0, interpolation=cv2.INTER_CUBIC)
                up = cv2.GaussianBlur(up, (3, 3), 0)
                try:
                    clahe_local = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    up = clahe_local.apply(up)
                except Exception:
                    pass
                threshold_variants: list[object] = []
                try:
                    _, thr_fixed = cv2.threshold(up, 150, 255, cv2.THRESH_BINARY)
                    threshold_variants.append(thr_fixed)
                except Exception:
                    pass
                try:
                    _, thr_otsu = cv2.threshold(up, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    threshold_variants.append(thr_otsu)
                except Exception:
                    pass
                kernel = np.ones((3, 3), np.uint8)
                for thr in threshold_variants:
                    try:
                        thr = cv2.morphologyEx(thr, cv2.MORPH_CLOSE, kernel, iterations=1)
                    except Exception:
                        pass
                    fg_ratio = float(np.count_nonzero(thr)) / float(thr.size)
                    if fg_ratio < 0.008 or fg_ratio > 0.55:
                        continue
                    col_hits = np.count_nonzero(np.count_nonzero(thr, axis=0) >= max(2, int(thr.shape[0] * 0.04)))
                    row_hits = np.count_nonzero(np.count_nonzero(thr, axis=1) >= max(2, int(thr.shape[1] * 0.02)))
                    col_ratio = float(col_hits) / float(max(1, thr.shape[1]))
                    row_ratio = float(row_hits) / float(max(1, thr.shape[0]))
                    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(thr, connectivity=8)
                    component_areas: list[int] = []
                    for idx in range(1, int(n_labels)):
                        area = int(stats[idx, cv2.CC_STAT_AREA])
                        if area >= 8:
                            component_areas.append(area)
                    if (
                        fg_ratio >= 0.012
                        and col_ratio >= 0.18
                        and row_ratio >= 0.10
                        and len(component_areas) >= 5
                    ):
                        return True
                return False
            except Exception:
                return False

        def _looks_like_otc_badge(img_bgr: object) -> bool:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return False
                h_local, w_local = img_bgr.shape[:2]
                if h_local < 22 or w_local < 80:
                    return False
                # O selo OTC costuma aparecer na metade esquerda, abaixo da bandeira.
                x0 = 0
                x1 = max(1, min(w_local, int(w_local * 0.24)))
                y0 = max(0, int(h_local * 0.22))
                y1 = max(y0 + 1, min(h_local, int(h_local * 0.88)))
                badge_roi = img_bgr[y0:y1, x0:x1]
                if badge_roi is None or getattr(badge_roi, "size", 0) == 0:
                    return False
                hsv_local = cv2.cvtColor(badge_roi, cv2.COLOR_BGR2HSV)
                orange_mask = cv2.inRange(
                    hsv_local,
                    np.array([5, 120, 120]),
                    np.array([28, 255, 255]),
                )
                orange_pixels = int(np.count_nonzero(orange_mask))
                orange_ratio = float(orange_pixels) / float(max(1, orange_mask.size))
                if orange_pixels < 18 or orange_ratio < 0.015:
                    return False
                kernel = np.ones((3, 3), np.uint8)
                orange_mask = cv2.morphologyEx(orange_mask, cv2.MORPH_OPEN, kernel, iterations=1)
                orange_mask = cv2.morphologyEx(orange_mask, cv2.MORPH_CLOSE, kernel, iterations=1)
                n_labels, _, stats, _ = cv2.connectedComponentsWithStats(orange_mask, connectivity=8)
                largest_area = 0
                for idx in range(1, int(n_labels)):
                    largest_area = max(largest_area, int(stats[idx, cv2.CC_STAT_AREA]))
                return largest_area >= 14
            except Exception:
                return False

        def _looks_like_empty_result(img_bgr: object) -> bool:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return True
                h_local, w_local = img_bgr.shape[:2]
                if h_local < 18 or w_local < 60:
                    return True
                gray_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                mean_val, std_val = cv2.meanStdDev(gray_local)
                gray_mean = float(mean_val[0][0]) if mean_val is not None else 0.0
                gray_std = float(std_val[0][0]) if std_val is not None else 0.0
                hsv_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
                white_mask = cv2.inRange(hsv_local, np.array([0, 0, 145]), np.array([180, 110, 255]))
                bright_mask = cv2.inRange(gray_local, 150, 255)
                mask = cv2.bitwise_or(white_mask, bright_mask)
                kernel = np.ones((3, 3), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
                mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
                fg_ratio = float(np.count_nonzero(mask)) / float(max(1, mask.size))
                col_hits = np.count_nonzero(np.count_nonzero(mask, axis=0) >= max(2, int(mask.shape[0] * 0.05)))
                row_hits = np.count_nonzero(np.count_nonzero(mask, axis=1) >= max(2, int(mask.shape[1] * 0.03)))
                col_ratio = float(col_hits) / float(max(1, mask.shape[1]))
                row_ratio = float(row_hits) / float(max(1, mask.shape[0]))
                n_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
                component_count = 0
                large_components = 0
                for idx in range(1, int(n_labels)):
                    area = int(stats[idx, cv2.CC_STAT_AREA])
                    if area >= 6:
                        component_count += 1
                    if area >= 24:
                        large_components += 1
                # Lista vazia costuma virar um retângulo escuro quase uniforme,
                # com baixíssima variação tonal e poucos componentes claros.
                if gray_mean <= 70.0 and gray_std <= 8.0 and component_count <= 12 and large_components <= 4:
                    return True
                return (
                    fg_ratio < 0.018
                    and col_ratio < 0.16
                    and row_ratio < 0.36
                    and component_count < 10
                    and large_components < 4
                )
            except Exception:
                return False

        def _looks_like_listed_result(img_bgr: object) -> bool:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return False
                h_local, w_local = img_bgr.shape[:2]
                if h_local < 18 or w_local < 60:
                    return False
                gray_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                hsv_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

                sat_mask = cv2.inRange(hsv_local, np.array([0, 35, 45]), np.array([180, 255, 255]))
                bright_mask = cv2.inRange(gray_local, 120, 255)
                edge_mask = cv2.Canny(gray_local, 35, 110)

                color_ratio = float(np.count_nonzero(sat_mask)) / float(max(1, sat_mask.size))
                bright_ratio = float(np.count_nonzero(bright_mask)) / float(max(1, bright_mask.size))
                edge_ratio = float(np.count_nonzero(edge_mask)) / float(max(1, edge_mask.size))

                left_w = max(1, int(w_local * 0.35))
                right_x = min(w_local - 1, max(0, int(w_local * 0.58)))
                left_color_ratio = float(np.count_nonzero(sat_mask[:, :left_w])) / float(max(1, sat_mask[:, :left_w].size))
                right_color_ratio = float(np.count_nonzero(sat_mask[:, right_x:])) / float(max(1, sat_mask[:, right_x:].size))
                right_bright_ratio = float(np.count_nonzero(bright_mask[:, right_x:])) / float(max(1, bright_mask[:, right_x:].size))

                n_labels, _, stats, _ = cv2.connectedComponentsWithStats(bright_mask, connectivity=8)
                bright_components = 0
                for idx in range(1, int(n_labels)):
                    area = int(stats[idx, cv2.CC_STAT_AREA])
                    if area >= 8:
                        bright_components += 1

                if (
                    color_ratio >= 0.010
                    and (left_color_ratio >= 0.008 or right_color_ratio >= 0.008)
                    and edge_ratio >= 0.010
                ):
                    return True

                return (
                    edge_ratio >= 0.014
                    and bright_ratio >= 0.028
                    and right_bright_ratio >= 0.020
                    and bright_components >= 6
                )
            except Exception:
                return False

        best_text = ""
        best_raw_text = ""
        best_variant = ""
        best_reason = ""
        best_score = -1
        ocr_samples: list[str] = []

        def _remember_ocr_sample(variant_name: str, raw_txt: str, norm_txt: str) -> None:
            raw_one = re.sub(r"\s+", " ", str(raw_txt or "").strip())
            norm_one = re.sub(r"\s+", " ", str(norm_txt or "").strip())
            if not raw_one and not norm_one:
                return
            entry = f"{variant_name}: raw='{raw_one[:80]}' norm='{norm_one[:80]}'"
            if entry in ocr_samples:
                return
            if len(ocr_samples) >= 12:
                return
            ocr_samples.append(entry)

        def _ocr_contains_otc(*texts: object) -> bool:
            try:
                for item in texts:
                    txt = str(item or "").upper()
                    if "OTC" in txt:
                        return True
                return False
            except Exception:
                return False

        def _ocr_has_otc_flag(best_norm: str = "", best_raw: str = "") -> bool:
            return _ocr_contains_otc(best_norm, best_raw, *ocr_samples)
        debug_saved_names: set[str] = set()

        try:
            word_gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            word_hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            word_variants: list[tuple[str, object]] = []
            try:
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                word_gray = clahe.apply(word_gray)
            except Exception:
                pass
            word_variants.append(("word:gray", word_gray))
            if "word_gray" not in debug_saved_names:
                _save_debug_variant("word_gray", word_gray)
                debug_saved_names.add("word_gray")
            try:
                white_mask = cv2.inRange(word_hsv, np.array([0, 0, 130]), np.array([180, 100, 255]))
                white_gray = cv2.bitwise_and(word_gray, word_gray, mask=white_mask)
                _, white_thr = cv2.threshold(white_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                word_variants.append(("word:white_inv", 255 - white_thr))
                word_variants.append(("word:white", white_thr))
                if "word_white_inv" not in debug_saved_names:
                    _save_debug_variant("word_white_inv", 255 - white_thr)
                    debug_saved_names.add("word_white_inv")
                if "word_white" not in debug_saved_names:
                    _save_debug_variant("word_white", white_thr)
                    debug_saved_names.add("word_white")
            except Exception:
                pass
            for variant_name, img in word_variants:
                if time.monotonic() >= scan_deadline:
                    break
                for scale in (8.0, 10.0):
                    if time.monotonic() >= scan_deadline:
                        break
                    try:
                        resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                    except Exception:
                        continue
                    try:
                        resized = cv2.medianBlur(resized, 3)
                    except Exception:
                        pass
                    for psm in (8, 7, 13):
                        if time.monotonic() >= scan_deadline:
                            break
                        try:
                            raw_txt = pytesseract.image_to_string(
                                resized,
                                config=(
                                    f"--oem 1 --psm {int(psm)} "
                                    "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-"
                                    " -c preserve_interword_spaces=1"
                                ),
                            )
                        except Exception:
                            continue
                        norm_txt = _normalize_text(raw_txt)
                        _remember_ocr_sample(f"{variant_name}@{scale:.1f}x_psm{psm}", raw_txt, norm_txt)
                        if not norm_txt:
                            continue
                        score, closed_detected, closed_reason = _score_text(norm_txt)
                        if score > best_score:
                            best_score = score
                            best_text = norm_txt
                            best_raw_text = re.sub(r"\s+", " ", str(raw_txt or "").strip())
                            best_variant = f"{variant_name}@{scale:.1f}x_psm{psm}"
                            best_reason = closed_reason
                        if _is_notify_text(norm_txt) or closed_detected:
                            return {
                                "text": norm_txt,
                                "raw_text": re.sub(r"\s+", " ", str(raw_txt or "").strip()),
                                "closed": True,
                                "empty": False,
                                "listed": True,
                                "ocr_has_otc": _ocr_has_otc_flag(norm_txt, raw_txt),
                                "variant": f"{variant_name}@{scale:.1f}x_psm{psm}",
                                "reason": (closed_reason or "notify_detected"),
                                "ocr_samples": ocr_samples,
                                "debug_images": debug_image_paths,
                            }
        except Exception:
            pass
        # Falso positivo por forma visual estava muito agressivo em ROIs pequenas e com icones.
        # A partir daqui, "fechado" so pode ser decidido por OCR forte.
        try:
            h, w = crop.shape[:2]
            focused_crops: list[tuple[str, object]] = []
            if h > 0 and w > 0:
                focused_crops = [
                    ("focus_abre", crop[max(0, int(h * 0.00)):min(h, int(h * 0.50)), max(0, int(w * 0.42)):min(w, int(w * 0.70))]),
                    ("focus_time_notif", crop[max(0, int(h * 0.18)):min(h, int(h * 0.92)), max(0, int(w * 0.46)):min(w, int(w * 0.98))]),
                    ("focus_notif", crop[max(0, int(h * 0.00)):min(h, int(h * 0.75)), max(0, int(w * 0.62)):min(w, int(w * 0.99))]),
                ]
            for focus_name, focus_crop in focused_crops:
                if time.monotonic() >= scan_deadline:
                    break
                if focus_crop is None or getattr(focus_crop, "size", 0) == 0:
                    continue
                if focus_name not in debug_saved_names:
                    _save_debug_variant(focus_name, focus_crop)
                    debug_saved_names.add(focus_name)
                focus_gray = cv2.cvtColor(focus_crop, cv2.COLOR_BGR2GRAY)
                focus_hsv = cv2.cvtColor(focus_crop, cv2.COLOR_BGR2HSV)
                try:
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    focus_gray = clahe.apply(focus_gray)
                except Exception:
                    pass
                focus_variants: list[tuple[str, object]] = [(f"{focus_name}:gray", focus_gray)]
                try:
                    white_mask = cv2.inRange(focus_hsv, np.array([0, 0, 130]), np.array([180, 90, 255]))
                    focus_white = cv2.bitwise_and(focus_gray, focus_gray, mask=white_mask)
                    _, white_thr = cv2.threshold(focus_white, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    focus_variants.append((f"{focus_name}:white_inv", 255 - white_thr))
                except Exception:
                    pass
                try:
                    _, otsu = cv2.threshold(focus_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    focus_variants.append((f"{focus_name}:otsu_inv", 255 - otsu))
                except Exception:
                    pass
                for variant_name, img in focus_variants:
                    if time.monotonic() >= scan_deadline:
                        break
                    for scale in (7.0, 9.0):
                        if time.monotonic() >= scan_deadline:
                            break
                        try:
                            resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                        except Exception:
                            continue
                        for psm in (7, 13, 6):
                            if time.monotonic() >= scan_deadline:
                                break
                            try:
                                raw_txt = pytesseract.image_to_string(
                                    resized,
                                    config=(
                                        f"--oem 1 --psm {int(psm)} "
                                        "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:/% -"
                                        " -c preserve_interword_spaces=1"
                                    ),
                                )
                            except Exception:
                                continue
                            norm_txt = _normalize_text(raw_txt)
                            _remember_ocr_sample(f"{variant_name}@{scale:.1f}x_psm{psm}", raw_txt, norm_txt)
                            if not norm_txt:
                                continue
                            score, closed_detected, closed_reason = _score_text(norm_txt)
                            if score > best_score:
                                best_score = score
                                best_text = norm_txt
                                best_raw_text = re.sub(r"\s+", " ", str(raw_txt or "").strip())
                                best_variant = f"{variant_name}@{scale:.1f}x_psm{psm}"
                                best_reason = closed_reason
                            if closed_detected:
                                return {
                                    "text": norm_txt,
                                    "raw_text": re.sub(r"\s+", " ", str(raw_txt or "").strip()),
                                    "closed": True,
                                    "empty": False,
                                    "listed": True,
                                    "ocr_has_otc": _ocr_has_otc_flag(norm_txt, raw_txt),
                                    "variant": f"{variant_name}@{scale:.1f}x_psm{psm}",
                                    "reason": (closed_reason or "closed_detected"),
                                    "ocr_samples": ocr_samples,
                                    "debug_images": debug_image_paths,
                                }
        except Exception:
            pass

        for crop_name, crop_img in crops_to_try:
            if time.monotonic() >= scan_deadline:
                break
            if crop_img is None or getattr(crop_img, "size", 0) == 0:
                continue
            if crop_name not in debug_saved_names and len(debug_saved_names) < 12:
                _save_debug_variant(crop_name, crop_img)
                debug_saved_names.add(crop_name)
            crop_gray = cv2.cvtColor(crop_img, cv2.COLOR_BGR2GRAY)
            crop_hsv = cv2.cvtColor(crop_img, cv2.COLOR_BGR2HSV)
            local_variants: list[tuple[str, object]] = []
            try:
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                crop_gray_clahe = clahe.apply(crop_gray)
            except Exception:
                crop_gray_clahe = crop_gray
            local_variants.append((f"{crop_name}:clahe", crop_gray_clahe))
            try:
                _, otsu = cv2.threshold(crop_gray_clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                local_variants.append((f"{crop_name}:otsu_inv", 255 - otsu))
            except Exception:
                pass
            try:
                white_mask = cv2.inRange(crop_hsv, np.array([0, 0, 130]), np.array([180, 90, 255]))
                white_gray = cv2.bitwise_and(crop_gray_clahe, crop_gray_clahe, mask=white_mask)
                _, white_thr = cv2.threshold(white_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                local_variants.append((f"{crop_name}:white_thr_inv", 255 - white_thr))
            except Exception:
                pass

            for variant_name, img in local_variants:
                if time.monotonic() >= scan_deadline:
                    break
                for scale in (4.0, 6.0):
                    if time.monotonic() >= scan_deadline:
                        break
                    try:
                        resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                    except Exception:
                        continue
                    try:
                        resized = cv2.medianBlur(resized, 3)
                    except Exception:
                        pass
                    for psm in (6, 7, 11):
                        if time.monotonic() >= scan_deadline:
                            break
                        try:
                            raw_txt = pytesseract.image_to_string(
                                resized,
                                config=(
                                    f"--psm {int(psm)} "
                                    "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:/% -"
                                    " -c preserve_interword_spaces=1"
                                ),
                            )
                        except Exception:
                            continue
                        norm_txt = _normalize_text(raw_txt)
                        _remember_ocr_sample(f"{variant_name}@{scale:.1f}x_psm{psm}", raw_txt, norm_txt)
                        if not norm_txt:
                            continue
                        score, closed_detected, closed_reason = _score_text(norm_txt)
                        if score > best_score:
                            best_score = score
                            best_text = norm_txt
                            best_raw_text = re.sub(r"\s+", " ", str(raw_txt or "").strip())
                            best_variant = f"{variant_name}@{scale:.1f}x_psm{psm}"
                            best_reason = closed_reason
                        if closed_detected:
                            return {
                                "text": norm_txt,
                                "raw_text": re.sub(r"\s+", " ", str(raw_txt or "").strip()),
                                "closed": True,
                                "empty": False,
                                "listed": True,
                                "ocr_has_otc": _ocr_has_otc_flag(norm_txt, raw_txt),
                                "variant": f"{variant_name}@{scale:.1f}x_psm{psm}",
                                "reason": (closed_reason or "closed_detected"),
                                "ocr_samples": ocr_samples,
                                "debug_images": debug_image_paths,
                            }

        # Fallback rápido: se OCR completo falhar, tenta ler apenas as duas palavras-chave em recortes muito focados.
        try:
            h, w = crop.shape[:2]
            if h > 0 and w > 0 and time.monotonic() < scan_deadline:
                abre_crop = crop[max(0, int(h * 0.00)):min(h, int(h * 0.72)), max(0, int(w * 0.42)):min(w, int(w * 0.70))]
                notif_crop = crop[max(0, int(h * 0.00)):min(h, int(h * 0.72)), max(0, int(w * 0.58)):min(w, int(w * 0.98))]
                for label, small_crop in (("abre_only", abre_crop), ("notif_only", notif_crop)):
                    if small_crop is None or getattr(small_crop, "size", 0) == 0:
                        continue
                    gray_small = cv2.cvtColor(small_crop, cv2.COLOR_BGR2GRAY)
                    hsv_small = cv2.cvtColor(small_crop, cv2.COLOR_BGR2HSV)
                    white_mask = cv2.inRange(hsv_small, np.array([0, 0, 130]), np.array([180, 90, 255]))
                    white_gray = cv2.bitwise_and(gray_small, gray_small, mask=white_mask)
                    _, thr_small = cv2.threshold(white_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    test_img = 255 - thr_small
                    up = cv2.resize(test_img, None, fx=7.0, fy=7.0, interpolation=cv2.INTER_CUBIC)
                    raw_txt = pytesseract.image_to_string(
                        up,
                        config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:/% -",
                    )
                    norm_txt = _normalize_text(raw_txt)
                    _remember_ocr_sample(f"{label}@7.0x_psm7", raw_txt, norm_txt)
                    if norm_txt and len(norm_txt) > len(best_text):
                        best_text = norm_txt
                        best_raw_text = re.sub(r"\s+", " ", str(raw_txt or "").strip())
                        best_variant = f"{label}@7.0x_psm7"
                        best_score = max(best_score, len(norm_txt))
        except Exception:
            pass
        listed_strength = _listed_text_strength(best_text)
        symbol_hint_match = _matches_symbol_hint(best_text, symbol_hint)
        listed_visual = _looks_like_listed_result(crop)
        otc_visual = _looks_like_otc_badge(crop)
        compact_best_text = re.sub(r"[^A-Z0-9]", "", str(best_text or ""))
        # OCR muito curto como "OE", "I", "LL" costuma ser puro ruído em ROI vazia.
        has_any_text = len(compact_best_text) >= 4
        empty_detected = (
            _looks_like_empty_result(crop)
            and not listed_visual
            and not symbol_hint_match
            and listed_strength <= 0
            and not has_any_text
        )
        return {
            "text": best_text,
            "raw_text": best_raw_text,
            "closed": False,
            "empty": empty_detected,
            "listed": (not empty_detected) and (listed_strength >= 2 or has_any_text or listed_visual or symbol_hint_match),
            "ocr_has_otc": _ocr_has_otc_flag(best_text, best_raw_text),
            "has_otc": (("OTC" in str(best_text or "").upper()) or bool(otc_visual)),
            "variant": best_variant,
            "reason": ("empty_roi" if empty_detected else best_reason),
            "ocr_samples": ocr_samples,
            "debug_images": debug_image_paths,
        }

    def _open_asset(
        self,
        iq_symbol: str,
        step_delay_seconds: float | None = None,
        stage_delay_seconds: float | None = None,
        debug: bool = False,
        save_debug_images: bool = False,
    ) -> bool:
        gui = self._gui
        if gui.asset_search_click is None:
            raise RuntimeError("gui.asset_search_click precisa estar configurado")

        sym_raw = str(iq_symbol or "").strip().upper().replace(" ", "")
        if len(sym_raw) < 3:
            raise ValueError(f"iq_symbol inválido (muito curto): {sym_raw!r}")
        self._last_open_asset_status = {
            "iq_symbol": str(iq_symbol),
            "symbol_typed": "",
            "ok": False,
            "result": "init",
            "reason": "",
            "ocr_text": "",
            "ocr_variant": "",
            "ocr_listed": False,
            "ocr_empty": False,
            "ocr_closed": False,
            "active_name": "",
        }
        logger.info("Abrindo ativo: %s", str(iq_symbol))
        panel = self._panel_cfg()
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit("trade_step", {"step": "open_asset_start", "iq_symbol": str(iq_symbol)})
        
        # Ativa a janela da IQ Option antes de começar a clicar
        activate_window(self._iq_window_title())
        time.sleep(0.5) # Aumentado para garantir foco total

        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()

        def _resolve_window_point(
            pt: Point | None,
            rel_pt: tuple[int, int] | None = None,
        ) -> Point | None:
            if pt is None:
                return None
            if win is None:
                return pt
            try:
                win_left = int(win.left)
                win_top = int(win.top)
                win_width = int(getattr(win, "width", 0) or 0)
                win_height = int(getattr(win, "height", 0) or 0)
                raw_x = int(pt.x)
                raw_y = int(pt.y)
                if win_width > 0 and win_height > 0 and 0 <= raw_x <= win_width and 0 <= raw_y <= win_height:
                    return Point(x=win_left + raw_x, y=win_top + raw_y)
                if rel_pt is not None:
                    dx, dy = rel_pt
                    return Point(x=win_left + int(dx), y=win_top + int(dy))
            except Exception:
                return pt
            return pt

        search_click = gui.asset_search_click
        search_click = _resolve_window_point(search_click, self._rel_asset_search_click)

        step_delay = None
        if step_delay_seconds is not None:
            try:
                step_delay = float(step_delay_seconds)
            except Exception:
                step_delay = None
        if step_delay is not None and step_delay <= 0.0:
            step_delay = None

        stage_delay = None
        if stage_delay_seconds is not None:
            try:
                stage_delay = float(stage_delay_seconds)
            except Exception:
                stage_delay = None
        if stage_delay is not None and stage_delay <= 0.0:
            stage_delay = None
        if stage_delay is None:
            stage_delay = 0.20
        stage_delay = max(0.45, float(stage_delay)) # Aumentado para VPS

        def _stage_sleep() -> None:
            time.sleep(float(stage_delay))

        def _do_click(pt: Point) -> None:
            # Move primeiro e espera um pouco para a UI reconhecer o hover
            move_mouse(int(pt.x), int(pt.y))
            time.sleep(0.15)
            _click(pt)
            time.sleep(0.1)

        logger.info("Abrindo busca de ativo")
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit("trade_step", {"step": "open_asset_search_click", "iq_symbol": sym_raw})
        if debug:
            logger.info("Debug clique search: x=%d y=%d", int(search_click.x), int(search_click.y))
            _stage_sleep()
        _do_click(search_click)
        time.sleep(max(1.5, float(stage_delay) * 3.0)) # Delay maior para a janela de busca abrir na VPS

        input_click = getattr(gui, "asset_input_click", None)
        input_click = _resolve_window_point(input_click, self._rel_asset_input_click)
        options_click = getattr(gui, "asset_options_click", None)
        options_click = _resolve_window_point(options_click, self._rel_asset_options_click)
        digital_click = getattr(gui, "asset_digital_click", None)
        digital_click = _resolve_window_point(digital_click, self._rel_asset_digital_click)
        binary_click = getattr(gui, "asset_binary_click", None)
        binary_click = _resolve_window_point(binary_click, self._rel_asset_binary_click)

        # Fluxo novo: menu "Opções" -> Digital/Binárias, sem depender da watchlist.
        # Só entra aqui quando o usuário habilita explicitamente esse modo.
        use_mode_tabs = (
            bool(getattr(gui, "asset_use_options_flow", False))
            and options_click is not None
            and (digital_click is not None or binary_click is not None)
        )

        if use_mode_tabs:
            logger.info("Abrindo menu Opções para seleção Digital/Binárias")
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "open_asset_options_click", "iq_symbol": sym_raw})
            if debug:
                logger.info("Debug clique opcoes: x=%d y=%d", int(options_click.x), int(options_click.y))
                _stage_sleep()
            _do_click(options_click)
            time.sleep(max(0.35, float(stage_delay)))
        else:
            # Fluxo antigo: quando o modo Opções > Digital/Binárias está desligado,
            # força o caminho Tendências -> Watchlist antes da digitação.
            trends_click = None
            watchlist_click = None
            trends_click = getattr(gui, "asset_trends_click", None)
            trends_click = _resolve_window_point(trends_click)
            watchlist_click = getattr(gui, "asset_watchlist_click", None)
            watchlist_click = _resolve_window_point(watchlist_click, self._rel_asset_watchlist_click)

            logger.info(
                "Fluxo legado de ativo habilitado: opcoes_flow=NAO, tendencias=%s, watchlist=%s, busca=%s",
                "OK" if trends_click is not None else "AUSENTE",
                "OK" if watchlist_click is not None else "AUSENTE",
                "OK" if input_click is not None else "AUSENTE",
            )

            if trends_click is not None:
                logger.info("Clicando na opcao Tendencias")
                if debug:
                    logger.info("Debug clique tendencias: x=%d y=%d", int(trends_click.x), int(trends_click.y))
                    _stage_sleep()
                _do_click(trends_click)
                time.sleep(max(0.25, float(stage_delay) * 0.8))

            if watchlist_click is None:
                try:
                    watchlist_click = self._find_watchlist_menu_point(gui)
                except Exception:
                    watchlist_click = None

            if watchlist_click is not None:
                logger.info("Clicando na aba Watchlist")
                if panel is not None and self._panel_send_verbose_events():
                    self._panel_emit("trade_step", {"step": "open_asset_watchlist_click", "iq_symbol": sym_raw})
                if debug:
                    logger.info("Debug clique watchlist: x=%d y=%d", int(watchlist_click.x), int(watchlist_click.y))
                    _stage_sleep()
                _do_click(watchlist_click)
                time.sleep(max(0.4, float(stage_delay) * 1.2))
            else:
                logger.info("Watchlist não utilizada (OCR falhou e sem coordenada fixa)")

            if input_click is not None:
                try:
                    logger.info("Focando campo de busca novamente (pós-watchlist)")
                    _do_click(input_click)
                    time.sleep(max(0.2, float(stage_delay) * 0.6))
                except Exception:
                    pass

        sym_to_type = sym_raw
        otc_match = re.match(r"^([A-Z]{6})(?:\s*)\(?OTC\)?$", sym_raw)
        if otc_match:
            sym_to_type = f"{otc_match.group(1)} (OTC)"
        elif len(sym_raw) == 6 and sym_raw.isalpha():
            sym_to_type = f"{sym_raw[:3]}/{sym_raw[3:]}"
        self._set_last_open_asset_status(symbol_typed=str(sym_to_type))

        first_click = getattr(gui, "asset_first_result_click", None)
        first_click = _resolve_window_point(first_click, self._rel_asset_first_result_click)
        second_click = getattr(gui, "asset_second_result_click", None)
        second_click = _resolve_window_point(second_click, self._rel_asset_second_result_click)
        closed_header_roi = getattr(gui, "asset_closed_header_roi", None)
        second_result_roi = getattr(gui, "asset_second_result_roi", None)
        expect_otc = "OTC" in sym_raw.upper()
        expected_symbol_clean = self._clean_ocr_asset_name(sym_to_type)
        if debug:
            logger.info("Debug actions: ctrl+a then type=%s", str(sym_to_type))
            _stage_sleep()
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit("trade_step", {"step": "open_asset_type_symbol", "iq_symbol": sym_raw, "typed": str(sym_to_type)})

        def _focus_search_input() -> None:
            if use_mode_tabs:
                return
            target_input_click = input_click or search_click
            if target_input_click is None:
                return
            _do_click(target_input_click)
            time.sleep(max(0.10, float(stage_delay) * 0.35))
            _do_click(target_input_click)
            time.sleep(max(0.10, float(stage_delay) * 0.35))

        def _clear_search_input() -> None:
            _focus_search_input()
            for _ in range(3):
                send_ctrl_a()
                time.sleep(0.05)
                send_backspace()
                time.sleep(0.02)
                send_delete()
                time.sleep(0.02)
            for _ in range(18):
                send_backspace()
                time.sleep(0.008)
            for _ in range(6):
                send_delete()
                time.sleep(0.008)

        def _type_symbol_into_search() -> None:
            _clear_search_input()
            logger.info("Digitando símbolo: %s", str(sym_to_type))
            if step_delay is not None:
                time.sleep(float(step_delay))
            type_text(str(sym_to_type))
            time.sleep(max(2.0, float(stage_delay) * 6.0))

        def _read_result_status(
            roi_override: list[int] | Rect | None = None,
            capture_primary: bool = False,
        ) -> dict[str, object]:
            status = self._read_search_first_result_status(
                roi_override=roi_override,
                symbol_hint=str(sym_to_type),
                save_debug_images=bool(save_debug_images),
            )
            result_text = str(status.get("text") or "").strip()
            result_variant = str(status.get("variant") or "").strip()
            result_reason = str(status.get("reason") or "").strip()
            if capture_primary:
                self._set_last_open_asset_status(
                    ocr_text=result_text,
                    ocr_variant=result_variant,
                    ocr_reason=result_reason,
                    ocr_listed=bool(status.get("listed")),
                    ocr_empty=bool(status.get("empty")),
                    ocr_closed=bool(status.get("closed")),
                    ocr_debug_images=list(status.get("debug_images") or []),
                )
            return status

        def _entry_from_status(index: int, click_pt: Point | None, status: dict[str, object]) -> dict[str, object]:
            text = str(status.get("text") or "").strip()
            clean = self._clean_ocr_asset_name(text)
            return {
                "index": int(index),
                "click": click_pt,
                "text": text,
                "clean": clean,
                "variant": str(status.get("variant") or "").strip(),
                "reason": str(status.get("reason") or "").strip(),
                "listed": bool(status.get("listed")),
                "empty": bool(status.get("empty")),
                "closed": bool(status.get("closed")),
                "has_otc": bool(status.get("has_otc")) or ("OTC" in text.upper()),
                "symbol_match": self._ocr_asset_symbols_match(
                    expected_symbol_clean,
                    clean,
                    text,
                ),
            }

        def _read_closed_header_status() -> dict[str, object]:
            if not (
                isinstance(closed_header_roi, (list, tuple))
                and len(closed_header_roi) == 4
                and int(closed_header_roi[2]) > 0
                and int(closed_header_roi[3]) > 0
            ):
                return {
                    "text": "",
                    "raw_text": "",
                    "closed": False,
                    "empty": True,
                    "listed": False,
                    "variant": "",
                    "reason": "header_roi_unavailable",
                }
            try:
                return self._read_search_first_result_status(
                    roi_override=[int(v) for v in closed_header_roi],
                    symbol_hint=str(sym_to_type),
                    save_debug_images=bool(save_debug_images),
                )
            except Exception as e:
                return {
                    "text": "",
                    "raw_text": "",
                    "closed": False,
                    "empty": True,
                    "listed": False,
                    "variant": "",
                    "reason": "header_roi_error",
                    "error": str(e),
                }

        def _read_result_entries() -> tuple[list[dict[str, object]], dict[str, object]]:
            primary_status = _read_result_status(capture_primary=True)
            entries: list[dict[str, object]] = [_entry_from_status(1, first_click, primary_status)]
            if (
                isinstance(second_result_roi, (list, tuple))
                and len(second_result_roi) == 4
                and int(second_result_roi[2]) > 0
                and int(second_result_roi[3]) > 0
            ):
                try:
                    secondary_status = _read_result_status(
                        roi_override=[int(v) for v in second_result_roi],
                        capture_primary=False,
                    )
                    entries.append(_entry_from_status(2, second_click, secondary_status))
                except Exception:
                    pass
            return entries, primary_status

        def _choose_result_entry(entries: list[dict[str, object]], mode_name: str | None) -> dict[str, object] | None:
            open_entries = [
                entry
                for entry in entries
                if bool(entry.get("listed")) and not bool(entry.get("empty")) and not bool(entry.get("closed"))
            ]
            require_symbol_match = bool(getattr(gui, "asset_require_symbol_match", False))

            def _open_candidates_relaxed() -> list[dict[str, object]]:
                if not open_entries:
                    return []
                if not expect_otc and bool(getattr(gui, "asset_avoid_otc", True)):
                    non_otc_entries = [entry for entry in open_entries if not bool(entry.get("has_otc"))]
                    if non_otc_entries:
                        return non_otc_entries
                if expect_otc:
                    otc_entries = [entry for entry in open_entries if bool(entry.get("has_otc"))]
                    if otc_entries:
                        return otc_entries
                return list(open_entries)

            if not require_symbol_match:
                relaxed = _open_candidates_relaxed()
                if relaxed:
                    chosen = sorted(relaxed, key=lambda item: int(item.get("index", 99)))[0]
                    logger.info(
                        "IQ/Bullex: selecionando resultado %d sem exigir match OCR do nome "
                        "(asset_require_symbol_match=desligado) OCR='%s'",
                        int(chosen.get("index", 1) or 1),
                        str(chosen.get("text") or "").strip(),
                    )
                    return chosen

            symbol_entries = [entry for entry in open_entries if bool(entry.get("symbol_match"))]
            exact_entries = [entry for entry in symbol_entries if bool(entry.get("has_otc")) == expect_otc]
            if exact_entries:
                return sorted(exact_entries, key=lambda item: int(item.get("index", 99)))[0]
            if expect_otc and len(symbol_entries) == 1:
                # Tolera OCR que não leu o "(OTC)", desde que só exista um candidato aberto.
                return symbol_entries[0]
            if not expect_otc and str(mode_name or "").strip().lower() in {"digital", "binary"}:
                non_otc_entries = [entry for entry in open_entries if not bool(entry.get("has_otc"))]
                otc_entries = [entry for entry in open_entries if bool(entry.get("has_otc"))]
                if len(non_otc_entries) == 1 and (len(otc_entries) + len(non_otc_entries) == len(open_entries)):
                    logger.info(
                        "Usando fallback seguro do modo %s: selecionando unico candidato sem OTC no resultado %d",
                        str(mode_name or "lista"),
                        int(non_otc_entries[0].get("index", 99) or 99),
                    )
                    return non_otc_entries[0]
            if len(open_entries) == 1 and bool(open_entries[0].get("symbol_match")):
                return open_entries[0]
            return None

        def _attempt_failure_reason(entries: list[dict[str, object]], fallback_reason: str) -> str:
            for entry in entries:
                if bool(entry.get("symbol_match")) and bool(entry.get("closed")):
                    return str(entry.get("reason") or "closed_detected")
            for entry in entries:
                if bool(entry.get("symbol_match")) and bool(entry.get("listed")) and not bool(entry.get("empty")):
                    return "otc_mismatch"
            if any(bool(entry.get("listed")) for entry in entries):
                if not bool(getattr(gui, "asset_require_symbol_match", False)):
                    return fallback_reason or "empty_roi"
                return "result_not_matching_signal"
            return fallback_reason or "empty_roi"

        def _select_mode_tab(mode_name: str) -> None:
            target_click = digital_click if mode_name == "digital" else binary_click
            if target_click is None:
                raise RuntimeError(f"Coordenada do modo {mode_name} não configurada")
            if options_click is not None:
                _do_click(options_click)
                time.sleep(max(0.20, float(stage_delay) * 0.6))
            logger.info("Selecionando modo de ativo: %s", mode_name)
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "open_asset_mode_click", "iq_symbol": sym_raw, "mode": mode_name})
            _do_click(target_click)
            time.sleep(max(0.45, float(stage_delay) * 1.2))
            if input_click is not None:
                _focus_search_input()

        def _select_result_entry(entry: dict[str, object], mode_name: str | None) -> None:
            idx = int(entry.get("index", 1) or 1)
            click_target = entry.get("click")
            use_keyboard = bool(getattr(gui, "asset_select_by_keyboard", True))
            if idx == 2 and click_target is None:
                use_keyboard = True
            if use_keyboard:
                logger.info("Selecionando ativo por teclado (%s resultado %d)", mode_name or "lista", idx)
                if panel is not None and self._panel_send_verbose_events():
                    self._panel_emit("trade_step", {"step": "open_asset_select_keyboard", "iq_symbol": sym_raw, "mode": mode_name or "", "result_index": idx})
                focus_pt = first_click or click_target
                if focus_pt is not None:
                    _do_click(focus_pt)
                    time.sleep(max(0.30, float(stage_delay)))
                if idx == 2:
                    try:
                        send_down()
                        time.sleep(max(0.18, float(stage_delay) * 0.5))
                    except Exception:
                        pass
                try:
                    send_enter()
                    time.sleep(max(0.45, float(stage_delay) * 1.5))
                    send_enter()
                except Exception:
                    pass
                time.sleep(max(1.0, float(stage_delay) * 3.0))
                return
            if not isinstance(click_target, Point):
                raise RuntimeError(f"resultado {idx} sem coordenada configurada para clique")
            logger.info("Selecionando ativo por clique no resultado %d (%s)", idx, mode_name or "lista")
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "open_asset_result_click", "iq_symbol": sym_raw, "mode": mode_name or "", "result_index": idx})
            try:
                send_enter()
            except Exception:
                pass
            time.sleep(max(0.40, float(stage_delay) * 1.2))
            _do_click(click_target)
            time.sleep(max(1.0, float(stage_delay) * 3.0))
            _do_click(click_target)
            time.sleep(max(0.50, float(stage_delay) * 2.0))

        mode_attempts: list[str | None]
        if use_mode_tabs:
            mode_attempts = [mode for mode, pt in (("digital", digital_click), ("binary", binary_click)) if pt is not None]
        else:
            mode_attempts = [None]

        selected_entry: dict[str, object] | None = None
        selected_mode: str | None = None
        last_failure_reason = "empty_roi"

        for attempt_idx, mode_name in enumerate(mode_attempts, start=1):
            if mode_name is not None:
                _select_mode_tab(mode_name)
            _type_symbol_into_search()
            closed_header_status = _read_closed_header_status()
            if bool(closed_header_status.get("closed")):
                last_failure_reason = str(closed_header_status.get("reason") or "closed_detected")
                logger.warning(
                    "Texto de fechado detectado no ROI superior para %s no modo %s (motivo=%s, tentativa=%d/%d)",
                    sym_to_type,
                    mode_name or "lista",
                    last_failure_reason,
                    int(attempt_idx),
                    int(len(mode_attempts)),
                )
                continue
            entries, first_result_status = _read_result_entries()
            if bool(first_result_status.get("empty")):
                logger.warning(
                    "Busca vazia para %s no modo %s. Reforcando limpeza do campo e tentando novamente.",
                    sym_to_type,
                    mode_name or "lista",
                )
                _type_symbol_into_search()
                closed_header_status = _read_closed_header_status()
                if bool(closed_header_status.get("closed")):
                    last_failure_reason = str(closed_header_status.get("reason") or "closed_detected")
                    logger.warning(
                        "Texto de fechado detectado no ROI superior para %s no modo %s após nova digitacao (motivo=%s, tentativa=%d/%d)",
                        sym_to_type,
                        mode_name or "lista",
                        last_failure_reason,
                        int(attempt_idx),
                        int(len(mode_attempts)),
                    )
                    continue
                entries, first_result_status = _read_result_entries()

            for entry in entries:
                if str(entry.get("text") or "").strip():
                    logger.info(
                        "IQ/Bullex: resultado %d modo=%s OCR='%s' variante=%s fechado=%s listado=%s otc=%s",
                        int(entry.get("index", 0) or 0),
                        mode_name or "lista",
                        str(entry.get("text") or "").strip(),
                        str(entry.get("variant") or "").strip() or "-",
                        "SIM" if bool(entry.get("closed")) else "NAO",
                        "SIM" if bool(entry.get("listed")) else "NAO",
                        "SIM" if bool(entry.get("has_otc")) else "NAO",
                    )

            selected_entry = _choose_result_entry(entries, mode_name)
            if selected_entry is not None:
                selected_mode = mode_name
                logger.info(
                    "Selecionado resultado %d no modo %s para %s",
                    int(selected_entry.get("index", 1) or 1),
                    selected_mode or "lista",
                    sym_to_type,
                )
                break

            last_failure_reason = _attempt_failure_reason(entries, str(first_result_status.get("reason") or "empty_roi"))
            logger.warning(
                "Nenhum resultado aberto compativel para %s no modo %s (motivo=%s, tentativa=%d/%d)",
                sym_to_type,
                mode_name or "lista",
                last_failure_reason,
                int(attempt_idx),
                int(len(mode_attempts)),
            )

        if selected_entry is None:
            try:
                send_escape()
                time.sleep(0.1)
                send_escape()
            except Exception:
                pass
            time.sleep(max(0.4, float(stage_delay)))
            closed_reason_norm = str(last_failure_reason or "").strip().lower()
            result_code = "closed" if any(tok in closed_reason_norm for tok in ("closed", "abre", "notify")) else "not_listed"
            self._set_last_open_asset_status(ok=False, result=result_code, reason=last_failure_reason)
            return False

        _select_result_entry(selected_entry, selected_mode)

        if debug:
            logger.info("Debug action: escape x2")
            _stage_sleep()
        send_escape()
        time.sleep(0.1)
        send_escape()
        time.sleep(max(0.5, float(stage_delay) * 1.5)) # Delay maior para a janela de busca fechar totalmente
        logger.info("Ativo selecionado (sem OCR): %s", sym_raw)
        if not bool(getattr(gui, "asset_name_ocr_confirm_enabled", False)):
            logger.info("Confirmação OCR do nome do ativo desativada. Prosseguindo após selecionar %s.", sym_raw)
            self._set_last_open_asset_status(ok=True, result="opened", reason="selected_without_name_ocr")
            return True
        time.sleep(max(0.8, float(stage_delay) * 2.5))
        active_name = str(self._get_active_asset_name() or "").strip()
        self._set_last_open_asset_status(active_name=active_name)
        if not active_name:
            logger.warning("Falha ao confirmar ativo via OCR após seleção: solicitado=%s", sym_raw)
            self._set_last_open_asset_status(ok=False, result="confirm_failed", reason="active_name_ocr_empty")
            return False
        logger.info("OCR nome ativo após seleção: %s", active_name)
        if not self._wait_asset_selected(sym_raw, timeout_seconds=max(1.5, float(stage_delay) * 4.0)):
            logger.warning("Falha ao confirmar ativo correto via OCR. Trade cancelado para %s", sym_raw)
            self._set_last_open_asset_status(ok=False, result="confirm_failed", reason="asset_name_mismatch")
            return False
        if bool(getattr(gui, "asset_avoid_otc", True)) and "OTC" in active_name.upper():
            logger.warning("Ativo OTC detectado com OTC bloqueado. Trade cancelado: %s", active_name)
            self._set_last_open_asset_status(ok=False, result="blocked_otc", reason="otc_blocked")
            return False

        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit("trade_step", {"step": "open_asset_done", "iq_symbol": sym_raw})
        self._set_last_open_asset_status(ok=True, result="opened", reason="confirmed")
        return True

    def _fetch_price_from_api(self, symbol: str) -> float | None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        price_cfg = api_cfg.price
        provider = self._resolve_price_provider()
        if provider in {"iq", "iqoption", "iq_option"}:
            return self._fetch_price_from_iqoption(symbol)
        if provider in {"twelvedata", "twelve_data", "twelve-data", "td"}:
            return self._fetch_price_from_twelvedata(symbol)
        if provider in {"finnhub"}:
            return self._fetch_price_from_finnhub(symbol)
        if provider in {"yahoo", "yahoo_finance", "yahoo-finance", "yf"}:
            try:
                import json
                import urllib.error
                import urllib.parse
                import urllib.request
            except Exception:
                return None

            ticker = str(symbol or "").strip().upper().replace(" ", "")
            if "/" in ticker:
                parts = [p for p in ticker.split("/") if p]
                if len(parts) == 2:
                    base, quote = parts[0], parts[1]
                    crypto = {
                        "BTC",
                        "ETH",
                        "LTC",
                        "XRP",
                        "BCH",
                        "ADA",
                        "SOL",
                        "DOGE",
                        "DOT",
                        "BNB",
                        "AVAX",
                        "LINK",
                        "TRX",
                        "XLM",
                        "UNI",
                    }
                    if base in crypto or quote in crypto:
                        ticker = f"{base}-{quote}"
                    else:
                        ticker = f"{base}{quote}"
            if ticker and ("=" not in ticker) and ("^" not in ticker) and ("-" not in ticker):
                ticker = f"{ticker}=X"
            if not ticker:
                return None

            url = "https://query1.finance.yahoo.com/v8/finance/chart/{t}".format(
                t=urllib.parse.quote(ticker, safe="")
            )
            url = f"{url}?interval=1m&range=1d"
            try:
                req = urllib.request.Request(
                    url,
                    method="GET",
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Accept": "application/json,text/plain,*/*",
                    },
                )
                with urllib.request.urlopen(req, timeout=float(price_cfg.timeout_seconds)) as resp:
                    raw = resp.read()
            except urllib.error.HTTPError as e:
                try:
                    code = int(getattr(e, "code", 0) or 0)
                except Exception:
                    code = 0
                if code == 429:
                    now = time.monotonic()
                    backoff_key = f"{provider}:{symbol}"
                    self._api_backoff_until[backoff_key] = now + 30.0
                    logger.warning("Yahoo rate limit (429) em %s, aguardando 30s", str(symbol))
                return None
            except Exception:
                return None

            try:
                obj = json.loads(raw.decode("utf-8", errors="ignore"))
            except Exception:
                return None

            meta = self._json_path_get(obj, "chart.result.0.meta")
            if isinstance(meta, dict) and "regularMarketPrice" in meta:
                try:
                    return float(meta["regularMarketPrice"])  # type: ignore[arg-type]
                except Exception:
                    return None
            return None

        url_t = str(price_cfg.url_template or "").strip()
        if not url_t:
            raise RuntimeError("api.price.url_template está vazio (provider=http). Configure no config.toml")

        try:
            import json
            import urllib.parse
            import urllib.request
        except Exception:
            return None

        try:
            url = url_t.format(symbol=urllib.parse.quote(str(symbol), safe=""))
        except Exception:
            return None

        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=float(price_cfg.timeout_seconds)) as resp:
                raw = resp.read()
        except Exception:
            return None

        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None

        val = self._json_path_get(obj, str(price_cfg.json_path or "price"))
        if val is None:
            return None
        try:
            return float(val)  # type: ignore[arg-type]
        except Exception:
            return None

    def _fetch_price_from_iqoption(self, symbol: str) -> float | None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        price_cfg = api_cfg.price

        email_env = str(getattr(price_cfg, "iq_email_env", "IQ_EMAIL") or "IQ_EMAIL").strip()
        pass_env = str(getattr(price_cfg, "iq_password_env", "IQ_PASSWORD") or "IQ_PASSWORD").strip()
        email = str(os.environ.get(email_env, "") or "").strip()
        password = str(os.environ.get(pass_env, "") or "").strip()
        if (not email or not password) and not self._dotenv_loaded:
            self._try_load_dotenv(".env")
            email = str(os.environ.get(email_env, "") or "").strip()
            password = str(os.environ.get(pass_env, "") or "").strip()
        if not email or not password:
            raise RuntimeError(f"Defina as variáveis de ambiente {email_env} e {pass_env}")

        try:
            from .iqoptionapi_compat import apply_iqoptionapi_websocket_compat

            apply_iqoptionapi_websocket_compat()
            from iqoptionapi.api import IQOptionAPI  # type: ignore[import-not-found]
            from iqoptionapi.constants import ACTIVES  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Instale iqoptionapi para usar provider=iqoption") from e

        if self._iq_api is None:
            host = "iqoption.com"
            api = IQOptionAPI(host, email, password)
            try:
                api.connect()
            except Exception as e:
                raise RuntimeError(f"Falha ao conectar no IQ Option API: {e}") from e
            self._iq_api = api

        api = self._iq_api
        if api is None:
            return None

        sym = str(symbol or "").strip().upper().replace(" ", "")
        if not sym:
            return None
        sym = "".join(ch for ch in sym if ch.isalnum())
        if not sym:
            return None

        active_id = None
        try:
            active_id = int(ACTIVES.get(sym))  # type: ignore[arg-type]
        except Exception:
            active_id = None
        if active_id is None:
            raise RuntimeError(f"Ativo não suportado pelo iqoptionapi: {sym}")

        stream_key = f"candles:{sym}:1"
        if hasattr(api, "start_candles_stream") and hasattr(api, "get_realtime_candles"):
            if stream_key not in self._iq_api_streams:
                try:
                    api.start_candles_stream(active_id, 1, 1)
                    self._iq_api_streams.add(stream_key)
                except Exception:
                    pass

            deadline = time.monotonic() + float(getattr(price_cfg, "timeout_seconds", 2.5) or 2.5)
            while time.monotonic() < deadline:
                try:
                    candles = api.get_realtime_candles(active_id, 1)
                except Exception:
                    candles = None
                if isinstance(candles, dict) and candles:
                    try:
                        k = max(candles.keys())
                    except Exception:
                        k = None
                    if k is not None:
                        c = candles.get(k)
                        close = None
                        if isinstance(c, dict):
                            close = c.get("close")
                            if close is None:
                                close = c.get("c")
                        if close is not None:
                            try:
                                out = float(close)  # type: ignore[arg-type]
                                self._iq_last_tick_at[sym] = time.monotonic()
                                return out
                            except Exception:
                                pass
                time.sleep(0.05)

        deadline = time.monotonic() + float(getattr(price_cfg, "timeout_seconds", 2.5) or 2.5)
        last_direct: float | None = None
        while time.monotonic() < deadline:
            ret = None
            try:
                if sym not in self._iq_api_streams:
                    self._iq_api_streams.add(sym)
                try:
                    ret = api.getcandles(active_id, 1, 1, int(time.time()))
                except TypeError:
                    ret = api.getcandles(active_id, 1)
            except Exception:
                ret = None

            if isinstance(ret, list) and ret:
                try:
                    c0 = ret[-1]
                    if isinstance(c0, dict) and "close" in c0:
                        last_direct = float(c0["close"])  # type: ignore[arg-type]
                    elif isinstance(c0, (list, tuple)) and len(c0) >= 3:
                        last_direct = float(c0[2])  # type: ignore[arg-type]
                except Exception:
                    pass

            data = getattr(api, "candles", None)
            candles_data = getattr(data, "candles_data", None) if data is not None else None
            if isinstance(candles_data, list) and candles_data:
                try:
                    close = candles_data[-1][2]
                    out = float(close)  # type: ignore[arg-type]
                    self._iq_last_tick_at[sym] = time.monotonic()
                    return out
                except Exception:
                    return last_direct
            if last_direct is not None:
                self._iq_last_tick_at[sym] = time.monotonic()
                return last_direct
            time.sleep(0.05)

        return None

    def _fetch_price_from_twelvedata(self, symbol: str) -> float | None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        price_cfg = api_cfg.price

        key_env = str(getattr(price_cfg, "twelvedata_api_key_env", "TWELVEDATA_API_KEY") or "TWELVEDATA_API_KEY").strip()
        api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key and not self._dotenv_loaded:
            self._try_load_dotenv(".env")
            api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key:
            raise RuntimeError(f"Defina a variável de ambiente {key_env} para usar provider=twelvedata")

        sym = str(symbol or "").strip()
        if not sym:
            return None

        try:
            import json
            import websocket  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError(
                "Dependência ausente: instale 'websocket-client' (python -m pip install websocket-client) "
                "ou rode com .\\.venv\\Scripts\\python.exe"
            ) from e

        def _on_open(ws) -> None:  # type: ignore[no-untyped-def]
            ev = self._twelvedata_ws_open_event
            if ev is not None:
                ev.set()

        def _on_close(ws, close_status_code, close_msg) -> None:  # type: ignore[no-untyped-def]
            with self._twelvedata_ws_lock:
                self._twelvedata_ws = None
                self._twelvedata_ws_thread = None
                self._twelvedata_ws_open_event = None
                self._twelvedata_subscribed = set()
                self._twelvedata_subscribe_at = {}
                self._twelvedata_last_tick_at = {}
                self._twelvedata_last_tick_log_at = {}
                self._twelvedata_rest_last_fetch_at = {}
                self._twelvedata_rest_last_log_at = {}
                self._twelvedata_rest_last_err_log_at = {}
                self._twelvedata_last_heartbeat_at = 0.0

        def _on_error(ws, error) -> None:  # type: ignore[no-untyped-def]
            logger.warning("Twelve Data WS erro: %s", str(error))

        def _on_message(ws, message) -> None:  # type: ignore[no-untyped-def]
            try:
                obj = json.loads(str(message))
            except Exception:
                return
            if not isinstance(obj, dict):
                return

            ev = obj.get("event")
            if ev == "subscribe-status":
                status = str(obj.get("status") or "").strip().lower()
                if status and status != "ok":
                    fails0 = obj.get("fails")
                    if isinstance(fails0, list) and fails0:
                        now0 = time.monotonic()
                        for item in fails0:
                            try:
                                fs = str((item or {}).get("symbol") or "").strip() if isinstance(item, dict) else str(item).strip()
                            except Exception:
                                fs = ""
                            if not fs:
                                continue
                            try:
                                self._twelvedata_subscribed.discard(fs)
                            except Exception:
                                pass
                            try:
                                self._api_backoff_until[f"twelvedata_ws:{fs}"] = now0 + 60.0
                            except Exception:
                                pass
                    logger.warning("Twelve Data WS subscribe-status: %s", str(obj))
                    return
                success = obj.get("success")
                fails = obj.get("fails")
                if isinstance(fails, list) and fails:
                    logger.warning("Twelve Data WS subscribe falhou: %s", str(fails))
                if isinstance(success, list) and success:
                    logger.info("Twelve Data WS subscribe ok: %s", str(success))
                    now1 = time.monotonic()
                    for item in success:
                        if not isinstance(item, dict):
                            continue
                        s1 = str(item.get("symbol") or "").strip()
                        if not s1:
                            continue
                        self._twelvedata_subscribe_at[s1] = now1
                return

            if ev == "error" or str(obj.get("status") or "").strip().lower() == "error":
                msg = obj.get("message") or obj.get("code") or obj
                logger.warning("Twelve Data WS erro: %s", str(msg))
                return

            payload: object = obj.get("data") if isinstance(obj.get("data"), dict) else obj
            if isinstance(payload, dict) and "price" in payload and "symbol" in payload:
                try:
                    p = float(payload.get("price"))  # type: ignore[arg-type]
                    s = str(payload.get("symbol") or "").strip()
                except Exception:
                    return
                if s:
                    self._twelvedata_prices[s] = p
                    nowp = time.monotonic()
                    prevp = float(self._twelvedata_last_tick_at.get(s, 0.0))
                    self._twelvedata_last_tick_at[s] = nowp
                    last_log = float(self._twelvedata_last_tick_log_at.get(s, 0.0))
                    if nowp - last_log >= 0.2:
                        self._twelvedata_last_tick_log_at[s] = nowp
                        dtp = (nowp - prevp) if prevp else 0.0
                        logger.info("Twelve Data tick: symbol=%s price=%s dt=%.3fs", s, p, dtp)

        with self._twelvedata_ws_lock:
            ws = self._twelvedata_ws
            th = self._twelvedata_ws_thread
            if ws is None or th is None or (not th.is_alive()):
                url = f"wss://ws.twelvedata.com/v1/quotes/price?apikey={api_key}"
                open_event = threading.Event()
                self._twelvedata_ws_open_event = open_event
                ws = websocket.WebSocketApp(
                    url,
                    on_open=_on_open,
                    on_message=_on_message,
                    on_error=_on_error,
                    on_close=_on_close,
                )
                self._twelvedata_ws = ws

                def _run() -> None:
                    try:
                        ws.run_forever(ping_interval=20, ping_timeout=10)
                    finally:
                        _on_close(ws, None, None)

                th = threading.Thread(target=_run, daemon=True, name="twelvedata-ws")
                self._twelvedata_ws_thread = th
                th.start()

        ev = self._twelvedata_ws_open_event
        if ev is not None:
            ev.wait(timeout=float(getattr(price_cfg, "timeout_seconds", 2.5) or 2.5))

        now = time.monotonic()
        ws_live = False
        with self._twelvedata_ws_lock:
            ws2 = self._twelvedata_ws
            if ws2 is not None:
                ws_live = True
                if now - float(self._twelvedata_last_heartbeat_at) >= 10.0:
                    try:
                        ws2.send(json.dumps({"action": "heartbeat"}))
                        self._twelvedata_last_heartbeat_at = now
                    except Exception:
                        pass

                ws_backoff_until = float(self._api_backoff_until.get(f"twelvedata_ws:{sym}", 0.0))
                if now >= ws_backoff_until and sym not in self._twelvedata_subscribed:
                    try:
                        ws2.send(json.dumps({"action": "subscribe", "params": {"symbols": sym}}))
                        self._twelvedata_subscribed.add(sym)
                        self._twelvedata_subscribe_at[sym] = now
                    except Exception:
                        return None

            cached = self._twelvedata_prices.get(sym)
            if cached is not None:
                tick_at = float(self._twelvedata_last_tick_at.get(sym, 0.0))
                tick_age = (now - tick_at) if tick_at > 0.0 else 9999.0
                if tick_age <= 6.0:
                    return cached

            sub_at = float(self._twelvedata_subscribe_at.get(sym, 0.0))
            if sub_at > 0.0 and (now - sub_at) < 3.0:
                deadline_ws = time.monotonic() + 0.6
                while time.monotonic() < deadline_ws:
                    cached2 = self._twelvedata_prices.get(sym)
                    if cached2 is not None:
                        return cached2
                    time.sleep(0.05)
                return None

            tick_at2 = float(self._twelvedata_last_tick_at.get(sym, 0.0))
            tick_age2 = (now - tick_at2) if tick_at2 > 0.0 else None
            if ws_live:
                if sub_at > 0.0 and tick_age2 is None and (now - sub_at) >= 5.0:
                    wk = f"twelvedata_ws_no_tick:{sym}"
                    last_warn = float(self._last_api_no_price_at.get(wk, 0.0))
                    if now - last_warn >= 10.0:
                        self._last_api_no_price_at[wk] = now
                        logger.warning("Twelve Data WS sem tick: symbol=%s (verifique plano/suporte do par)", sym)

            if not bool(getattr(price_cfg, "twelvedata_rest_fallback", True)):
                return None

            rest_backoff_key = f"twelvedata_rest:{sym}"
            rest_backoff_until = float(self._api_backoff_until.get(rest_backoff_key, 0.0))
            if now < rest_backoff_until:
                return None

            last_rest_fetch = float(self._twelvedata_rest_last_fetch_at.get(sym, 0.0))
            rest_min_interval = 1.0
            if ws_live and (tick_age2 is None or float(tick_age2) > 6.0):
                rest_min_interval = 15.0
            if now - last_rest_fetch < rest_min_interval:
                return None
            self._twelvedata_rest_last_fetch_at[sym] = now

        try:
            import urllib.parse
            import urllib.request
        except Exception:
            return None

        url = "https://api.twelvedata.com/price?symbol={s}&apikey={k}".format(
            s=urllib.parse.quote(sym, safe=""),
            k=urllib.parse.quote(api_key, safe=""),
        )

        try:
            req = urllib.request.Request(
                url,
                method="GET",
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json,text/plain,*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=float(price_cfg.timeout_seconds)) as resp:
                raw = resp.read()
        except Exception:
            return None

        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        if isinstance(obj, dict):
            if str(obj.get("status") or "").strip().lower() == "error":
                last_el = float(self._twelvedata_rest_last_err_log_at.get(sym, 0.0))
                if now - last_el >= 30.0:
                    self._twelvedata_rest_last_err_log_at[sym] = now
                    msg = obj.get("message") or obj.get("code") or obj
                    logger.warning("Twelve Data REST erro: symbol=%s msg=%s", sym, str(msg))
                self._api_backoff_until[rest_backoff_key] = now + 15.0
                return None
            if "price" in obj:
                try:
                    p2 = float(obj["price"])  # type: ignore[arg-type]
                except Exception:
                    return None
                self._twelvedata_prices[sym] = p2
                self._twelvedata_last_tick_at[sym] = now
                last_rl = float(self._twelvedata_rest_last_log_at.get(sym, 0.0))
                if now - last_rl >= 5.0:
                    self._twelvedata_rest_last_log_at[sym] = now
                    logger.info("Twelve Data REST price: symbol=%s price=%s", sym, p2)
                return p2
        return None

    def _normalize_finnhub_symbol(self, symbol: str) -> str:
        s = str(symbol or "").strip().upper().replace(" ", "")
        if not s:
            return ""
        if ":" in s:
            return s
        if "/" in s:
            parts = [p for p in s.split("/") if p]
            if len(parts) == 2 and len(parts[0]) == 3 and len(parts[1]) == 3 and parts[0].isalpha() and parts[1].isalpha():
                return f"OANDA:{parts[0]}_{parts[1]}"
            return s
        if "_" in s:
            parts = [p for p in s.split("_") if p]
            if len(parts) == 2 and len(parts[0]) == 3 and len(parts[1]) == 3 and parts[0].isalpha() and parts[1].isalpha():
                return f"OANDA:{parts[0]}_{parts[1]}"
            return s
        if len(s) == 6 and s.isalpha():
            return f"OANDA:{s[:3]}_{s[3:]}"
        return s

    def _fetch_price_from_finnhub(self, symbol: str) -> float | None:
        api_cfg = getattr(self._cfg, "api", None)
        if api_cfg is None:
            return None
        price_cfg = api_cfg.price

        key_env = str(getattr(price_cfg, "finnhub_api_key_env", "FINNHUB_API_KEY") or "FINNHUB_API_KEY").strip()
        api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key and not self._dotenv_loaded:
            self._try_load_dotenv(".env")
            api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key:
            raise RuntimeError(f"Defina a variável de ambiente {key_env} para usar provider=finnhub")

        sym = self._normalize_finnhub_symbol(symbol)
        if not sym:
            return None

        try:
            import json
            import websocket  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError(
                "Dependência ausente: instale 'websocket-client' (python -m pip install websocket-client) "
                "ou rode com .\\.venv\\Scripts\\python.exe"
            ) from e

        def _on_open(ws) -> None:  # type: ignore[no-untyped-def]
            ev = self._finnhub_ws_open_event
            if ev is not None:
                ev.set()

        def _on_close(ws, close_status_code, close_msg) -> None:  # type: ignore[no-untyped-def]
            with self._finnhub_ws_lock:
                self._finnhub_ws = None
                self._finnhub_ws_thread = None
                self._finnhub_ws_open_event = None
                self._finnhub_subscribed = set()
                self._finnhub_subscribe_at = {}
                self._finnhub_last_tick_at = {}
                self._finnhub_last_tick_log_at = {}
                self._finnhub_rest_last_fetch_at = {}
                self._finnhub_rest_last_log_at = {}
                self._finnhub_rest_last_err_log_at = {}

        def _on_error(ws, error) -> None:  # type: ignore[no-untyped-def]
            logger.warning("Finnhub WS erro: %s", str(error))

        def _on_message(ws, message) -> None:  # type: ignore[no-untyped-def]
            try:
                obj = json.loads(str(message))
            except Exception:
                return
            if not isinstance(obj, dict):
                return
            t = str(obj.get("type") or "").strip().lower()
            if t == "ping":
                return
            if t == "error":
                msg = obj.get("message") or obj.get("code") or obj
                logger.warning("Finnhub WS erro: %s", str(msg))
                return
            if t != "trade":
                return
            data = obj.get("data")
            if not isinstance(data, list) or not data:
                return
            nowp = time.monotonic()
            for item in data:
                if not isinstance(item, dict):
                    continue
                try:
                    s = str(item.get("s") or "").strip()
                    p = float(item.get("p"))  # type: ignore[arg-type]
                except Exception:
                    continue
                if not s:
                    continue
                self._finnhub_prices[s] = p
                prevp = float(self._finnhub_last_tick_at.get(s, 0.0))
                self._finnhub_last_tick_at[s] = nowp
                last_log = float(self._finnhub_last_tick_log_at.get(s, 0.0))
                if nowp - last_log >= 0.2:
                    self._finnhub_last_tick_log_at[s] = nowp
                    dtp = (nowp - prevp) if prevp else 0.0
                    logger.info("Finnhub tick: symbol=%s price=%s dt=%.3fs", s, p, dtp)

        with self._finnhub_ws_lock:
            ws = self._finnhub_ws
            th = self._finnhub_ws_thread
            if ws is None or th is None or (not th.is_alive()):
                url = f"wss://ws.finnhub.io?token={api_key}"
                open_event = threading.Event()
                self._finnhub_ws_open_event = open_event
                ws = websocket.WebSocketApp(
                    url,
                    on_open=_on_open,
                    on_message=_on_message,
                    on_error=_on_error,
                    on_close=_on_close,
                )
                self._finnhub_ws = ws

                def _run() -> None:
                    try:
                        ws.run_forever(ping_interval=20, ping_timeout=10)
                    finally:
                        _on_close(ws, None, None)

                th = threading.Thread(target=_run, daemon=True, name="finnhub-ws")
                self._finnhub_ws_thread = th
                th.start()

        ev = self._finnhub_ws_open_event
        if ev is not None:
            ev.wait(timeout=float(getattr(price_cfg, "timeout_seconds", 2.5) or 2.5))

        now = time.monotonic()
        ws_live = False
        with self._finnhub_ws_lock:
            ws2 = self._finnhub_ws
            if ws2 is not None:
                ws_live = True
                ws_backoff_until = float(self._api_backoff_until.get(f"finnhub_ws:{sym}", 0.0))
                if now >= ws_backoff_until and sym not in self._finnhub_subscribed:
                    try:
                        ws2.send(json.dumps({"type": "subscribe", "symbol": sym}))
                        self._finnhub_subscribed.add(sym)
                        self._finnhub_subscribe_at[sym] = now
                    except Exception:
                        return None

            cached = self._finnhub_prices.get(sym)
            if cached is not None:
                tick_at = float(self._finnhub_last_tick_at.get(sym, 0.0))
                tick_age = (now - tick_at) if tick_at > 0.0 else 9999.0
                if tick_age <= 6.0:
                    return cached

            sub_at = float(self._finnhub_subscribe_at.get(sym, 0.0))
            if sub_at > 0.0 and (now - sub_at) < 3.0:
                deadline_ws = time.monotonic() + 0.8
                while time.monotonic() < deadline_ws:
                    cached2 = self._finnhub_prices.get(sym)
                    if cached2 is not None:
                        return cached2
                    time.sleep(0.05)
                return None

            tick_at2 = float(self._finnhub_last_tick_at.get(sym, 0.0))
            tick_age2 = (now - tick_at2) if tick_at2 > 0.0 else None
            if ws_live:
                if sub_at > 0.0 and tick_age2 is None and (now - sub_at) >= 8.0:
                    wk = f"finnhub_ws_no_tick:{sym}"
                    last_warn = float(self._last_api_no_price_at.get(wk, 0.0))
                    if now - last_warn >= 10.0:
                        self._last_api_no_price_at[wk] = now
                        logger.warning("Finnhub WS sem tick: symbol=%s (pode não ter streaming no plano)", sym)

            if not bool(getattr(price_cfg, "finnhub_rest_fallback", True)):
                return None

            rest_backoff_key = f"finnhub_rest:{sym}"
            rest_backoff_until = float(self._api_backoff_until.get(rest_backoff_key, 0.0))
            if now < rest_backoff_until:
                return None

            last_rest_fetch = float(self._finnhub_rest_last_fetch_at.get(sym, 0.0))
            rest_min_interval = 1.0
            if ws_live and (tick_age2 is None or float(tick_age2) > 6.0):
                rest_min_interval = 15.0
            if now - last_rest_fetch < rest_min_interval:
                return None
            self._finnhub_rest_last_fetch_at[sym] = now

        try:
            import urllib.error
            import urllib.parse
            import urllib.request
        except Exception:
            return None

        url = "https://finnhub.io/api/v1/quote?symbol={s}&token={k}".format(
            s=urllib.parse.quote(sym, safe=""),
            k=urllib.parse.quote(api_key, safe=""),
        )

        try:
            req = urllib.request.Request(
                url,
                method="GET",
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json,text/plain,*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=float(price_cfg.timeout_seconds)) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                code = int(getattr(e, "code", 0) or 0)
            except Exception:
                code = 0
            if code == 429:
                now2 = time.monotonic()
                self._api_backoff_until[rest_backoff_key] = now2 + 30.0
                logger.warning("Finnhub rate limit (429) em %s, aguardando 30s", sym)
            return None
        except Exception:
            return None

        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            return None
        if isinstance(obj, dict):
            if str(obj.get("error") or "").strip():
                last_el = float(self._finnhub_rest_last_err_log_at.get(sym, 0.0))
                if now - last_el >= 30.0:
                    self._finnhub_rest_last_err_log_at[sym] = now
                    logger.warning("Finnhub REST erro: symbol=%s msg=%s", sym, str(obj.get("error")))
                self._api_backoff_until[rest_backoff_key] = now + 15.0
                return None
            if "c" in obj:
                try:
                    p2 = float(obj["c"])  # type: ignore[arg-type]
                except Exception:
                    return None
                if abs(float(p2)) <= 0.0:
                    wk = f"finnhub_rest_zero:{sym}"
                    last_warn = float(self._last_api_no_price_at.get(wk, 0.0))
                    if now - last_warn >= 10.0:
                        self._last_api_no_price_at[wk] = now
                        logger.warning(
                            "Finnhub REST retornou 0.0: symbol=%s (símbolo inválido ou sem suporte; ex FX: OANDA:EUR_USD)",
                            sym,
                        )
                    return None
                self._finnhub_prices[sym] = p2
                self._finnhub_last_tick_at[sym] = now
                last_rl = float(self._finnhub_rest_last_log_at.get(sym, 0.0))
                if now - last_rl >= 5.0:
                    self._finnhub_rest_last_log_at[sym] = now
                    logger.info("Finnhub REST price: symbol=%s price=%s", sym, p2)
                return p2
        return None

    def _json_path_get(self, obj: object, path: str) -> object | None:
        p = str(path or "").strip()
        if not p:
            return None
        cur: object = obj
        for part in p.split("."):
            key = part.strip()
            if not key:
                return None
            if isinstance(cur, dict):
                cur = cur.get(key)
                continue
            if isinstance(cur, list):
                try:
                    idx = int(key)
                except Exception:
                    return None
                if idx < 0 or idx >= len(cur):
                    return None
                cur = cur[idx]
                continue
            return None
        return cur

    def _trigger_match(
        self,
        prev_price: float | None,
        price: float,
        condition: str,
        target: float,
        touch_tolerance: float,
    ) -> bool:
        c = str(condition or "").strip().lower()
        tol = abs(float(touch_tolerance))
        if c in {"touch", "cross", "hit"}:
            p = float(price)
            t = float(target)
            b = p - t
            if prev_price is None:
                return False

            a = float(prev_price) - t

            if (a < -tol and b > tol) or (a > tol and b < -tol):
                return True

            if abs(b) <= tol:
                if a < -tol:
                    return p >= t
                if a > tol:
                    return p <= t
                return True

            return False
        if c in {"gte", ">=", "above", "up"}:
            return float(price) >= float(target)
        if c in {"lte", "<=", "below", "down"}:
            return float(price) <= float(target)
        if c in {"eq", "=="}:
            return abs(float(price) - float(target)) <= tol
        return False

    def _tick(self, support_y: int | None, resistance_y: int | None, price_y: int | None) -> None:
        if price_y is None:
            logger.debug("Sem preço detectado (price_y=None). Ajuste price_hsv_* ou ROI.")
            return
        logger.debug("Detect: price_y=%s support_y=%s resistance_y=%s", price_y, support_y, resistance_y)

        min_update_dist = max(0, int(self._gui.line_update_min_distance_px))
        if support_y is not None:
            if self._last_support_y is None or abs(int(price_y) - int(support_y)) >= min_update_dist:
                self._last_support_y = int(support_y)
        if resistance_y is not None:
            if self._last_resistance_y is None or abs(int(price_y) - int(resistance_y)) >= min_update_dist:
                self._last_resistance_y = int(resistance_y)

        now = time.monotonic()
        if self._prev_price_y is None:
            self._prev_price_y = price_y
            return

        action = _decide_action(
            self._prev_price_y,
            price_y,
            self._last_support_y,
            self._last_resistance_y,
            tolerance_px=int(self._gui.cross_tolerance_px),
            require_entry=bool(self._gui.touch_requires_entry),
        )
        self._prev_price_y = price_y
        if action is None:
            return

        direction, reason = action

        if self._gui.alerts_enabled and self._gui.alerts_trade_only_when_alerted:
            if now > float(self._alert_trade_until):
                return

        if self._gui.prevent_overlapping_trades and now < self._trade_lock_until:
            if str(direction) == "call":
                ly = self._last_support_y
                if ly is None:
                    return
                level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                if self._fired_support_y is not None and abs(int(ly) - int(self._fired_support_y)) <= level_lock_dist:
                    return
                self._fired_support_y = int(ly)
            else:
                ly = self._last_resistance_y
                if ly is None:
                    return
                level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
                if self._fired_resistance_y is not None and abs(int(ly) - int(self._fired_resistance_y)) <= level_lock_dist:
                    return
                self._fired_resistance_y = int(ly)
            logger.info("Sinal: %s (%s) IGNORADO (operação em andamento)", str(direction), str(reason))
            return

        if now - self._last_trade_at < float(self._gui.cooldown_seconds):
            return

        level_lock_dist = max(2, int(getattr(self._gui, "line_update_min_distance_px", 12) or 12))
        if str(direction) == "call":
            ly = self._last_support_y
            if ly is not None and self._fired_support_y is not None and abs(int(ly) - int(self._fired_support_y)) <= level_lock_dist:
                return
            if ly is not None:
                self._fired_support_y = int(ly)
        else:
            ly = self._last_resistance_y
            if ly is not None and self._fired_resistance_y is not None and abs(int(ly) - int(self._fired_resistance_y)) <= level_lock_dist:
                return
            if ly is not None:
                self._fired_resistance_y = int(ly)
        support_delta = None if self._last_support_y is None else int(price_y - self._last_support_y)
        resistance_delta = None if self._last_resistance_y is None else int(price_y - self._last_resistance_y)
        logger.info(
            "Diagnóstico: price_y=%s support_y=%s (delta=%s) resistance_y=%s (delta=%s) tol=%s min_update_dist=%s",
            price_y,
            self._last_support_y,
            support_delta,
            self._last_resistance_y,
            resistance_delta,
            int(self._gui.cross_tolerance_px),
            min_update_dist,
        )
        logger.info("Sinal: %s (%s)", direction, reason)
        if self._dry_run:
            logger.info("DRY RUN: sinal gerado, nenhum clique será executado")
            self._last_trade_at = now
            return

        try:
            self._execute_trade(direction)
        except Exception:
            logger.exception("Falha ao executar trade direction=%s", direction)
            raise
        self._last_trade_at = now
        if self._gui.alerts_enabled and self._gui.alerts_trade_only_when_alerted:
            self._alert_trade_until = 0.0
        if self._gui.prevent_overlapping_trades:
            self._trade_lock_until = now + float(self._gui.expiry_seconds)

    def _resolve_trade_stake_value(self, stake_override: float | None = None) -> tuple[float, bool, str]:
        gui = self._gui
        stake_value = float(gui.stake_value)
        strat_enabled = False
        strat_desc = ""
        try:
            from .config import load_config
            current_cfg = load_config()
            strat_state = current_cfg.strategy_state
            if strat_state.enabled:
                strat_enabled = True
                stake_value = float(strat_state.current_stake)
                strat_desc = strat_state.next_step_description
                logger.info("ESTRATÉGIA ATIVA: Valor=$ %.2f (%s)", stake_value, strat_desc)
        except Exception as e:
            logger.error("Erro ao ler estado da estratégia para trade: %s", e)

        if stake_override is not None:
            try:
                stake_value = float(stake_override)
                strat_enabled = False
                strat_desc = ""
            except Exception:
                pass

        return float(stake_value), bool(strat_enabled), str(strat_desc)

    def _prepare_trade_value_only(self, stake_override: float | None = None) -> float:
        gui = self._gui
        stake_value, strat_enabled, strat_desc = self._resolve_trade_stake_value(stake_override=stake_override)

        logger.info(
            "Preparando trade: somente valor=$ %.2f",
            stake_value,
        )
        panel = self._panel_cfg()
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit(
                "trade_step",
                {
                    "step": "set_stake_only",
                    "stake": float(stake_value),
                    "strat_enabled": strat_enabled,
                    "strat_desc": strat_desc
                },
            )

        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()

        invest_click = gui.invest_click
        if win is not None and self._rel_invest_click is not None:
            dx, dy = self._rel_invest_click
            invest_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        if invest_click is not None:
            logger.info("Definindo valor: $ %.2f", stake_value)
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "set_stake", "stake": float(stake_value)})

            _click(invest_click)
            time.sleep(0.15)

            send_ctrl_a()
            time.sleep(0.05)
            for _ in range(18):
                send_backspace()
                time.sleep(0.01)
            send_ctrl_a()
            time.sleep(0.05)
            send_backspace()
            time.sleep(0.05)

            stake_text = f"{stake_value:.2f}"
            type_text(stake_text)
            time.sleep(0.15)

            send_enter()
            time.sleep(0.1)
        else:
            logger.warning("Valor não definido: gui.invest_click não configurado")

        return float(stake_value)

    def _click_options_plus_only(self) -> None:
        gui = self._gui
        panel = self._panel_cfg()

        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()

        options_plus_click = getattr(gui, "options_plus_click", None)
        if win is not None and self._rel_options_plus_click is not None:
            dx, dy = self._rel_options_plus_click
            options_plus_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        if options_plus_click is not None:
            logger.info("Clicando botão + (Opções)")
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "click_plus_options"})
            activate_window(self._iq_window_title())
            time.sleep(0.1)
            _click(options_plus_click)
            time.sleep(2.55)
        elif getattr(gui, "expiry_click", None) is not None:
            time.sleep(2.55)

    def _prepare_trade_current_asset_only(self, stake_override: float | None = None) -> float:
        gui = self._gui
        stake_value, strat_enabled, strat_desc = self._resolve_trade_stake_value(stake_override=stake_override)

        logger.info(
            "Preparando trade no ativo atual: valor=$ %.2f expiração=%ss",
            stake_value,
            int(gui.expiry_seconds),
        )
        panel = self._panel_cfg()
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit(
                "trade_step",
                {
                    "step": "prepare_trade_current_asset",
                    "stake": float(stake_value),
                    "expiry_seconds": float(gui.expiry_seconds),
                    "strat_enabled": strat_enabled,
                    "strat_desc": strat_desc,
                },
            )

        stake_value = float(self._prepare_trade_value_only(stake_override=stake_override))
        self._apply_trade_expiry()
        self._click_options_plus_only()
        return float(stake_value)

    def _prepare_trade(self, stake_override: float | None = None) -> float:
        gui = self._gui
        stake_value, strat_enabled, strat_desc = self._resolve_trade_stake_value(stake_override=stake_override)

        logger.info(
            "Preparando trade: valor=$ %.2f expiração=%ss",
            stake_value,
            int(gui.expiry_seconds),
        )
        panel = self._panel_cfg()
        if panel is not None and self._panel_send_verbose_events():
            self._panel_emit(
                "trade_step",
                {
                    "step": "prepare_trade",
                    "stake": float(stake_value),
                    "expiry_seconds": float(gui.expiry_seconds),
                    "strat_enabled": strat_enabled,
                    "strat_desc": strat_desc
                },
            )

        stake_value = float(self._prepare_trade_value_only(stake_override=stake_override))
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        options_plus_click = getattr(gui, "options_plus_click", None)
        if win is not None and self._rel_options_plus_click is not None:
            dx, dy = self._rel_options_plus_click
            options_plus_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))
        self._apply_trade_expiry()

        if options_plus_click is not None or getattr(gui, "expiry_click", None) is not None:
            self._click_options_plus_only()

        return float(stake_value)

    def _iq_asset_mode(self, gui: GuiConfig | None = None) -> str:
        gui_obj = gui or self._gui
        mode = str(getattr(gui_obj, "iq_asset_mode", "digital") or "digital").strip().lower()
        return "binary" if mode in {"binary", "binaria"} else "digital"

    def _selected_expiry_menu_roi(self, gui: GuiConfig | None = None) -> Rect | None:
        rois = self._selected_expiry_menu_rois(gui)
        return rois[0] if rois else None

    def _selected_expiry_menu_rois(
        self, gui: GuiConfig | None = None, binary_mode: str = "auto"
    ) -> list[Rect]:
        gui_obj = gui or self._gui
        if self._iq_asset_mode(gui_obj) == "binary":
            large_roi = getattr(gui_obj, "expiry_menu_roi_binary", None)
            small_roi = getattr(gui_obj, "expiry_menu_roi_binary_small", None)
            if binary_mode == "small_only":
                return [small_roi] if small_roi is not None else []
            if binary_mode == "large_only":
                return [large_roi] if large_roi is not None else []
            out: list[Rect] = []
            if large_roi is not None:
                out.append(large_roi)
            if small_roi is not None:
                out.append(small_roi)
            return out
        roi = getattr(gui_obj, "expiry_menu_roi", None)
        return [roi] if roi is not None else []

    def _expected_binary_expiry_datetime(
        self, expiry_seconds: int | None = None, now: datetime.datetime | None = None
    ) -> datetime.datetime | None:
        try:
            seconds = int(expiry_seconds or getattr(self._gui, "expiry_seconds", 0) or 0)
        except Exception:
            seconds = 0
        if seconds <= 0:
            return None
        current = now or datetime.datetime.now()
        interval = max(60, int(seconds))
        midnight = current.replace(hour=0, minute=0, second=0, microsecond=0)
        secs_from_midnight = int((current - midnight).total_seconds())
        rounded = ((secs_from_midnight + interval - 1) // interval) * interval
        return midnight + datetime.timedelta(seconds=rounded)

    def _expected_binary_expiry_time(
        self, expiry_seconds: int | None = None, now: datetime.datetime | None = None
    ) -> str | None:
        finish_dt = self._expected_binary_expiry_datetime(expiry_seconds=expiry_seconds, now=now)
        if finish_dt is None:
            return None
        return finish_dt.strftime("%H:%M")

    def _binary_min_remaining_seconds(self) -> int:
        # Evita pegar um vencimento "em cima da hora" com poucos segundos restantes.
        return 60

    def _binary_max_remaining_seconds(self, expiry_seconds: int | None = None) -> int:
        try:
            seconds = int(expiry_seconds or getattr(self._gui, "expiry_seconds", 0) or 0)
        except Exception:
            seconds = 0
        if seconds <= 0:
            return 0
        # Para um sinal M5, por exemplo, permite no máximo 6 minutos de duração.
        return seconds + 60

    def _apply_trade_expiry(self) -> None:
        gui = self._gui
        panel = self._panel_cfg()

        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()

        expiry_click = gui.expiry_click
        if win is not None and self._rel_expiry_click is not None:
            dx, dy = self._rel_expiry_click
            expiry_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        if expiry_click is not None:
            use_ocr_expiry = (
                self._iq_asset_mode(gui) == "binary"
                or bool(getattr(gui, "expiry_auto_select", False))
                or bool(self._selected_expiry_menu_rois(gui))
            )
            if use_ocr_expiry:
                logger.info("Definindo expiração (auto): %ss", int(gui.expiry_seconds))
                if panel is not None and self._panel_send_verbose_events():
                    self._panel_emit("trade_step", {"step": "set_expiry_auto", "expiry_seconds": float(gui.expiry_seconds)})
                _click(expiry_click)
                time.sleep(0.85)
                pt_ocr = self._find_expiry_option_point(gui)
                if pt_ocr is not None:
                    logger.info("Selecionando expiração por OCR: %s", gui.expiry_label)
                    _click(pt_ocr)
                else:
                    desired = int(gui.expiry_seconds)
                    logger.warning(
                        "OCR não encontrou a expiração '%s' nos ROIs configurados; trade cancelado",
                        gui.expiry_label,
                    )
                    if panel is not None and self._panel_send_verbose_events():
                        self._panel_emit(
                            "trade_step",
                            {
                                "step": "set_expiry_failed",
                                "expiry_seconds": float(gui.expiry_seconds),
                                "expiry_label": str(gui.expiry_label),
                                "reason": "ocr_not_found_in_configured_rois",
                            },
                        )
                    try:
                        _click(expiry_click)
                    except Exception:
                        pass
                    try:
                        send_escape()
                        time.sleep(0.10)
                    except Exception:
                        pass
                    if desired == 60:
                        raise RuntimeError("expiry_option_unavailable:m1")
                    raise RuntimeError(f"expiry_option_unavailable:{desired}")

                time.sleep(0.5)
            else:
                logger.info("Definindo expiração: %ss", int(gui.expiry_seconds))
                if panel is not None and self._panel_send_verbose_events():
                    self._panel_emit("trade_step", {"step": "set_expiry", "expiry_seconds": float(gui.expiry_seconds)})
                option = gui.expiry_options.get(int(gui.expiry_seconds))
                if win is not None and self._rel_expiry_options is not None and int(gui.expiry_seconds) in self._rel_expiry_options:
                    odx, ody = self._rel_expiry_options[int(gui.expiry_seconds)]
                    option = Point(x=int(win.left) + int(odx), y=int(win.top) + int(ody))
                if option is not None:
                    _click(expiry_click)
                    time.sleep(0.2)
                    _click(option)
                    time.sleep(0.2)
        else:
            logger.warning("Expiração não definida: gui.expiry_click não configurado")

        try:
            send_escape()
            time.sleep(0.10)
        except Exception:
            pass
        if expiry_click is not None:
            time.sleep(0.10)

    def _click_trade_direction(self, direction: str, stake_value: float | None = None) -> None:
        gui = self._gui
        direction_norm = str(direction or "").strip().lower()
        panel = self._panel_cfg()
        if panel is not None and self._panel_send_verbose_events():
            payload = {
                "step": "execute_trade",
                "direction": direction_norm,
                "expiry_seconds": float(gui.expiry_seconds),
            }
            if stake_value is not None:
                payload["stake"] = float(stake_value)
            self._panel_emit("trade_step", payload)

        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()

        call_click = gui.call_click
        if win is not None and self._rel_call_click is not None:
            dx, dy = self._rel_call_click
            call_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        put_click = gui.put_click
        if win is not None and self._rel_put_click is not None:
            dx, dy = self._rel_put_click
            put_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        if direction_norm == "call":
            if call_click is None:
                raise RuntimeError("gui.call_click não configurado")
            logger.info("Clicando HIGHER (CALL)")
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "click_call"})
            
            # Garante que a janela está ativa e visível antes do clique final
            activate_window(self._iq_window_title())
            time.sleep(0.1)
            
            _click(call_click)
        else:
            if put_click is None:
                raise RuntimeError("gui.put_click não configurado")
            logger.info("Clicando LOWER (PUT)")
            if panel is not None and self._panel_send_verbose_events():
                self._panel_emit("trade_step", {"step": "click_put"})
            
            # Garante que a janela está ativa e visível antes do clique final
            activate_window(self._iq_window_title())
            time.sleep(0.1)
                
            _click(put_click)

        # --- NOVO: Reiniciar IQ Option após o trade se configurado ---
        if bool(getattr(gui, "restart_after_trade", False)):
            logger.info("Estratégia: Reiniciando IQ Option após execução do trade...")
            time.sleep(1.0) # Pequena pausa para o clique ser processado pela plataforma
            self.restart_iq_option()
            logger.info("Aguardando 10 segundos para estabilização pós-reinicio...")
            time.sleep(10.0)
            logger.info("Monitoramento retomado.")

    def _execute_trade(self, direction: str, stake_override: float | None = None) -> float:
        stake_value = float(self._prepare_trade(stake_override=stake_override))
        self._click_trade_direction(direction, stake_value=stake_value)

        return float(stake_value)

    def _try_open_alert_asset(self) -> bool:
        now = time.monotonic()
        if now - float(self._last_alert_click_at) < float(self._gui.alerts_click_cooldown_seconds):
            return False

        anchor = self._find_alert_anchor_point()
        if anchor is None:
            return False

        if self._last_alert_card_rect is not None:
            r = self._last_alert_card_rect
            dx = int(max(18, min(int(r.width) - 18, int(round(float(r.width) * 0.35)))))
            dy = int(max(12, min(int(r.height) - 12, int(round(float(r.height) * 0.55)))))
            open_pt = Point(x=int(r.left) + int(dx), y=int(r.top) + int(dy))
        else:
            open_pt = Point(
                x=int(anchor.x) + int(self._gui.alerts_open_offset_x),
                y=int(anchor.y) + int(self._gui.alerts_open_offset_y),
            )
        close_pt = Point(
            x=int(anchor.x) + int(self._gui.alerts_close_offset_x),
            y=int(anchor.y) + int(self._gui.alerts_close_offset_y),
        )

        trade_running = bool(self._gui.prevent_overlapping_trades) and now < float(self._trade_lock_until)
        pt = open_pt
        logger.info("Alerta detectado: anchor=%s open=%s close=%s chosen=%s", anchor, open_pt, close_pt, pt)
        if self._dry_run:
            self._last_alert_click_at = now
            self._last_alert_open_pt = pt
            self._last_alert_open_pt_at = now
            self._alert_trade_until = max(float(self._alert_trade_until), now + float(self._gui.alerts_trade_window_seconds))
            self._prev_price_y = None
            self._last_support_y = None
            self._last_resistance_y = None
            logger.info("DRY RUN: alerta detectado, nenhum clique será executado")
            return True

        if self._last_alert_open_pt is not None:
            dx = int(pt.x) - int(self._last_alert_open_pt.x)
            dy = int(pt.y) - int(self._last_alert_open_pt.y)
            if (dx * dx + dy * dy) <= (10 * 10) and (now - float(self._last_alert_open_pt_at)) < 8.0:
                self._last_alert_click_at = now
                return False

        _click(pt)
        self._last_alert_click_at = now
        self._last_alert_open_pt = pt
        self._last_alert_open_pt_at = now
        self._alert_trade_until = max(float(self._alert_trade_until), now + float(self._gui.alerts_trade_window_seconds))
        self._prev_price_y = None
        self._last_support_y = None
        self._last_resistance_y = None
        time.sleep(max(0.0, float(self._gui.alerts_after_click_sleep_seconds)))
        return True

    def _find_alert_anchor_point(self) -> Point | None:
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception:
            return None
        try:
            import pytesseract  # type: ignore[import-not-found]
        except Exception:
            pytesseract = None
        if pytesseract is not None:
            try:
                pytesseract.pytesseract.tesseract_cmd = str(self._gui.tesseract_cmd)
            except Exception:
                pass

        self._last_alert_card_rect = None
        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None:
            bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, left, top = ui_capturer.grab_bgr_with_origin()
        h, w = bgr.shape[:2]
        if h <= 0 or w <= 0:
            return None

        def _anchor_from_bottom_toast_rects() -> Point | None:
            try:
                gray_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            hh_full, ww_full = gray_full.shape[:2]
            if ww_full <= 0 or hh_full <= 0:
                return None

            rx0 = max(0, min(int(ww_full), 36))
            rx1 = min(int(ww_full), max(int(rx0 + 1), min(780, int(ww_full * 0.55))))
            ry0 = max(0, min(int(hh_full), int(hh_full * 0.58)))
            ry1 = min(int(hh_full), max(int(ry0 + 1), int(hh_full * 0.998)))
            if rx1 <= rx0 or ry1 <= ry0:
                return None

            crop = gray_full[int(ry0) : int(ry1), int(rx0) : int(rx1)]
            if crop.size <= 0:
                return None

            try:
                thr = float(np.percentile(crop, 26))
                thr = float(max(45.0, min(120.0, thr)))
                _, dark = cv2.threshold(crop, int(thr), 255, cv2.THRESH_BINARY_INV)
            except Exception:
                return None

            dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((9, 9), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                    cont_area = float(cv2.contourArea(c))
                except Exception:
                    continue

                if ww < 260 or hh < 64:
                    continue
                if ww > int(rx1 - rx0) or hh > 150:
                    continue

                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 2.2 or ar > 9.5:
                    continue

                rect_area = float(ww * hh)
                if rect_area <= 0.0:
                    continue
                fill = cont_area / rect_area
                if fill < 0.40:
                    continue

                roi = crop[int(y) : int(y + hh), int(x) : int(x + ww)]
                if roi.size <= 0:
                    continue

                mean_v = float(np.mean(roi))
                if mean_v > 150.0:
                    continue
                white_ratio = float(np.mean(roi > 185))
                if white_ratio < 0.002:
                    continue

                px0 = max(0, int(x + ww - 58))
                px1 = min(int(rx1 - rx0), int(x + ww - 10))
                py0 = max(0, int(y + 6))
                py1 = min(int(ry1 - ry0), int(y + 46))
                if px1 <= px0 or py1 <= py0:
                    continue
                patch = crop[int(py0) : int(py1), int(px0) : int(px1)]
                if patch.size <= 0:
                    continue
                try:
                    pedges = cv2.Canny(patch, 60, 180)
                except Exception:
                    continue
                s = min(int(pedges.shape[0]), int(pedges.shape[1]))
                if s < 10:
                    continue
                e = pedges[:s, :s]
                yy, xx = np.indices((s, s))
                d1 = np.abs(xx - yy) <= 1
                d2 = np.abs((xx + yy) - (s - 1)) <= 1
                diag1 = int(np.count_nonzero(e[d1]))
                diag2 = int(np.count_nonzero(e[d2]))
                total = int(np.count_nonzero(e))
                if diag1 < 2 or diag2 < 2 or total < 10:
                    continue
                diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                if diag_ratio < 0.26:
                    continue

                score = float(rect_area) * float(fill) * float(0.7 + min(0.35, white_ratio)) * float(0.6 + diag_ratio)
                candidates.append((int(y), int(x), int(ww), int(hh), float(score)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (-t[4], t[0]))
            y, x, ww, hh, _ = candidates[0]

            pad_x = max(16, min(28, int(hh * 0.28)))
            pad_y = max(14, min(26, int(hh * 0.28)))
            self._last_alert_card_rect = Rect(
                left=int(left) + int(rx0) + int(x),
                top=int(top) + int(ry0) + int(y),
                width=int(ww),
                height=int(hh),
            )
            close_x = int(left) + int(rx0) + int(x + ww - pad_x)
            close_y = int(top) + int(ry0) + int(y + pad_y)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
            return Point(x=int(anchor_x), y=int(anchor_y))

        def _anchor_from_bottom_toast_badges() -> Point | None:
            try:
                hsv_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            except Exception:
                return None

            rx0 = max(0, min(int(w), 52))
            rx1 = min(int(w), max(int(rx0 + 1), min(980, int(w * 0.70))))
            ry0 = max(0, min(int(h), int(h * 0.72)))
            ry1 = min(int(h), max(int(ry0 + 1), int(h * 0.999)))
            if rx1 <= rx0 or ry1 <= ry0:
                return None

            roi = hsv_full[int(ry0) : int(ry1), int(rx0) : int(rx1)]
            if roi.size <= 0:
                return None

            blue_lo = np.array([90, 55, 40], dtype=np.uint8)
            blue_hi = np.array([140, 255, 255], dtype=np.uint8)
            orange_lo = np.array([5, 80, 80], dtype=np.uint8)
            orange_hi = np.array([28, 255, 255], dtype=np.uint8)
            try:
                blue = cv2.inRange(roi, blue_lo, blue_hi)
                orange = cv2.inRange(roi, orange_lo, orange_hi)
            except Exception:
                return None

            blue = cv2.morphologyEx(blue, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            blue = cv2.morphologyEx(blue, cv2.MORPH_CLOSE, np.ones((5, 5), dtype=np.uint8), iterations=1)
            orange = cv2.morphologyEx(orange, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            orange = cv2.morphologyEx(orange, cv2.MORPH_CLOSE, np.ones((7, 7), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, float, int, int, int, int]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                    a = float(cv2.contourArea(c))
                except Exception:
                    continue
                if ww < 10 or hh < 10 or ww > 70 or hh > 70:
                    continue
                if a < 70.0 or a > 4500.0:
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 0.65 or ar > 1.75:
                    continue

                cx = int(x + (ww / 2.0))
                cy = int(y + (hh / 2.0))
                abs_x = int(rx0) + int(cx)
                abs_y = int(ry0) + int(cy)
                if abs_x < 70:
                    continue
                if abs_x > int(w * 0.35):
                    continue
                if abs_y < int(h * 0.76):
                    continue

                fill_blue = float(cv2.countNonZero(blue[int(y) : int(y + hh), int(x) : int(x + ww)])) / float(ww * hh)
                if fill_blue < 0.38:
                    continue

                ox0 = max(0, int(x + ww - 2))
                oy0 = max(0, int(y) - 8)
                ox1 = min(int(rx1 - rx0), int(x + ww + 86))
                oy1 = min(int(ry1 - ry0), int(y + hh + 8))
                if ox1 <= ox0 or oy1 <= oy0:
                    continue
                orange_patch = orange[int(oy0) : int(oy1), int(ox0) : int(ox1)]
                if orange_patch.size <= 0:
                    continue
                orange_count = int(cv2.countNonZero(orange_patch))
                orange_ratio = float(orange_count) / float(orange_patch.size) if orange_patch.size else 0.0
                if orange_count < 28 and orange_ratio < 0.006:
                    continue

                try:
                    ocnts = cv2.findContours(orange_patch, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    ocontours = ocnts[0] if len(ocnts) == 2 else ocnts[1]
                except Exception:
                    continue
                ok_orange = False
                for oc in ocontours:
                    try:
                        ox, oy, oww, ohh = cv2.boundingRect(oc)
                        oa = float(cv2.contourArea(oc))
                    except Exception:
                        continue
                    if oww < 10 or ohh < 8 or oww > 95 or ohh > 44:
                        continue
                    orect = float(oww * ohh)
                    if orect <= 0.0:
                        continue
                    ofill = oa / orect
                    if ofill < 0.30:
                        continue
                    ok_orange = True
                    break
                if not ok_orange:
                    continue

                score = float(a) * float(0.6 + min(0.12, orange_ratio))
                candidates.append((int(abs_y), float(score), int(abs_x), int(abs_y), int(ww), int(hh)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
            _, _, abs_x, abs_y, ww, hh = candidates[0]

            toast_left = int(max(0, min(int(w - 320), int(abs_x) - 34)))
            toast_top = int(max(0, min(int(h - 90), int(abs_y) - 56)))
            toast_w = int(min(int(w - toast_left), 560))
            toast_h = int(min(int(h - toast_top), 130))
            if toast_w < 300 or toast_h < 80:
                return None

            toast_patch = bgr[int(toast_top) : int(toast_top + toast_h), int(toast_left) : int(toast_left + toast_w)]
            if toast_patch.size <= 0:
                return None
            try:
                g = cv2.cvtColor(toast_patch, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None
            mean_v = float(np.mean(g))
            std_v = float(np.std(g))
            white_ratio = float(np.mean(g > 200))
            dark_ratio = float(np.mean(g < 120))
            if mean_v > 165.0:
                return None
            if std_v > 95.0:
                return None
            if white_ratio < 0.0015 or white_ratio > 0.30:
                return None
            if dark_ratio < 0.05:
                return None

            try:
                thr = float(np.percentile(g, 35))
                thr = float(max(60.0, min(140.0, thr)))
                _, dark = cv2.threshold(g, int(thr), 255, cv2.THRESH_BINARY_INV)
            except Exception:
                return None
            dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((9, 9), dtype=np.uint8), iterations=1)
            try:
                cnts = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None
            if not contours:
                return None
            best = None
            for c in contours:
                try:
                    x0, y0, ww0, hh0 = cv2.boundingRect(c)
                    a0 = float(cv2.contourArea(c))
                except Exception:
                    continue
                if ww0 < int(toast_w * 0.60) or hh0 < int(toast_h * 0.40):
                    continue
                rect0 = float(ww0 * hh0)
                if rect0 <= 0.0:
                    continue
                fill0 = a0 / rect0
                if fill0 < 0.42:
                    continue
                key = (rect0 * fill0, ww0)
                if best is None or key > best[0]:
                    best = (key, x0, y0, ww0, hh0)
            if best is None:
                return None
            _, bx, by, bww, bhh = best
            roi2 = g[int(by) : int(by + bhh), int(bx) : int(bx + bww)]
            if roi2.size <= 0:
                return None
            white_ratio2 = float(np.mean(roi2 > 190))
            if white_ratio2 < 0.0025:
                return None

            self._last_alert_card_rect = Rect(
                left=int(left) + int(toast_left),
                top=int(top) + int(toast_top),
                width=int(toast_w),
                height=int(toast_h),
            )

            close_x = int(left) + int(toast_left + toast_w - 24)
            close_y = int(top) + int(toast_top + 22)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
            return Point(x=int(anchor_x), y=int(anchor_y))

        def _anchor_from_toast_icon() -> Point | None:
            try:
                hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            except Exception:
                return None

            x0 = max(0, min(int(w), 42))
            x1 = max(x0 + 1, min(int(w), int(w * 0.42)))
            y0 = max(0, min(int(h), int(h * 0.18)))
            y1 = max(y0 + 1, min(int(h), int(h * 0.995)))

            roi = hsv[int(y0) : int(y1), int(x0) : int(x1)]
            if roi.size <= 0:
                return None

            lo = np.array(self._gui.alerts_icon_hsv_lower, dtype=np.uint8)
            hi = np.array(self._gui.alerts_icon_hsv_upper, dtype=np.uint8)
            try:
                mask = cv2.inRange(roi, lo, hi)
            except Exception:
                return None

            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                    a = float(cv2.contourArea(c))
                except Exception:
                    continue
                if a < float(self._gui.alerts_min_area_px):
                    continue
                if ww < 12 or hh < 12 or ww > 60 or hh > 60:
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 0.70 or ar > 1.45:
                    continue
                rect_area = float(ww * hh)
                if rect_area <= 0.0:
                    continue
                fill = a / rect_area
                if fill < 0.35:
                    continue

                score = float(a) * float(fill)
                candidates.append((int(x), int(y), int(ww), int(hh), float(score)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (t[1], -t[4]))
            x, y, ww, hh, _ = candidates[0]

            icon_cx = int(x + ww / 2)
            icon_cy = int(y + hh / 2)
            abs_icon_x = int(x0) + int(icon_cx)
            abs_icon_y = int(y0) + int(icon_cy)

            vx0 = int(x0) + int(x) + int(ww) + 8
            vy0 = int(abs_icon_y) - 45
            vx1 = int(vx0) + 360
            vy1 = int(vy0) + 90
            vx0 = max(0, min(int(w - 1), int(vx0)))
            vy0 = max(0, min(int(h - 1), int(vy0)))
            vx1 = max(vx0 + 1, min(int(w), int(vx1)))
            vy1 = max(vy0 + 1, min(int(h), int(vy1)))

            patch = bgr[int(vy0) : int(vy1), int(vx0) : int(vx1)]
            if patch.size <= 0:
                return None
            try:
                gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            mean_v = float(np.mean(gray))
            std_v = float(np.std(gray))
            white_ratio = float(np.mean(gray > 205))
            dark_ratio = float(np.mean(gray < 85))
            if mean_v > 135.0:
                return None
            if std_v > 75.0:
                return None
            if white_ratio < 0.003 or white_ratio > 0.28:
                return None
            if dark_ratio < 0.20:
                return None

            card_left_px = max(0, int(x0) + int(x) - 18)
            card_right_px = min(int(w), int(vx1) + 18)
            card_top_px = max(0, int(vy0) - 8)
            card_bot_px = min(int(h), int(vy1) + 8)
            card_w = int(card_right_px - card_left_px)
            card_h = int(card_bot_px - card_top_px)
            if card_w > 80 and card_h > 50:
                self._last_alert_card_rect = Rect(
                    left=int(left) + int(card_left_px),
                    top=int(top) + int(card_top_px),
                    width=int(card_w),
                    height=int(card_h),
                )

            return Point(x=int(left) + int(abs_icon_x), y=int(top) + int(abs_icon_y))

        def _norm(w: str) -> str:
            return "".join(ch for ch in w.lower() if ("a" <= ch <= "z"))

        def _has_price(w: str) -> bool:
            n = _norm(w)
            return n.startswith("pric") or n == "price"

        def _has_reached(w: str) -> bool:
            n = _norm(w)
            return "reach" in n or n.startswith("reac")

        def _try_data(img, psm: int):
            if pytesseract is None:
                return None
            try:
                return pytesseract.image_to_data(
                    img, output_type=pytesseract.Output.DICT, config=f"--psm {int(psm)} -l eng"
                )
            except Exception:
                return None

        def _scan_box(x0: int, y0: int, x1: int, y1: int) -> Point | None:
            if x1 <= x0 or y1 <= y0:
                return None
            if pytesseract is None:
                return None

            crop = bgr[y0:y1, x0:x1]
            try:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None
            gray = cv2.GaussianBlur(gray, (3, 3), 0)
            scale = 3.0

            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            inv = 255 - th
            adap = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5
            )
            adap_inv = 255 - adap

            candidates_imgs = [inv, th, adap_inv, adap]
            best = None

            for base in candidates_imgs:
                img = cv2.resize(base, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
                img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)
                for psm in (6, 11, 12):
                    data = _try_data(img, psm)
                    if not isinstance(data, dict):
                        continue

                    n = len(data.get("text", []))
                    words: list[tuple[int, int, int, int, bool, bool, float]] = []
                    for i in range(n):
                        wraw = str(data["text"][i]).strip()
                        if not wraw:
                            continue
                        is_price = _has_price(wraw)
                        is_reached = _has_reached(wraw)
                        if not (is_price or is_reached):
                            continue
                        try:
                            x = int(data["left"][i])
                            y = int(data["top"][i])
                            ww = int(data["width"][i])
                            hh = int(data["height"][i])
                        except Exception:
                            continue
                        try:
                            conf = float(data.get("conf", ["0"])[i])
                        except Exception:
                            conf = 0.0
                        words.append((x, y, x + ww, y + hh, is_price, is_reached, conf))

                    if not words:
                        continue

                    has_price_any = any(w[4] for w in words)
                    has_reached_any = any(w[5] for w in words)
                    if not (has_price_any and has_reached_any):
                        continue

                    img_h = int(img.shape[0]) if hasattr(img, "shape") else 0
                    y_tol = max(10, int(img_h * 0.04))

                    best_pair = None
                    for (x0a, y0a, x1a, y1a, pa, ra, ca) in words:
                        if not pa:
                            continue
                        yca = int((y0a + y1a) / 2)
                        xa = int((x0a + x1a) / 2)
                        for (x0b, y0b, x1b, y1b, pb, rb, cb) in words:
                            if not rb:
                                continue
                            ycb = int((y0b + y1b) / 2)
                            if abs(yca - ycb) > y_tol:
                                continue
                            xb = int((x0b + x1b) / 2)
                            dx = abs(xa - xb)
                            dy = abs(yca - ycb)
                            score = (min(y0a, y0b), dy, dx, -(ca + cb))
                            if best_pair is None or score < best_pair[0]:
                                best_pair = (score, x0a, y0a, x1a, y1a, x0b, y0b, x1b, y1b, ca + cb)

                    if best_pair is None:
                        continue

                    _, x0a, y0a, x1a, y1a, x0b, y0b, x1b, y1b, conf_sum = best_pair
                    bx0 = min(int(x0a), int(x0b))
                    by0 = min(int(y0a), int(y0b))
                    bx1 = max(int(x1a), int(x1b))
                    by1 = max(int(y1a), int(y1b))
                    best_item = (int(by0), -float(conf_sum), int(bx0), int(by0), int(bx1), int(by1))
                    if best is None or best_item < best:
                        best = best_item

            if best is None:
                return None

            _, _, bx0, by0, bx1, by1 = best
            cx = int(((bx0 + bx1) / 2.0) / scale)
            cy = int(((by0 + by1) / 2.0) / scale)
            return Point(x=int(left) + int(x0) + int(cx), y=int(top) + int(y0) + int(cy))

        def _anchor_from_icon_and_text(rx0: int, ry0: int, rx1: int, ry1: int) -> Point | None:
            if rx1 <= rx0 or ry1 <= ry0:
                return None
            crop = bgr[ry0:ry1, rx0:rx1]
            try:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None
            try:
                hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            except Exception:
                return None

            cw = int(crop.shape[1])
            ch = int(crop.shape[0])
            if cw <= 0 or ch <= 0:
                return None

            try:
                l0, l1, l2 = self._gui.alerts_icon_hsv_lower
                u0, u1, u2 = self._gui.alerts_icon_hsv_upper
                lower = np.array([int(l0), int(l1), int(l2)], dtype=np.uint8)
                upper = np.array([int(u0), int(u1), int(u2)], dtype=np.uint8)
            except Exception:
                lower = np.array([5, 70, 80], dtype=np.uint8)
                upper = np.array([25, 255, 255], dtype=np.uint8)

            icon_mask = cv2.inRange(hsv, lower, upper)
            try:
                smin = 55
                vmin = 30
                red1 = cv2.inRange(
                    hsv,
                    np.array([0, smin, vmin], dtype=np.uint8),
                    np.array([12, 255, 255], dtype=np.uint8),
                )
                red2 = cv2.inRange(
                    hsv, np.array([170, smin, vmin], dtype=np.uint8), np.array([180, 255, 255], dtype=np.uint8)
                )
                orange = cv2.inRange(
                    hsv,
                    np.array([0, smin, vmin], dtype=np.uint8),
                    np.array([40, 255, 255], dtype=np.uint8),
                )
                icon_mask = cv2.bitwise_or(icon_mask, cv2.bitwise_or(orange, cv2.bitwise_or(red1, red2)))
            except Exception:
                pass
            icon_mask = cv2.morphologyEx(icon_mask, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            icon_mask = cv2.morphologyEx(icon_mask, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(icon_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int]] = []
            for c in contours:
                try:
                    cont_area = float(cv2.contourArea(c))
                except Exception:
                    continue
                if cont_area < 25.0 or cont_area > 2600.0:
                    continue
                try:
                    (fx, fy), fr = cv2.minEnclosingCircle(c)
                except Exception:
                    continue
                r = float(fr)
                if r < 3.5 or r > 22.0:
                    continue
                cx = int(fx)
                cy = int(fy)
                if cx < 0 or cy < 0 or cx >= cw or cy >= ch:
                    continue
                circle_area = float(3.141592653589793 * r * r)
                if circle_area <= 0.0:
                    continue
                fill = float(cont_area) / float(circle_area)
                if fill < 0.25:
                    continue

                x0p = max(0, int(cx) - int(r) - 2)
                x1p = min(cw, int(cx) + int(r) + 2)
                y0p = max(0, int(cy) - int(r) - 2)
                y1p = min(ch, int(cy) + int(r) + 2)
                patch = gray[y0p:y1p, x0p:x1p]
                if patch.size <= 0:
                    continue
                yy, xx = np.indices(patch.shape)
                ox = int(cx) - int(x0p)
                oy = int(cy) - int(y0p)
                inside = ((xx - ox) * (xx - ox) + (yy - oy) * (yy - oy)) <= int((r * 0.95) * (r * 0.95))
                bright_inside = float(np.mean((patch >= 190) & inside))
                if bright_inside < 0.002 or bright_inside > 0.35:
                    continue

                x0t = min(cw, max(0, int(cx) + int(r) + 6))
                x1t = min(cw, max(0, int(cx) + int(r) + 320))
                y0t = max(0, int(cy) - 25)
                y1t = min(ch, int(cy) + 55)
                if x1t <= x0t or y1t <= y0t:
                    continue
                text_area = gray[y0t:y1t, x0t:x1t]
                if text_area.size <= 0:
                    continue
                bright_text = float(np.mean(text_area >= 180))
                if bright_text < 0.006:
                    continue

                x0b = max(0, int(cx) - int(r) - 6)
                x1b = min(cw, int(cx) + int(r) + 340)
                y0b = max(0, int(cy) - 35)
                y1b = min(ch, int(cy) + 75)
                if x1b <= x0b or y1b <= y0b:
                    continue
                bg_area = gray[y0b:y1b, x0b:x1b]
                if bg_area.size <= 0:
                    continue
                bg_mean = float(np.mean(bg_area))
                if bg_mean < 15.0 or bg_mean > 155.0:
                    continue

                candidates.append((int(cy), int(cx), int(max(1.0, r))))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (t[0], t[1]))
            if len(candidates) < 3:
                return None
            for cy, cx, r in candidates[2:]:
                y0s = max(0, int(cy) - 30)
                y1s = min(ch, int(cy) + 30)
                x0s = min(cw, max(0, int(cx) + int(r) + 140))
                x1s = min(cw, max(0, int(cx) + int(r) + 460))
                if int(x1s - x0s) < 60:
                    x0s = max(0, int(cw * 0.55))
                    x1s = cw
                if x1s <= x0s or y1s <= y0s:
                    continue
                strip = gray[y0s:y1s, x0s:x1s]
                if strip.size <= 0:
                    continue
                try:
                    _, sth = cv2.threshold(strip, 120, 255, cv2.THRESH_BINARY)
                except Exception:
                    continue
                sth = cv2.morphologyEx(sth, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
                try:
                    cnts = cv2.findContours(sth, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    sc = cnts[0] if len(cnts) == 2 else cnts[1]
                except Exception:
                    continue
                strip_w = int(strip.shape[1])
                best_x: tuple[int, int] | None = None
                for c in sc:
                    try:
                        x, y, ww, hh = cv2.boundingRect(c)
                    except Exception:
                        continue
                    if ww < 8 or hh < 8 or ww > 26 or hh > 26:
                        continue
                    if int(x + ww) < int(strip_w - 35):
                        continue
                    ar = float(ww) / float(hh) if hh else 0.0
                    if ar < 0.6 or ar > 1.7:
                        continue
                    if int(x) < int(strip.shape[1] * 0.55):
                        continue
                    px0 = max(0, int(x) - 2)
                    px1 = min(int(strip.shape[1]), int(x + ww + 2))
                    py0 = max(0, int(y) - 2)
                    py1 = min(int(strip.shape[0]), int(y + hh + 2))
                    p = strip[py0:py1, px0:px1]
                    if p.size <= 0:
                        continue
                    try:
                        edges = cv2.Canny(p, 60, 180)
                    except Exception:
                        continue
                    s = min(int(edges.shape[0]), int(edges.shape[1]))
                    if s < 10:
                        continue
                    e = edges[:s, :s]
                    yy, xx = np.indices((s, s))
                    d1 = np.abs(xx - yy) <= 1
                    d2 = np.abs((xx + yy) - (s - 1)) <= 1
                    diag1 = int(np.count_nonzero(e[d1]))
                    diag2 = int(np.count_nonzero(e[d2]))
                    total = int(np.count_nonzero(e))
                    if diag1 < 3 or diag2 < 3 or total < 10:
                        continue
                    diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                    if diag_ratio < 0.35:
                        continue
                    cx2 = int(x + (ww / 2.0))
                    cy2 = int(y + (hh / 2.0))
                    cand = (int(cx2), int(cy2))
                    if best_x is None or cand[0] > best_x[0]:
                        best_x = cand

                if best_x is None:
                    continue

                close_cx = int(x0s) + int(best_x[0])
                close_cy = int(y0s) + int(best_x[1])
                close_x = int(left) + int(rx0) + int(close_cx)
                close_y = int(top) + int(ry0) + int(close_cy)
                anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
                anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
                return Point(x=int(anchor_x), y=int(anchor_y))

            return None

        def _anchor_from_close_x(rx0: int, ry0: int, rx1: int, ry1: int) -> Point | None:
            if rx1 <= rx0 or ry1 <= ry0:
                return None
            crop = bgr[ry0:ry1, rx0:rx1]
            try:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            cw = int(crop.shape[1])
            ch = int(crop.shape[0])
            if cw <= 0 or ch <= 0:
                return None

            try:
                edges = cv2.Canny(gray, 40, 140)
            except Exception:
                return None
            edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)
            try:
                cnts = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float, float, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                except Exception:
                    continue
                if ww < 9 or hh < 9 or ww > 52 or hh > 52:
                    continue
                if int(x) < int(cw * 0.55):
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 0.65 or ar > 1.6:
                    continue

                px0 = max(0, int(x) - 2)
                px1 = min(cw, int(x + ww + 2))
                py0 = max(0, int(y) - 2)
                py1 = min(ch, int(y + hh + 2))
                p = edges[py0:py1, px0:px1]
                if p.size <= 0:
                    continue
                s = min(int(p.shape[0]), int(p.shape[1]))
                if s < 10:
                    continue
                e = p[:s, :s]
                yy, xx = np.indices((s, s))
                d1 = np.abs(xx - yy) <= 1
                d2 = np.abs((xx + yy) - (s - 1)) <= 1
                diag1 = int(np.count_nonzero(e[d1]))
                diag2 = int(np.count_nonzero(e[d2]))
                total = int(np.count_nonzero(e))
                if diag1 < 3 or diag2 < 3 or total < 10:
                    continue
                diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                if diag_ratio < 0.30:
                    continue
                cx0 = max(0, int(x) - min(520, max(240, int(cw * 0.95))))
                cx1 = min(cw, int(x + ww + 22))
                cy0 = max(0, int(y) - 10)
                cy1 = min(ch, int(y + hh + 105))
                if cx1 <= cx0 or cy1 <= cy0:
                    continue
                card_roi = gray[cy0:cy1, cx0:cx1]
                if card_roi.size <= 0:
                    continue
                dark_ratio = float(np.mean(card_roi < 135))
                white_ratio = float(np.mean(card_roi > 185))
                if dark_ratio < 0.10:
                    continue
                if white_ratio < 0.0015:
                    continue

                candidates.append((int(y), int(x), int(ww), int(hh), float(diag_ratio), float(dark_ratio), float(white_ratio)))

            if not candidates:
                return None
            centers: list[tuple[int, int, int, int, float, float, float]] = []
            for y, x, ww, hh, diag_ratio, dark_ratio, white_ratio in candidates:
                cx = int(x + (ww / 2.0))
                cy = int(y + (hh / 2.0))
                centers.append((int(cy), int(cx), int(y), int(x), float(diag_ratio), float(dark_ratio), float(white_ratio)))
            centers.sort(key=lambda t: (t[1], t[0]))

            groups: list[list[tuple[int, int, int, int, float, float, float]]] = []
            for it in centers:
                if not groups:
                    groups.append([it])
                    continue
                if abs(int(it[1]) - int(groups[-1][-1][1])) <= 22:
                    groups[-1].append(it)
                else:
                    groups.append([it])

            best_group = None
            best_key = None
            for g in groups:
                if len(g) < 3:
                    continue
                ys = [int(t[0]) for t in g]
                if (max(ys) - min(ys)) < 60:
                    continue
                g_sorted = sorted(g, key=lambda t: t[0])
                key = (len(g_sorted), -int(g_sorted[0][0]))
                if best_key is None or key > best_key:
                    best_key = key
                    best_group = g_sorted

            pick = None
            if best_group is not None:
                pick = best_group[2]
            else:
                return None

            cy, cx, y, x, _, _, _ = pick
            close_x = int(left) + int(rx0) + int(cx)
            close_y = int(top) + int(ry0) + int(cy)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)

            cx_abs = int(rx0) + int(cx)
            cy_abs = int(ry0) + int(cy)
            card_left_px = max(0, int(cx_abs) - 520)
            card_right_px = min(int(w), int(cx_abs) + 30)
            card_top_px = max(0, int(cy_abs) - 34)
            card_bot_px = min(int(h), int(card_top_px) + 156)
            card_w = int(card_right_px - card_left_px)
            card_h = int(card_bot_px - card_top_px)
            if card_w >= 160 and card_h >= 70:
                self._last_alert_card_rect = Rect(
                    left=int(left) + int(card_left_px),
                    top=int(top) + int(card_top_px),
                    width=int(card_w),
                    height=int(card_h),
                )
            return Point(x=int(anchor_x), y=int(anchor_y))

        def _anchor_from_bottom_toast_close_x() -> Point | None:
            rx0 = 0
            rx1 = min(int(w), max(700, int(w * 0.62)))
            ry0 = max(0, min(int(h), int(h * 0.52)))
            ry1 = int(h)
            if rx1 <= rx0 or ry1 <= ry0:
                return None
            crop = bgr[int(ry0) : int(ry1), int(rx0) : int(rx1)]
            if crop.size <= 0:
                return None
            try:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            cw = int(gray.shape[1])
            ch = int(gray.shape[0])
            if cw <= 0 or ch <= 0:
                return None

            try:
                blur = cv2.GaussianBlur(gray, (3, 3), 0)
                edges = cv2.Canny(blur, 18, 85)
            except Exception:
                return None

            edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)
            try:
                cnts = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                except Exception:
                    continue
                if ww < 7 or hh < 7 or ww > 34 or hh > 34:
                    continue
                if int(x) < int(cw * 0.58):
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 0.55 or ar > 1.9:
                    continue

                px0 = max(0, int(x) - 2)
                px1 = min(cw, int(x + ww + 2))
                py0 = max(0, int(y) - 2)
                py1 = min(ch, int(y + hh + 2))
                p = edges[int(py0) : int(py1), int(px0) : int(px1)]
                if p.size <= 0:
                    continue
                s = min(int(p.shape[0]), int(p.shape[1]))
                if s < 9:
                    continue
                e = p[:s, :s]
                yy, xx = np.indices((s, s))
                d1 = np.abs(xx - yy) <= 1
                d2 = np.abs((xx + yy) - (s - 1)) <= 1
                diag1 = int(np.count_nonzero(e[d1]))
                diag2 = int(np.count_nonzero(e[d2]))
                total = int(np.count_nonzero(e))
                if diag1 < 2 or diag2 < 2 or total < 8:
                    continue
                diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                if diag_ratio < 0.22:
                    continue

                cx0 = max(0, int(x) - min(560, max(280, int(cw * 0.98))))
                cx1 = min(cw, int(x + ww + 26))
                cy0 = max(0, int(y) - 10)
                cy1 = min(ch, int(y + hh + 130))
                if cx1 <= cx0 or cy1 <= cy0:
                    continue
                card_roi = gray[int(cy0) : int(cy1), int(cx0) : int(cx1)]
                if card_roi.size <= 0:
                    continue
                dark_ratio = float(np.mean(card_roi < 155))
                white_ratio = float(np.mean(card_roi > 175))
                if dark_ratio < 0.08:
                    continue
                if white_ratio < 0.0009:
                    continue

                score = float(diag_ratio) * float(0.6 + dark_ratio + (6.0 * white_ratio))
                candidates.append((int(y), int(x), int(ww), int(hh), float(score)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (-t[0], -t[4], -t[1]))
            y, x, ww, hh, _ = candidates[0]
            close_cx = int(x + (ww / 2.0))
            close_cy = int(y + (hh / 2.0))
            close_x = int(left) + int(rx0) + int(close_cx)
            close_y = int(top) + int(ry0) + int(close_cy)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)

            cx_abs = int(close_x) - int(left)
            cy_abs = int(close_y) - int(top)
            card_left_px = max(0, int(cx_abs) - 520)
            card_right_px = min(int(w), int(cx_abs) + 30)
            card_top_px = max(0, int(cy_abs) - 34)
            card_bot_px = min(int(h), int(card_top_px) + 156)
            card_w = int(card_right_px - card_left_px)
            card_h = int(card_bot_px - card_top_px)
            if card_w >= 160 and card_h >= 70:
                self._last_alert_card_rect = Rect(
                    left=int(left) + int(card_left_px),
                    top=int(top) + int(card_top_px),
                    width=int(card_w),
                    height=int(card_h),
                )

            return Point(x=int(anchor_x), y=int(anchor_y))

        def _anchor_from_rect_box(rx0: int, ry0: int, rx1: int, ry1: int) -> Point | None:
            if rx1 <= rx0 or ry1 <= ry0:
                return None
            crop = bgr[ry0:ry1, rx0:rx1]
            try:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            cw = int(crop.shape[1])
            ch = int(crop.shape[0])
            if cw <= 0 or ch <= 0:
                return None

            try:
                blur = cv2.GaussianBlur(gray, (5, 5), 0)
                edges = cv2.Canny(blur, 25, 90)
            except Exception:
                return None
            edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), dtype=np.uint8), iterations=1)
            try:
                cnts = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                except Exception:
                    continue
                if ww < 160 or hh < 45:
                    continue
                if ww > int(cw * 0.98) or hh > int(ch * 0.40):
                    continue
                if int(x) > int(cw * 0.45):
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 2.2 or ar > 9.0:
                    continue
                try:
                    cont_area = float(cv2.contourArea(c))
                except Exception:
                    continue
                rect_area = float(ww * hh)
                if rect_area <= 0.0:
                    continue
                fill = cont_area / rect_area
                if fill < 0.30:
                    continue

                roi = gray[int(y) : int(y + hh), int(x) : int(x + ww)]
                if roi.size <= 0:
                    continue
                mean_v = float(np.mean(roi))
                if mean_v > 95.0:
                    continue

                score = float(rect_area) * float(fill)
                candidates.append((int(y), int(x), int(ww), int(hh), float(score)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (t[0], -t[4]))
            y, x, ww, hh, _ = candidates[0]

            pad_x = max(12, min(28, int(hh * 0.35)))
            pad_y = max(12, min(28, int(hh * 0.35)))
            close_x = int(left) + int(rx0) + int(x + ww - pad_x)
            close_y = int(top) + int(ry0) + int(y + pad_y)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
            return Point(x=int(anchor_x), y=int(anchor_y))

        def _anchor_from_left_card_rects() -> Point | None:
            try:
                gray_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            hh_full, ww_full = gray_full.shape[:2]
            if ww_full <= 0 or hh_full <= 0:
                return None

            x0 = 0
            x1 = min(int(ww_full), max(520, min(1100, int(ww_full * 0.45))))
            y0 = max(0, int(hh_full * 0.10))
            y1 = min(int(hh_full), int(hh_full * 0.985))
            if x1 <= x0 or y1 <= y0:
                return None

            crop = gray_full[int(y0) : int(y1), int(x0) : int(x1)]
            if crop.size <= 0:
                return None

            try:
                thr = float(np.percentile(crop, 30))
                thr = float(max(45.0, min(120.0, thr)))
                _, dark = cv2.threshold(crop, int(thr), 255, cv2.THRESH_BINARY_INV)
            except Exception:
                return None

            dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)
            dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((7, 7), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                except Exception:
                    continue
                if ww < 180 or hh < 55:
                    continue
                if ww > min(620, int(x1 * 0.95)) or hh > 230:
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 1.7 or ar > 7.5:
                    continue
                if int(x) > int(x1 * 0.42):
                    continue

                try:
                    cont_area = float(cv2.contourArea(c))
                except Exception:
                    continue
                rect_area = float(ww * hh)
                if rect_area <= 0.0:
                    continue
                fill = cont_area / rect_area
                if fill < 0.38:
                    continue

                roi = crop[int(y) : int(y + hh), int(x) : int(x + ww)]
                if roi.size <= 0:
                    continue
                mean_v = float(np.mean(roi))
                if mean_v > 145.0:
                    continue
                white_ratio = float(np.mean(roi > 170))
                if white_ratio < 0.0015 or white_ratio > 0.35:
                    continue

                px0 = max(0, int(x + ww - 54))
                px1 = min(int(x1 - x0), int(x + ww - 10))
                py0 = max(0, int(y + 6))
                py1 = min(int(y1 - y0), int(y + 44))
                if px1 <= px0 or py1 <= py0:
                    continue
                patch = crop[int(py0) : int(py1), int(px0) : int(px1)]
                if patch.size <= 0:
                    continue
                try:
                    pedges = cv2.Canny(patch, 40, 140)
                except Exception:
                    continue
                s = min(int(pedges.shape[0]), int(pedges.shape[1]))
                if s < 10:
                    continue
                e = pedges[:s, :s]
                yy, xx = np.indices((s, s))
                d1 = np.abs(xx - yy) <= 1
                d2 = np.abs((xx + yy) - (s - 1)) <= 1
                diag1 = int(np.count_nonzero(e[d1]))
                diag2 = int(np.count_nonzero(e[d2]))
                total = int(np.count_nonzero(e))
                if diag1 < 2 or diag2 < 2 or total < 8:
                    continue
                diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                if diag_ratio < 0.22:
                    continue

                score = float(rect_area) * float(fill) * float(white_ratio) * float(0.6 + diag_ratio)
                candidates.append((int(y), int(x), int(ww), int(hh), float(score)))

            if len(candidates) < 3:
                return None

            candidates.sort(key=lambda t: (t[0], -t[4]))
            y, x, ww, hh, _ = candidates[0]

            pad_x = 18
            pad_y = 18
            self._last_alert_card_rect = Rect(
                left=int(left) + int(x0) + int(x),
                top=int(top) + int(y0) + int(y),
                width=int(ww),
                height=int(hh),
            )
            close_x = int(left) + int(x0) + int(x + ww - pad_x)
            close_y = int(top) + int(y0) + int(y + pad_y)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
            return Point(x=int(anchor_x), y=int(anchor_y))

        anchor = _anchor_from_left_card_rects()
        if anchor is not None:
            return anchor

        def _anchor_from_dark_blocks() -> Point | None:
            try:
                gray_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            except Exception:
                return None

            hh_full, ww_full = gray_full.shape[:2]
            if ww_full <= 0 or hh_full <= 0:
                return None

            scale = 1.0
            if ww_full >= 2400 or hh_full >= 1400:
                scale = 0.5
            elif ww_full >= 1700 or hh_full >= 1000:
                scale = 0.7

            if scale != 1.0:
                try:
                    gray = cv2.resize(gray_full, None, fx=float(scale), fy=float(scale), interpolation=cv2.INTER_AREA)
                except Exception:
                    gray = gray_full
                    scale = 1.0
            else:
                gray = gray_full

            h2, w2 = gray.shape[:2]
            if w2 <= 0 or h2 <= 0:
                return None

            left_w = max(1, int(w2 * 0.52))
            left_gray = gray[:, :left_w]

            try:
                thr = float(np.percentile(left_gray, 28))
                thr = float(max(55.0, min(120.0, thr)))
                _, dark = cv2.threshold(left_gray, int(thr), 255, cv2.THRESH_BINARY_INV)
            except Exception:
                return None

            dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((11, 3), dtype=np.uint8), iterations=1)
            dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((3, 3), dtype=np.uint8), iterations=1)

            try:
                cnts = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                contours = cnts[0] if len(cnts) == 2 else cnts[1]
            except Exception:
                return None

            candidates: list[tuple[int, int, int, int, float]] = []
            for c in contours:
                try:
                    x, y, ww, hh = cv2.boundingRect(c)
                except Exception:
                    continue
                if int(y) > int(h2 * 0.72):
                    continue
                if ww < 140 or hh < 40:
                    continue
                if ww > int(left_w * 0.98) or hh > int(h2 * 0.22):
                    continue
                ar = float(ww) / float(hh) if hh else 0.0
                if ar < 2.0 or ar > 12.0:
                    continue

                roi_dark = dark[int(y) : int(y + hh), int(x) : int(x + ww)]
                if roi_dark.size <= 0:
                    continue
                dark_ratio = float(np.mean(roi_dark > 0))
                if dark_ratio < 0.45:
                    continue

                roi_gray = left_gray[int(y) : int(y + hh), int(x) : int(x + ww)]
                if roi_gray.size <= 0:
                    continue
                white_ratio = float(np.mean(roi_gray > 190))
                if white_ratio < 0.004 or white_ratio > 0.20:
                    continue

                px0 = max(0, int(x + ww - 58))
                px1 = min(int(left_w), int(x + ww - 10))
                py0 = max(0, int(y + 6))
                py1 = min(int(h2), int(y + 48))
                if px1 <= px0 or py1 <= py0:
                    continue
                patch = left_gray[int(py0) : int(py1), int(px0) : int(px1)]
                if patch.size <= 0:
                    continue
                try:
                    pedges = cv2.Canny(patch, 60, 180)
                except Exception:
                    continue
                s = min(int(pedges.shape[0]), int(pedges.shape[1]))
                if s < 10:
                    continue
                e = pedges[:s, :s]
                yy, xx = np.indices((s, s))
                d1 = np.abs(xx - yy) <= 1
                d2 = np.abs((xx + yy) - (s - 1)) <= 1
                diag1 = int(np.count_nonzero(e[d1]))
                diag2 = int(np.count_nonzero(e[d2]))
                total = int(np.count_nonzero(e))
                if diag1 < 3 or diag2 < 3 or total < 12:
                    continue
                diag_ratio = float(diag1 + diag2) / float(total) if total else 0.0
                if diag_ratio < 0.30:
                    continue

                score = float(ww * hh) * float(dark_ratio) * float(white_ratio)
                candidates.append((int(y), int(x), int(ww), int(hh), float(score)))

            if not candidates:
                return None

            candidates.sort(key=lambda t: (t[0], -t[4]))
            y2, x2, ww2, hh2, _ = candidates[0]

            inv = 1.0 / float(scale) if scale else 1.0
            x = int(round(float(x2) * inv))
            y = int(round(float(y2) * inv))
            ww = int(round(float(ww2) * inv))
            hh = int(round(float(hh2) * inv))

            pad_x = max(14, min(34, int(hh * 0.22)))
            pad_y = max(12, min(30, int(hh * 0.32)))
            self._last_alert_card_rect = Rect(left=int(left) + int(x), top=int(top) + int(y), width=int(ww), height=int(hh))
            close_x = int(left) + int(x + ww - pad_x)
            close_y = int(top) + int(y + pad_y)
            anchor_x = int(close_x) - int(self._gui.alerts_close_offset_x)
            anchor_y = int(close_y) - int(self._gui.alerts_close_offset_y)
            return Point(x=int(anchor_x), y=int(anchor_y))

        alerts_roi = self._gui.alerts_roi
        if win is not None and self._rel_alerts_roi is not None:
            dx, dy, ww, hh = self._rel_alerts_roi
            alerts_roi = Rect(left=int(win.left) + int(dx), top=int(win.top) + int(dy), width=int(ww), height=int(hh))

        if alerts_roi is not None:
            rx0 = max(0, int(alerts_roi.left) - int(left))
            ry0 = max(0, int(alerts_roi.top) - int(top))
            rx1 = min(w, rx0 + int(alerts_roi.width))
            ry1 = min(h, ry0 + int(alerts_roi.height))
            anchor = _anchor_from_icon_and_text(int(rx0), int(ry0), int(rx1), int(ry1))
            if anchor is None:
                anchor = _anchor_from_close_x(int(rx0), int(ry0), int(rx1), int(ry1))
            if anchor is None:
                anchor = _anchor_from_rect_box(int(rx0), int(ry0), int(rx1), int(ry1))
            if anchor is not None:
                return anchor

        rx0 = 0
        rx1 = min(int(w), max(700, int(w * 0.60)))
        ry0 = max(0, min(int(h), int(h * 0.10)))
        ry1 = max(ry0 + 1, min(int(h), int(h * 0.92)))
        anchor = _anchor_from_close_x(int(rx0), int(ry0), int(rx1), int(ry1))
        if anchor is not None:
            return anchor

        anchor = _anchor_from_left_card_rects()
        if anchor is not None:
            return anchor
        return None

    def _find_watchlist_menu_point(self, gui: GuiConfig) -> Point | None:
        """Localiza o botão 'Watchlist' via OCR na janela de busca, com retentativas."""
        for attempt in range(2):
            res = self._do_find_watchlist_menu_point(gui)
            if res:
                return res
            if attempt == 0:
                logger.info("Watchlist não encontrada (Tentativa 1), aguardando mais 1.2s para menu carregar...")
                time.sleep(1.2)
        return None

    def _find_asset_mode_menu_point(self, gui: GuiConfig, mode: str) -> Point | None:
        for attempt in range(2):
            res = self._do_find_asset_mode_menu_point(gui, mode)
            if res:
                return res
            if attempt == 0:
                logger.info("Modo %s não encontrado (Tentativa 1), aguardando mais 1.2s para menu carregar...", mode)
                time.sleep(1.2)
        return None

    def _do_find_watchlist_menu_point(self, gui: GuiConfig) -> Point | None:
        """Lógica interna de busca do Watchlist via OCR."""
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
            import pytesseract  # type: ignore[import-not-found]
        except Exception:
            return None

        try:
            pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None:
            bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, left, top = ui_capturer.grab_bgr_with_origin()

        # ROI estimada para o menu lateral da busca (lado esquerdo da tela)
        # Se o usuário calibrou o asset_sidebar_roi, usamos ele.
        # Caso contrário, usamos um fallback genérico (x=0-250, y=80-1000)
        sidebar_roi = getattr(gui, "asset_sidebar_roi", [0, 100, 300, 600])
        if sidebar_roi and len(sidebar_roi) == 4:
            x0, y0, w, h = sidebar_roi
            x1 = x0 + w
            y1 = y0 + h
        else:
            x0 = 10 
            y0 = 80
            x1 = 250
            y1 = 980
        
        if x1 >= bgr.shape[1]: x1 = bgr.shape[1] - 1
        if y1 >= bgr.shape[0]: y1 = bgr.shape[0] - 1
        
        crop = bgr[y0:y1, x0:x1]
        
        # Processamento similar ao do tempo para detectar o texto
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        
        results = []
        # 1. Otsu thresholding (bom para o fundo escuro da IQ)
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        results.append(255 - th) # Inverte para preto no branco
        
        # 2. Grayscale invertido (para o texto cinza do sidebar)
        results.append(255 - gray)
        
        for process_img in results:
            # Upscale para ajudar o Tesseract
            sf = 2.5
            resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
            
            try:
                data = pytesseract.image_to_data(resized, output_type=pytesseract.Output.DICT, config='--psm 6')
            except Exception:
                continue
                
            targets = ["watchlist", "watch", "list", "vatch", "atchlist", "waichlist", "watc", "list", "favoritos", "fav"]
            n = len(data.get("text", []))
            best_box = None
            
            for i in range(n):
                txt = str(data["text"][i]).strip().lower()
                if any(t in txt for t in targets):
                    x = int(data["left"][i])
                    y = int(data["top"][i])
                    w = int(data["width"][i])
                    h = int(data["height"][i])
                    # Converte de volta para escala 1.0x e adiciona o offset do crop
                    best_box = (
                        (x / sf) + x0,
                        (y / sf) + y0,
                        ((x + w) / sf) + x0,
                        ((y + h) / sf) + y0
                    )
                    break
                    
            if best_box:
                bx0, by0, bx1, by1 = best_box
                cx = int((bx0 + bx1) / 2)
                cy = int((by0 + by1) / 2)
                # Retorna o ponto absoluto na tela
                logger.info("OCR Encontrou 'Watchlist' em: x=%d y=%d (Texto: %s)", cx, cy, txt)
                return Point(x=int(left) + cx, y=int(top) + cy)
            
        # Tenta também procurar por "Digital" se o Watchlist falhar, pois às vezes o menu 
        # está em uma aba diferente ou o OCR falha no texto 'Watchlist'
        digital_targets = ["digital", "digi", "tal", "igital"]
        for process_img in results:
            sf = 2.5
            resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
            try:
                data = pytesseract.image_to_data(resized, output_type=pytesseract.Output.DICT, config='--psm 6')
            except Exception:
                continue
            n = len(data.get("text", []))
            for i in range(n):
                txt = str(data["text"][i]).strip().lower()
                if any(t in txt for t in digital_targets):
                    x = int(data["left"][i])
                    y = int(data["top"][i])
                    w = int(data["width"][i])
                    h = int(data["height"][i])
                    bx0, by0, bx1, by1 = (
                        (x / sf) + x0,
                        (y / sf) + y0,
                        ((x + w) / sf) + x0,
                        ((y + h) / sf) + y0
                    )
                    cx = int((bx0 + bx1) / 2)
                    cy = int((by0 + by1) / 2)
                    logger.info("OCR Encontrou 'Digital' em: x=%d y=%d (Texto: %s)", cx, cy, txt)
                    return Point(x=int(left) + cx, y=int(top) + cy)
            
        # Log informativo para ajudar no ajuste de ROI se falhar
        try:
            detected = [" ".join(str(data["text"][i]).strip() for i in range(len(data.get("text", []))) if str(data["text"][i]).strip())]
            logger.warning("OCR não encontrou 'Watchlist' no menu lateral. Texto detectado: %s", detected)
        except Exception:
            pass
            
        return None

    def _do_find_asset_mode_menu_point(self, gui: GuiConfig, mode: str) -> Point | None:
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
            import pytesseract  # type: ignore[import-not-found]
        except Exception:
            return None

        try:
            pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None:
            bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, left, top = ui_capturer.grab_bgr_with_origin()

        sidebar_roi = getattr(gui, "asset_sidebar_roi", [0, 100, 300, 600])
        if sidebar_roi and len(sidebar_roi) == 4:
            x0, y0, w, h = sidebar_roi
            x1 = x0 + w
            y1 = y0 + h
        else:
            x0 = 10
            y0 = 80
            x1 = 250
            y1 = 980

        if x1 >= bgr.shape[1]:
            x1 = bgr.shape[1] - 1
        if y1 >= bgr.shape[0]:
            y1 = bgr.shape[0] - 1

        crop = bgr[y0:y1, x0:x1]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        results = []
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        results.append(255 - th)
        results.append(255 - gray)

        mode_norm = str(mode or "").strip().lower()
        if mode_norm in {"binary", "binaria"}:
            targets = ["binaria", "binário", "binario", "binary", "turbo", "bo"]
            label = "Binaria"
        else:
            targets = ["digital", "digi", "igital", "digit"]
            label = "Digital"

        for process_img in results:
            sf = 2.5
            resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
            try:
                data = pytesseract.image_to_data(resized, output_type=pytesseract.Output.DICT, config="--psm 6")
            except Exception:
                continue
            n = len(data.get("text", []))
            for i in range(n):
                txt = str(data["text"][i]).strip().lower()
                if not txt:
                    continue
                if not any(t in txt for t in targets):
                    continue
                x = int(data["left"][i])
                y = int(data["top"][i])
                w = int(data["width"][i])
                h = int(data["height"][i])
                bx0 = (x / sf) + x0
                by0 = (y / sf) + y0
                bx1 = ((x + w) / sf) + x0
                by1 = ((y + h) / sf) + y0
                cx = int((bx0 + bx1) / 2)
                cy = int((by0 + by1) / 2)
                logger.info("OCR Encontrou '%s' em: x=%d y=%d (Texto: %s)", label, cx, cy, txt)
                return Point(x=int(left) + cx, y=int(top) + cy)

        try:
            detected = [
                " ".join(
                    str(data["text"][i]).strip() for i in range(len(data.get("text", []))) if str(data["text"][i]).strip()
                )
            ]
            logger.warning("OCR não encontrou '%s' no menu lateral. Texto detectado: %s", label, detected)
        except Exception:
            pass
        return None

    def _save_roi_debug_image(self, gui: GuiConfig, roi: list[int], filename: str = "debug_roi.png") -> str | None:
        """Captura e salva uma imagem da área do ROI para validação visual."""
        try:
            import cv2
            import numpy as np
        except Exception:
            return None

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        
        if win is not None:
            bgr, _, _ = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, _, _ = ui_capturer.grab_bgr_with_origin()

        if len(roi) != 4:
            return None

        x0, y0, w, h = roi
        x1 = x0 + w
        y1 = y0 + h

        if x1 >= bgr.shape[1]: x1 = bgr.shape[1] - 1
        if y1 >= bgr.shape[0]: y1 = bgr.shape[0] - 1
        
        if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
            return None

        crop = bgr[y0:y1, x0:x1]
        
        # Cria diretório debug se não existir
        debug_dir = os.path.join(os.getcwd(), "debug_images")
        if not os.path.exists(debug_dir):
            os.makedirs(debug_dir)
            
        path = os.path.join(debug_dir, filename)
        cv2.imwrite(path, crop)
        logger.info("Imagem de debug salva em: %s", path)
        return path

    def _find_expiry_finish_time(self, gui: GuiConfig) -> str | None:
        """Lê o horário de término (expiração) da opção selecionada no menu de tempo."""
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception:
            return None

        # Captura a área do menu de expiração (lado direito da tela)
        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is None:
            return None
            
        bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        h_full, w_full = bgr.shape[:2]
        
        selected_roi = self._selected_expiry_menu_roi(gui)
        if selected_roi is not None:
            x0 = max(0, int(selected_roi.left))
            y0 = max(0, int(selected_roi.top))
            x1 = min(int(w_full), x0 + int(selected_roi.width))
            y1 = min(int(h_full), y0 + int(selected_roi.height))
        else:
            # ROI para o menu de tempo (geralmente lado direito, dinâmico)
            # x: 75% a 98%, y: 10% a 60%
            x0 = int(w_full * 0.75)
            x1 = int(w_full * 0.98)
            y0 = int(h_full * 0.10)
            y1 = int(h_full * 0.60)
        
        if x1 >= w_full: x1 = w_full - 1
        if y1 >= h_full: y1 = h_full - 1
        
        crop = bgr[y0:y1, x0:x1]
        
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        process_img = 255 - th
        
        sf = 2.5
        resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
        
        try:
            data = pytesseract.image_to_data(resized, output_type=pytesseract.Output.DICT, config='--psm 6')
        except Exception:
            return None
            
        # Procura por horários no formato HH:MM
        n = len(data.get("text", []))
        import re
        # Pattern mais flexível para capturar HH:MM dentro de strings com ruído (ex: @01:31, ©14:50)
        time_pattern = re.compile(r'([012]?[0-9]:[0-5][0-9])')
        
        found_times = []
        raw_texts = []
        for i in range(n):
            txt = str(data["text"][i]).strip()
            if not txt: continue
            raw_texts.append(txt)
            
            match = time_pattern.search(txt)
            if match:
                # Limpa o horário encontrado (remove espaços se houver, embora o regex já ajude)
                clean_time = match.group(1).replace(" ", "")
                # Garante formato HH:MM (ex: 1:31 -> 01:31)
                if ":" in clean_time:
                    h, m = clean_time.split(":")
                    clean_time = f"{int(h):02d}:{int(m):02d}"
                    found_times.append(clean_time)
        
        if not found_times:
            logger.debug("ExpiryOCR: Nenhum horário HH:MM encontrado. Visto: %s", raw_texts)
            # Tenta um fallback: procurar por números que pareçam horários mas sem o ':' (OCR às vezes erra o colon)
            # Ex: '01 31' ou '1451'
            for txt in raw_texts:
                digit_match = re.search(r'(\d{1,2})\s*(\d{2})', txt)
                if digit_match:
                    h, m = int(digit_match.group(1)), int(digit_match.group(2))
                    if 0 <= h <= 23 and 0 <= m <= 59:
                        found_times.append(f"{h:02d}:{m:02d}")

        if not found_times:
            return None
            
        # Lógica para escolher o melhor horário:
        # Se o usuário configurou 5 min (300s), procuramos o horário mais próximo de now + 5 min
        now = datetime.datetime.now()
        target_delta = float(getattr(gui, "expiry_seconds", 0) or self._cfg.order_duration_seconds or 300)
        target_time = now + datetime.timedelta(seconds=target_delta)
        
        best_time = None
        min_diff = float('inf')
        
        # --- NOVO: Tenta ler o cronômetro na linha vertical (se OCR falhar) ---
        # Na IQ Option, quando um trade está aberto, aparece um círculo branco na linha vertical
        # com o tempo restante (ex: 3m, 2m, 59s).
        timer_text = self._detect_vertical_line_timer()
        if timer_text:
            logger.info("Cronômetro detectado na linha vertical: %s", timer_text)
            # Converte para um horário de término (now + timer)
            import re
            m_match = re.search(r'(\d+)m', timer_text.lower())
            s_match = re.search(r'(\d+)s', timer_text.lower())
            
            total_sec = 0
            if m_match: total_sec += int(m_match.group(1)) * 60
            if s_match: total_sec += int(s_match.group(1))
            
            if total_sec > 0:
                finish_dt = datetime.datetime.now() + datetime.timedelta(seconds=total_sec)
                best_time = finish_dt.strftime("%H:%M")
                logger.info("Horário de término inferido pelo cronômetro: %s", best_time)
                return best_time

        for ft in found_times:
            try:
                h, m = map(int, ft.split(':'))
                # Assume que o horário é para hoje
                f_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
                # Se o horário já passou hoje (ex: leu 23:59 e agora é 00:01), pode ser para amanhã
                if f_dt < now - datetime.timedelta(hours=12):
                    f_dt += datetime.timedelta(days=1)
                
                diff = abs((f_dt - target_time).total_seconds())
                if diff < min_diff:
                    min_diff = diff
                    best_time = ft
            except Exception:
                continue
                
        if best_time:
            logger.info("Melhor horário de expiração encontrado via OCR: %s (Diferença do alvo: %.1fs)", best_time, min_diff)
            return best_time
            
        return found_times[0] if found_times else None

    def _detect_vertical_line_timer(self) -> str | None:
        """Tenta detectar o tempo restante no círculo branco da linha vertical de expiração."""
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception:
            return None

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None: return None
        
        full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        h_full, w_full = full_screen.shape[:2]
        
        # A linha vertical geralmente fica no centro-direita (60% a 90% da largura)
        # O círculo branco com o tempo fica na parte inferior da linha (70% a 95% da altura)
        x0, y0 = int(w_full * 0.50), int(h_full * 0.70)
        x1, y1 = int(w_full * 0.95), int(h_full * 0.98)
        
        crop = full_screen[y0:y1, x0:x1]
        
        # Filtra por cor branca (o círculo é branco)
        # HSV para branco: S baixo, V alto
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        lower_white = np.array([0, 0, 200])
        upper_white = np.array([180, 50, 255])
        mask_white = cv2.inRange(hsv, lower_white, upper_white)
        
        # OCR na máscara branca
        # Inverte para ter texto preto em fundo branco
        process_img = 255 - mask_white
        
        # Upscale para ajudar OCR em textos pequenos como '3m'
        sf = 3.0
        resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
        
        try:
            # PSM 11 (Sparse text) ou 6 (Single block)
            text = pytesseract.image_to_string(resized, config='--psm 11').strip().lower()
            
            # Procura por padrões como '3m', '2m', '59s'
            import re
            match = re.search(r'(\d+[ms])', text)
            if match:
                return match.group(1)
        except Exception:
            pass
            
        return None

    def _read_timer_text(self) -> str | None:
        """Lê o texto do cronômetro usando o ROI configurado (timer_roi)."""
        try:
            import cv2
            import pytesseract
            import numpy as np
        except Exception:
            return None

        gui = self._gui
        if not gui.timer_roi:
            return None

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None: return None
        
        # O timer_roi é relativo à janela da IQ Option
        dx, dy, ww, hh = gui.timer_roi.left, gui.timer_roi.top, gui.timer_roi.width, gui.timer_roi.height
        
        # Captura apenas o ROI do cronômetro
        full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        crop = full_screen[dy:dy+hh, dx:dx+ww]
        
        if crop.size == 0: return None
        
        # Processamento para OCR
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        # Binarização para destacar o texto (branco ou vermelho)
        _, th = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
        resized = cv2.resize(th, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        
        try:
            # PSM 7: Treat the image as a single text line.
            raw = pytesseract.image_to_string(
                resized,
                config="--psm 7 -c tessedit_char_whitelist=0123456789:msMS",
            )
            text = str(raw or "").strip().lower().replace(" ", "")
            if not text:
                return None

            import re

            m = re.search(r"(\d{1,2}:\d{2})", text)
            if m:
                return m.group(1)
            m = re.search(r"(\d+[ms])", text)
            if m:
                return m.group(1)

            if not re.search(r"\d", text):
                return None
            return text
        except Exception:
            pass
        return None

    def _detect_top_timer_is_red(self) -> bool:
        """Detecta se o cronômetro ficou vermelho (usando timer_roi se disponível)."""
        try:
            import cv2
            import numpy as np
        except Exception:
            return False

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None: return False
        
        gui = self._gui
        full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        h_full, w_full = full_screen.shape[:2]
        
        if gui.timer_roi:
            # Usa o ROI configurado pelo usuário (coordenadas relativas à janela)
            dx, dy, ww, hh = gui.timer_roi.left, gui.timer_roi.top, gui.timer_roi.width, gui.timer_roi.height
            crop = full_screen[dy:dy+hh, dx:dx+ww]
        else:
            # Fallback para o ROI automático (estimado)
            x0, y0 = int(w_full * 0.60), int(h_full * 0.03)
            x1, y1 = int(w_full * 0.72), int(h_full * 0.12)
            crop = full_screen[y0:y1, x0:x1]
        
        if crop.size == 0: return False
        
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        
        # Máscara para Vermelho PURO (mais rigorosa)
        lower_red1 = np.array([0, 150, 150])
        upper_red1 = np.array([10, 255, 255])
        lower_red2 = np.array([170, 150, 150])
        upper_red2 = np.array([180, 255, 255])
        
        mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
        mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
        mask_red = cv2.bitwise_or(mask1, mask2)
        
        red_pixels = cv2.countNonZero(mask_red)
        if red_pixels > 150: # Reduzido de 250 para 150 para ser mais sensível no timer_roi
            return True
            
        return False

    def _detect_visual_result(self, gui: GuiConfig) -> str | None:
        """Detecta visualmente WIN ou LOSS na tela pelo balão de resultado (sem OCR)."""
        try:
            return self._detect_result_balloon_cv_only(gui)
        except Exception:
            return None

    def _detect_result_balloon_ocr_only(self, gui: GuiConfig, debug_tag: str | None = None) -> str | None:
        try:
            import cv2
            import pytesseract
        except Exception:
            return None

        import re
        import os

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None:
            return None

        screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        if screen is None or getattr(screen, "size", 0) == 0:
            return None

        h, w = screen.shape[:2]
        roi = self._get_balloon_search_roi(gui)
        if roi is None or len(roi) != 4:
            return None
        rx, ry, rw, rh = roi
        x0 = max(0, int(rx))
        y0 = max(0, int(ry))
        x1 = min(int(w), int(rx + rw))
        y1 = min(int(h), int(ry + rh))
        if x1 <= x0 or y1 <= y0:
            return None
        crop = screen[y0:y1, x0:x1]
        if crop is None or getattr(crop, "size", 0) == 0:
            return None

        debug_dir = os.path.join(os.getcwd(), "debug_images")
        if debug_tag:
            try:
                os.makedirs(debug_dir, exist_ok=True)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_roi_{debug_tag}.png"), crop)
            except Exception:
                pass

        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        lower_green = (35, 60, 60)
        upper_green = (95, 255, 255)
        lower_red1 = (0, 60, 60)
        upper_red1 = (20, 255, 255)
        lower_red2 = (155, 60, 60)
        upper_red2 = (180, 255, 255)

        mask_g = cv2.inRange(hsv, lower_green, upper_green)
        mask_r = cv2.bitwise_or(
            cv2.inRange(hsv, lower_red1, upper_red1),
            cv2.inRange(hsv, lower_red2, upper_red2),
        )
        mask = cv2.bitwise_or(mask_g, mask_r)
        try:
            k = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 7))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=2)
        except Exception:
            pass

        try:
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        except Exception:
            contours = []

        best = None
        best_score = 0.0
        for c in contours:
            try:
                bx, by, bw, bh = cv2.boundingRect(c)
            except Exception:
                continue
            area = float(bw * bh)
            if area < 900.0:
                continue
            ar = float(bw) / float(max(1, bh))
            if ar < 2.0 or ar > 9.0:
                continue
            score = area * (1.0 + min(1.5, ar / 4.0))
            if score > best_score:
                best_score = score
                best = (bx, by, bw, bh)

        if best is None:
            return None

        bx, by, bw, bh = best
        pad_x = int(max(10, bw * 0.10))
        pad_y = int(max(10, bh * 0.25))
        cx0 = max(0, int(bx) - pad_x)
        cy0 = max(0, int(by) - pad_y)
        cx1 = min(int(crop.shape[1]), int(bx + bw) + pad_x)
        cy1 = min(int(crop.shape[0]), int(by + bh) + pad_y)
        cand = crop[cy0:cy1, cx0:cx1]
        if cand is None or getattr(cand, "size", 0) == 0:
            return None

        gray = cv2.cvtColor(cand, cv2.COLOR_BGR2GRAY)
        try:
            gray = cv2.resize(gray, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)
        except Exception:
            pass
        try:
            gray = cv2.GaussianBlur(gray, (3, 3), 0)
        except Exception:
            pass
        try:
            _, thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        except Exception:
            _, thr = cv2.threshold(gray, 170, 255, cv2.THRESH_BINARY)
        inv = 255 - thr

        if debug_tag:
            try:
                cv2.imwrite(os.path.join(debug_dir, f"balloon_candidate_{debug_tag}.png"), cand)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_candidate_thr_{debug_tag}.png"), inv)
            except Exception:
                pass

        try:
            s = pytesseract.image_to_string(
                inv,
                config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:+-/$%() ",
            ).upper()
        except Exception:
            return None

        if ("RESULT" not in s) and ("L/P" not in s):
            return None

        if re.search(r"[-–—]\s*\$?\s*\d", s):
            return "loss"
        if re.search(r"\+\s*\$?\s*\d", s):
            return "win"

        has_minus = "-" in s
        has_plus = "+" in s
        if has_minus and not has_plus:
            return "loss"
        if has_plus and not has_minus:
            return "win"
        return None

    def _get_balloon_search_roi(self, gui: GuiConfig) -> list[int] | None:
        win = self._iq_window_rect()
        if win is None:
            return None
        w = int(win.width)
        h = int(win.height)
        if w <= 0 or h <= 0:
            return None
        x0 = int(w * 0.10)
        y0 = int(h * 0.20)
        ww = int(w * 0.80)
        hh = int(h * 0.75)
        return [x0, y0, ww, hh]

    def _detect_result_balloon_cv_only(self, gui: GuiConfig, debug_tag: str | None = None) -> str | None:
        try:
            import cv2
            import numpy as np
        except Exception:
            return None

        import os

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None:
            return None

        screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        if screen is None or getattr(screen, "size", 0) == 0:
            return None

        h, w = screen.shape[:2]
        roi = self._get_balloon_search_roi(gui)
        if roi is None or len(roi) != 4:
            return None
        rx, ry, rw, rh = roi
        x0 = max(0, int(rx))
        y0 = max(0, int(ry))
        x1 = min(int(w), int(rx + rw))
        y1 = min(int(h), int(ry + rh))
        if x1 <= x0 or y1 <= y0:
            return None
        crop = screen[y0:y1, x0:x1]
        if crop is None or getattr(crop, "size", 0) == 0:
            return None

        debug_dir = os.path.join(os.getcwd(), "debug_images")
        if debug_tag:
            try:
                os.makedirs(debug_dir, exist_ok=True)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_roi_{debug_tag}.png"), crop)
            except Exception:
                pass

        # Foca mais para a direita do ROI, onde o balão normalmente aparece (reduz ruído do gráfico)
        try:
            x_focus = int(crop.shape[1] * 0.25)
            crop = crop[:, x_focus:crop.shape[1]]
        except Exception:
            x_focus = 0

        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

        # O balão tem cor bem saturada. Limita o verde para não pegar candles azul/ciano.
        lower_green = np.array([45, 110, 80])
        upper_green = np.array([85, 255, 255])
        lower_red_orange = np.array([0, 110, 80])
        upper_red_orange = np.array([25, 255, 255])
        lower_red2 = np.array([160, 110, 80])
        upper_red2 = np.array([180, 255, 255])

        mask_g0 = cv2.inRange(hsv, lower_green, upper_green)
        mask_r0 = cv2.bitwise_or(
            cv2.inRange(hsv, lower_red_orange, upper_red_orange),
            cv2.inRange(hsv, lower_red2, upper_red2),
        )

        def _remove_lines(mask_in: np.ndarray) -> np.ndarray:
            mask_out = mask_in
            try:
                # Remove linhas longas (grade/expiração) com kernels bem maiores
                k_v = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 121))
                k_h = cv2.getStructuringElement(cv2.MORPH_RECT, (121, 5))
                lines_v = cv2.morphologyEx(mask_out, cv2.MORPH_OPEN, k_v, iterations=2)
                lines_h = cv2.morphologyEx(mask_out, cv2.MORPH_OPEN, k_h, iterations=2)
                mask_out = cv2.bitwise_and(mask_out, cv2.bitwise_not(cv2.bitwise_or(lines_v, lines_h)))
            except Exception:
                pass
            return mask_out

        def _remove_dominant_projection_lines(mask_in: np.ndarray) -> np.ndarray:
            try:
                h_m, w_m = mask_in.shape[:2]
                if h_m <= 0 or w_m <= 0:
                    return mask_in
                out = mask_in.copy()

                col_sum = np.sum(out > 0, axis=0)
                if col_sum.size > 0:
                    x = int(np.argmax(col_sum))
                    if int(col_sum[x]) >= int(h_m * 0.55):
                        band = max(4, int(w_m * 0.008))
                        x0b = max(0, x - band)
                        x1b = min(w_m, x + band + 1)
                        out[:, x0b:x1b] = 0

                row_sum = np.sum(out > 0, axis=1)
                if row_sum.size > 0:
                    y = int(np.argmax(row_sum))
                    if int(row_sum[y]) >= int(w_m * 0.60):
                        band = max(3, int(h_m * 0.008))
                        y0b = max(0, y - band)
                        y1b = min(h_m, y + band + 1)
                        out[y0b:y1b, :] = 0
                return out
            except Exception:
                return mask_in

        def _remove_long_components(mask_in: np.ndarray) -> np.ndarray:
            try:
                num, labels, stats, _ = cv2.connectedComponentsWithStats(mask_in, connectivity=8)
            except Exception:
                return mask_in
            h_m, w_m = mask_in.shape[:2]
            out = mask_in.copy()
            for i in range(1, int(num)):
                x, y, w0, h0, area = stats[i]
                if int(area) < 60:
                    continue
                # remove linhas verticais tipo "expiração"
                if (int(h0) >= int(h_m * 0.60)) and (int(w0) <= int(w_m * 0.05)):
                    out[labels == i] = 0
                    continue
                # remove linhas horizontais longas tipo grid
                if (int(w0) >= int(w_m * 0.70)) and (int(h0) <= int(h_m * 0.05)):
                    out[labels == i] = 0
                    continue
            return out

        def _process_masks(mg0: np.ndarray, mr0: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            mg = _remove_lines(mg0.copy())
            mr = _remove_lines(mr0.copy())
            mg = _remove_long_components(mg)
            mr = _remove_long_components(mr)
            mg = _remove_dominant_projection_lines(mg)
            mr = _remove_dominant_projection_lines(mr)
            try:
                # Fecha melhor os cards da Bullex, que costumam ficar divididos em 2 faixas horizontais.
                k = cv2.getStructuringElement(cv2.MORPH_RECT, (13, 13))
                mg = cv2.morphologyEx(mg, cv2.MORPH_CLOSE, k, iterations=1)
                mr = cv2.morphologyEx(mr, cv2.MORPH_CLOSE, k, iterations=1)
            except Exception:
                pass
            return mg, mr

        mask_g, mask_r = _process_masks(mask_g0, mask_r0)

        if debug_tag:
            try:
                cv2.imwrite(os.path.join(debug_dir, f"balloon_mask_g_{debug_tag}.png"), mask_g)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_mask_r_{debug_tag}.png"), mask_r)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_mask_{debug_tag}.png"), cv2.bitwise_or(mask_g, mask_r))
            except Exception:
                pass

        def _best_contour(mask_in: np.ndarray) -> tuple[int, int, int, int] | None:
            try:
                contours, _ = cv2.findContours(mask_in, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            except Exception:
                contours = []

            ch, cw = mask_in.shape[:2]
            min_bw = max(110, int(cw * 0.12))
            max_bw = int(cw * 0.85)
            min_bh = max(14, int(ch * 0.020))
            max_bh = int(ch * 0.35)

            best_local = None
            best_score_local = 0.0
            for c in contours:
                try:
                    bx, by, bw, bh = cv2.boundingRect(c)
                except Exception:
                    continue
                if bw < int(min_bw) or bw > int(max_bw) or bh < int(min_bh) or bh > int(max_bh):
                    continue
                area = float(bw * bh)
                if area < 1200.0:
                    continue
                ar = float(bw) / float(max(1, bh))
                if ar < 2.2 or ar > 20.0:
                    continue
                try:
                    fill = float(cv2.contourArea(c)) / float(area)
                except Exception:
                    fill = 0.0
                if fill < 0.25:
                    continue
                try:
                    covered = float(cv2.countNonZero(mask_in[by : by + bh, bx : bx + bw])) / float(area)
                except Exception:
                    covered = 0.0
                if covered < 0.18:
                    continue

                cx = float(bx + (bw / 2.0))
                cy = float(by + (bh / 2.0))
                # prioriza um pouco a região central direita do crop
                target_x = float(cw) * 0.70
                target_y = float(ch) * 0.55
                center_penalty = abs(cx - target_x) / float(max(1, cw)) + abs(cy - target_y) / float(max(1, ch))
                score = area * (0.7 + min(1.0, ar / 7.0)) * (0.7 + min(0.9, fill * 2.0)) * (1.2 - min(1.0, center_penalty))
                if score > best_score_local:
                    best_score_local = score
                    best_local = (bx, by, bw, bh)
            return best_local

        best_r = _best_contour(mask_r)
        best_g = _best_contour(mask_g)

        best = None
        chosen = None
        if (best_r is not None) and (best_g is not None):
            # Prefere vermelho se ambos existirem (evita falso positivo em candles/ciano)
            best = best_r
            chosen = "r"
        elif best_r is not None:
            best = best_r
            chosen = "r"
        elif best_g is not None:
            best = best_g
            chosen = "g"

        if best is None:
            lower_green2 = np.array([40, 80, 60])
            upper_green2 = np.array([95, 255, 255])
            lower_red_orange2 = np.array([0, 80, 60])
            upper_red_orange2 = np.array([30, 255, 255])
            lower_red22 = np.array([155, 80, 60])
            upper_red22 = np.array([180, 255, 255])

            mask_g0b = cv2.inRange(hsv, lower_green2, upper_green2)
            mask_r0b = cv2.bitwise_or(
                cv2.inRange(hsv, lower_red_orange2, upper_red_orange2),
                cv2.inRange(hsv, lower_red22, upper_red22),
            )
            mask_g, mask_r = _process_masks(mask_g0b, mask_r0b)

            if debug_tag:
                try:
                    cv2.imwrite(os.path.join(debug_dir, f"balloon_mask_g2_{debug_tag}.png"), mask_g)
                    cv2.imwrite(os.path.join(debug_dir, f"balloon_mask_r2_{debug_tag}.png"), mask_r)
                    cv2.imwrite(os.path.join(debug_dir, f"balloon_mask2_{debug_tag}.png"), cv2.bitwise_or(mask_g, mask_r))
                except Exception:
                    pass

            best_r = _best_contour(mask_r)
            best_g = _best_contour(mask_g)
            best = None
            chosen = None
            if (best_r is not None) and (best_g is not None):
                best = best_r
                chosen = "r"
            elif best_r is not None:
                best = best_r
                chosen = "r"
            elif best_g is not None:
                best = best_g
                chosen = "g"

            if best is None:
                return None

        bx, by, bw, bh = best
        pad_x = int(max(10, bw * 0.10))
        pad_y = int(max(10, bh * 0.25))
        cx0 = max(0, int(bx) - pad_x)
        cy0 = max(0, int(by) - pad_y)
        cx1 = min(int(crop.shape[1]), int(bx + bw) + pad_x)
        cy1 = min(int(crop.shape[0]), int(by + bh) + pad_y)
        cand = crop[cy0:cy1, cx0:cx1]
        if cand is None or getattr(cand, "size", 0) == 0:
            return None

        if debug_tag:
            try:
                cv2.imwrite(os.path.join(debug_dir, f"balloon_candidate_{debug_tag}.png"), cand)
                vis = crop.copy()
                cv2.rectangle(vis, (int(cx0), int(cy0)), (int(cx1), int(cy1)), (0, 255, 255), 2)
                cv2.putText(vis, f"chosen={chosen}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_roi_box_{debug_tag}.png"), vis)
            except Exception:
                pass

        try:
            gray_c = cv2.cvtColor(cand, cv2.COLOR_BGR2GRAY)
            _, thr_w = cv2.threshold(gray_c, 235, 255, cv2.THRESH_BINARY)
            white_ratio = float(cv2.countNonZero(thr_w)) / float(max(1, int(cand.shape[0] * cand.shape[1])))
        except Exception:
            white_ratio = 0.0

        hsv_c = cv2.cvtColor(cand, cv2.COLOR_BGR2HSV)
        mg = cv2.inRange(hsv_c, lower_green, upper_green)
        mr = cv2.bitwise_or(
            cv2.inRange(hsv_c, lower_red_orange, upper_red_orange),
            cv2.inRange(hsv_c, lower_red2, upper_red2),
        )

        g = int(cv2.countNonZero(mg))
        r = int(cv2.countNonZero(mr))
        area = int(cand.shape[0] * cand.shape[1])
        if area <= 0:
            return None

        g_ratio = float(g) / float(area)
        r_ratio = float(r) / float(area)

        if debug_tag:
            try:
                cv2.imwrite(os.path.join(debug_dir, f"balloon_candidate_mask_g_{debug_tag}.png"), mg)
                cv2.imwrite(os.path.join(debug_dir, f"balloon_candidate_mask_r_{debug_tag}.png"), mr)
            except Exception:
                pass

        # Confirmação final: usa a cor que gerou o candidato (mask_r ou mask_g).
        # É mais robusto do que a proporção no recorte com padding.
        try:
            box_area = float(int(bw) * int(bh))
            if box_area > 0:
                r_cov = float(cv2.countNonZero(mask_r[int(by) : int(by + bh), int(bx) : int(bx + bw)])) / box_area
                g_cov = float(cv2.countNonZero(mask_g[int(by) : int(by + bh), int(bx) : int(bx + bw)])) / box_area
            else:
                r_cov = 0.0
                g_cov = 0.0
        except Exception:
            r_cov = 0.0
            g_cov = 0.0

        if chosen == "r" and r_cov >= 0.12 and white_ratio >= 0.001:
            return "loss"
        if chosen == "g" and g_cov >= 0.12 and white_ratio >= 0.001:
            return "win"

        # Fallback: proporção no recorte (menos confiável, mas ajuda quando o contorno ficou pequeno)
        if (g_ratio > 0.07) and (g_ratio > float(r_ratio * 1.8)) and white_ratio >= 0.001:
            return "win"
        if (r_ratio > 0.07) and (r_ratio > float(g_ratio * 1.8)) and white_ratio >= 0.001:
            return "loss"
        return None

    def _detect_result_from_history(
        self,
        gui: GuiConfig,
        target_symbol: str,
        retries: int = 1,
        delay_seconds: float = 0.0,
        min_trade_dt: datetime.datetime | None = None,
    ) -> str | None:
        """Abre o histórico de trading e verifica o resultado do último trade para o ativo alvo."""
        try:
            import cv2
            import numpy as np
            import pytesseract
            from .win_input import left_click
        except Exception:
            return None

        # 1. Abre o Histórico de Trading
        if not gui.trading_history_click or (gui.trading_history_click.x == 0 and gui.trading_history_click.y == 0):
            logger.warning("Histórico: trading_history_click não configurado ou zerado (%s).", gui.trading_history_click)
            return None
        
        history_click = self._resolve_history_click_point(gui)
        if history_click is None:
            return None
        logger.info("Histórico: Abrindo menu em x=%d, y=%d para validar resultado...", history_click.x, history_click.y)
        left_click(history_click.x, history_click.y)
        time.sleep(2.0)

        try:
            time.sleep(1.0)
            _, ui_capturer = self._ensure_capturers()
            win = self._iq_window_rect()
            if win is None:
                return None

            full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
            h_full, w_full = full_screen.shape[:2]

            x0, y0 = 0, 85
            x1, y1 = min(360, w_full), min(h_full - 60, h_full)
            if x1 >= w_full:
                x1 = w_full - 1
            if y1 >= h_full:
                y1 = h_full - 1

            import re
            target = re.sub(r"[^A-Z0-9]", "", str(target_symbol or "").upper())
            min_floor = None
            if min_trade_dt is not None:
                try:
                    min_floor = min_trade_dt.replace(second=0, microsecond=0)
                except Exception:
                    min_floor = None

            lower_green = np.array([35, 50, 50])
            upper_green = np.array([90, 255, 255])
            lower_red1 = np.array([0, 50, 50])
            upper_red1 = np.array([20, 255, 255])
            lower_red2 = np.array([155, 50, 50])
            upper_red2 = np.array([180, 255, 255])

            def _ocr_line_entries(img) -> list[dict]:
                data = pytesseract.image_to_data(
                    img,
                    output_type=pytesseract.Output.DICT,
                    config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:+-/$% ",
                )
                n = len(data.get("text", []))
                by_line: dict[tuple[int, int], dict] = {}
                for i in range(n):
                    txt = str(data.get("text", [""])[i]).strip().upper()
                    if not txt:
                        continue
                    try:
                        block_id = int(data.get("block_num", [0])[i])
                    except Exception:
                        block_id = 0
                    try:
                        line_id = int(data.get("line_num", [0])[i])
                    except Exception:
                        line_id = 0
                    key = (block_id, line_id)
                    try:
                        top = int(data.get("top", [0])[i])
                        height = int(data.get("height", [0])[i])
                    except Exception:
                        top = 0
                        height = 0
                    y_top = int(top)
                    y_bot = int(top + height)
                    entry = by_line.get(key)
                    if entry is None:
                        by_line[key] = {"text": txt, "y0": y_top, "y1": y_bot}
                    else:
                        entry["text"] = str(entry["text"]) + " " + txt
                        entry["y0"] = min(int(entry["y0"]), y_top)
                        entry["y1"] = max(int(entry["y1"]), y_bot)
                out = list(by_line.values())
                out.sort(key=lambda d: int(d.get("y0", 0)))
                return out

            def _try_parse_result_from_row_color(row_bgr) -> str | None:
                try:
                    h, w = row_bgr.shape[:2]
                    # Foca na metade inferior (onde fica o valor +$ / -$) e evita o triângulo/ícones da parte superior
                    y0 = int(h * 0.55)
                    x0 = int(w * 0.35)
                    roi = row_bgr[y0:h, x0:w]
                    if roi.size == 0:
                        roi = row_bgr
                    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
                except Exception:
                    return None
                mask_green = cv2.inRange(hsv, lower_green, upper_green)
                mask_red = cv2.bitwise_or(
                    cv2.inRange(hsv, lower_red1, upper_red1),
                    cv2.inRange(hsv, lower_red2, upper_red2),
                )
                g = int(cv2.countNonZero(mask_green))
                r = int(cv2.countNonZero(mask_red))
                area = int(hsv.shape[0] * hsv.shape[1]) if getattr(hsv, "shape", None) is not None else 0
                if area <= 0:
                    return None
                g_ratio = float(g) / float(area)
                r_ratio = float(r) / float(area)
                # Se as duas cores aparecerem de forma relevante, é ambíguo (evita falso WIN/LOSS)
                if (g_ratio > 0.008) and (r_ratio > 0.008):
                    return None
                if g > 90 and g_ratio > 0.012 and g_ratio > float(r_ratio * 2.0):
                    return "win"
                if r > 90 and r_ratio > 0.012 and r_ratio > float(g_ratio * 2.0):
                    return "loss"
                return None

            attempts = max(1, int(retries))
            for _ in range(attempts):
                result = None
                full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
                crop = full_screen[y0:y1, x0:x1]

                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                try:
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    gray = clahe.apply(gray)
                except Exception:
                    pass
                _, th_a = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                _, th_b = cv2.threshold(gray, 160, 255, cv2.THRESH_BINARY)
                img_inv_a = 255 - th_a
                img_inv_b = 255 - th_b

                # Mescla entradas dos 2 processamentos por proximidade vertical (evita duplicatas/confusão)
                entries_a = _ocr_line_entries(img_inv_a)
                entries_b = _ocr_line_entries(img_inv_b)
                merged: dict[int, dict] = {}
                for e in list(entries_a) + list(entries_b):
                    try:
                        y0e = int(e.get("y0", 0))
                        y1e = int(e.get("y1", 0))
                    except Exception:
                        y0e = 0
                        y1e = 0
                    yc = int((y0e + y1e) / 2) if (y0e or y1e) else int(y0e)
                    key = int(round(float(yc) / 8.0) * 8)
                    prev = merged.get(key)
                    if prev is None:
                        merged[key] = dict(e)
                        merged[key]["yc"] = yc
                    else:
                        # Mantém o texto mais completo e o centro mais recente
                        prev_txt = str(prev.get("text", "") or "")
                        new_txt = str(e.get("text", "") or "")
                        if len(new_txt) > len(prev_txt):
                            prev["text"] = new_txt
                        prev["yc"] = int(prev.get("yc", yc))
                        prev["y0"] = min(int(prev.get("y0", y0e)), y0e)
                        prev["y1"] = max(int(prev.get("y1", y1e)), y1e)
                entries = list(merged.values())
                entries.sort(key=lambda d: int(d.get("y0", 0)))
                if entries:
                    logger.debug("Histórico OCR: %s", [str(e.get("text", "")) for e in entries[:10]])

                candidate_seen = False
                for e in entries:
                    line = str(e.get("text", "") or "").upper()
                    clean_line = "".join(ch for ch in line if ch.isalnum() or ch in " :+-")
                    clean_compact = clean_line.replace(" ", "")
                    if not target or (target not in clean_compact):
                        continue
                    candidate_seen = True

                    time_match = re.search(r"(\d{2}:\d{2})", line)
                    if time_match:
                        try:
                            h_hist, m_hist = map(int, time_match.group(1).split(":"))
                            now_dt = datetime.datetime.now()
                            hist_dt = now_dt.replace(hour=h_hist, minute=m_hist, second=0, microsecond=0)
                            if hist_dt > now_dt + datetime.timedelta(minutes=1):
                                hist_dt -= datetime.timedelta(days=1)
                            diff_min = (now_dt - hist_dt).total_seconds() / 60.0
                            if diff_min > 12.0:
                                continue
                            if (min_floor is not None) and (hist_dt < min_floor):
                                continue
                        except Exception:
                            pass

                    if re.search(r"\+\s*\$?\s*\d", line):
                        result = "win"
                        break
                    if re.search(r"-\s*\$?\s*\d", line):
                        result = "loss"
                        break

                    # Usa uma faixa de altura fixa ao redor do centro da linha (evita pegar a linha de baixo/cima)
                    yc = int(e.get("yc", int((int(e.get("y0", 0)) + int(e.get("y1", 0))) / 2)))
                    y_top = max(0, int(yc) - 22)
                    y_bot = min(int(crop.shape[0]), int(yc) + 22)
                    # Corta apenas a região do resultado à direita
                    x_cut = int(crop.shape[1] * 0.78)
                    row_bgr = crop[y_top:y_bot, x_cut:crop.shape[1]]

                    # Tenta OCR rápido só do sinal +/- nessa região (muito estável quando a cor falha)
                    try:
                        gray_row = cv2.cvtColor(row_bgr, cv2.COLOR_BGR2GRAY)
                        _, thr = cv2.threshold(gray_row, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                        inv = 255 - thr
                        s = pytesseract.image_to_string(inv, config="--psm 7 -c tessedit_char_whitelist=+-0123456789.$% ").upper()
                        has_plus = re.search(r"\+\s*\$?\s*\d", s) is not None
                        has_minus = re.search(r"-\s*\$?\s*\d", s) is not None
                        if has_plus and not has_minus:
                            result = "win"
                            break
                        if has_minus and not has_plus:
                            result = "loss"
                            break
                    except Exception:
                        pass

                    color_res = _try_parse_result_from_row_color(row_bgr)
                    if color_res:
                        result = color_res
                        break

                if result:
                    if result == "win":
                        logger.info("Histórico: WIN confirmado para %s", target_symbol)
                    else:
                        logger.info("Histórico: LOSS confirmado para %s", target_symbol)
                    return result

                if not candidate_seen:
                    logger.warning("Histórico: Ativo %s não encontrado. Visto: %s", target_symbol, [str(e.get("text", "")) for e in entries[:8]])

                if float(delay_seconds or 0.0) > 0.0:
                    time.sleep(float(delay_seconds))

            return None
        except Exception as e:
            logger.error("Erro no OCR do Histórico: %s", e)
            return None
        finally:
            logger.info("Histórico: Fechando menu...")
            history_click = self._resolve_history_click_point(gui)
            if history_click is not None:
                left_click(history_click.x, history_click.y)
            time.sleep(0.5)

    def _history_result_read_mode(self, gui: GuiConfig) -> str:
        mode = str(getattr(gui, "history_result_read_mode", "cv_first") or "cv_first").strip().lower()
        if mode not in {"cv_first", "cv_only", "ocr"}:
            return "cv_first"
        return mode

    def _detect_history_value_cv(
        self,
        crop_bgr,
        *,
        x_start: float = 0.0,
        y_start: float = 0.0,
        min_pixels: int = 80,
        min_ratio: float = 0.008,
        dominance_factor: float = 1.25,
    ) -> dict[str, object]:
        try:
            import cv2
            import numpy as np
        except Exception:
            return {"result": "", "detection_reason": "cv_unavailable", "method": "cv"}

        if crop_bgr is None or getattr(crop_bgr, "size", 0) == 0:
            return {"result": "", "detection_reason": "empty_crop", "method": "cv"}

        h, w = crop_bgr.shape[:2]
        x0 = max(0, int(w * float(x_start)))
        y0 = max(0, int(h * float(y_start)))
        roi = crop_bgr[y0:h, x0:w]
        if roi.size == 0:
            roi = crop_bgr

        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        green_mask = cv2.inRange(hsv, np.array([35, 50, 50]), np.array([95, 255, 255]))
        red_mask = cv2.bitwise_or(
            cv2.inRange(hsv, np.array([0, 50, 50]), np.array([15, 255, 255])),
            cv2.inRange(hsv, np.array([165, 50, 50]), np.array([180, 255, 255])),
        )
        green_count = int(cv2.countNonZero(green_mask))
        red_count = int(cv2.countNonZero(red_mask))
        area = max(1, int(roi.shape[0] * roi.shape[1]))
        green_ratio = float(green_count) / float(area)
        red_ratio = float(red_count) / float(area)

        result = ""
        reason = ""
        if (
            green_count >= int(min_pixels)
            and green_ratio >= float(min_ratio)
            and green_ratio >= red_ratio * float(dominance_factor)
        ):
            result = "win"
            reason = "green_dominant"
        elif (
            red_count >= int(min_pixels)
            and red_ratio >= float(min_ratio)
            and red_ratio >= green_ratio * float(dominance_factor)
        ):
            result = "loss"
            reason = "red_dominant"

        confidence = 0.0
        if result == "win":
            confidence = min(1.0, green_ratio / max(red_ratio, 0.0001))
        elif result == "loss":
            confidence = min(1.0, red_ratio / max(green_ratio, 0.0001))

        return {
            "result": result,
            "green_count": green_count,
            "red_count": red_count,
            "green_ratio": green_ratio,
            "red_ratio": red_ratio,
            "detection_reason": reason,
            "method": "cv",
            "confidence": confidence,
            "value_roi": roi,
            "green_mask": green_mask,
            "red_mask": red_mask,
        }

    def _detect_last_trade_from_history_roi(
        self,
        gui: GuiConfig,
        debug_tag: str | None = None,
    ) -> dict | None:
        try:
            import cv2
            import numpy as np
            import pytesseract
            from .win_input import left_click
        except Exception:
            return None

        if not gui.trading_history_click or (gui.trading_history_click.x == 0 and gui.trading_history_click.y == 0):
            return None
        if gui.trading_history_roi is None:
            return None

        try:
            if gui.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        try:
            self._activate_broker_window()
            time.sleep(0.15)
        except Exception:
            pass
        try:
            self._ensure_window_relative_geometry()
        except Exception:
            pass

        history_click = self._resolve_history_click_point(gui)
        if history_click is None:
            return None
        left_click(history_click.x, history_click.y)
        time.sleep(1.2)

        try:
            _, ui_capturer = self._ensure_capturers()
            win = self._iq_window_rect()
            if win is None:
                return None
            full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
            h_full, w_full = full_screen.shape[:2]

            r = gui.trading_history_roi
            x0 = max(0, int(r.left))
            y0 = max(0, int(r.top))
            x1 = min(int(w_full), x0 + int(r.width))
            y1 = min(int(h_full), y0 + int(r.height))
            if x1 <= x0 or y1 <= y0:
                return None

            crop = full_screen[int(y0) : int(y1), int(x0) : int(x1)]
            if crop.size == 0:
                return None

            h, w = crop.shape[:2]
            if h <= 0 or w <= 0:
                return None

            def _row_score(row_bgr) -> tuple[int, int, int]:
                try:
                    hh, ww = row_bgr.shape[:2]
                    if hh <= 0 or ww <= 0:
                        return (0, 0, 0)
                    x0r = int(ww * 0.55)
                    y0r = int(hh * 0.35)
                    roi = row_bgr[y0r:hh, x0r:ww]
                    if roi.size == 0:
                        roi = row_bgr
                    hsv0 = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
                    mg = cv2.inRange(hsv0, np.array([35, 50, 50]), np.array([90, 255, 255]))
                    mr = cv2.bitwise_or(
                        cv2.inRange(hsv0, np.array([0, 50, 50]), np.array([20, 255, 255])),
                        cv2.inRange(hsv0, np.array([155, 50, 50]), np.array([180, 255, 255])),
                    )
                    g0 = int(cv2.countNonZero(mg))
                    r0 = int(cv2.countNonZero(mr))
                    return (g0 + r0, g0, r0)
                except Exception:
                    return (0, 0, 0)

            def _ocr_profit_text(img_bgr) -> str:
                try:
                    g0 = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                    variants: list[object] = [g0]
                    try:
                        clahe2 = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                        g1 = clahe2.apply(g0)
                        variants.append(g1)
                    except Exception:
                        g1 = g0
                    try:
                        _, th0 = cv2.threshold(g0, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                        variants.append(th0)
                        variants.append(255 - th0)
                    except Exception:
                        pass
                    try:
                        _, th1 = cv2.threshold(g1, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                        variants.append(th1)
                        variants.append(255 - th1)
                    except Exception:
                        pass

                    best_txt = ""
                    best_score = -1
                    for base_img in variants:
                        for sf0 in (3.0, 4.0, 5.0):
                            try:
                                rz0 = cv2.resize(base_img, None, fx=sf0, fy=sf0, interpolation=cv2.INTER_CUBIC)
                            except Exception:
                                continue
                            for psm in (7, 6, 11, 13):
                                try:
                                    t0 = str(
                                        pytesseract.image_to_string(
                                            rz0,
                                            config=(
                                                f"--psm {int(psm)} "
                                                "-c tessedit_char_whitelist=0123456789+-,.$R% "
                                                "-c preserve_interword_spaces=1"
                                            ),
                                        )
                                        or ""
                                    ).strip()
                                except Exception:
                                    t0 = ""
                                if not t0:
                                    continue
                                score = 0
                                if "+" in t0 or "-" in t0:
                                    score += 4
                                if "R$" in t0 or "$" in t0:
                                    score += 3
                                if any(ch.isdigit() for ch in t0):
                                    score += 2
                                if "," in t0 or "." in t0:
                                    score += 1
                                if score > best_score:
                                    best_score = score
                                    best_txt = t0
                    if best_txt:
                        return best_txt
                except Exception:
                    pass
                return ""

            def _ocr_row_text(img_bgr) -> str:
                try:
                    gray0 = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                    variants: list[object] = [gray0]
                    try:
                        clahe0 = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                        gray1 = clahe0.apply(gray0)
                        variants.append(gray1)
                    except Exception:
                        gray1 = gray0
                    try:
                        _, th0 = cv2.threshold(gray0, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                        variants.append(th0)
                        variants.append(255 - th0)
                    except Exception:
                        pass
                    try:
                        _, th1 = cv2.threshold(gray1, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                        variants.append(th1)
                        variants.append(255 - th1)
                    except Exception:
                        pass

                    best_txt = ""
                    best_score = -1
                    for base_img in variants:
                        for sf0 in (3.0, 4.0, 5.0):
                            try:
                                rz0 = cv2.resize(base_img, None, fx=sf0, fy=sf0, interpolation=cv2.INTER_CUBIC)
                            except Exception:
                                continue
                            for psm in (6, 7, 11, 13):
                                try:
                                    t0 = str(
                                        pytesseract.image_to_string(
                                            rz0,
                                            config="--psm "
                                            + str(int(psm))
                                            + " -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:+-.,$% /",
                                        )
                                        or ""
                                    ).strip()
                                except Exception:
                                    t0 = ""
                                if not t0:
                                    continue
                                upper0 = t0.upper()
                                score = len(t0)
                                if "WIN" in upper0 or "LOSS" in upper0 or "LOSE" in upper0:
                                    score += 8
                                if "R$" in upper0 or "$" in upper0:
                                    score += 4
                                if any(ch.isdigit() for ch in t0):
                                    score += 2
                                if score > best_score:
                                    best_score = score
                                    best_txt = t0
                    if best_txt:
                        return best_txt
                except Exception:
                    pass
                return ""

            stripes = 6 if h >= 120 else 4
            pick_threshold = 80
            top_idx = -1
            top_score = 0
            top_g = 0
            top_r = 0
            best_idx = -1
            best_score = 0
            best_g = 0
            best_r = 0

            for si in range(stripes):
                ya = int((si * h) / stripes)
                yb2 = int(((si + 1) * h) / stripes)
                if yb2 <= ya:
                    continue
                row = crop[ya:yb2, 0:w]
                score, gg0, rr0 = _row_score(row)

                if score > best_score:
                    best_score = score
                    best_idx = si
                    best_g = gg0
                    best_r = rr0

                if top_idx < 0 and score >= pick_threshold:
                    top_idx = si
                    top_score = score
                    top_g = gg0
                    top_r = rr0
                    break

            pick_idx = top_idx if top_idx >= 0 else best_idx
            pick_score = top_score if top_idx >= 0 else best_score
            pick_g = top_g if top_idx >= 0 else best_g
            pick_r = top_r if top_idx >= 0 else best_r

            crop_row = crop
            if pick_idx is not None and int(pick_idx) >= 0 and pick_score > 0:
                ya = int((int(pick_idx) * h) / stripes)
                yb2 = int(((int(pick_idx) + 1) * h) / stripes)
                if yb2 > ya:
                    crop_row = crop[ya:yb2, 0:w]

            read_mode = self._history_result_read_mode(gui)
            cv_hit = self._detect_history_value_cv(crop_row, x_start=0.55, y_start=0.35)
            cv_result = str(cv_hit.get("result") or "").strip().lower()
            if read_mode == "cv_only" or (read_mode == "cv_first" and cv_result in {"win", "loss"}):
                out = {
                    "result": cv_result,
                    "profit": None,
                    "text": "",
                    "profit_text": "",
                    "g_ratio": float(cv_hit.get("green_ratio") or 0.0),
                    "r_ratio": float(cv_hit.get("red_ratio") or 0.0),
                    "picked_row": pick_idx,
                    "picked_score": pick_score,
                    "picked_g": int(cv_hit.get("green_count") or 0),
                    "picked_r": int(cv_hit.get("red_count") or 0),
                    "detection_reason": str(cv_hit.get("detection_reason") or ""),
                    "method": "cv",
                }
                if cv_result in {"win", "loss"}:
                    if debug_tag:
                        try:
                            dbg_dir = os.path.join(os.getcwd(), "debug_images")
                            os.makedirs(dbg_dir, exist_ok=True)
                            cv2.imwrite(os.path.join(dbg_dir, f"history_roi_{debug_tag}.png"), crop)
                            cv2.imwrite(os.path.join(dbg_dir, f"history_row_{debug_tag}.png"), crop_row)
                            cv2.imwrite(
                                os.path.join(dbg_dir, f"history_mask_g_{debug_tag}.png"),
                                cv_hit.get("green_mask"),
                            )
                            cv2.imwrite(
                                os.path.join(dbg_dir, f"history_mask_r_{debug_tag}.png"),
                                cv_hit.get("red_mask"),
                            )
                        except Exception:
                            pass
                    return out
                if read_mode == "cv_only":
                    return out

            hsv = cv2.cvtColor(crop_row, cv2.COLOR_BGR2HSV)
            lower_green = np.array([35, 50, 50])
            upper_green = np.array([90, 255, 255])
            lower_red1 = np.array([0, 50, 50])
            upper_red1 = np.array([20, 255, 255])
            lower_red2 = np.array([155, 50, 50])
            upper_red2 = np.array([180, 255, 255])

            mask_green = cv2.inRange(hsv, lower_green, upper_green)
            mask_red = cv2.bitwise_or(
                cv2.inRange(hsv, lower_red1, upper_red1),
                cv2.inRange(hsv, lower_red2, upper_red2),
            )

            h2, w2 = crop_row.shape[:2]
            x2a = int(w2 * 0.55)
            y2a = int(h2 * 0.35)
            g = int(cv2.countNonZero(mask_green[y2a:h2, x2a:w2]))
            rr = int(cv2.countNonZero(mask_red[y2a:h2, x2a:w2]))
            area = int((h2 - y2a) * (w2 - x2a)) if (h2 > y2a and w2 > x2a) else int(h2 * w2)
            g_ratio = (float(g) / float(area)) if area > 0 else 0.0
            r_ratio = (float(rr) / float(area)) if area > 0 else 0.0

            gray = cv2.cvtColor(crop_row, cv2.COLOR_BGR2GRAY)
            try:
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                gray = clahe.apply(gray)
            except Exception:
                pass
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            img_inv = 255 - th
            sf = 3.0
            resized = cv2.resize(img_inv, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)

            txt = _ocr_row_text(crop_row)
            if not str(txt or "").strip():
                try:
                    txt = str(
                        pytesseract.image_to_string(
                            resized,
                            config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:+-.,$% ",
                        )
                    )
                except Exception:
                    txt = ""

            import re

            text_up = str(txt or "").upper()
            profit = None
            profit_text = ""
            try:
                hh, ww = crop_row.shape[:2]
                xpa0 = int(ww * 0.50)
                ypa0 = max(0, int(hh * 0.10))
                profit_area = crop_row[ypa0:hh, xpa0:ww]
                profit_text = _ocr_profit_text(profit_area)
            except Exception:
                profit_area = None  # type: ignore[assignment]
                profit_text = ""

            combined = (profit_text + "\n" + text_up).upper()
            m1 = re.search(r"([+-])\s*(?:R?\$)?\s*(\d+(?:[.,]\d+)?)", combined)
            if m1:
                sgn = -1.0 if str(m1.group(1)) == "-" else 1.0
                raw = str(m1.group(2)).replace(" ", "").replace(",", ".")
                try:
                    profit = float(raw) * float(sgn)
                except Exception:
                    profit = None

            result = None
            if profit is not None:
                result = "win" if float(profit) > 0 else "loss"
            elif "WIN" in text_up or "WlN" in text_up:
                result = "win"
            elif "LOSS" in text_up or "LOSE" in text_up:
                result = "loss"
            else:
                if (g_ratio > 0.012) and (g_ratio > float(r_ratio * 2.2)) and g > 120:
                    result = "win"
                elif (r_ratio > 0.012) and (r_ratio > float(g_ratio * 2.2)) and rr > 120:
                    result = "loss"

            if debug_tag:
                try:
                    dbg_dir = os.path.join(os.getcwd(), "debug_images")
                    os.makedirs(dbg_dir, exist_ok=True)
                    cv2.imwrite(os.path.join(dbg_dir, f"history_roi_{debug_tag}.png"), crop)
                    cv2.imwrite(os.path.join(dbg_dir, f"history_row_{debug_tag}.png"), crop_row)
                    try:
                        if profit_area is not None and getattr(profit_area, "size", 0) > 0:
                            cv2.imwrite(os.path.join(dbg_dir, f"history_profit_{debug_tag}.png"), profit_area)
                    except Exception:
                        pass
                    cv2.imwrite(os.path.join(dbg_dir, f"history_mask_g_{debug_tag}.png"), mask_green)
                    cv2.imwrite(os.path.join(dbg_dir, f"history_mask_r_{debug_tag}.png"), mask_red)
                    cv2.imwrite(os.path.join(dbg_dir, f"history_thr_{debug_tag}.png"), img_inv)
                except Exception:
                    pass

            return {
                "result": result,
                "profit": profit,
                "text": txt,
                "profit_text": profit_text,
                "g_ratio": g_ratio,
                "r_ratio": r_ratio,
                "picked_row": pick_idx,
                "picked_score": pick_score,
                "picked_g": pick_g,
                "picked_r": pick_r,
                "method": "ocr",
            }
        except Exception as e:
            logger.error("Erro no histórico (ROI): %s", e)
            return None
        finally:
            try:
                history_click = self._resolve_history_click_point(gui)
                if history_click is not None:
                    left_click(history_click.x, history_click.y)
            except Exception:
                pass
            time.sleep(0.5)

    def _find_expiry_option_point(self, gui: GuiConfig, binary_mode: str = "auto") -> Point | None:
        if gui.expiry_click is None:
            return None
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception:
            return None
        try:
            import pytesseract  # type: ignore[import-not-found]
        except Exception:
            return None
        try:
            pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None:
            bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, left, top = ui_capturer.grab_bgr_with_origin()

        expiry_click = gui.expiry_click
        if win is not None and self._rel_expiry_click is not None:
            dx, dy = self._rel_expiry_click
            expiry_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))

        if expiry_click is None:
            return None

        mode = self._iq_asset_mode(gui)
        roi_candidates: list[tuple[str, int, int, int, int]] = []
        selected_menu_roi: Rect | None = None
        if win is not None:
            selected_rois = self._selected_expiry_menu_rois(gui, binary_mode=binary_mode)
            if selected_rois:
                try:
                    selected_menu_roi = selected_rois[0]
                except Exception:
                    selected_menu_roi = None
            large_roi = getattr(gui, "expiry_menu_roi_binary", None)
            small_roi = getattr(gui, "expiry_menu_roi_binary_small", None)
            for idx, r in enumerate(selected_rois):
                x0 = max(0, int(r.left))
                y0 = max(0, int(r.top))
                x1 = min(int(bgr.shape[1]), x0 + int(r.width))
                y1 = min(int(bgr.shape[0]), y0 + int(r.height))
                if x1 > x0 and y1 > y0:
                    label = f"roi_{idx + 1}"
                    if mode == "binary":
                        if large_roi is not None and int(r.left) == int(large_roi.left) and int(r.top) == int(large_roi.top) and int(r.width) == int(large_roi.width) and int(r.height) == int(large_roi.height):
                            label = "maior"
                        elif small_roi is not None and int(r.left) == int(small_roi.left) and int(r.top) == int(small_roi.top) and int(r.width) == int(small_roi.width) and int(r.height) == int(small_roi.height):
                            label = "menor"
                    roi_candidates.append((label, x0, y0, x1, y1))
        if not roi_candidates:
            if mode == "binary":
                return None
            ex = int(expiry_click.x) - int(left)
            ey = int(expiry_click.y) - int(top)
            x0 = max(0, ex - int(gui.expiry_ocr_left_offset))
            y0 = max(0, ey - int(gui.expiry_ocr_top_offset))
            x1 = min(int(bgr.shape[1]), x0 + int(gui.expiry_ocr_width))
            y1 = min(int(bgr.shape[0]), y0 + int(gui.expiry_ocr_height))
            if x1 <= x0 or y1 <= y0:
                return None
            roi_candidates.append(("padrao", x0, y0, x1, y1))

        crop = bgr[int(roi_candidates[0][2]) : int(roi_candidates[0][4]), int(roi_candidates[0][1]) : int(roi_candidates[0][3])]
        
        # Processamento de imagem otimizado para Tesseract
        def _get_ocr_data(img):
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            # Tenta múltiplos processamentos para maior precisão
            results = []
            
            # 1. Otsu thresholding (bom para alto contraste)
            _, th1 = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            results.append(255 - th1) # Inverte para preto no branco
            
            # 2. Fixed thresholding (se o Otsu falhar em áreas pequenas)
            _, th2 = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
            results.append(255 - th2)
            
            # 3. Escala de cinza simples
            results.append(gray)

            # 4. Adaptive threshold (ajuda em monitores grandes / fontes finas)
            try:
                thr_ad = cv2.adaptiveThreshold(
                    gray,
                    255,
                    cv2.ADAPTIVE_THRESH_MEAN_C,
                    cv2.THRESH_BINARY,
                    21,
                    6,
                )
                results.append(255 - thr_ad)
            except Exception:
                pass
            
            for process_img in results:
                # Upscale para ajudar o Tesseract em fontes pequenas
                # Usamos fator 3.0 para maior clareza
                sf = 4.0
                resized = cv2.resize(process_img, None, fx=sf, fy=sf, interpolation=cv2.INTER_CUBIC)
                try:
                    for psm in (6, 7, 11):
                        data = pytesseract.image_to_data(
                            resized,
                            output_type=pytesseract.Output.DICT,
                            config=(
                                f"--psm {int(psm)} "
                                "-c tessedit_char_whitelist=0123456789MmIiNnSs:/ "
                                "-c preserve_interword_spaces=1"
                            ),
                        )
                        if any(str(t).strip() for t in data.get("text", [])):
                            return data, sf
                except Exception:
                    continue
            return None, 1.0

        def _match_tf_token(target_num: str, t: str) -> bool:
            s = re.sub(r"[^0-9a-z]", "", str(t or "").lower())
            if not s:
                return False
            if target_num == "1":
                return s in {"1m", "1min", "im", "imin", "lm", "lmin"} or bool(re.search(r"(?:^|[^0-9])\d+im$", s))
            if target_num == "5":
                return s in {"5m", "5min", "sm", "smin"} or bool(re.search(r"(?:^|[^0-9])\d+sm$", s))
            if target_num == "15":
                return s in {"15m", "15min", "i5m", "i5min", "l5m", "l5min"}
            return s in {f"{target_num}m", f"{target_num}min"}

        def _extract_hhmm_candidates(text: str) -> list[str]:
            raw = str(text or "").strip()
            if not raw:
                return []
            out: list[str] = []
            for hh, mm in re.findall(r"([0-2]?\d)\s*[:hH]?\s*([0-5]\d)", raw):
                try:
                    h_i = int(hh)
                    m_i = int(mm)
                except Exception:
                    continue
                if 0 <= h_i <= 23 and 0 <= m_i <= 59:
                    norm = f"{h_i:02d}:{m_i:02d}"
                    if norm not in out:
                        out.append(norm)
            return out

        def _try_right_column_timeframe_click(target_num: str) -> Point | None:
            try:
                cw = int(crop.shape[1])
                ch = int(crop.shape[0])
                if cw <= 0 or ch <= 0:
                    return None
                x_cut = int(max(0, min(cw - 1, round(cw * 0.72))))
                right = crop[:, x_cut:cw]
                data_dict_r, scale_factor_r = _get_ocr_data(right)
                if not data_dict_r:
                    return None
                by_line_r: dict[tuple[int, int], list[int]] = {}
                n_r = len(data_dict_r.get("text", []))
                for i in range(n_r):
                    txt = str(data_dict_r["text"][i]).strip().lower()
                    if not txt:
                        continue
                    try:
                        block = int(data_dict_r.get("block_num", [0])[i])
                        line = int(data_dict_r.get("line_num", [0])[i])
                    except Exception:
                        block = 0
                        line = 0
                    by_line_r.setdefault((block, line), []).append(i)

                for _, idxs in by_line_r.items():
                    toks = [str(data_dict_r["text"][i]).strip() for i in idxs if str(data_dict_r["text"][i]).strip()]
                    if not toks:
                        continue
                    if not any(_match_tf_token(str(target_num), t) for t in toks):
                        continue
                    xs = []
                    ys = []
                    xe = []
                    ye = []
                    for i in idxs:
                        x = int(data_dict_r["left"][i])
                        y = int(data_dict_r["top"][i])
                        w = int(data_dict_r["width"][i])
                        h = int(data_dict_r["height"][i])
                        xs.append(x)
                        ys.append(y)
                        xe.append(x + w)
                        ye.append(y + h)
                    if not xs:
                        continue
                    bx0 = (min(xs) / float(scale_factor_r)) + float(x_cut)
                    by0 = (min(ys) / float(scale_factor_r))
                    bx1 = (max(xe) / float(scale_factor_r)) + float(x_cut)
                    by1 = (max(ye) / float(scale_factor_r))
                    cx = int((bx0 + bx1) / 2)
                    cy = int((by0 + by1) / 2)
                    return Point(x=int(left) + x0 + int(cx), y=int(top) + y0 + int(cy))
            except Exception:
                return None
            return None

        import re
        if mode == "binary":
            expiry_seconds = int(getattr(gui, "expiry_seconds", 0) or 0)
            now_dt = datetime.datetime.now()
            target_finish_dt = self._expected_binary_expiry_datetime(expiry_seconds, now=now_dt)
            if target_finish_dt is None or expiry_seconds <= 0:
                logger.info("OCR Expiracao Binaria: não foi possível calcular o horário mínimo.")
                return None
            target_finish = target_finish_dt.strftime("%H:%M")
            target_min_dt = target_finish_dt
            min_remaining_seconds = self._binary_min_remaining_seconds()
            max_remaining_seconds = self._binary_max_remaining_seconds(expiry_seconds)
            fallback_seen: list[str] = []
            for roi_label, rx0, ry0, rx1, ry1 in roi_candidates:
                local_crop = bgr[int(ry0) : int(ry1), int(rx0) : int(rx1)]
                data_dict, scale_factor = _get_ocr_data(local_crop)
                if not data_dict:
                    logger.info("OCR Expiracao Binaria: ROI %s sem texto OCR.", roi_label)
                    continue
                by_line_bin: dict[tuple[int, int], list[int]] = {}
                n_bin = len(data_dict.get("text", []))
                for i in range(n_bin):
                    txt = str(data_dict["text"][i]).strip()
                    if not txt:
                        continue
                    try:
                        block = int(data_dict.get("block_num", [0])[i])
                        line = int(data_dict.get("line_num", [0])[i])
                    except Exception:
                        block = 0
                        line = 0
                    by_line_bin.setdefault((block, line), []).append(i)

                seen_times: list[str] = []
                best_choice: tuple[datetime.datetime, Point, str] | None = None
                for _, idxs in by_line_bin.items():
                    token_items: list[tuple[int, int, int, int, str]] = []
                    for i in idxs:
                        txt = str(data_dict["text"][i]).strip()
                        if not txt:
                            continue
                        x = int(data_dict["left"][i]) / scale_factor
                        y = int(data_dict["top"][i]) / scale_factor
                        w = int(data_dict["width"][i]) / scale_factor
                        h = int(data_dict["height"][i]) / scale_factor
                        token_items.append((int(x), int(y), int(w), int(h), txt))
                    if not token_items:
                        continue
                    token_items.sort(key=lambda it: (it[0], it[1]))

                    line_times: list[tuple[str, int, int, int, int]] = []
                    for x, y, w, h, txt in token_items:
                        for cand in _extract_hhmm_candidates(txt):
                            line_times.append((cand, x, y, w, h))

                    if not line_times:
                        joined_line = " ".join(txt for _, _, _, _, txt in token_items)
                        for cand in _extract_hhmm_candidates(joined_line):
                            xs = [it[0] for it in token_items]
                            ys = [it[1] for it in token_items]
                            xe = [it[0] + it[2] for it in token_items]
                            ye = [it[1] + it[3] for it in token_items]
                            if xs and ys and xe and ye:
                                line_times.append((cand, min(xs), min(ys), max(xe) - min(xs), max(ye) - min(ys)))

                    if not line_times:
                        continue

                    for line_time, bx, by, bw, bh in sorted(line_times, key=lambda item: (item[1], item[2])):
                        if line_time not in seen_times:
                            seen_times.append(line_time)
                        try:
                            hh, mm = [int(v) for v in line_time.split(":")]
                        except Exception:
                            continue
                        candidate_dt = now_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
                        if candidate_dt < target_min_dt - datetime.timedelta(hours=12):
                            candidate_dt += datetime.timedelta(days=1)
                        if candidate_dt < target_min_dt:
                            continue
                        remaining_seconds = int((candidate_dt - now_dt).total_seconds())
                        if remaining_seconds < min_remaining_seconds:
                            continue
                        if max_remaining_seconds > 0 and remaining_seconds > max_remaining_seconds:
                            continue

                        cx = int(float(bx) + (float(bw) / 2.0))
                        cy = int(float(by) + (float(bh) / 2.0))
                        candidate_point = Point(x=int(left) + rx0 + cx, y=int(top) + ry0 + cy)
                        if best_choice is None or candidate_dt < best_choice[0]:
                            best_choice = (candidate_dt, candidate_point, line_time)

                if best_choice is not None:
                    chosen_pt = best_choice[1]
                    logger.info(
                        "OCR Expiracao Binaria: ROI=%s minimo=%s escolhido=%s clique=%s,%s restante=%ss faixa=%s-%ss vistos_roi_completo=%s",
                        roi_label,
                        target_finish,
                        best_choice[2],
                        int(chosen_pt.x),
                        int(chosen_pt.y),
                        int((best_choice[0] - now_dt).total_seconds()),
                        min_remaining_seconds,
                        max_remaining_seconds,
                        seen_times,
                    )
                    return chosen_pt
                fallback_seen.extend([t for t in seen_times if t not in fallback_seen])
                logger.info(
                    "OCR Expiracao Binaria: ROI=%s sem horario valido. vistos_roi_completo=%s",
                    roi_label,
                    seen_times,
                )

            logger.info(
                "OCR Expiracao Binaria: minimo=%s sem horario valido nas ROIs configuradas. vistos_roi_completo=%s",
                target_finish,
                fallback_seen,
            )
            return None

        x0 = int(roi_candidates[0][1])
        y0 = int(roi_candidates[0][2])
        data_dict, scale_factor = _get_ocr_data(crop)
        if not data_dict:
            return None

        target_label = str(gui.expiry_label).lower().strip()
        num_match = re.search(r"(\d+)", target_label)
        target_num = num_match.group(1) if num_match else None

        if target_num in {"1", "5", "15"} and selected_menu_roi is not None:
            pt_r = _try_right_column_timeframe_click(str(target_num))
            if pt_r is not None:
                logger.info("Selecionando expiração por OCR (coluna direita): %s", str(gui.expiry_label))
                return pt_r
        
        by_line: dict[tuple[int, int], list[int]] = {}
        n = len(data_dict.get("text", []))
        for i in range(n):
            txt = str(data_dict["text"][i]).strip().lower()
            if not txt:
                continue
            try:
                block = int(data_dict.get("block_num", [0])[i])
                line = int(data_dict.get("line_num", [0])[i])
            except Exception:
                block = 0
                line = 0
            by_line.setdefault((block, line), []).append(i)

        best_box = None
        for _, idxs in by_line.items():
            tokens = [str(data_dict["text"][i]).strip().lower() for i in idxs if str(data_dict["text"][i]).strip()]
            line_text = " ".join(tokens)
            
            match = False
            if target_label in line_text:
                match = True
            elif target_num:
                # Busca flexível por "5m", "5min", "5 m" ou até "sm" (erro comum de OCR para 5)
                if any(_match_tf_token(str(target_num), t) for t in tokens):
                    match = True
                else:
                    pass
            
            if not match:
                continue

            xs = []
            ys = []
            xe = []
            ye = []
            for i in idxs:
                x = int(data_dict["left"][i])
                y = int(data_dict["top"][i])
                w = int(data_dict["width"][i])
                h = int(data_dict["height"][i])
                xs.append(x)
                ys.append(y)
                xe.append(x + w)
                ye.append(y + h)
            
            if not xs:
                continue
            # Ajusta de volta para a escala original (1.0x)
            box = (min(xs)/scale_factor, min(ys)/scale_factor, max(xe)/scale_factor, max(ye)/scale_factor)
            best_box = box
            break

        if best_box is None:
            try:
                if selected_menu_roi is not None and target_num in {"1", "5", "15"}:
                    idx = None
                    if target_num == "1":
                        try:
                            all_tokens = [
                                str(t).strip().lower()
                                for t in data_dict.get("text", [])
                                if str(t).strip()
                            ]
                            norm_all = [re.sub(r"[^0-9a-z]", "", t) for t in all_tokens]
                            has_1m = any(
                                re.search(r"(?:^|[^0-9])(1m|1min|im|imin|lm|lmin)$", t) or re.search(r"\d+im$", t)
                                for t in norm_all
                            )
                        except Exception:
                            has_1m = False
                        if has_1m:
                            idx = 0
                    elif target_num == "5":
                        idx = 1
                    elif target_num == "15":
                        idx = 2
                    if idx is None:
                        raise RuntimeError("no-fallback-row")
                    h = int(y1) - int(y0)
                    w = int(x1) - int(x0)
                    if h > 0 and w > 0:
                        row_h = float(h) / 3.0
                        cy = float(y0) + (row_h * (float(int(idx)) + 0.5))
                        cx = float(x0) + (float(w) * 0.50)
                        logger.info(
                            "OCR Expiracao: fallback por linha (target=%s) idx=%d roi=%s",
                            str(target_label),
                            int(idx),
                            f"{int(x0)},{int(y0)},{int(w)},{int(h)}",
                        )
                        return Point(x=int(left) + int(cx), y=int(top) + int(cy))
            except Exception:
                pass
            # Log informativo das linhas detectadas para ajudar o suporte
            detected_lines = [" ".join(str(data_dict["text"][i]).strip() for i in idxs) for _, idxs in by_line.items()]
            if detected_lines:
                logger.info("OCR Expiracao: Nao encontrou '%s'. Visto na tela: %s", target_label, detected_lines)
            return None

        # Ponto central do box (já convertido para 1.0x)
        bx0, by0, bx1, by1 = best_box
        cx = int((bx0 + bx1) / 2)
        cy = int((by0 + by1) / 2)
        return Point(x=int(left) + x0 + cx, y=int(top) + y0 + cy)


def _click(pt: Point) -> None:
    if _EMERGENCY_STOP.is_set() or emergency_stop_pressed():
        request_emergency_stop()
        raise KeyboardInterrupt()
    
    # Pequena pausa antes de cada clique
    time.sleep(0.05)
    left_click(pt.x, pt.y)
    
    delay = float(_CLICK_DELAY_SECONDS or 0.0)
    if delay > 0.0:
        time.sleep(delay)


def _format_stake(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(value).replace(",", ".")


def _decide_action(
    prev_price_y: int,
    price_y: int,
    support_y: int | None,
    resistance_y: int | None,
    tolerance_px: int,
    require_entry: bool,
) -> tuple[str, str] | None:
    candidates: list[tuple[str, str, int]] = []

    if support_y is not None:
        prev_delta = prev_price_y - support_y
        delta = price_y - support_y
        if _touched(prev_delta, delta, tolerance_px, require_entry=require_entry):
            candidates.append(("call", "tocou suporte", abs(delta)))

    if resistance_y is not None:
        prev_delta = prev_price_y - resistance_y
        delta = price_y - resistance_y
        if _touched(prev_delta, delta, tolerance_px, require_entry=require_entry):
            candidates.append(("put", "tocou resistência", abs(delta)))

    if not candidates:
        return None

    candidates.sort(key=lambda x: x[2])
    direction, reason, _ = candidates[0]
    return direction, reason


def _round_money(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _gale1_stake_bonus_percent(state: object) -> float:
    try:
        return max(0.0, float(getattr(state, "gale1_stake_bonus_percent", 20.0) or 0.0))
    except Exception:
        return 20.0


def _gale1_stake_from_loss(loss_stake: float, bonus_percent: float) -> float:
    """Valor da reentrada = mão que deu LOSS + bônus %."""
    factor = 1.0 + max(0.0, float(bonus_percent)) / 100.0
    return _round_money(max(0.01, float(loss_stake)) * factor)


def _gale1_loss_stake_from_gale(gale_stake: float, bonus_percent: float) -> float:
    """Inverso: recupera a mão original a partir do valor da reentrada."""
    factor = 1.0 + max(0.0, float(bonus_percent)) / 100.0
    if factor <= 0:
        return _round_money(max(0.01, float(gale_stake)))
    return _round_money(max(0.01, float(gale_stake)) / factor)


def _soros_gale_level_base_from_current_stake(current_stake: float, payout_rate: float, hand: int) -> float:
    safe_current = max(0.01, float(current_stake))
    safe_payout = max(0.0, float(payout_rate))
    current_hand = 2 if int(hand) >= 2 else 1
    if current_hand == 1:
        return _round_money(safe_current)
    divisor = max(0.01, 1.0 + safe_payout)
    return _round_money(safe_current / divisor)


def _soros_gale_next_level_base_stake(total_failed_level_risk: float) -> float:
    return _round_money(max(0.01, float(total_failed_level_risk)) / 2.0)


def _soros_gale_level_values(initial_stake: float, payout_rate: float, target_level: int) -> tuple[float, float, float]:
    safe_initial = max(0.01, float(initial_stake))
    safe_payout = max(0.0, float(payout_rate))
    safe_level = max(1, int(target_level))
    accumulated_failed_first_hands = 0.0
    m1 = _round_money(safe_initial)
    for level in range(1, safe_level + 1):
        if level == 1:
            m1 = _round_money(safe_initial)
        else:
            m1 = _round_money(accumulated_failed_first_hands / 2.0)
        accumulated_failed_first_hands += m1
    lucro1 = _round_money(m1 * safe_payout)
    m2 = _round_money(m1 + lucro1)
    return m1, m2, m1


def _resolve_strategy_mode(state: object) -> str:
    mode = str(getattr(state, "strategy_mode", "") or "").strip().lower()
    if mode == "mao_fixa":
        mode = "fixed_hand"
    if mode in {"classic", "fixed_hand", "soros_gale", "soros_100", "meta_dias", "signal_recovery", "soros_n2"}:
        return mode
    return "soros_gale" if bool(getattr(state, "soros_gale_enabled", False)) else "classic"


def _brt_today() -> str:
    """Data civil em horário de Brasília (America/Sao_Paulo)."""
    try:
        from zoneinfo import ZoneInfo

        return datetime.datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d")
    except Exception:
        # Fallback aproximado: UTC-3
        return (datetime.datetime.utcnow() - datetime.timedelta(hours=3)).strftime("%Y-%m-%d")


def _strategy_soros_n2_paused(state: object) -> bool:
    if _resolve_strategy_mode(state) != "soros_n2":
        return False
    return bool(getattr(state, "soros_n2_daily_done", False))


def _soros_n2_level_base(
    initial_stake: float,
    *,
    gale_level: int = 1,
    gale_multiplier: float = 2.0,
) -> float:
    """Mão base do nível atual (Nível 1 = initial; Nível N = initial * mult^(N-1))."""
    base = max(0.01, float(initial_stake))
    lvl = max(1, int(gale_level or 1))
    mult = max(1.0, float(gale_multiplier or 2.0))
    if lvl <= 1:
        return _round_money(base)
    return _round_money(base * (mult ** (lvl - 1)))


def build_soros_n2_start_kv(
    *,
    initial_stake: float,
    stop_win_cycles: int = 2,
    stop_loss_consec: int = 2,
    stop_loss_day: int = 3,
    stop_win_enabled: bool = True,
    stop_loss_enabled: bool = True,
    gale_enabled: bool = True,
    gale_trigger_losses: int = 4,
    gale_multiplier: float = 2.0,
    gale_max_level: int = 2,
    gale_stop_on_elevated_loss: bool = True,
    enabled: bool = True,
) -> dict[str, object]:
    stake = max(0.01, float(initial_stake))
    today = _brt_today()
    gale_on = bool(gale_enabled)
    trigger = max(1, int(gale_trigger_losses))
    mult = max(1.0, float(gale_multiplier))
    max_lvl = max(2, int(gale_max_level))
    sw_on = bool(stop_win_enabled)
    sl_on = bool(stop_loss_enabled)
    # Sem Stop Loss do dia, o loss elevado nunca encerra a sessão.
    stop_elev = bool(gale_stop_on_elevated_loss) and sl_on
    if sw_on:
        sw_txt = f"Stop Win={max(1, int(stop_win_cycles))} ciclos"
    else:
        sw_txt = "Stop Win=OFF (não encerra)"
    if gale_on:
        stop_txt = (
            f"loss no Nv{max_lvl} = Stop Loss do dia"
            if stop_elev
            else f"loss no Nv{max_lvl} = volta à mão base (sem encerrar)"
        )
        risk_txt = (
            f"SorosGale ON: após {trigger} losses Passo1 eleva mão x{mult:.1f} "
            f"(máx Nv{max_lvl}); {stop_txt}."
        )
    elif sl_on:
        risk_txt = (
            f"Stop Loss={max(1, int(stop_loss_consec))} losses Passo1 seguidos "
            f"(máx {max(1, int(stop_loss_day))}/dia)."
        )
    else:
        risk_txt = "Stop Loss=OFF (não encerra)."
    return {
        "enabled": bool(enabled),
        "strategy_mode": "soros_n2",
        "initial_stake": float(stake),
        "current_stake": float(stake),
        "soros_pending": False,
        "soros_n2_hand": 1,
        "soros_n2_stop_win_cycles": max(1, int(stop_win_cycles)),
        "soros_n2_stop_loss_consec": max(1, int(stop_loss_consec)),
        "soros_n2_stop_loss_day": max(1, int(stop_loss_day)),
        "soros_n2_stop_win_enabled": sw_on,
        "soros_n2_stop_loss_enabled": sl_on,
        "soros_n2_cycles_today": 0,
        "soros_n2_step1_losses_today": 0,
        "soros_n2_step1_consec": 0,
        "soros_n2_day_date": today,
        "soros_n2_day_profit": 0.0,
        "soros_n2_daily_done": False,
        "soros_n2_daily_done_reason": "",
        "soros_n2_auto_resume_pending": False,
        "soros_n2_gale_enabled": gale_on,
        "soros_n2_gale_trigger_losses": trigger,
        "soros_n2_gale_multiplier": float(mult),
        "soros_n2_gale_level": 1,
        "soros_n2_gale_max_level": max_lvl,
        "soros_n2_gale_stop_on_elevated_loss": bool(gale_stop_on_elevated_loss),
        "session_profit": 0.0,
        "consecutive_losses": 0,
        "consecutive_wins": 0,
        "next_step_description": (
            f"Soros N2: Passo 1 ($ {stake:.2f}). {sw_txt} | {risk_txt}"
        ),
    }


def build_soros_n2_resume_kv(state: object) -> dict[str, object]:
    """Religa Soros N2 no novo dia BRT (zera contadores do dia)."""
    stake = max(0.01, float(getattr(state, "initial_stake", 2.0) or 2.0))
    today = _brt_today()
    sw = max(1, int(getattr(state, "soros_n2_stop_win_cycles", 2) or 2))
    slc = max(1, int(getattr(state, "soros_n2_stop_loss_consec", 2) or 2))
    sld = max(1, int(getattr(state, "soros_n2_stop_loss_day", 3) or 3))
    sw_on = bool(getattr(state, "soros_n2_stop_win_enabled", True))
    sl_on = bool(getattr(state, "soros_n2_stop_loss_enabled", True))
    gale_on = bool(getattr(state, "soros_n2_gale_enabled", True))
    trigger = max(1, int(getattr(state, "soros_n2_gale_trigger_losses", 4) or 4))
    mult = max(1.0, float(getattr(state, "soros_n2_gale_multiplier", 2.0) or 2.0))
    max_lvl = max(2, int(getattr(state, "soros_n2_gale_max_level", 2) or 2))
    stop_elev = bool(getattr(state, "soros_n2_gale_stop_on_elevated_loss", True))
    return {
        "enabled": True,
        "strategy_mode": "soros_n2",
        "current_stake": float(stake),
        "initial_stake": float(stake),
        "soros_pending": False,
        "soros_n2_hand": 1,
        "soros_n2_cycles_today": 0,
        "soros_n2_step1_losses_today": 0,
        "soros_n2_step1_consec": 0,
        "soros_n2_day_date": today,
        "soros_n2_day_profit": 0.0,
        "soros_n2_daily_done": False,
        "soros_n2_daily_done_reason": "",
        "soros_n2_auto_resume_pending": False,
        "soros_n2_stop_win_cycles": sw,
        "soros_n2_stop_loss_consec": slc,
        "soros_n2_stop_loss_day": sld,
        "soros_n2_stop_win_enabled": sw_on,
        "soros_n2_stop_loss_enabled": sl_on,
        "soros_n2_gale_enabled": gale_on,
        "soros_n2_gale_trigger_losses": trigger,
        "soros_n2_gale_multiplier": float(mult),
        "soros_n2_gale_level": 1,
        "soros_n2_gale_max_level": max_lvl,
        "soros_n2_gale_stop_on_elevated_loss": stop_elev,
        "session_profit": 0.0,
        "consecutive_losses": 0,
        "consecutive_wins": 0,
        "next_step_description": (
            f"Soros N2: novo dia BRT {today}. Passo 1 ($ {stake:.2f}). "
            f"SW={'ON ' + str(sw) if sw_on else 'OFF'} | "
            + (
                f"SorosGale ON (gatilho {trigger}, x{mult:.1f}, máx Nv{max_lvl})."
                if gale_on
                else (f"SL={'ON' if sl_on else 'OFF'}.")
            )
        ),
    }


def try_auto_resume_soros_n2(config_path: str | None = None) -> bool:
    """Religa Soros N2 após 00:00 BRT se o dia anterior encerrou por Stop Win/Loss."""
    path = str(config_path or _runtime_config_path() or "config.toml")
    try:
        from .config import load_config
        from .ui import ConfigTomlEditor

        cfg = load_config(path)
        st = cfg.strategy_state
        mode = str(getattr(st, "strategy_mode", "") or "").strip().lower()
        if mode != "soros_n2":
            return False
        pending = bool(getattr(st, "soros_n2_auto_resume_pending", False))
        daily_done = bool(getattr(st, "soros_n2_daily_done", False))
        enabled = bool(getattr(st, "enabled", False))
        if not pending and not (daily_done and not enabled):
            return False
        today = _brt_today()
        day_date = str(getattr(st, "soros_n2_day_date", "") or "")
        if day_date and day_date >= today:
            return False

        try:
            clear_emergency_stop()
        except Exception:
            pass

        kv = build_soros_n2_resume_kv(st)
        ConfigTomlEditor(path).save_strategy_state_kv(kv)
        logger.warning(
            "SOROS N2: religamento automático após 00:00 BRT — estratégia ligada de novo (dia %s).",
            today,
        )
        return True
    except Exception as exc:
        logger.error("Soros N2: falha no religamento automático: %s", exc)
        return False


def wait_soros_n2_auto_resume(
    config_path: str | None = None,
    *,
    poll_seconds: float = 60.0,
) -> bool:
    """Aguarda 00:00 BRT e religa Soros N2. Retorna True se religou."""
    path = str(config_path or _runtime_config_path() or "config.toml")
    poll = max(15.0, float(poll_seconds or 60.0))
    logged_wait = False
    while True:
        try:
            from .config import load_config

            cfg = load_config(path)
            st = cfg.strategy_state
            mode = str(getattr(st, "strategy_mode", "") or "").strip().lower()
            if mode != "soros_n2":
                return False
            pending = bool(getattr(st, "soros_n2_auto_resume_pending", False))
            daily_done = bool(getattr(st, "soros_n2_daily_done", False))
            enabled = bool(getattr(st, "enabled", False))
            if not pending and not (daily_done and not enabled):
                return False
            if try_auto_resume_soros_n2(path):
                return True
            if not logged_wait:
                logger.warning(
                    "SOROS N2: aguardando 00:00 BRT para religar (dia atual=%s, last=%s).",
                    _brt_today(),
                    str(getattr(st, "soros_n2_day_date", "") or "-"),
                )
                logged_wait = True
        except Exception as exc:
            logger.error("Soros N2 wait auto-resume: %s", exc)
        time.sleep(poll)


def _signal_recovery_bonus_amount(state: object) -> float:
    """Bônus em $ legado (somado depois do cálculo com payout)."""
    try:
        return max(0.0, float(getattr(state, "signal_recovery_bonus", 0.0) or 0.0))
    except Exception:
        return 0.0


def _signal_recovery_bonus_percent(state: object) -> float:
    try:
        return max(0.0, float(getattr(state, "signal_recovery_bonus_percent", 0.0) or 0.0))
    except Exception:
        return 0.0


def _signal_recovery_next_stake(
    initial: float,
    loss_to_recover: float,
    *,
    payout_rate: float = 0.85,
    bonus_percent: float = 0.0,
    bonus_money: float = 0.0,
) -> float:
    """
    Próxima entrada na recuperação (próximo sinal).

    Sem prejuízo: mão normal (valor inicial).
    Com prejuízo: (prejuízo + lucro_alvo) / payout, onde lucro_alvo = valor inicial.
    Assim, no WIN: lucro bruto - prejuízo = valor da entrada inicial (ex.: $ 2).
    Bônus % multiplica essa mão; bônus $ (legado) soma no final.
    """
    base = max(0.01, float(initial))
    loss = max(0.0, float(loss_to_recover))
    payout = max(0.01, min(0.99, float(payout_rate or 0.85)))
    pct = max(0.0, float(bonus_percent or 0.0))
    extra = max(0.0, float(bonus_money or 0.0))
    if loss <= 0.0:
        return _round_money(base)
    # stake * payout - loss == base  =>  stake = (loss + base) / payout
    target_profit = base  # lucro líquido desejado = valor da entrada inicial
    stake = (loss + target_profit) / payout
    if pct > 0.0:
        stake = stake * (1.0 + pct / 100.0)
    stake = stake + extra
    return _round_money(max(base, stake))


def _meta_dias_daily_pct(initial: float, target: float, days: int) -> float:
    bank0 = max(0.01, float(initial))
    bank_t = max(bank0, float(target))
    n = max(1, int(days))
    if bank_t <= bank0:
        return 0.0
    try:
        return float((bank_t / bank0) ** (1.0 / float(n)) - 1.0)
    except Exception:
        return 0.0


def _meta_dias_cycle_profit_factor(payout_rate: float) -> float:
    """Lucro de um ciclo WIN (mão + soros) como múltiplo da mão base."""
    p = max(0.01, float(payout_rate))
    return float(p * (2.0 + p))


def _meta_dias_calc_base_stake(
    *,
    daily_goal: float,
    ops_per_day: int,
    payout_rate: float,
) -> float:
    factor = _meta_dias_cycle_profit_factor(payout_rate)
    goal = max(0.0, float(daily_goal))
    if factor <= 0 or goal <= 0:
        return 0.01
    ops = max(0, int(ops_per_day))
    per_op = goal / float(ops) if ops > 0 else goal
    return max(0.01, _round_money(per_op / factor))


def _meta_dias_plan_snapshot(
    *,
    bank_initial: float,
    bank_target: float,
    days: int,
    ops_per_day: int,
    payout_rate: float,
    current_bank: float | None = None,
    day_index: int = 1,
) -> dict[str, float | int]:
    daily_pct = _meta_dias_daily_pct(bank_initial, bank_target, days)
    bank = float(bank_initial if current_bank is None else current_bank)
    idx = max(1, min(int(days), int(day_index)))
    # Meta do dia: crescimento composto sobre a banca atual (replaneja o restante).
    days_left = max(1, int(days) - idx + 1)
    remaining_target = max(bank, float(bank_target))
    if bank > 0 and remaining_target > bank and days_left > 0:
        day_pct = _meta_dias_daily_pct(bank, remaining_target, days_left)
    else:
        day_pct = daily_pct
    day_goal = _round_money(bank * day_pct)
    base_stake = _meta_dias_calc_base_stake(
        daily_goal=day_goal,
        ops_per_day=ops_per_day,
        payout_rate=payout_rate,
    )
    return {
        "daily_pct": float(daily_pct),
        "day_pct": float(day_pct),
        "day_goal": float(day_goal),
        "base_stake": float(base_stake),
        "day_index": int(idx),
        "days_left": int(days_left),
        "total_goal_profit": float(_round_money(max(0.0, float(bank_target) - float(bank_initial)))),
    }


def _meta_dias_build_plan_kv(
    *,
    bank_initial: float,
    bank_target: float,
    days: int,
    ops_per_day: int,
    payout_rate: float,
    reset_progress: bool = True,
) -> dict[str, object]:
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    snap = _meta_dias_plan_snapshot(
        bank_initial=bank_initial,
        bank_target=bank_target,
        days=days,
        ops_per_day=ops_per_day,
        payout_rate=payout_rate,
        current_bank=bank_initial if reset_progress else None,
        day_index=1,
    )
    base_stake = float(snap["base_stake"])
    kv: dict[str, object] = {
        "strategy_mode": "meta_dias",
        "soros_gale_enabled": False,
        "meta_bank_initial": float(bank_initial),
        "meta_bank_target": float(bank_target),
        "meta_days": int(days),
        "meta_ops_per_day": int(ops_per_day),
        "meta_day_pct": float(snap["day_pct"]),
        "meta_day_goal": float(snap["day_goal"]),
        "meta_base_stake": float(base_stake),
        "initial_stake": float(base_stake),
        "current_stake": float(base_stake),
        "meta_soros_pending": False,
        "meta_awaiting_gale": False,
        "soros_pending": False,
        "next_step_description": (
            f"Meta em dias: mão base $ {base_stake:.2f} | "
            f"meta do dia $ {float(snap['day_goal']):.2f} ({float(snap['day_pct']) * 100:.2f}%)"
        ),
    }
    if reset_progress:
        kv.update(
            {
                "meta_start_date": today,
                "meta_day_date": today,
                "meta_day_index": 1,
                "meta_day_profit": 0.0,
                "meta_day_ops": 0,
                "meta_current_bank": float(bank_initial),
                "meta_daily_done": False,
                "meta_plan_done": False,
                "meta_auto_resume_pending": False,
                "session_profit": 0.0,
                "consecutive_losses": 0,
                "consecutive_wins": 0,
            }
        )
    return kv


def _strategy_meta_paused(state: object) -> bool:
    if _resolve_strategy_mode(state) != "meta_dias":
        return False
    return bool(getattr(state, "meta_daily_done", False) or getattr(state, "meta_plan_done", False))


def build_meta_dias_resume_kv(
    state: object,
    *,
    payout_rate: float,
    today: str | None = None,
) -> tuple[dict[str, object], str]:
    """Monta KV + mensagem WhatsApp para religar Meta em dias (novo dia ou manual)."""
    today_s = str(today or datetime.datetime.now().strftime("%Y-%m-%d"))
    day_date = str(getattr(state, "meta_day_date", "") or "")
    day_index = max(1, int(getattr(state, "meta_day_index", 1) or 1))
    days = max(1, int(getattr(state, "meta_days", 30) or 30))
    was_daily_done = bool(getattr(state, "meta_daily_done", False))
    new_day = bool(day_date and day_date != today_s)
    if new_day:
        day_index = min(days, day_index + 1)
    bank0 = float(getattr(state, "meta_bank_initial", 1000.0) or 1000.0)
    target = float(getattr(state, "meta_bank_target", bank0) or bank0)
    bank = float(getattr(state, "meta_current_bank", bank0) or bank0)
    ops = max(0, int(getattr(state, "meta_ops_per_day", 0) or 0))
    snap = _meta_dias_plan_snapshot(
        bank_initial=bank0,
        bank_target=target,
        days=days,
        ops_per_day=ops,
        payout_rate=float(payout_rate),
        current_bank=bank,
        day_index=day_index,
    )
    kv: dict[str, object] = {
        "enabled": True,
        "strategy_mode": "meta_dias",
        "meta_day_date": today_s,
        "meta_day_index": int(day_index),
        "meta_day_profit": 0.0,
        "meta_day_ops": 0,
        "meta_daily_done": False,
        "meta_plan_done": False,
        "meta_auto_resume_pending": False,
        "meta_soros_pending": False,
        "meta_awaiting_gale": False,
        "meta_day_goal": float(snap["day_goal"]),
        "meta_day_pct": float(snap["day_pct"]),
        "meta_base_stake": float(snap["base_stake"]),
        "initial_stake": float(snap["base_stake"]),
        "current_stake": float(snap["base_stake"]),
        "session_profit": 0.0,
        "consecutive_losses": 0,
        "consecutive_wins": 0,
        "soros_pending": False,
        "next_step_description": (
            f"Meta em dias: religado dia {day_index}/{days}. "
            f"Mão base $ {float(snap['base_stake']):.2f}"
        ),
    }
    wa = _build_meta_dias_resume_whatsapp_message(
        day_index=int(day_index),
        days=int(days),
        day_goal=float(snap["day_goal"]),
        day_pct=float(snap["day_pct"]),
        current_bank=float(bank),
        bank_initial=float(bank0),
        bank_target=float(target),
        base_stake=float(snap["base_stake"]),
        ops_per_day=int(ops),
        new_day=bool(new_day or was_daily_done),
    )
    return kv, wa


def try_auto_resume_meta_dias(config_path: str | None = None) -> bool:
    """
    Religa Meta em dias na virada do dia civil se meta_auto_resume_pending.
    Retorna True se religou agora.
    """
    path = str(config_path or _runtime_config_path() or "config.toml")
    try:
        from .config import load_config
        from .ui import ConfigTomlEditor

        cfg = load_config(path)
        st = cfg.strategy_state
        mode = str(getattr(st, "strategy_mode", "") or "").strip().lower()
        if mode != "meta_dias":
            return False
        if bool(getattr(st, "meta_plan_done", False)):
            if bool(getattr(st, "meta_auto_resume_pending", False)):
                ConfigTomlEditor(path).save_strategy_state_kv({"meta_auto_resume_pending": False})
            return False
        pending = bool(getattr(st, "meta_auto_resume_pending", False))
        daily_done = bool(getattr(st, "meta_daily_done", False))
        enabled = bool(getattr(st, "enabled", False))
        if not pending and not (daily_done and not enabled):
            return False
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        day_date = str(getattr(st, "meta_day_date", "") or "")
        if day_date and day_date >= today:
            return False

        try:
            clear_emergency_stop()
        except Exception:
            pass

        payout = float(getattr(cfg, "payout", 0.85) or 0.85)
        kv, wa = build_meta_dias_resume_kv(st, payout_rate=payout, today=today)
        ConfigTomlEditor(path).save_strategy_state_kv(kv)
        try:
            _send_meta_dias_whatsapp_text(wa)
        except Exception as exc:
            logger.warning("WhatsApp Meta Dias (auto-religar): %s", exc)
        logger.warning(
            "META EM DIAS: religamento automático no novo dia — estratégia ligada de novo."
        )
        return True
    except Exception as exc:
        logger.error("Meta em dias: falha no religamento automático: %s", exc)
        return False


def wait_meta_dias_auto_resume(
    config_path: str | None = None,
    *,
    poll_seconds: float = 60.0,
) -> bool:
    """
    Bloqueia até o próximo dia e religa Meta em dias (se pending).
    Retorna True se religou; False se pending foi cancelado / meta total.
    """
    path = str(config_path or _runtime_config_path() or "config.toml")
    poll = max(15.0, float(poll_seconds or 60.0))
    logged_wait = False
    while True:
        try:
            from .config import load_config

            cfg = load_config(path)
            st = cfg.strategy_state
            mode = str(getattr(st, "strategy_mode", "") or "").strip().lower()
            if mode != "meta_dias":
                return False
            if bool(getattr(st, "meta_plan_done", False)):
                return False
            pending = bool(getattr(st, "meta_auto_resume_pending", False))
            daily_done = bool(getattr(st, "meta_daily_done", False))
            enabled = bool(getattr(st, "enabled", False))
            if not pending and not (daily_done and not enabled):
                return False
            if try_auto_resume_meta_dias(path):
                return True
            if not logged_wait:
                day_date = str(getattr(st, "meta_day_date", "") or "")
                logger.warning(
                    "META EM DIAS: pausado até o próximo dia (meta_day_date=%s). "
                    "Religamento automático ativo.",
                    day_date or "?",
                )
                logged_wait = True
        except Exception as exc:
            logger.warning("Meta em dias: espera de religamento: %s", exc)
        time.sleep(poll)


def _build_meta_dias_whatsapp_message(
    *,
    result: str,
    trade_profit: float,
    next_stake: float,
    description: str,
    day_profit: float,
    day_goal: float,
    day_ops: int,
    ops_per_day: int,
    day_index: int,
    days: int,
    current_bank: float,
    bank_initial: float,
    bank_target: float,
    daily_done: bool,
    plan_done: bool,
) -> str:
    result_label = str(result or "").strip().upper()
    day_pct_done = 0.0 if day_goal <= 0 else max(0.0, min(999.0, (day_profit / day_goal) * 100.0))
    total_need = max(0.01, float(bank_target) - float(bank_initial))
    total_have = float(current_bank) - float(bank_initial)
    total_pct = max(0.0, min(999.0, (total_have / total_need) * 100.0))
    ops_txt = f"{int(day_ops)}"
    if int(ops_per_day) > 0:
        ops_txt = f"{int(day_ops)}/{int(ops_per_day)}"
    status = "em andamento"
    if plan_done:
        status = "META TOTAL ATINGIDA — ROBO DESLIGADO"
    elif daily_done:
        status = "META DO DIA ATINGIDA — ROBO DESLIGADO"
    lines = [
        "ROBO META EM DIAS\n"
        f"Resultado: {result_label} ({_format_profit_status(trade_profit)})\n"
        f"Dia {int(day_index)}/{int(days)} | Ops: {ops_txt}\n"
        f"Meta do dia: $ {float(day_profit):.2f} / $ {float(day_goal):.2f} ({day_pct_done:.1f}%)\n"
        f"Meta total: $ {float(current_bank):.2f} / $ {float(bank_target):.2f} ({total_pct:.1f}%)\n"
        f"Status: {status}\n"
    ]
    if daily_done or plan_done:
        lines.append(
            "Acao: estrategia desligada e websocket parado.\n"
            "Ligue novamente na aba Estrategias no proximo dia.\n"
        )
    else:
        lines.append(f"Proxima entrada: $ {float(next_stake):.2f}\n")
    lines.append(f"{str(description or '').strip()}")
    return "".join(lines)


def _send_meta_dias_whatsapp_text(message: str) -> None:
    """Envia texto livre via WhatsApp (mesmas credenciais do Soros Gale / Meta Dias)."""
    try:
        from .mt5_log_publisher import _parse_whatsapp_targets, _send_whatsapp_via_zapi
    except Exception as exc:
        logger.error("WhatsApp Meta Dias: falha ao importar Z-API: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_importacao",
            message="",
            detail=str(exc),
            sent_count=0,
            error_count=1,
        )
        return

    settings = _load_soros_gale_whatsapp_settings()
    targets = _parse_whatsapp_targets(str(settings.get("whatsapp_numbers_csv") or ""))
    if not targets:
        _save_soros_gale_whatsapp_status(
            status="sem_destino",
            message="",
            detail="Nenhum numero WhatsApp configurado",
            sent_count=0,
            error_count=1,
        )
        return

    msg = str(message or "").strip()
    if not msg:
        return
    try:
        sent_count, error_count = _send_whatsapp_via_zapi(
            base_url=str(settings.get("zapi_base_url") or ""),
            verify_ssl=bool(settings.get("zapi_verify_ssl", False)),
            instance_id=str(settings.get("zapi_instance_id") or ""),
            instance_token=str(settings.get("zapi_instance_token") or ""),
            client_token=str(settings.get("zapi_client_token") or ""),
            target_numbers=targets,
            message=msg,
            timeout_seconds=8.0,
        )
        _save_soros_gale_whatsapp_status(
            status="enviado" if sent_count > 0 and error_count == 0 else "erro_envio",
            message=msg,
            detail=f"sent={sent_count} errors={error_count}",
            sent_count=int(sent_count),
            error_count=int(error_count),
        )
    except Exception as exc:
        logger.error("WhatsApp Meta Dias: falha no envio: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_envio",
            message=msg,
            detail=str(exc),
            sent_count=0,
            error_count=max(1, len(targets)),
        )


def _build_meta_dias_resume_whatsapp_message(
    *,
    day_index: int,
    days: int,
    day_goal: float,
    day_pct: float,
    current_bank: float,
    bank_initial: float,
    bank_target: float,
    base_stake: float,
    ops_per_day: int,
    new_day: bool,
) -> str:
    total_need = max(0.01, float(bank_target) - float(bank_initial))
    total_have = float(current_bank) - float(bank_initial)
    total_pct = max(0.0, min(999.0, (total_have / total_need) * 100.0))
    ops_txt = "ate a meta" if int(ops_per_day) <= 0 else str(int(ops_per_day))
    header = "ROBO META EM DIAS — RELIGADO"
    if new_day:
        header = "ROBO META EM DIAS — NOVO DIA (RELIGADO)"
    return (
        f"{header}\n"
        f"Dia {int(day_index)}/{int(days)}\n"
        f"Meta do dia: $ {float(day_goal):.2f} ({float(day_pct) * 100:.3f}%)\n"
        f"Ops planejadas: {ops_txt}\n"
        f"Banca atual: $ {float(current_bank):.2f}\n"
        f"Meta total: $ {float(current_bank):.2f} / $ {float(bank_target):.2f} ({total_pct:.1f}%)\n"
        f"Mao base: $ {float(base_stake):.2f}\n"
        "Status: estrategia ligada e pronta para sinais."
    )


def _send_meta_dias_whatsapp_update(**kwargs) -> None:
    message = _build_meta_dias_whatsapp_message(**kwargs)
    _send_meta_dias_whatsapp_text(message)


def _soros100_base_stake(initial_stake: float, negative_cycles: int) -> float:
    safe_initial = max(0.01, float(initial_stake))
    cycle_count = max(0, int(negative_cycles))
    if cycle_count >= 6:
        factor = 2.0
    elif cycle_count >= 4:
        factor = 1.5
    else:
        factor = 1.0
    return _round_money(safe_initial * factor)


def _soros100_max_negative_cycles() -> int:
    return 8


def _runtime_config_path() -> str:
    configured = str(os.environ.get("ROBO_CONFIG_PATH", "") or "").strip()
    return configured or "config.toml"


def _load_local_soros_gale_whatsapp_settings() -> dict[str, object]:
    try:
        from .config import load_config

        cfg = load_config(_runtime_config_path())
        gui = getattr(cfg, "gui", None)
        if gui is None:
            return {}
        return {
            "whatsapp_numbers_csv": str(getattr(gui, "soros_gale_whatsapp_numbers_csv", "") or "").strip(),
            "zapi_base_url": str(getattr(gui, "soros_gale_zapi_base_url", "") or "").strip(),
            "zapi_verify_ssl": bool(getattr(gui, "soros_gale_zapi_verify_ssl", False)),
            "zapi_instance_id": str(getattr(gui, "soros_gale_zapi_instance_id", "") or "").strip(),
            "zapi_instance_token": str(getattr(gui, "soros_gale_zapi_instance_token", "") or "").strip(),
            "zapi_client_token": str(getattr(gui, "soros_gale_zapi_client_token", "") or "").strip(),
        }
    except Exception as exc:
        logger.error("WhatsApp Soros Gale: erro ao ler config local: %s", exc)
        return {}


def _load_legacy_iceberg_whatsapp_settings() -> dict[str, object]:
    settings_path = Path.cwd() / "mt5_log_publisher_ui.json"
    if not settings_path.exists():
        return {}
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.error("WhatsApp Soros Gale: erro ao ler %s: %s", settings_path, exc)
        return {}
    return raw if isinstance(raw, dict) else {}


def _load_soros_gale_whatsapp_settings() -> dict[str, object]:
    local_settings = _load_local_soros_gale_whatsapp_settings()
    if any(
        str(local_settings.get(key) or "").strip()
        for key in (
            "whatsapp_numbers_csv",
            "zapi_base_url",
            "zapi_instance_id",
            "zapi_instance_token",
            "zapi_client_token",
        )
    ):
        return local_settings
    return _load_legacy_iceberg_whatsapp_settings()


def _soros_gale_whatsapp_status_path() -> Path:
    return Path.cwd() / "soros_gale_whatsapp_status.json"


def _save_soros_gale_whatsapp_status(
    *,
    status: str,
    message: str,
    detail: str = "",
    sent_count: int = 0,
    error_count: int = 0,
) -> None:
    payload = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": str(status or "").strip(),
        "detail": str(detail or "").strip(),
        "message": str(message or "").strip(),
        "sent_count": int(sent_count),
        "error_count": int(error_count),
    }
    try:
        _soros_gale_whatsapp_status_path().write_text(
            json.dumps(payload, indent=2, ensure_ascii=True),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.error("WhatsApp Soros Gale: falha ao salvar status local: %s", exc)


def _format_profit_status(value: float) -> str:
    amount = float(value)
    if amount > 0:
        return f"lucro de $ {amount:.2f}"
    if amount < 0:
        return f"prejuizo de $ {abs(amount):.2f}"
    return "zerado"


def _build_signal_recovery_whatsapp_message(
    *,
    result: str,
    stake_used: float,
    trade_profit: float,
    session_profit: float,
    loss_to_recover: float,
    bonus: float,
    initial_stake: float,
    next_stake: float,
    description: str,
    disabled_after: bool,
) -> str:
    result_label = str(result or "").strip().upper()
    session_status = _format_profit_status(session_profit)
    loss = max(0.0, float(loss_to_recover))
    if bool(disabled_after):
        status_line = "Status: encerrado (meta atingida)"
    elif loss > 0:
        status_line = f"Prejuizo a recuperar: $ {loss:.2f}"
    else:
        status_line = "Prejuizo zerado — proxima mao normal"

    lines = [
        "ROBO RECUPERACAO (PROXIMO SINAL)",
        f"Resultado: {result_label}",
        f"Entrada: $ {float(stake_used):.2f}",
        f"Trade: {_format_profit_status(trade_profit)}",
        f"Sessao: {session_status}",
        status_line,
        f"Mao normal: $ {float(initial_stake):.2f}",
    ]
    if float(bonus) > 0:
        lines.append(f"Bonus: {float(bonus):.2f}%")
    lines.append(f"Proxima entrada: $ {float(next_stake):.2f}")
    desc = str(description or "").strip()
    if desc:
        lines.append(f"Detalhe: {desc}")
    return "\n".join(lines)


def _send_signal_recovery_whatsapp_update(
    *,
    result: str,
    stake_used: float,
    trade_profit: float,
    session_profit: float,
    loss_to_recover: float,
    bonus: float,
    initial_stake: float,
    next_stake: float,
    description: str,
    disabled_after: bool,
) -> None:
    try:
        from .mt5_log_publisher import _parse_whatsapp_targets, _send_whatsapp_via_zapi
    except Exception as exc:
        logger.error("WhatsApp Recuperacao: falha ao importar integracao Z-API: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_importacao",
            message="",
            detail=str(exc),
            sent_count=0,
            error_count=1,
        )
        return

    settings = _load_soros_gale_whatsapp_settings()
    targets = _parse_whatsapp_targets(str(settings.get("whatsapp_numbers_csv") or ""))
    if not targets:
        logger.info("WhatsApp Recuperacao: nenhum numero configurado localmente.")
        _save_soros_gale_whatsapp_status(
            status="sem_destinos",
            message="",
            detail="Nenhum numero configurado no config.toml do robo",
            sent_count=0,
            error_count=0,
        )
        return

    message = _build_signal_recovery_whatsapp_message(
        result=result,
        stake_used=stake_used,
        trade_profit=trade_profit,
        session_profit=session_profit,
        loss_to_recover=loss_to_recover,
        bonus=bonus,
        initial_stake=initial_stake,
        next_stake=next_stake,
        description=description,
        disabled_after=disabled_after,
    )

    try:
        sent_count, error_count = _send_whatsapp_via_zapi(
            base_url=str(settings.get("zapi_base_url") or ""),
            verify_ssl=bool(settings.get("zapi_verify_ssl", False)),
            instance_id=str(settings.get("zapi_instance_id") or ""),
            instance_token=str(settings.get("zapi_instance_token") or ""),
            client_token=str(settings.get("zapi_client_token") or ""),
            target_numbers=targets,
            message=message,
        )
        if error_count <= 0:
            _save_soros_gale_whatsapp_status(
                status="enviado",
                message=message,
                detail="Recuperacao (proximo sinal) enviado",
                sent_count=int(sent_count),
                error_count=0,
            )
        else:
            _save_soros_gale_whatsapp_status(
                status="parcial",
                message=message,
                detail="Envio concluido com pendencias",
                sent_count=int(sent_count),
                error_count=int(error_count),
            )
    except Exception as exc:
        logger.error("WhatsApp Recuperacao: falha ao enviar mensagem: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_envio",
            message=message,
            detail=str(exc),
            sent_count=0,
            error_count=max(1, len(targets)),
        )


def _build_soros_gale_whatsapp_message(
    *,
    result: str,
    initial_stake: float,
    payout_rate: float,
    level_before: int,
    hand_before: int,
    level_after: int,
    hand_after: int,
    max_levels: int,
    stake_used: float,
    trade_profit: float,
    session_profit: float,
    next_stake: float,
    description: str,
    disabled_after: bool,
) -> str:
    result_label = str(result or "").strip().upper()
    session_status = _format_profit_status(session_profit)
    next_step = f"nivel {int(level_after)}/{int(max_levels)} mao {int(hand_after)}/2"
    if bool(disabled_after):
        step_label = "Status"
        next_step = "encerrado"
    elif int(level_after) == 1 and int(hand_after) == 1 and (
        int(level_before) != 1 or int(hand_before) != 1
    ):
        step_label = "Novo ciclo"
    elif int(level_after) == int(level_before) and int(hand_after) > int(hand_before):
        step_label = "Proxima mao"
    elif int(level_after) > int(level_before):
        step_label = "Proximo nivel"
    else:
        step_label = "Agora"
    return (
        "ROBO SOROS GALE\n"
        f"Resultado: {result_label}\n"
        f"Fechou: nivel {int(level_before)}/{int(max_levels)} mao {int(hand_before)}/2\n"
        f"{step_label}: {next_step}\n"
        f"Sessao: {session_status}\n"
        f"Proxima entrada: $ {float(next_stake):.2f}"
    )


def _send_soros_gale_whatsapp_update(
    *,
    result: str,
    initial_stake: float,
    payout_rate: float,
    level_before: int,
    hand_before: int,
    level_after: int,
    hand_after: int,
    max_levels: int,
    stake_used: float,
    trade_profit: float,
    session_profit: float,
    next_stake: float,
    description: str,
    disabled_after: bool,
) -> None:
    try:
        from .mt5_log_publisher import _parse_whatsapp_targets, _send_whatsapp_via_zapi
    except Exception as exc:
        logger.error("WhatsApp Soros Gale: falha ao importar integracao Z-API: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_importacao",
            message="",
            detail=str(exc),
            sent_count=0,
            error_count=1,
        )
        return

    settings = _load_soros_gale_whatsapp_settings()
    targets = _parse_whatsapp_targets(str(settings.get("whatsapp_numbers_csv") or ""))
    if not targets:
        logger.info("WhatsApp Soros Gale: nenhum numero configurado localmente.")
        _save_soros_gale_whatsapp_status(
            status="sem_destinos",
            message="",
            detail="Nenhum numero configurado no config.toml do robo",
            sent_count=0,
            error_count=0,
        )
        return

    message = _build_soros_gale_whatsapp_message(
        result=result,
        initial_stake=initial_stake,
        payout_rate=payout_rate,
        level_before=level_before,
        hand_before=hand_before,
        level_after=level_after,
        hand_after=hand_after,
        max_levels=max_levels,
        stake_used=stake_used,
        trade_profit=trade_profit,
        session_profit=session_profit,
        next_stake=next_stake,
        description=description,
        disabled_after=disabled_after,
    )

    try:
        sent_count, error_count = _send_whatsapp_via_zapi(
            base_url=str(settings.get("zapi_base_url") or ""),
            verify_ssl=bool(settings.get("zapi_verify_ssl", False)),
            instance_id=str(settings.get("zapi_instance_id") or ""),
            instance_token=str(settings.get("zapi_instance_token") or ""),
            client_token=str(settings.get("zapi_client_token") or ""),
            target_numbers=targets,
            message=message,
            timeout_seconds=8.0,
        )
        if sent_count > 0 and error_count == 0:
            logger.info("WhatsApp Soros Gale enviado com sucesso para %d destino(s).", int(sent_count))
            _save_soros_gale_whatsapp_status(
                status="enviado",
                message=message,
                detail="Mensagem enviada com sucesso",
                sent_count=int(sent_count),
                error_count=int(error_count),
            )
        else:
            logger.warning(
                "WhatsApp Soros Gale concluido com pendencias. enviados=%d erros=%d",
                int(sent_count),
                int(error_count),
            )
            _save_soros_gale_whatsapp_status(
                status="parcial",
                message=message,
                detail="Envio concluido com pendencias",
                sent_count=int(sent_count),
                error_count=int(error_count),
            )
    except Exception as exc:
        logger.error("WhatsApp Soros Gale: falha ao enviar mensagem: %s", exc)
        _save_soros_gale_whatsapp_status(
            status="erro_envio",
            message=message,
            detail=str(exc),
            sent_count=0,
            error_count=max(1, len(targets)),
        )


def _update_strategy_after_result(
    result: str, stake_used: float | None = None, *, is_gale: bool = False
) -> None:
    """Atualiza o estado da estratégia após um resultado (win/loss)."""
    try:
        from .config import load_config
        from .ui import ConfigTomlEditor
        
        cfg = load_config(_runtime_config_path())
        state = cfg.strategy_state
        if not state.enabled:
            return

        res = str(result).lower() # "win" ou "loss"
        initial = float(state.initial_stake)
        current = float(state.current_stake)
        if stake_used is not None:
            try:
                su = float(stake_used)
                if su > 0:
                    current = su
            except Exception:
                pass
        
        new_stake = initial
        new_losses = int(state.consecutive_losses)
        new_wins = int(state.consecutive_wins)
        new_soros_pending = bool(getattr(state, "soros_pending", False))
        new_recovery = bool(state.recovery_mode)
        new_rec_step = int(state.recovery_step)
        # Soma das 1as mãos perdidas dos níveis já falhados. A planilha usa isso para
        # recalcular a 1a mão do próximo nível como metade do prejuízo acumulado.
        new_loss_sum = float(state.total_loss_sum)
        new_session_profit = float(state.session_profit)
        desc = "Voltando ao valor original"

        # Calcula o resultado financeiro do trade atual
        trade_profit = 0.0
        payout_rate = float(cfg.payout or 0.85)
        strategy_mode = _resolve_strategy_mode(state)
        soros_gale_enabled = strategy_mode == "soros_gale"
        soros_gale_levels = max(1, int(getattr(state, "soros_gale_levels", 1)))
        soros_gale_level = max(1, int(getattr(state, "soros_gale_current_level", 1)))
        soros_gale_hand = 2 if int(getattr(state, "soros_gale_current_hand", 1)) >= 2 else 1
        gale1_enabled = bool(getattr(state, "gale1_enabled", True))
        gale1_bonus_percent = _gale1_stake_bonus_percent(state)
        level_up_on_raw = str(getattr(state, "soros_gale_level_up_on", "every_loss") or "every_loss").strip().lower()
        level_up_on = "gale_loss_only" if level_up_on_raw in {
            "gale_loss_only",
            "gale_only",
            "only_gale",
            "somente_gale",
        } else "every_loss"
        # Sobe nível só no LOSS da reentrada quando Gale 1 + opção estão ativos.
        advance_only_on_gale_loss = bool(
            soros_gale_enabled and gale1_enabled and level_up_on == "gale_loss_only"
        )
        soros100_negative_cycles = max(0, int(getattr(state, "soros100_negative_cycles", 0)))
        soros100_pending = bool(getattr(state, "soros100_pending", False))
        recovery_enabled = bool(getattr(state, "recovery_enabled", False))
        recovery_multiplier = 1.5
        recovery_trigger_losses = 4
        recovery_soros_bonus = 0.8
        soros_bonus = initial * recovery_soros_bonus
        next_level = 1
        next_hand = 1
        new_soros100_negative_cycles = soros100_negative_cycles
        new_soros100_pending = False
        management_stop_hit = False
        meta_kv_extra: dict[str, object] = {}
        send_meta_whatsapp = False
        meta_wa_payload: dict[str, object] = {}
        send_signal_recovery_whatsapp = False
        signal_recovery_wa_payload: dict[str, object] = {}
        soros_n2_kv_extra: dict[str, object] = {}
        just_hit_soros_n2_stop = False

        if strategy_mode == "soros_n2":
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            today = _brt_today()
            day_date = str(getattr(state, "soros_n2_day_date", "") or "")
            hand = 2 if int(getattr(state, "soros_n2_hand", 1) or 1) >= 2 else 1
            cycles = max(0, int(getattr(state, "soros_n2_cycles_today", 0) or 0))
            step1_day = max(0, int(getattr(state, "soros_n2_step1_losses_today", 0) or 0))
            step1_consec = max(0, int(getattr(state, "soros_n2_step1_consec", 0) or 0))
            day_profit = float(getattr(state, "soros_n2_day_profit", 0.0) or 0.0)
            daily_done = bool(getattr(state, "soros_n2_daily_done", False))
            done_reason = str(getattr(state, "soros_n2_daily_done_reason", "") or "")
            sw_cycles = max(1, int(getattr(state, "soros_n2_stop_win_cycles", 2) or 2))
            sl_consec = max(1, int(getattr(state, "soros_n2_stop_loss_consec", 2) or 2))
            sl_day = max(1, int(getattr(state, "soros_n2_stop_loss_day", 3) or 3))
            sw_enabled = bool(getattr(state, "soros_n2_stop_win_enabled", True))
            sl_enabled = bool(getattr(state, "soros_n2_stop_loss_enabled", True))
            gale_on = bool(getattr(state, "soros_n2_gale_enabled", True))
            gale_trigger = max(1, int(getattr(state, "soros_n2_gale_trigger_losses", 4) or 4))
            gale_mult = max(1.0, float(getattr(state, "soros_n2_gale_multiplier", 2.0) or 2.0))
            gale_max_level = max(2, int(getattr(state, "soros_n2_gale_max_level", 2) or 2))
            gale_stop_on_elevated_loss = bool(
                getattr(state, "soros_n2_gale_stop_on_elevated_loss", True)
            ) and sl_enabled
            gale_level = max(1, min(gale_max_level, int(getattr(state, "soros_n2_gale_level", 1) or 1)))
            was_daily_done = bool(daily_done)
            level_base = _soros_n2_level_base(
                initial, gale_level=gale_level, gale_multiplier=gale_mult
            )

            # Virada de dia BRT: zera contadores e libera novo dia.
            if day_date and day_date != today:
                cycles = 0
                step1_day = 0
                step1_consec = 0
                day_profit = 0.0
                daily_done = False
                done_reason = ""
                hand = 1
                gale_level = 1
                level_base = initial
                new_session_profit = 0.0
            elif not day_date:
                day_date = today
            day_date = today

            if daily_done:
                # Já encerrou o dia: não muda stake/ciclos; mantém pausa.
                new_stake = initial
                gale_level = 1
                desc = f"Soros N2: dia encerrado ({done_reason or 'stop'}). Aguarda 00:00 BRT."
                management_stop_hit = True
            else:
                new_session_profit = _round_money(float(new_session_profit) + trade_profit)
                day_profit = _round_money(day_profit + trade_profit)
                lvl_tag = "SorosGale" if gale_level >= 2 else "base"

                if res == "win":
                    new_losses = 0
                    new_wins += 1
                    if hand == 1:
                        # Passo 1 WIN → avança para mão de Soros (entrada + lucro).
                        step1_consec = 0
                        hand = 2
                        new_soros_pending = True
                        new_stake = _round_money(current + trade_profit)
                        desc = (
                            f"Soros N2 [{lvl_tag}]: Passo 1 WIN (+$ {trade_profit:.2f}). "
                            f"Próxima = Passo 2 ($ {new_stake:.2f})"
                        )
                    else:
                        # Passo 2 WIN → ciclo completo.
                        cycles += 1
                        hand = 1
                        new_soros_pending = False
                        recovered = gale_level >= 2
                        if recovered:
                            # Regra de ouro: após recuperar, volta IMEDIATAMENTE à mão base.
                            gale_level = 1
                            level_base = initial
                            new_stake = initial
                            step1_consec = 0
                            sw_label = f"{cycles}/{sw_cycles}" if sw_enabled else str(cycles)
                            desc = (
                                f"Soros N2: CICLO SorosGale {sw_label} recuperado "
                                f"(+$ {trade_profit:.2f}, dia $ {day_profit:.2f}). "
                                f"Volta à mão base $ {initial:.2f}"
                            )
                        else:
                            new_stake = initial
                            step1_consec = 0
                            sw_label = f"{cycles}/{sw_cycles}" if sw_enabled else str(cycles)
                            desc = (
                                f"Soros N2: CICLO {sw_label} concluído "
                                f"(+$ {trade_profit:.2f}). Volta ao Passo 1 ($ {initial:.2f})"
                            )
                        if sw_enabled and cycles >= sw_cycles:
                            daily_done = True
                            done_reason = f"Stop Win: {cycles} ciclo(s) completo(s)"
                            desc = (
                                f"Soros N2: {done_reason}. "
                                f"Lucro do dia $ {day_profit:.2f}. Para até 00:00 BRT."
                            )
                else:
                    new_wins = 0
                    new_losses += 1
                    new_soros_pending = False
                    if gale_on and gale_level >= 2:
                        # Loss em qualquer mão do nível elevado.
                        hand = 1
                        new_soros_pending = False
                        if gale_level < gale_max_level:
                            # Ainda há nível acima: sobe (ex.: Nv2 → Nv3 se máx=3).
                            gale_level = int(gale_level) + 1
                            level_base = _soros_n2_level_base(
                                initial, gale_level=gale_level, gale_multiplier=gale_mult
                            )
                            new_stake = level_base
                            desc = (
                                f"Soros N2: LOSS no nível elevado — sobe para Nv{gale_level}/"
                                f"{gale_max_level} ($ {level_base:.2f}). "
                                f"Saldo dia $ {day_profit:.2f}"
                            )
                        elif gale_stop_on_elevated_loss:
                            daily_done = True
                            done_reason = (
                                f"Stop Loss SorosGale: loss no Nv{gale_level} "
                                f"(mão $ {level_base:.2f}, saldo dia $ {day_profit:.2f})"
                            )
                            gale_level = 1
                            new_stake = initial
                            desc = f"Soros N2: {done_reason}. Para até 00:00 BRT."
                        else:
                            # Configurado para NÃO encerrar: volta à mão base e segue.
                            gale_level = 1
                            level_base = initial
                            new_stake = initial
                            desc = (
                                f"Soros N2: LOSS no nível elevado (máx Nv{gale_max_level}) — "
                                f"volta à mão base $ {initial:.2f} (sem encerrar o dia). "
                                f"Saldo dia $ {day_profit:.2f}"
                            )
                    elif hand == 1:
                        # Loss no Passo 1 (nível base).
                        step1_day += 1
                        step1_consec += 1
                        hand = 1
                        if gale_on and step1_day >= gale_trigger:
                            gale_level = 2
                            level_base = _soros_n2_level_base(
                                initial, gale_level=2, gale_multiplier=gale_mult
                            )
                            new_stake = level_base
                            step1_consec = 0
                            desc = (
                                f"Soros N2: {step1_day} losses Passo1 — ativa SorosGale "
                                f"(mão elevada $ {level_base:.2f}). Saldo dia $ {day_profit:.2f}"
                            )
                        elif not gale_on:
                            new_stake = initial
                            desc = (
                                f"Soros N2: Passo 1 LOSS ({step1_consec} seguidos / "
                                f"{step1_day} no dia). Mantém $ {initial:.2f}"
                            )
                            if sl_enabled:
                                if step1_consec >= sl_consec:
                                    daily_done = True
                                    done_reason = (
                                        f"Stop Loss: {step1_consec} losses seguidos no Passo 1"
                                    )
                                elif step1_day >= sl_day:
                                    daily_done = True
                                    done_reason = (
                                        f"Stop Loss: {step1_day} losses no Passo 1 no dia"
                                    )
                            if daily_done:
                                desc = (
                                    f"Soros N2: {done_reason}. "
                                    f"Saldo do dia $ {day_profit:.2f}. Para até 00:00 BRT."
                                )
                        else:
                            new_stake = initial
                            desc = (
                                f"Soros N2: Passo 1 LOSS ({step1_day}/{gale_trigger} p/ SorosGale). "
                                f"Mantém $ {initial:.2f}. Saldo dia $ {day_profit:.2f}"
                            )
                    else:
                        # Loss no Passo 2 (nível base): prejuízo real ≈ mão base; reinicia ciclo.
                        hand = 1
                        new_stake = initial
                        desc = (
                            f"Soros N2: Passo 2 LOSS (prejuízo real ≈ $ {level_base:.2f}). "
                            f"Reinicia Passo 1 ($ {initial:.2f})"
                        )

            just_hit_soros_n2_stop = bool(daily_done and not was_daily_done)
            if daily_done:
                management_stop_hit = True
                new_stake = initial
                hand = 1
                gale_level = 1
                new_soros_pending = False

            soros_n2_kv_extra = {
                "soros_n2_hand": int(hand),
                "soros_n2_cycles_today": int(cycles),
                "soros_n2_step1_losses_today": int(step1_day),
                "soros_n2_step1_consec": int(step1_consec),
                "soros_n2_day_date": day_date,
                "soros_n2_day_profit": float(day_profit),
                "soros_n2_daily_done": bool(daily_done),
                "soros_n2_daily_done_reason": done_reason,
                "soros_n2_auto_resume_pending": bool(daily_done),
                "soros_n2_stop_win_cycles": int(sw_cycles),
                "soros_n2_stop_loss_consec": int(sl_consec),
                "soros_n2_stop_loss_day": int(sl_day),
                "soros_n2_stop_win_enabled": bool(sw_enabled),
                "soros_n2_stop_loss_enabled": bool(sl_enabled),
                "soros_n2_gale_enabled": bool(gale_on),
                "soros_n2_gale_trigger_losses": int(gale_trigger),
                "soros_n2_gale_multiplier": float(gale_mult),
                "soros_n2_gale_level": int(gale_level),
                "soros_n2_gale_max_level": int(gale_max_level),
                "soros_n2_gale_stop_on_elevated_loss": bool(
                    getattr(state, "soros_n2_gale_stop_on_elevated_loss", True)
                ),
            }

        elif strategy_mode == "meta_dias":
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            today = datetime.datetime.now().strftime("%Y-%m-%d")
            bank_initial = max(0.01, float(getattr(state, "meta_bank_initial", initial) or initial))
            bank_target = max(bank_initial, float(getattr(state, "meta_bank_target", bank_initial) or bank_initial))
            days = max(1, int(getattr(state, "meta_days", 30) or 30))
            ops_per_day = max(0, int(getattr(state, "meta_ops_per_day", 0) or 0))
            day_date = str(getattr(state, "meta_day_date", "") or "")
            day_index = max(1, int(getattr(state, "meta_day_index", 1) or 1))
            day_profit = float(getattr(state, "meta_day_profit", 0.0) or 0.0)
            day_ops = max(0, int(getattr(state, "meta_day_ops", 0) or 0))
            current_bank = float(getattr(state, "meta_current_bank", bank_initial) or bank_initial)
            base_stake = max(0.01, float(getattr(state, "meta_base_stake", initial) or initial))
            soros_hand = bool(getattr(state, "meta_soros_pending", False))
            awaiting_gale = bool(getattr(state, "meta_awaiting_gale", False))
            daily_done = bool(getattr(state, "meta_daily_done", False))
            plan_done = bool(getattr(state, "meta_plan_done", False))
            was_daily_done = bool(daily_done)
            was_plan_done = bool(plan_done)

            # Virada de dia civil: reinicia meta diária e avança o índice do plano.
            if day_date and day_date != today:
                day_index = min(days, day_index + 1)
                day_profit = 0.0
                day_ops = 0
                daily_done = False
                soros_hand = False
                awaiting_gale = False
            elif not day_date:
                day_date = today

            day_date = today
            current_bank = _round_money(current_bank + trade_profit)
            day_profit = _round_money(day_profit + trade_profit)
            new_session_profit = _round_money(float(new_session_profit) + trade_profit)

            op_complete = False
            if res == "win":
                new_losses = 0
                new_wins += 1
                if is_gale or soros_hand:
                    # WIN na mão de soros ou na reentrada (Gale 1): fecha a operação.
                    soros_hand = False
                    awaiting_gale = False
                    op_complete = True
                    desc = "Meta em dias: WIN — operação concluída. Próxima mão base."
                else:
                    # WIN na mão base → entra mão de soros.
                    soros_hand = True
                    awaiting_gale = False
                    new_stake = _round_money(current + trade_profit)
                    desc = (
                        f"Meta em dias: WIN na mão base. "
                        f"Próxima = mão de soros $ {new_stake:.2f}"
                    )
            else:
                new_wins = 0
                new_losses += 1
                if is_gale or soros_hand or (not gale1_enabled):
                    # LOSS no gale, na soros, ou sem gale1: fecha a operação.
                    soros_hand = False
                    awaiting_gale = False
                    op_complete = True
                    desc = "Meta em dias: LOSS — operação concluída. Próxima mão base."
                else:
                    # LOSS na base com Gale 1: mesma operação, aguarda reentrada.
                    awaiting_gale = True
                    soros_hand = False
                    new_stake = float(current)
                    desc = (
                        "Meta em dias: LOSS na mão base. "
                        "Reentrada (Gale 1) na mesma operação (conta como 1 op)."
                    )

            if op_complete:
                day_ops += 1
                snap = _meta_dias_plan_snapshot(
                    bank_initial=bank_initial,
                    bank_target=bank_target,
                    days=days,
                    ops_per_day=ops_per_day,
                    payout_rate=payout_rate,
                    current_bank=current_bank,
                    day_index=day_index,
                )
                base_stake = float(snap["base_stake"])
                day_goal = float(snap["day_goal"])
                day_pct = float(snap["day_pct"])
                new_stake = float(base_stake)
                desc = (
                    f"{desc} Meta dia $ {day_profit:.2f}/$ {day_goal:.2f} "
                    f"({day_pct * 100:.2f}%). Ops {day_ops}"
                    + (f"/{ops_per_day}" if ops_per_day > 0 else "")
                    + f". Banca $ {current_bank:.2f}"
                )
            else:
                day_goal = float(getattr(state, "meta_day_goal", 0.0) or 0.0)
                day_pct = float(getattr(state, "meta_day_pct", 0.0) or 0.0)
                if day_goal <= 0:
                    snap = _meta_dias_plan_snapshot(
                        bank_initial=bank_initial,
                        bank_target=bank_target,
                        days=days,
                        ops_per_day=ops_per_day,
                        payout_rate=payout_rate,
                        current_bank=current_bank,
                        day_index=day_index,
                    )
                    day_goal = float(snap["day_goal"])
                    day_pct = float(snap["day_pct"])
                    base_stake = float(snap["base_stake"])

            if current_bank >= bank_target:
                plan_done = True
                daily_done = True
                desc = (
                    f"Meta em dias: META TOTAL atingida! Banca $ {current_bank:.2f} "
                    f">= $ {bank_target:.2f}. Robô DESLIGADO."
                )
            elif day_profit >= day_goal and day_goal > 0:
                daily_done = True
                desc = (
                    f"Meta em dias: meta do dia atingida "
                    f"($ {day_profit:.2f}/$ {day_goal:.2f}). Robô DESLIGADO."
                )
            elif ops_per_day > 0 and day_ops >= ops_per_day and day_profit < day_goal:
                # Fez as ops planejadas sem bater a meta: continua com stake recalculado.
                daily_done = False

            just_hit_meta_stop = (daily_done and not was_daily_done) or (plan_done and not was_plan_done)
            if just_hit_meta_stop:
                management_stop_hit = True

            new_soros_pending = bool(soros_hand)
            new_recovery = False
            new_rec_step = 0
            meta_kv_extra = {
                "meta_day_date": day_date,
                "meta_day_index": int(day_index),
                "meta_day_profit": float(day_profit),
                "meta_day_ops": int(day_ops),
                "meta_day_goal": float(day_goal),
                "meta_day_pct": float(day_pct),
                "meta_current_bank": float(current_bank),
                "meta_base_stake": float(base_stake),
                "meta_soros_pending": bool(soros_hand),
                "meta_awaiting_gale": bool(awaiting_gale),
                "meta_daily_done": bool(daily_done),
                "meta_plan_done": bool(plan_done),
                "initial_stake": float(base_stake),
            }
            if just_hit_meta_stop:
                # Meta total: não religa. Meta do dia: agenda religamento no dia seguinte.
                meta_kv_extra["meta_auto_resume_pending"] = bool(daily_done and not plan_done)
            send_meta_whatsapp = True
            meta_wa_payload = {
                "result": res,
                "trade_profit": float(trade_profit),
                "next_stake": float(new_stake),
                "description": desc,
                "day_profit": float(day_profit),
                "day_goal": float(day_goal),
                "day_ops": int(day_ops),
                "ops_per_day": int(ops_per_day),
                "day_index": int(day_index),
                "days": int(days),
                "current_bank": float(current_bank),
                "bank_initial": float(bank_initial),
                "bank_target": float(bank_target),
                "daily_done": bool(daily_done),
                "plan_done": bool(plan_done),
            }
            # Flag para o caller/CLI: desligar websocket após persistir.
            meta_kv_extra["_just_hit_meta_stop"] = bool(just_hit_meta_stop)

        elif strategy_mode == "soros_100":
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            max_negative_cycles = _soros100_max_negative_cycles()
            if soros100_pending:
                if res == "win":
                    new_losses = 0
                    new_wins += 1
                    new_stake = _soros100_base_stake(initial, soros100_negative_cycles)
                    desc = (
                        "Soros 100%: WIN na mão de soros. "
                        f"Voltando para a mão base de $ {new_stake:.2f}"
                    )
                else:
                    new_wins = 0
                    new_losses += 1
                    new_soros100_negative_cycles = soros100_negative_cycles + 1
                    if new_soros100_negative_cycles >= max_negative_cycles:
                        management_stop_hit = True
                        new_stake = _soros100_base_stake(initial, new_soros100_negative_cycles)
                        desc = (
                            f"Soros 100%: LOSS na mão de soros. Limite da gestão atingido "
                            f"({new_soros100_negative_cycles}/{max_negative_cycles} ciclos negativos)."
                        )
                    else:
                        new_stake = _soros100_base_stake(initial, new_soros100_negative_cycles)
                        desc = (
                            f"Soros 100%: LOSS na mão de soros. "
                            f"Ciclo negativo {new_soros100_negative_cycles}/{max_negative_cycles}. "
                            f"Próxima mão base = $ {new_stake:.2f}"
                        )
            else:
                if res == "win":
                    new_losses = 0
                    new_wins += 1
                    new_soros100_pending = True
                    new_stake = _round_money(current + trade_profit)
                    desc = (
                        "Soros 100%: WIN na mão base. "
                        f"Próxima entrada = mão de soros com $ {new_stake:.2f}"
                    )
                else:
                    new_wins = 0
                    new_losses += 1
                    new_soros100_negative_cycles = soros100_negative_cycles + 1
                    if new_soros100_negative_cycles >= max_negative_cycles:
                        management_stop_hit = True
                        new_stake = _soros100_base_stake(initial, new_soros100_negative_cycles)
                        desc = (
                            f"Soros 100%: LOSS na mão base. Limite da gestão atingido "
                            f"({new_soros100_negative_cycles}/{max_negative_cycles} ciclos negativos)."
                        )
                    else:
                        new_stake = _soros100_base_stake(initial, new_soros100_negative_cycles)
                        desc = (
                            f"Soros 100%: LOSS na mão base. "
                            f"Ciclo negativo {new_soros100_negative_cycles}/{max_negative_cycles}. "
                            f"Próxima mão base = $ {new_stake:.2f}"
                        )
            new_soros_pending = False
            new_recovery = False
            new_rec_step = 0
            new_loss_sum = 0.0
            new_session_profit += trade_profit
        elif strategy_mode == "signal_recovery":
            # Gale de recuperação no PRÓXIMO sinal (não reentra na hora).
            # LOSS: acumula prejuízo; próximo = (prejuízo + entrada_inicial) / payout (+ bônus %).
            # WIN: zera prejuízo e volta à mão normal. Lucro alvo no WIN = valor da entrada inicial.
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            bonus_money = _signal_recovery_bonus_amount(state)
            bonus_pct = _signal_recovery_bonus_percent(state)
            if res == "win":
                new_losses = 0
                new_wins += 1
                new_loss_sum = 0.0
                new_stake = _signal_recovery_next_stake(
                    initial,
                    0.0,
                    payout_rate=payout_rate,
                    bonus_percent=bonus_pct,
                    bonus_money=bonus_money,
                )
                desc = (
                    "Recuperação (próximo sinal): WIN. "
                    f"Prejuízo zerado. Próxima mão normal $ {new_stake:.2f}"
                )
            else:
                new_wins = 0
                new_losses += 1
                new_loss_sum = _round_money(float(new_loss_sum) + float(current))
                new_stake = _signal_recovery_next_stake(
                    initial,
                    new_loss_sum,
                    payout_rate=payout_rate,
                    bonus_percent=bonus_pct,
                    bonus_money=bonus_money,
                )
                desc = (
                    f"Recuperação (próximo sinal): LOSS. Prejuízo acumulado $ {new_loss_sum:.2f}. "
                    f"Próximo = (prejuízo + entrada $ {initial:.2f}) / payout"
                    + (f" + {bonus_pct:.0f}%" if bonus_pct > 0 else "")
                    + (f" + $ {bonus_money:.2f}" if bonus_money > 0 else "")
                    + f" = $ {new_stake:.2f} (lucro alvo $ {initial:.2f})"
                )
            new_soros_pending = False
            new_recovery = False
            new_rec_step = 0
            new_session_profit += trade_profit
            send_signal_recovery_whatsapp = True
            signal_recovery_wa_payload = {
                "result": res,
                "stake_used": float(current),
                "trade_profit": float(trade_profit),
                "session_profit": float(new_session_profit),
                "loss_to_recover": float(new_loss_sum),
                "bonus": float(bonus_pct),
                "initial_stake": float(initial),
                "next_stake": float(new_stake),
                "description": desc,
            }
        elif strategy_mode == "fixed_hand":
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            new_stake = _round_money(initial)
            new_soros_pending = False
            new_recovery = False
            new_rec_step = 0
            if res == "win":
                new_losses = 0
                new_wins += 1
                new_loss_sum = 0.0
                if is_gale:
                    desc = (
                        "Mão fixa: WIN no Gale 1. "
                        f"Próxima entrada = mão base $ {new_stake:.2f}"
                    )
                else:
                    desc = f"Mão fixa: WIN. Próxima entrada = mão base $ {new_stake:.2f}"
            else:
                new_wins = 0
                new_losses += 1
                if is_gale:
                    desc = (
                        "Mão fixa: LOSS no Gale 1. "
                        f"Próxima entrada = mão base $ {new_stake:.2f}"
                    )
                elif gale1_enabled:
                    gale_preview = _gale1_stake_from_loss(current, gale1_bonus_percent)
                    desc = (
                        "Mão fixa: LOSS. "
                        f"Reentrada Gale 1 = $ {gale_preview:.2f}; "
                        f"depois volta à mão base $ {new_stake:.2f}"
                    )
                else:
                    desc = f"Mão fixa: LOSS. Próxima entrada = mão base $ {new_stake:.2f}"
            new_session_profit += trade_profit
        elif soros_gale_enabled:
            trade_profit = _round_money(current * payout_rate) if res == "win" else (-current)
            next_level = soros_gale_level
            next_hand = soros_gale_hand

            if res == "win":
                new_losses = 0
                new_wins += 1
                if is_gale and advance_only_on_gale_loss:
                    # Recuperou na reentrada: volta para a mão original (sem o bônus do Gale).
                    next_level = soros_gale_level
                    next_hand = soros_gale_hand
                    new_stake = _gale1_loss_stake_from_gale(current, gale1_bonus_percent)
                    desc = (
                        f"Soros Gale: WIN na reentrada (Gale 1) do nível {soros_gale_level}. "
                        f"Mantendo nível {soros_gale_level}/{soros_gale_levels} e a mesma mão "
                        f"($ {new_stake:.2f})"
                    )
                elif is_gale and gale1_enabled:
                    # Já havia subido de nível no LOSS da entrada; mantém 1a mão do nível atual.
                    next_level = soros_gale_level
                    next_hand = 1
                    if float(new_loss_sum) > 0:
                        new_stake = _soros_gale_next_level_base_stake(new_loss_sum)
                    else:
                        new_stake = _round_money(initial)
                    desc = (
                        f"Soros Gale: WIN na reentrada (Gale 1). "
                        f"Mantendo nível {soros_gale_level}/{soros_gale_levels} na 1a mão"
                    )
                elif soros_gale_hand == 1:
                    next_hand = 2
                    new_stake = _round_money(current + trade_profit)
                    desc = (
                        f"Soros Gale: WIN na 1a mão do nível {soros_gale_level}. "
                        f"Próxima entrada = 2a mão do nível {soros_gale_level}"
                    )
                else:
                    next_level = 1
                    next_hand = 1
                    new_stake = _round_money(initial)
                    new_loss_sum = 0.0
                    desc = (
                        "Soros Gale: nivel completo no gain. "
                        "Reiniciando no nivel 1 e continuando a sessao"
                    )
            else:
                new_wins = 0
                new_losses += 1
                if advance_only_on_gale_loss and not is_gale:
                    # LOSS na entrada: não sobe nível; reentrada = mão + bônus %.
                    next_level = soros_gale_level
                    next_hand = soros_gale_hand
                    new_stake = _gale1_stake_from_loss(current, gale1_bonus_percent)
                    desc = (
                        f"Soros Gale: LOSS na entrada do nível {soros_gale_level}/{soros_gale_levels}. "
                        f"Mantendo nível; reentrada (Gale 1) = mão + {gale1_bonus_percent:.0f}% "
                        f"($ {new_stake:.2f})"
                    )
                else:
                    stake_for_level_base = current
                    if is_gale and gale1_enabled:
                        # A reentrada usou mão+bônus; o risco do nível é a mão original.
                        stake_for_level_base = _gale1_loss_stake_from_gale(current, gale1_bonus_percent)
                    level_base_stake = _soros_gale_level_base_from_current_stake(
                        current_stake=stake_for_level_base,
                        payout_rate=payout_rate,
                        hand=soros_gale_hand,
                    )
                    total_failed_risk = float(new_loss_sum) + float(level_base_stake)
                    if soros_gale_level < soros_gale_levels:
                        next_level = soros_gale_level + 1
                        next_hand = 1
                        new_loss_sum = float(total_failed_risk)
                        new_stake = _soros_gale_next_level_base_stake(total_failed_risk)
                        if is_gale and advance_only_on_gale_loss:
                            desc = (
                                f"Soros Gale: LOSS na reentrada (Gale 1). "
                                f"Indo para o nível {next_level}/{soros_gale_levels}, "
                                "reiniciando na 1a mão com metade do prejuízo acumulado"
                            )
                        elif (not is_gale) and gale1_enabled:
                            gale_preview = _gale1_stake_from_loss(current, gale1_bonus_percent)
                            desc = (
                                f"Soros Gale: LOSS. Indo para o nível {next_level}/{soros_gale_levels}. "
                                f"Reentrada (Gale 1) = mão + {gale1_bonus_percent:.0f}% "
                                f"($ {gale_preview:.2f}); depois segue o novo nível"
                            )
                            # Mantém o próximo nível no estado, mas a reentrada imediata
                            # usa mão+bônus via CLI. current_stake fica no novo nível
                            # para o sinal seguinte após a reentrada.
                        else:
                            desc = (
                                f"Soros Gale: LOSS. Indo para o nível {next_level}/{soros_gale_levels}, "
                                "reiniciando na 1a mão com metade do prejuízo acumulado"
                            )
                    else:
                        next_level = 1
                        next_hand = 1
                        new_stake = _round_money(initial)
                        new_loss_sum = 0.0
                        if is_gale and advance_only_on_gale_loss:
                            desc = (
                                f"Soros Gale: LOSS na reentrada (Gale 1) no último nível "
                                f"{soros_gale_levels}/{soros_gale_levels}. "
                                "Reiniciando no nivel 1 e continuando a sessao"
                            )
                        else:
                            desc = (
                                f"Soros Gale: stop dos niveis atingido no nivel {soros_gale_levels}/{soros_gale_levels}. "
                                "Reiniciando no nivel 1 e continuando a sessao"
                            )

            new_soros_pending = False
            new_recovery = False
            new_rec_step = 0
            new_session_profit += trade_profit
        else:
            if not recovery_enabled:
                new_recovery = False
                new_rec_step = 0

            def _base_stake(recovery: bool) -> float:
                return (initial * recovery_multiplier) if recovery else initial

            if res == "win":
                trade_profit = current * payout_rate
                new_losses = 0
                new_wins += 1
                new_loss_sum = 0.0
                if new_soros_pending:
                    new_soros_pending = False
                    if new_recovery and new_rec_step >= 1:
                        new_recovery = False
                        new_rec_step = 0
                        new_stake = _base_stake(False)
                        desc = "Recuperação concluída (Win Recuperação + Win Soros). Voltando ao valor original"
                    else:
                        new_stake = _base_stake(new_recovery)
                        desc = "Soros concluído. Voltando ao valor base"
                else:
                    if new_recovery:
                        new_rec_step = 1
                        new_soros_pending = True
                        new_stake = _base_stake(True) + soros_bonus
                        desc = "WIN na Recuperação. Próxima entrada = Recuperação + Soros (+80%)"
                    else:
                        new_soros_pending = True
                        new_stake = _base_stake(False) + soros_bonus
                        desc = "WIN no valor base. Próxima entrada = Soros (+80%)"
            else: # LOSS
                trade_profit = -current
                new_wins = 0
                new_losses += 1
                new_loss_sum += current
                new_soros_pending = False

                if new_recovery and recovery_enabled:
                    new_rec_step = 0
                    new_stake = _base_stake(True)
                    desc = "Recuperação: LOSS. Voltando para +50%"
                elif recovery_enabled and new_losses >= recovery_trigger_losses:
                    new_recovery = True
                    new_rec_step = 0
                    new_stake = _base_stake(True)
                    desc = f"Iniciando Recuperação (+50%) após {recovery_trigger_losses} loss seguidos"
                elif (not recovery_enabled) and new_losses >= recovery_trigger_losses:
                    new_recovery = False
                    new_rec_step = 0
                    new_stake = _base_stake(False)
                    desc = f"Loss ({new_losses}/{recovery_trigger_losses}). Recuperação desativada, mantendo valor original"
                else:
                    # Loss normal antes de 4 seguidos
                    new_stake = _base_stake(False)
                    desc = f"Loss ({new_losses}/{recovery_trigger_losses}). Mantendo valor original"

            # Atualiza lucro da sessão
            new_session_profit += trade_profit

        if not recovery_enabled:
            new_recovery = False
            new_rec_step = 0
        
        # Metas financeiras param novas entradas, mas não desligam a estratégia.
        should_disable = bool(management_stop_hit)
        stop_target_hit = False
        if strategy_mode == "meta_dias":
            if bool(meta_kv_extra.get("meta_plan_done")):
                stop_target_hit = True
            elif bool(meta_kv_extra.get("meta_daily_done")):
                stop_target_hit = True
        elif strategy_mode == "soros_n2":
            if bool(soros_n2_kv_extra.get("soros_n2_daily_done")):
                stop_target_hit = True
        elif state.stop_win_target is not None and new_session_profit >= float(state.stop_win_target):
            stop_target_hit = True
            desc = f"Meta de WIN atingida ($ {new_session_profit:.2f})! Robo pausado para novas entradas."
        elif state.stop_loss_target is not None and new_session_profit <= -float(state.stop_loss_target):
            stop_target_hit = True
            desc = f"Meta de LOSS atingida ($ {new_session_profit:.2f})! Robo pausado para novas entradas."

        # Salva o novo estado
        kv = {
            "strategy_mode": strategy_mode,
            "current_stake": float(new_stake),
            "consecutive_losses": int(new_losses),
            "consecutive_wins": int(new_wins),
            "soros_pending": bool(new_soros_pending),
            "recovery_mode": bool(new_recovery),
            "recovery_step": int(new_rec_step),
            "total_loss_sum": float(new_loss_sum),
            "session_profit": float(new_session_profit),
            "last_result": res,
            "next_step_description": desc,
            "enabled": not should_disable,
            "soros_gale_enabled": bool(soros_gale_enabled),
            "soros_gale_current_level": int(next_level if soros_gale_enabled else 1),
            "soros_gale_current_hand": int(next_hand if soros_gale_enabled else 1),
            "soros100_negative_cycles": int(new_soros100_negative_cycles if strategy_mode == "soros_100" else 0),
            "soros100_pending": bool(new_soros100_pending if strategy_mode == "soros_100" else False),
        }
        if meta_kv_extra:
            just_hit_meta_stop = bool(meta_kv_extra.pop("_just_hit_meta_stop", False))
            kv.update(meta_kv_extra)
        else:
            just_hit_meta_stop = False
        if soros_n2_kv_extra:
            kv.update(soros_n2_kv_extra)
        
        # Usa o editor para salvar no TOML
        editor = ConfigTomlEditor(_runtime_config_path())
        editor.save_strategy_state_kv(kv)

        if soros_gale_enabled:
            _send_soros_gale_whatsapp_update(
                result=res,
                initial_stake=float(initial),
                payout_rate=float(payout_rate),
                level_before=soros_gale_level,
                hand_before=soros_gale_hand,
                level_after=int(next_level),
                hand_after=int(next_hand),
                max_levels=int(soros_gale_levels),
                stake_used=float(current),
                trade_profit=float(trade_profit),
                session_profit=float(new_session_profit),
                next_stake=float(new_stake),
                description=desc,
                disabled_after=bool(should_disable or stop_target_hit),
            )
        elif send_meta_whatsapp and meta_wa_payload:
            try:
                _send_meta_dias_whatsapp_update(**meta_wa_payload)
            except Exception as exc:
                logger.error("WhatsApp Meta Dias: falha ao enviar: %s", exc)
        elif send_signal_recovery_whatsapp and signal_recovery_wa_payload:
            try:
                _send_signal_recovery_whatsapp_update(
                    disabled_after=bool(should_disable or stop_target_hit),
                    **signal_recovery_wa_payload,
                )
            except Exception as exc:
                logger.error("WhatsApp Recuperacao: falha ao enviar: %s", exc)

        if just_hit_meta_stop:
            logger.warning(
                "META EM DIAS: meta atingida — desligando estratégia e solicitando parada do websocket/robô."
            )
            try:
                request_emergency_stop()
            except Exception:
                pass

        if just_hit_soros_n2_stop:
            logger.warning(
                "SOROS N2: Stop Win/Loss do dia — desligando até 00:00 BRT e solicitando parada do robô."
            )
            try:
                request_emergency_stop()
            except Exception:
                pass
        
        if should_disable:
            logger.info("STOP ATINGIDO: %s", desc)
        elif stop_target_hit:
            logger.info("META FINANCEIRA ATINGIDA: %s", desc)
        else:
            logger.info("ESTRATÉGIA ATUALIZADA: Resultado=%s, Próxima entrada: $ %.2f (%s)", res.upper(), new_stake, desc)
        
    except Exception as e:
        logger.error("Erro ao atualizar estratégia após resultado: %s", e)


def _reset_strategy_after_unknown() -> None:
    """Quando o resultado fica unknown, volta a proxima entrada para a mao base configurada."""
    try:
        from .config import load_config
        from .ui import ConfigTomlEditor

        cfg = load_config(_runtime_config_path())
        state = cfg.strategy_state
        if not state.enabled:
            return

        initial = float(state.initial_stake)
        strategy_mode = _resolve_strategy_mode(state)
        soros_gale_enabled = strategy_mode == "soros_gale"
        soros_gale_levels = max(1, int(getattr(state, "soros_gale_levels", 1)))
        soros100_negative_cycles = max(0, int(getattr(state, "soros100_negative_cycles", 0)))
        soros100_base = _soros100_base_stake(initial, soros100_negative_cycles)
        kv = {
            "strategy_mode": strategy_mode,
            "current_stake": float(initial),
            "consecutive_losses": 0,
            "consecutive_wins": 0,
            "soros_pending": False,
            "recovery_mode": False,
            "recovery_step": 0,
            "total_loss_sum": 0.0,
            "last_result": "unknown",
            "next_step_description": (
                f"Resultado nao confirmado. Soros Gale voltou para o nível 1/{soros_gale_levels}, 1a mão."
                if soros_gale_enabled
                else (
                    f"Resultado nao confirmado. Soros 100% voltou para a mão base atual de $ {soros100_base:.2f}."
                    if strategy_mode == "soros_100"
                    else (
                        "Resultado nao confirmado. Recuperação (próximo sinal) zerou o prejuízo "
                        f"e voltou à mão normal $ {initial:.2f}."
                        if strategy_mode == "signal_recovery"
                        else (
                            f"Resultado nao confirmado. Soros N2 voltou ao Passo 1 ($ {initial:.2f})."
                            if strategy_mode == "soros_n2"
                            else "Resultado nao confirmado. Proxima entrada volta ao valor original ate sair um resultado valido."
                        )
                    )
                )
            ),
            "soros_gale_current_level": 1,
            "soros_gale_current_hand": 1,
            "soros_gale_enabled": bool(soros_gale_enabled),
            "soros100_negative_cycles": int(soros100_negative_cycles if strategy_mode == "soros_100" else 0),
            "soros100_pending": False,
        }
        if strategy_mode == "soros_100":
            kv["current_stake"] = float(soros100_base)
        if strategy_mode == "soros_n2":
            kv["soros_n2_hand"] = 1
            kv["soros_pending"] = False
            kv["soros_n2_gale_level"] = 1
            kv["current_stake"] = float(initial)

        editor = ConfigTomlEditor(_runtime_config_path())
        editor.save_strategy_state_kv(kv)
        logger.warning(
            "ESTRATEGIA AJUSTADA: Resultado UNKNOWN. Proxima entrada redefinida para $ %.2f (mao base).",
            initial,
        )
    except Exception as e:
        logger.error("Erro ao resetar estratégia após resultado unknown: %s", e)


def _crossed(prev_delta: int, delta: int) -> bool:
    if delta == 0:
        return True
    return (prev_delta < 0 <= delta) or (prev_delta > 0 >= delta)


def _touched(prev_delta: int, delta: int, tolerance_px: int, require_entry: bool) -> bool:
    tol = max(0, int(tolerance_px))
    if tol <= 0:
        return delta == 0 and (prev_delta != 0 if require_entry else True)
    if require_entry:
        return abs(prev_delta) > tol and abs(delta) <= tol
    if abs(delta) <= tol:
        return True
    return (prev_delta < -tol and delta > tol) or (prev_delta > tol and delta < -tol)
