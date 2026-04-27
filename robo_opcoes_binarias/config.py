from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RiskConfig:
    initial_stake: float = 2.0
    martingale_multiplier: float = 2.0
    max_martingale_steps: int = 3
    stop_loss: float = 50.0
    stop_win: float = 50.0


@dataclass(frozen=True)
class StrategyConfig:
    name: str = "rsi"
    rsi_period: int = 14
    oversold: float = 30.0
    overbought: float = 70.0


@dataclass(frozen=True)
class Point:
    x: int
    y: int


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    width: int
    height: int


@dataclass(frozen=True)
class GuiMultiAssetConfig:
    roi: Rect
    invest_click: Point
    expiry_click: Point
    expiry_option_click: Point
    call_click: Point
    put_click: Point
    name: str = ""


@dataclass(frozen=True)
class GuiConfig:
    roi: Rect | None = None
    grid_roi: Rect | None = None
    grid_seam_px: int = 4
    grid_split_mode: str = "fixed"
    grid_mid_x_px: int | None = None
    grid_mid_y_px: int | None = None
    grid_cell_padding_px: int = 10
    grid_allow_simultaneous_trades: bool = False
    grid_base_invest_click: Point | None = None
    grid_base_expiry_click: Point | None = None
    grid_base_expiry_option_click: Point | None = None
    grid_base_call_click: Point | None = None
    grid_base_put_click: Point | None = None
    grid_invest_offset: tuple[float, float] = (0.78, 0.08)
    grid_expiry_offset: tuple[float, float] = (0.78, 0.14)
    grid_expiry_option_offset: tuple[float, float] = (0.70, 0.30)
    grid_call_offset: tuple[float, float] = (0.88, 0.62)
    grid_put_offset: tuple[float, float] = (0.88, 0.78)
    multi_assets: list[GuiMultiAssetConfig] = field(default_factory=list)
    invest_click: Point | None = None
    expiry_click: Point | None = None
    expiry_options: dict[int, Point] = field(default_factory=dict)
    call_click: Point | None = None
    put_click: Point | None = None
    options_plus_click: Point | None = None
    asset_search_click: Point | None = None
    asset_input_click: Point | None = None
    asset_watchlist_click: Point | None = None
    asset_first_result_click: Point | None = None
    trading_history_click: Point | None = None # Ícone de histórico (relógio) à esquerda
    trading_history_roi: Rect | None = None # ROI da lista/detalhe do histórico para leitura do último trade
    asset_sidebar_roi: list[int] = field(default_factory=lambda: [0, 100, 300, 600]) # Área do menu lateral (Tendências, Digital, Watchlist)
    asset_name_roi: list[int] = field(default_factory=lambda: [0, 0, 350, 60]) # Área do nome do ativo (topo esquerdo)
    asset_avoid_otc: bool = True # Se True, tenta evitar ativos que contenham (OTC) se o sinal não pedir OTC
    asset_use_watchlist: bool = True
    asset_select_by_keyboard: bool = True
    timer_roi: Rect | None = None # ROI do cronômetro (ex: [x, y, w, h])
    expiry_menu_roi: Rect | None = None # ROI do menu de expiração (lista de tempos) para OCR
    alerts_enabled: bool = False
    alerts_roi: Rect | None = None
    alerts_icon_hsv_lower: tuple[int, int, int] = (5, 70, 80)
    alerts_icon_hsv_upper: tuple[int, int, int] = (25, 255, 255)
    alerts_min_area_px: int = 30
    alerts_open_offset_x: int = 70
    alerts_open_offset_y: int = 0
    alerts_close_offset_x: int = 263
    alerts_close_offset_y: int = -25
    alerts_click_cooldown_seconds: float = 1.5
    alerts_after_click_sleep_seconds: float = 0.4
    alerts_trade_only_when_alerted: bool = False
    alerts_trade_window_seconds: float = 8.0
    stake_value: float = 50.0
    expiry_seconds: int = 300
    expiry_auto_select: bool = False
    expiry_label: str = "5 min"
    manual_result_prompt_enabled: bool = True
    manual_result_prompt_timeout_seconds: float = 120.0
    tesseract_cmd: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    alert_popup_ocr_roi: Rect | None = None
    mt5_bridge_path: str = ""
    ignore_pings: bool = False
    signal_max_age_seconds: float = 20.0
    expiry_ocr_left_offset: int = 380
    expiry_ocr_top_offset: int = 20
    expiry_ocr_width: int = 460
    expiry_ocr_height: int = 560
    cross_tolerance_px: int = 3
    touch_requires_entry: bool = False
    line_update_min_distance_px: int = 12
    prevent_overlapping_trades: bool = True
    restart_after_trade: bool = False
    cooldown_seconds: float = 10.0
    click_delay_seconds: float = 0.0
    fps: float = 8.0
    ignore_right_ratio: float = 0.22
    min_row_coverage: float = 0.08
    price_force_from_resistance_mask: bool = False
    price_from_resistance_mask: bool = True
    price_secondary_max_ratio: float = 0.8
    exclude_line_band_px: int = 3
    ignore_blue: bool = True
    blue_hsv_lower: tuple[int, int, int] = (95, 80, 80)
    blue_hsv_upper: tuple[int, int, int] = (140, 255, 255)
    support_hsv_lower: tuple[int, int, int] = (40, 80, 80)
    support_hsv_upper: tuple[int, int, int] = (90, 255, 255)
    resistance_hsv_lower: tuple[int, int, int] = (0, 80, 80)
    resistance_hsv_upper: tuple[int, int, int] = (10, 255, 255)
    resistance2_hsv_lower: tuple[int, int, int] = (170, 80, 80)
    resistance2_hsv_upper: tuple[int, int, int] = (180, 255, 255)
    price_hsv_lower: tuple[int, int, int] = (0, 0, 180)
    price_hsv_upper: tuple[int, int, int] = (180, 60, 255)


@dataclass(frozen=True)
class ApiPriceConfig:
    enabled: bool = False
    provider: str = "http"
    url_template: str = ""
    json_path: str = "price"
    timeout_seconds: float = 2.5
    poll_interval_seconds: float = 0.25
    touch_tolerance: float = 0.0
    twelvedata_api_key_env: str = "TWELVEDATA_API_KEY"
    twelvedata_rest_fallback: bool = True
    finnhub_api_key_env: str = "FINNHUB_API_KEY"
    finnhub_rest_fallback: bool = True
    iq_email_env: str = "IQ_EMAIL"
    iq_password_env: str = "IQ_PASSWORD"
    iq_account_type: str = "PRACTICE"
    asset_step_delay_seconds: float = 0.3
    asset_after_open_delay_seconds: float = 0.3


@dataclass(frozen=True)
class ApiTriggerConfig:
    id: str
    iq_symbol: str
    direction: str
    condition: str
    target_price: float
    api_symbol: str | None = None
    once: bool = True
    cooldown_seconds: float = 5.0


@dataclass(frozen=True)
class ApiLevelConfig:
    id: str
    iq_symbol: str
    enabled: bool = True
    api_symbol: str | None = None
    buy_price: float | None = None
    sell_price: float | None = None
    buy_condition: str = "touch"
    sell_condition: str = "touch"
    once: bool = True
    cooldown_seconds: float = 5.0


@dataclass(frozen=True)
class ApiPanelConfig:
    enabled: bool = False
    base_url: str = ""
    robot_id: str = "default"
    api_key_env: str = "ROBO_PANEL_API_KEY"
    config_path: str = "/api/robot/config"
    levels_path: str = "/api/robot/levels"
    signals_path: str = "/api/robot/signals"
    events_path: str = "/api/robot/events"
    license_path: str = "/api/robot/check-license"
    timeout_seconds: float = 1.5
    levels_poll_interval_seconds: float = 2.0
    fetch_remote_config: bool = False
    send_price_events: bool = False
    send_verbose_events: bool = False


@dataclass(frozen=True)
class PusherConfig:
    enabled: bool = False
    app_key: str = ""
    cluster: str = "sa1"
    channel: str = "trading-signals"
    event: str = "signal.received"


@dataclass(frozen=True)
class ApiConfig:
    price: ApiPriceConfig = ApiPriceConfig()
    panel: ApiPanelConfig = ApiPanelConfig()
    pusher: PusherConfig = PusherConfig()
    triggers: list[ApiTriggerConfig] = field(default_factory=list)
    levels: list[ApiLevelConfig] = field(default_factory=list)


@dataclass(frozen=True)
class StrategyState:
    enabled: bool = False
    gale1_enabled: bool = True
    recovery_enabled: bool = False
    first_half_hour_only: bool = False
    signal_source_filter: str = ""
    timeframe_preference: str = "auto"
    initial_stake: float = 2.0
    current_stake: float = 2.0
    consecutive_losses: int = 0
    consecutive_wins: int = 0
    soros_pending: bool = False
    recovery_mode: bool = False
    recovery_step: int = 0
    total_loss_sum: float = 0.0
    session_profit: float = 0.0
    stop_win_target: float | None = None
    stop_loss_target: float | None = None
    last_result: str | None = None
    next_step_description: str = "Aguardando início"


@dataclass(frozen=True)
class BotConfig:
    symbol: str = "EURUSD"
    timeframe_seconds: int = 60
    order_duration_seconds: int = 60
    payout: float = 0.85
    max_candles_buffer: int = 1000
    risk: RiskConfig = RiskConfig()
    strategy: StrategyConfig = StrategyConfig()
    gui: GuiConfig = GuiConfig()
    api: ApiConfig = ApiConfig()
    strategy_state: StrategyState = StrategyState()


def _coerce_float(value: object, default: float) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except Exception:
        return default


def _coerce_int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except Exception:
        return default


def _coerce_optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except Exception:
        return None


def _coerce_optional_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except Exception:
        return None


def _coerce_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"1", "true", "yes", "y", "on"}:
            return True
        if v in {"0", "false", "no", "n", "off"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _coerce_str(value: object, default: str) -> str:
    if value is None:
        return default
    if isinstance(value, str):
        v = value.strip()
        return v if v else default
    try:
        return str(value)
    except Exception:
        return default


def _coerce_list_int(v: object, default: list[int]) -> list[int]:
    if isinstance(v, list):
        try:
            return [int(x) for x in v]  # type: ignore[arg-type]
        except Exception:
            return default
    return default


def _coerce_tuple3_int(v: object, default: tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(v, (list, tuple)) and len(v) == 3:
        try:
            return (int(v[0]), int(v[1]), int(v[2]))
        except Exception:
            return default
    return default


def _coerce_tuple2_float(value: object, default: tuple[float, float]) -> tuple[float, float]:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            return (float(value[0]), float(value[1]))
        except Exception:
            return default
    return default


def _parse_point(value: object) -> Point | None:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            return Point(x=int(value[0]), y=int(value[1]))
        except Exception:
            return None
    if isinstance(value, dict) and "x" in value and "y" in value:
        try:
            return Point(x=int(value["x"]), y=int(value["y"]))
        except Exception:
            return None
    return None


def _parse_rect(value: object) -> Rect | None:
    if isinstance(value, (list, tuple)) and len(value) == 4:
        try:
            return Rect(left=int(value[0]), top=int(value[1]), width=int(value[2]), height=int(value[3]))
        except Exception:
            return None
    if isinstance(value, dict) and {"left", "top", "width", "height"} <= set(value.keys()):
        try:
            return Rect(
                left=int(value["left"]),
                top=int(value["top"]),
                width=int(value["width"]),
                height=int(value["height"]),
            )
        except Exception:
            return None
    return None


def load_config(config_path: str | os.PathLike[str] | None = None) -> BotConfig:
    path = Path(config_path) if config_path else Path("config.toml")
    if not path.exists():
        return BotConfig()

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    bot = raw.get("bot", {})
    gui = raw.get("gui", {})
    api_raw = raw.get("api", {})
    risk = bot.get("risk", {})
    strategy = bot.get("strategy", {})

    risk_cfg = RiskConfig(
        initial_stake=_coerce_float(risk.get("initial_stake"), RiskConfig.initial_stake),
        martingale_multiplier=_coerce_float(
            risk.get("martingale_multiplier"), RiskConfig.martingale_multiplier
        ),
        max_martingale_steps=_coerce_int(
            risk.get("max_martingale_steps"), RiskConfig.max_martingale_steps
        ),
        stop_loss=_coerce_float(risk.get("stop_loss"), RiskConfig.stop_loss),
        stop_win=_coerce_float(risk.get("stop_win"), RiskConfig.stop_win),
    )

    strat_cfg = StrategyConfig(
        name=str(strategy.get("name", StrategyConfig.name)),
        rsi_period=_coerce_int(strategy.get("rsi_period"), StrategyConfig.rsi_period),
        oversold=_coerce_float(strategy.get("oversold"), StrategyConfig.oversold),
        overbought=_coerce_float(strategy.get("overbought"), StrategyConfig.overbought),
    )

    expiry_options_raw = gui.get("expiry_options", {}) if isinstance(gui, dict) else {}
    expiry_options: dict[int, Point] = {}
    if isinstance(expiry_options_raw, dict):
        for k, v in expiry_options_raw.items():
            try:
                key_int = int(k)
            except Exception:
                continue
            pt = _parse_point(v)
            if pt is not None:
                expiry_options[key_int] = pt

    multi_assets_raw = gui.get("multi_assets", []) if isinstance(gui, dict) else []
    multi_assets: list[GuiMultiAssetConfig] = []
    if isinstance(multi_assets_raw, list):
        for item in list(multi_assets_raw):
            if not isinstance(item, dict):
                continue
            roi = _parse_rect(item.get("roi"))
            invest_click = _parse_point(item.get("invest_click"))
            expiry_click = _parse_point(item.get("expiry_click"))
            expiry_option_click = _parse_point(item.get("expiry_option_click"))
            call_click = _parse_point(item.get("call_click"))
            put_click = _parse_point(item.get("put_click"))
            if (
                roi is None
                or invest_click is None
                or expiry_click is None
                or expiry_option_click is None
                or call_click is None
                or put_click is None
            ):
                continue
            multi_assets.append(
                GuiMultiAssetConfig(
                    roi=roi,
                    invest_click=invest_click,
                    expiry_click=expiry_click,
                    expiry_option_click=expiry_option_click,
                    call_click=call_click,
                    put_click=put_click,
                    name=_coerce_str(item.get("name"), "").strip(),
                )
            )

    gui_cfg = GuiConfig(
        roi=_parse_rect(gui.get("roi")) if isinstance(gui, dict) else None,
        grid_roi=_parse_rect(gui.get("grid_roi")) if isinstance(gui, dict) else None,
        grid_seam_px=_coerce_int(gui.get("grid_seam_px"), GuiConfig.grid_seam_px) if isinstance(gui, dict) else GuiConfig.grid_seam_px,
        grid_split_mode=(
            _coerce_str(gui.get("grid_split_mode"), GuiConfig.grid_split_mode).strip().lower()
            if isinstance(gui, dict)
            else GuiConfig.grid_split_mode
        ),
        grid_mid_x_px=_coerce_optional_int(gui.get("grid_mid_x_px")) if isinstance(gui, dict) else None,
        grid_mid_y_px=_coerce_optional_int(gui.get("grid_mid_y_px")) if isinstance(gui, dict) else None,
        grid_cell_padding_px=_coerce_int(gui.get("grid_cell_padding_px"), GuiConfig.grid_cell_padding_px)
        if isinstance(gui, dict)
        else GuiConfig.grid_cell_padding_px,
        grid_allow_simultaneous_trades=_coerce_bool(gui.get("grid_allow_simultaneous_trades"), GuiConfig.grid_allow_simultaneous_trades)
        if isinstance(gui, dict)
        else GuiConfig.grid_allow_simultaneous_trades,
        grid_base_invest_click=_parse_point(gui.get("grid_base_invest_click")) if isinstance(gui, dict) else None,
        grid_base_expiry_click=_parse_point(gui.get("grid_base_expiry_click")) if isinstance(gui, dict) else None,
        grid_base_expiry_option_click=_parse_point(gui.get("grid_base_expiry_option_click")) if isinstance(gui, dict) else None,
        grid_base_call_click=_parse_point(gui.get("grid_base_call_click")) if isinstance(gui, dict) else None,
        grid_base_put_click=_parse_point(gui.get("grid_base_put_click")) if isinstance(gui, dict) else None,
        grid_invest_offset=_coerce_tuple2_float(gui.get("grid_invest_offset"), GuiConfig.grid_invest_offset)
        if isinstance(gui, dict)
        else GuiConfig.grid_invest_offset,
        grid_expiry_offset=_coerce_tuple2_float(gui.get("grid_expiry_offset"), GuiConfig.grid_expiry_offset)
        if isinstance(gui, dict)
        else GuiConfig.grid_expiry_offset,
        grid_expiry_option_offset=_coerce_tuple2_float(gui.get("grid_expiry_option_offset"), GuiConfig.grid_expiry_option_offset)
        if isinstance(gui, dict)
        else GuiConfig.grid_expiry_option_offset,
        grid_call_offset=_coerce_tuple2_float(gui.get("grid_call_offset"), GuiConfig.grid_call_offset)
        if isinstance(gui, dict)
        else GuiConfig.grid_call_offset,
        grid_put_offset=_coerce_tuple2_float(gui.get("grid_put_offset"), GuiConfig.grid_put_offset)
        if isinstance(gui, dict)
        else GuiConfig.grid_put_offset,
        multi_assets=multi_assets,
        invest_click=_parse_point(gui.get("invest_click")) if isinstance(gui, dict) else None,
        expiry_click=_parse_point(gui.get("expiry_click")) if isinstance(gui, dict) else None,
        expiry_options=expiry_options,
        call_click=_parse_point(gui.get("call_click")) if isinstance(gui, dict) else None,
        put_click=_parse_point(gui.get("put_click")) if isinstance(gui, dict) else None,
        options_plus_click=_parse_point(gui.get("options_plus_click")) if isinstance(gui, dict) else None,
        asset_search_click=_parse_point(gui.get("asset_search_click")) if isinstance(gui, dict) else None,
        asset_watchlist_click=_parse_point(gui.get("asset_watchlist_click")) if isinstance(gui, dict) else None,
        asset_first_result_click=_parse_point(gui.get("asset_first_result_click"))
        if isinstance(gui, dict)
        else None,
        trading_history_click=_parse_point(gui.get("trading_history_click"))
        if isinstance(gui, dict)
        else None,
        trading_history_roi=_parse_rect(gui.get("trading_history_roi")) if isinstance(gui, dict) else None,
        asset_sidebar_roi=_coerce_list_int(gui.get("asset_sidebar_roi"), [0, 100, 300, 600])
        if isinstance(gui, dict)
        else [0, 100, 300, 600],
        asset_name_roi=_coerce_list_int(gui.get("asset_name_roi"), [0, 0, 300, 50])
        if isinstance(gui, dict)
        else [0, 0, 300, 50],
        asset_avoid_otc=_coerce_bool(gui.get("asset_avoid_otc"), True)
        if isinstance(gui, dict)
        else True,
        asset_use_watchlist=_coerce_bool(gui.get("asset_use_watchlist"), GuiConfig.asset_use_watchlist)
        if isinstance(gui, dict)
        else GuiConfig.asset_use_watchlist,
        asset_select_by_keyboard=_coerce_bool(gui.get("asset_select_by_keyboard"), GuiConfig.asset_select_by_keyboard)
        if isinstance(gui, dict)
        else GuiConfig.asset_select_by_keyboard,
        timer_roi=_parse_rect(gui.get("timer_roi")) if isinstance(gui, dict) else None,
        expiry_menu_roi=_parse_rect(gui.get("expiry_menu_roi")) if isinstance(gui, dict) else None,
        alerts_enabled=_coerce_bool(gui.get("alerts_enabled"), GuiConfig.alerts_enabled)
        if isinstance(gui, dict)
        else GuiConfig.alerts_enabled,
        alerts_roi=_parse_rect(gui.get("alerts_roi")) if isinstance(gui, dict) else None,
        alerts_icon_hsv_lower=_coerce_tuple3_int(
            gui.get("alerts_icon_hsv_lower"), GuiConfig.alerts_icon_hsv_lower
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_icon_hsv_lower,
        alerts_icon_hsv_upper=_coerce_tuple3_int(
            gui.get("alerts_icon_hsv_upper"), GuiConfig.alerts_icon_hsv_upper
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_icon_hsv_upper,
        alerts_min_area_px=_coerce_int(gui.get("alerts_min_area_px"), GuiConfig.alerts_min_area_px)
        if isinstance(gui, dict)
        else GuiConfig.alerts_min_area_px,
        alerts_open_offset_x=_coerce_int(gui.get("alerts_open_offset_x"), GuiConfig.alerts_open_offset_x)
        if isinstance(gui, dict)
        else GuiConfig.alerts_open_offset_x,
        alerts_open_offset_y=_coerce_int(gui.get("alerts_open_offset_y"), GuiConfig.alerts_open_offset_y)
        if isinstance(gui, dict)
        else GuiConfig.alerts_open_offset_y,
        alerts_close_offset_x=_coerce_int(gui.get("alerts_close_offset_x"), GuiConfig.alerts_close_offset_x)
        if isinstance(gui, dict)
        else GuiConfig.alerts_close_offset_x,
        alerts_close_offset_y=_coerce_int(gui.get("alerts_close_offset_y"), GuiConfig.alerts_close_offset_y)
        if isinstance(gui, dict)
        else GuiConfig.alerts_close_offset_y,
        alerts_click_cooldown_seconds=_coerce_float(
            gui.get("alerts_click_cooldown_seconds"), GuiConfig.alerts_click_cooldown_seconds
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_click_cooldown_seconds,
        alerts_after_click_sleep_seconds=_coerce_float(
            gui.get("alerts_after_click_sleep_seconds"), GuiConfig.alerts_after_click_sleep_seconds
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_after_click_sleep_seconds,
        alerts_trade_only_when_alerted=_coerce_bool(
            gui.get("alerts_trade_only_when_alerted"), GuiConfig.alerts_trade_only_when_alerted
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_trade_only_when_alerted,
        alerts_trade_window_seconds=_coerce_float(
            gui.get("alerts_trade_window_seconds"), GuiConfig.alerts_trade_window_seconds
        )
        if isinstance(gui, dict)
        else GuiConfig.alerts_trade_window_seconds,
        stake_value=_coerce_float(gui.get("stake_value"), GuiConfig.stake_value)
        if isinstance(gui, dict)
        else GuiConfig.stake_value,
        expiry_seconds=_coerce_int(gui.get("expiry_seconds"), GuiConfig.expiry_seconds)
        if isinstance(gui, dict)
        else GuiConfig.expiry_seconds,
        expiry_auto_select=_coerce_bool(gui.get("expiry_auto_select"), GuiConfig.expiry_auto_select)
        if isinstance(gui, dict)
        else GuiConfig.expiry_auto_select,
        expiry_label=_coerce_str(gui.get("expiry_label"), GuiConfig.expiry_label)
        if isinstance(gui, dict)
        else GuiConfig.expiry_label,
        manual_result_prompt_enabled=_coerce_bool(
            gui.get("manual_result_prompt_enabled"), GuiConfig.manual_result_prompt_enabled
        )
        if isinstance(gui, dict)
        else GuiConfig.manual_result_prompt_enabled,
        manual_result_prompt_timeout_seconds=_coerce_float(
            gui.get("manual_result_prompt_timeout_seconds"), GuiConfig.manual_result_prompt_timeout_seconds
        )
        if isinstance(gui, dict)
        else GuiConfig.manual_result_prompt_timeout_seconds,
        tesseract_cmd=_coerce_str(gui.get("tesseract_cmd"), GuiConfig.tesseract_cmd)
        if isinstance(gui, dict)
        else GuiConfig.tesseract_cmd,
        alert_popup_ocr_roi=_parse_rect(gui.get("alert_popup_ocr_roi")) if isinstance(gui, dict) else None,
        mt5_bridge_path=_coerce_str(gui.get("mt5_bridge_path"), GuiConfig.mt5_bridge_path)
        if isinstance(gui, dict)
        else GuiConfig.mt5_bridge_path,
        ignore_pings=_coerce_bool(gui.get("ignore_pings"), GuiConfig.ignore_pings)
        if isinstance(gui, dict)
        else GuiConfig.ignore_pings,
        signal_max_age_seconds=_coerce_float(gui.get("signal_max_age_seconds"), GuiConfig.signal_max_age_seconds)
        if isinstance(gui, dict)
        else GuiConfig.signal_max_age_seconds,
        expiry_ocr_left_offset=_coerce_int(
            gui.get("expiry_ocr_left_offset"), GuiConfig.expiry_ocr_left_offset
        )
        if isinstance(gui, dict)
        else GuiConfig.expiry_ocr_left_offset,
        expiry_ocr_top_offset=_coerce_int(gui.get("expiry_ocr_top_offset"), GuiConfig.expiry_ocr_top_offset)
        if isinstance(gui, dict)
        else GuiConfig.expiry_ocr_top_offset,
        expiry_ocr_width=_coerce_int(gui.get("expiry_ocr_width"), GuiConfig.expiry_ocr_width)
        if isinstance(gui, dict)
        else GuiConfig.expiry_ocr_width,
        expiry_ocr_height=_coerce_int(gui.get("expiry_ocr_height"), GuiConfig.expiry_ocr_height)
        if isinstance(gui, dict)
        else GuiConfig.expiry_ocr_height,
        cross_tolerance_px=_coerce_int(gui.get("cross_tolerance_px"), GuiConfig.cross_tolerance_px)
        if isinstance(gui, dict)
        else GuiConfig.cross_tolerance_px,
        touch_requires_entry=_coerce_bool(gui.get("touch_requires_entry"), GuiConfig.touch_requires_entry)
        if isinstance(gui, dict)
        else GuiConfig.touch_requires_entry,
        line_update_min_distance_px=_coerce_int(
            gui.get("line_update_min_distance_px"), GuiConfig.line_update_min_distance_px
        )
        if isinstance(gui, dict)
        else GuiConfig.line_update_min_distance_px,
        prevent_overlapping_trades=_coerce_bool(
            gui.get("prevent_overlapping_trades"), GuiConfig.prevent_overlapping_trades
        )
        if isinstance(gui, dict)
        else GuiConfig.prevent_overlapping_trades,
        restart_after_trade=_coerce_bool(
            gui.get("restart_after_trade"), GuiConfig.restart_after_trade
        )
        if isinstance(gui, dict)
        else GuiConfig.restart_after_trade,
        cooldown_seconds=_coerce_float(gui.get("cooldown_seconds"), GuiConfig.cooldown_seconds)
        if isinstance(gui, dict)
        else GuiConfig.cooldown_seconds,
        click_delay_seconds=_coerce_float(gui.get("click_delay_seconds"), GuiConfig.click_delay_seconds)
        if isinstance(gui, dict)
        else GuiConfig.click_delay_seconds,
        fps=_coerce_float(gui.get("fps"), GuiConfig.fps) if isinstance(gui, dict) else GuiConfig.fps,
        ignore_right_ratio=_coerce_float(gui.get("ignore_right_ratio"), GuiConfig.ignore_right_ratio)
        if isinstance(gui, dict)
        else GuiConfig.ignore_right_ratio,
        min_row_coverage=_coerce_float(gui.get("min_row_coverage"), GuiConfig.min_row_coverage)
        if isinstance(gui, dict)
        else GuiConfig.min_row_coverage,
        price_force_from_resistance_mask=_coerce_bool(
            gui.get("price_force_from_resistance_mask"), GuiConfig.price_force_from_resistance_mask
        )
        if isinstance(gui, dict)
        else GuiConfig.price_force_from_resistance_mask,
        price_from_resistance_mask=_coerce_bool(
            gui.get("price_from_resistance_mask"), GuiConfig.price_from_resistance_mask
        )
        if isinstance(gui, dict)
        else GuiConfig.price_from_resistance_mask,
        price_secondary_max_ratio=_coerce_float(
            gui.get("price_secondary_max_ratio"), GuiConfig.price_secondary_max_ratio
        )
        if isinstance(gui, dict)
        else GuiConfig.price_secondary_max_ratio,
        exclude_line_band_px=_coerce_int(gui.get("exclude_line_band_px"), GuiConfig.exclude_line_band_px)
        if isinstance(gui, dict)
        else GuiConfig.exclude_line_band_px,
        ignore_blue=_coerce_bool(gui.get("ignore_blue"), GuiConfig.ignore_blue)
        if isinstance(gui, dict)
        else GuiConfig.ignore_blue,
        blue_hsv_lower=_coerce_tuple3_int(gui.get("blue_hsv_lower"), GuiConfig.blue_hsv_lower)
        if isinstance(gui, dict)
        else GuiConfig.blue_hsv_lower,
        blue_hsv_upper=_coerce_tuple3_int(gui.get("blue_hsv_upper"), GuiConfig.blue_hsv_upper)
        if isinstance(gui, dict)
        else GuiConfig.blue_hsv_upper,
        support_hsv_lower=_coerce_tuple3_int(gui.get("support_hsv_lower"), GuiConfig.support_hsv_lower)
        if isinstance(gui, dict)
        else GuiConfig.support_hsv_lower,
        support_hsv_upper=_coerce_tuple3_int(gui.get("support_hsv_upper"), GuiConfig.support_hsv_upper)
        if isinstance(gui, dict)
        else GuiConfig.support_hsv_upper,
        resistance_hsv_lower=_coerce_tuple3_int(
            gui.get("resistance_hsv_lower"), GuiConfig.resistance_hsv_lower
        )
        if isinstance(gui, dict)
        else GuiConfig.resistance_hsv_lower,
        resistance_hsv_upper=_coerce_tuple3_int(
            gui.get("resistance_hsv_upper"), GuiConfig.resistance_hsv_upper
        )
        if isinstance(gui, dict)
        else GuiConfig.resistance_hsv_upper,
        resistance2_hsv_lower=_coerce_tuple3_int(
            gui.get("resistance2_hsv_lower"), GuiConfig.resistance2_hsv_lower
        )
        if isinstance(gui, dict)
        else GuiConfig.resistance2_hsv_lower,
        resistance2_hsv_upper=_coerce_tuple3_int(
            gui.get("resistance2_hsv_upper"), GuiConfig.resistance2_hsv_upper
        )
        if isinstance(gui, dict)
        else GuiConfig.resistance2_hsv_upper,
        price_hsv_lower=_coerce_tuple3_int(gui.get("price_hsv_lower"), GuiConfig.price_hsv_lower)
        if isinstance(gui, dict)
        else GuiConfig.price_hsv_lower,
        price_hsv_upper=_coerce_tuple3_int(gui.get("price_hsv_upper"), GuiConfig.price_hsv_upper)
        if isinstance(gui, dict)
        else GuiConfig.price_hsv_upper,
    )

    api_cfg = ApiConfig()
    if isinstance(api_raw, dict):
        price_raw = api_raw.get("price", {})
        panel_raw = api_raw.get("panel", {})
        price_cfg = ApiPriceConfig(
            enabled=_coerce_bool(
                (price_raw.get("enabled") if isinstance(price_raw, dict) else None), ApiPriceConfig.enabled
            ),
            provider=_coerce_str(
                (price_raw.get("provider") if isinstance(price_raw, dict) else None), ApiPriceConfig.provider
            ),
            url_template=_coerce_str(
                (price_raw.get("url_template") if isinstance(price_raw, dict) else None), ApiPriceConfig.url_template
            ),
            json_path=_coerce_str(
                (price_raw.get("json_path") if isinstance(price_raw, dict) else None), ApiPriceConfig.json_path
            ),
            timeout_seconds=_coerce_float(
                (price_raw.get("timeout_seconds") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.timeout_seconds,
            ),
            poll_interval_seconds=_coerce_float(
                (price_raw.get("poll_interval_seconds") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.poll_interval_seconds,
            ),
            touch_tolerance=_coerce_float(
                (price_raw.get("touch_tolerance") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.touch_tolerance,
            ),
            twelvedata_api_key_env=_coerce_str(
                (price_raw.get("twelvedata_api_key_env") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.twelvedata_api_key_env,
            ),
            twelvedata_rest_fallback=_coerce_bool(
                (price_raw.get("twelvedata_rest_fallback") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.twelvedata_rest_fallback,
            ),
            finnhub_api_key_env=_coerce_str(
                (price_raw.get("finnhub_api_key_env") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.finnhub_api_key_env,
            ),
            finnhub_rest_fallback=_coerce_bool(
                (price_raw.get("finnhub_rest_fallback") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.finnhub_rest_fallback,
            ),
            iq_email_env=_coerce_str(
                (price_raw.get("iq_email_env") if isinstance(price_raw, dict) else None), ApiPriceConfig.iq_email_env
            ),
            iq_password_env=_coerce_str(
                (price_raw.get("iq_password_env") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.iq_password_env,
            ),
            iq_account_type=_coerce_str(
                (price_raw.get("iq_account_type") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.iq_account_type,
            ),
            asset_step_delay_seconds=_coerce_float(
                (price_raw.get("asset_step_delay_seconds") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.asset_step_delay_seconds,
            ),
            asset_after_open_delay_seconds=_coerce_float(
                (price_raw.get("asset_after_open_delay_seconds") if isinstance(price_raw, dict) else None),
                ApiPriceConfig.asset_after_open_delay_seconds,
            ),
        )
        panel_cfg = ApiPanelConfig(
            enabled=_coerce_bool(
                (panel_raw.get("enabled") if isinstance(panel_raw, dict) else None), ApiPanelConfig.enabled
            ),
            base_url=_coerce_str(
                (panel_raw.get("base_url") if isinstance(panel_raw, dict) else None), ApiPanelConfig.base_url
            ),
            robot_id=_coerce_str(
                (panel_raw.get("robot_id") if isinstance(panel_raw, dict) else None), ApiPanelConfig.robot_id
            ),
            api_key_env=_coerce_str(
                (panel_raw.get("api_key_env") if isinstance(panel_raw, dict) else None), ApiPanelConfig.api_key_env
            ),
            config_path=_coerce_str(
                (panel_raw.get("config_path") if isinstance(panel_raw, dict) else None), ApiPanelConfig.config_path
            ),
            levels_path=_coerce_str(
                (panel_raw.get("levels_path") if isinstance(panel_raw, dict) else None), ApiPanelConfig.levels_path
            ),
            signals_path=_coerce_str(
                (panel_raw.get("signals_path") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.signals_path,
            ),
            events_path=_coerce_str(
                (panel_raw.get("events_path") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.events_path,
            ),
            license_path=_coerce_str(
                (panel_raw.get("license_path") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.license_path,
            ),
            timeout_seconds=_coerce_float(
                (panel_raw.get("timeout_seconds") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.timeout_seconds,
            ),
            levels_poll_interval_seconds=_coerce_float(
                (panel_raw.get("levels_poll_interval_seconds") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.levels_poll_interval_seconds,
            ),
            fetch_remote_config=_coerce_bool(
                (panel_raw.get("fetch_remote_config") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.fetch_remote_config,
            ),
            send_price_events=_coerce_bool(
                (panel_raw.get("send_price_events") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.send_price_events,
            ),
            send_verbose_events=_coerce_bool(
                (panel_raw.get("send_verbose_events") if isinstance(panel_raw, dict) else None),
                ApiPanelConfig.send_verbose_events,
            ),
        )
        
        pusher_raw = api_raw.get("pusher", {})
        pusher_cfg = PusherConfig(
            enabled=_coerce_bool(pusher_raw.get("enabled"), False),
            app_key=_coerce_str(pusher_raw.get("app_key"), ""),
            cluster=_coerce_str(pusher_raw.get("cluster"), "sa1"),
            channel=_coerce_str(pusher_raw.get("channel"), "trading-signals"),
            event=_coerce_str(pusher_raw.get("event"), "signal.received")
        )

        triggers: list[ApiTriggerConfig] = []
        triggers_raw = api_raw.get("triggers", [])
        if isinstance(triggers_raw, list):
            for idx, t in enumerate(triggers_raw):
                if not isinstance(t, dict):
                    continue
                tid = _coerce_str(t.get("id"), "").strip()
                iq_symbol = _coerce_str(t.get("iq_symbol"), "")
                direction = _coerce_str(t.get("direction"), "")
                condition = _coerce_str(t.get("condition"), "")
                try:
                    target_price = float(t.get("target_price"))  # type: ignore[arg-type]
                except Exception:
                    continue
                if not iq_symbol or not direction or not condition:
                    continue
                api_symbol = _coerce_str(t.get("api_symbol"), "").strip()
                if not tid:
                    tid = f"trigger:{idx}:{iq_symbol}:{direction}:{condition}:{target_price}"
                triggers.append(
                    ApiTriggerConfig(
                        id=tid,
                        iq_symbol=iq_symbol,
                        api_symbol=(api_symbol if api_symbol else None),
                        direction=direction,
                        condition=condition,
                        target_price=float(target_price),
                        once=_coerce_bool(t.get("once"), ApiTriggerConfig.once),
                        cooldown_seconds=_coerce_float(t.get("cooldown_seconds"), ApiTriggerConfig.cooldown_seconds),
                    )
                )
        levels: list[ApiLevelConfig] = []
        levels_raw = api_raw.get("levels", [])
        if isinstance(levels_raw, list):
            for idx, lv in enumerate(levels_raw):
                if not isinstance(lv, dict):
                    continue
                lid = _coerce_str(lv.get("id"), "").strip()
                iq_symbol = _coerce_str(lv.get("iq_symbol"), "")
                if not iq_symbol:
                    continue
                api_symbol = _coerce_str(lv.get("api_symbol"), "").strip()
                buy_price = None
                sell_price = None
                if lv.get("buy_price") is not None:
                    try:
                        buy_price = float(lv.get("buy_price"))  # type: ignore[arg-type]
                    except Exception:
                        buy_price = None
                if lv.get("sell_price") is not None:
                    try:
                        sell_price = float(lv.get("sell_price"))  # type: ignore[arg-type]
                    except Exception:
                        sell_price = None
                buy_condition = _coerce_str(lv.get("buy_condition"), ApiLevelConfig.buy_condition)
                sell_condition = _coerce_str(lv.get("sell_condition"), ApiLevelConfig.sell_condition)
                enabled = _coerce_bool(lv.get("enabled"), ApiLevelConfig.enabled)
                once = _coerce_bool(lv.get("once"), ApiLevelConfig.once)
                cooldown_seconds = _coerce_float(lv.get("cooldown_seconds"), ApiLevelConfig.cooldown_seconds)
                if not lid:
                    lid = f"level:{idx}:{iq_symbol}"
                levels.append(
                    ApiLevelConfig(
                        id=lid,
                        iq_symbol=iq_symbol,
                        enabled=enabled,
                        api_symbol=(api_symbol if api_symbol else None),
                        buy_price=buy_price,
                        sell_price=sell_price,
                        buy_condition=buy_condition,
                        sell_condition=sell_condition,
                        once=once,
                        cooldown_seconds=cooldown_seconds,
                    )
                )

        expanded_triggers: list[ApiTriggerConfig] = []
        for lv in levels:
            if not bool(lv.enabled):
                continue
            sym = lv.iq_symbol
            api_sym = lv.api_symbol
            if lv.buy_price is not None:
                expanded_triggers.append(
                    ApiTriggerConfig(
                        id=f"{lv.id}:buy:{lv.buy_price}",
                        iq_symbol=sym,
                        api_symbol=api_sym,
                        direction="call",
                        condition=str(lv.buy_condition),
                        target_price=float(lv.buy_price),
                        once=bool(lv.once),
                        cooldown_seconds=float(lv.cooldown_seconds),
                    )
                )
            if lv.sell_price is not None:
                expanded_triggers.append(
                    ApiTriggerConfig(
                        id=f"{lv.id}:sell:{lv.sell_price}",
                        iq_symbol=sym,
                        api_symbol=api_sym,
                        direction="put",
                        condition=str(lv.sell_condition),
                        target_price=float(lv.sell_price),
                        once=bool(lv.once),
                        cooldown_seconds=float(lv.cooldown_seconds),
                    )
                )

        api_cfg = ApiConfig(panel=panel_cfg, price=price_cfg, pusher=pusher_cfg, triggers=[*triggers, *expanded_triggers], levels=levels)

    # Carrega estado da estratégia se existir
    strategy_state_raw = raw.get("strategy_state", {})
    strategy_state = StrategyState(
        enabled=_coerce_bool(strategy_state_raw.get("enabled"), False),
        gale1_enabled=_coerce_bool(strategy_state_raw.get("gale1_enabled"), True),
        recovery_enabled=_coerce_bool(strategy_state_raw.get("recovery_enabled"), False),
        first_half_hour_only=_coerce_bool(strategy_state_raw.get("first_half_hour_only"), False),
        signal_source_filter=_coerce_str(strategy_state_raw.get("signal_source_filter"), ""),
        timeframe_preference=_coerce_str(strategy_state_raw.get("timeframe_preference"), "auto"),
        initial_stake=_coerce_float(strategy_state_raw.get("initial_stake"), 2.0),
        current_stake=_coerce_float(strategy_state_raw.get("current_stake"), 2.0),
        consecutive_losses=_coerce_int(strategy_state_raw.get("consecutive_losses"), 0),
        consecutive_wins=_coerce_int(strategy_state_raw.get("consecutive_wins"), 0),
        soros_pending=_coerce_bool(strategy_state_raw.get("soros_pending"), False),
        recovery_mode=_coerce_bool(strategy_state_raw.get("recovery_mode"), False),
        recovery_step=_coerce_int(strategy_state_raw.get("recovery_step"), 0),
        total_loss_sum=_coerce_float(strategy_state_raw.get("total_loss_sum"), 0.0),
        session_profit=_coerce_float(strategy_state_raw.get("session_profit"), 0.0),
        stop_win_target=_coerce_optional_float(strategy_state_raw.get("stop_win_target")),
        stop_loss_target=_coerce_optional_float(strategy_state_raw.get("stop_loss_target")),
        last_result=_coerce_str(strategy_state_raw.get("last_result"), None),
        next_step_description=_coerce_str(strategy_state_raw.get("next_step_description"), "Aguardando início"),
    )

    return BotConfig(
        symbol=str(bot.get("symbol", BotConfig.symbol)),
        timeframe_seconds=_coerce_int(bot.get("timeframe_seconds"), BotConfig.timeframe_seconds),
        order_duration_seconds=_coerce_int(
            bot.get("order_duration_seconds"), BotConfig.order_duration_seconds
        ),
        payout=_coerce_float(bot.get("payout"), BotConfig.payout),
        max_candles_buffer=_coerce_int(
            bot.get("max_candles_buffer"), BotConfig.max_candles_buffer
        ),
        risk=risk_cfg,
        strategy=strat_cfg,
        gui=gui_cfg,
        api=api_cfg,
        strategy_state=strategy_state,
    )
