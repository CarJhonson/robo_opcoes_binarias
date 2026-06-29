from __future__ import annotations

import datetime as dt

from robo_opcoes_binarias.config import BotConfig
from robo_opcoes_binarias.mt5_log_publisher import (
    ParsedMt5IcebergSignal,
    _build_payload,
    _panel_headers,
    parse_mt5_log_line,
)


def test_parse_mt5_log_line_iceberg_compra() -> None:
    line = (
        "KJ\t0\t05:01:00.988\tCEREBRO_IA_V23_ONLINE (XAUUSD,M1)\t"
        "Alert: ICEBERG | XAUUSD | 🧊 ABSORÇÃO COMPRA (Iceberg) | Eff: 0.001579 | Conf: 92%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 29))
    assert parsed is not None
    assert parsed.symbol == "XAUUSD"
    assert parsed.timeframe == "M1"
    assert parsed.direction == "call"
    assert parsed.confidence_percent == 92.0
    assert parsed.eff_value == 0.001579


def test_parse_mt5_log_line_iceberg_venda() -> None:
    line = (
        "CF\t0\t18:56:05.572\tCEREBRO_IA_V23_ONLINE (USDCHF,M5)\t"
        "Alert: ICEBERG | USDCHF | ABSORCAO VENDA (Iceberg) | Eff: 0.000000 | Conf: 100%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 28))
    assert parsed is not None
    assert parsed.symbol == "USDCHF"
    assert parsed.timeframe == "M5"
    assert parsed.direction == "put"
    assert parsed.confidence_percent == 100.0


def test_parse_mt5_log_line_iceberg_without_alert_prefix() -> None:
    line = (
        "CF\t0\t18:56:05.572\tCEREBRO_IA_V23_ONLINE (USDJPY,M1)\t"
        "ICEBERG | USDJPY | ABSORCAO VENDA (Iceberg) | Eff: 0.000200 | Conf: 65%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 29))
    assert parsed is not None
    assert parsed.symbol == "USDJPY"
    assert parsed.timeframe == "M1"
    assert parsed.direction == "put"
    assert parsed.confidence_percent == 65.0


def test_parse_mt5_log_line_accepts_message_filter_text() -> None:
    line = (
        "CF\t0\t18:56:05.572\tCEREBRO_IA_V23_ONLINE (USDJPY,M1)\t"
        "ICEBERG | USDJPY | ABSORCAO VENDA (Iceberg) | Eff: 0.000200 | Conf: 65%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 29), source_filter="iceberg")
    assert parsed is not None
    assert parsed.direction == "put"


def test_parse_mt5_log_line_converts_otc_symbol() -> None:
    line = (
        "CF\t0\t18:56:05.572\tCEREBRO_IA_V23_ONLINE (EURUSD-OTCiqo,M1)\t"
        "ICEBERG | EURUSD-OTCiqo | ABSORCAO VENDA (Iceberg) | Eff: 0.000200 | Conf: 99%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 29))
    assert parsed is not None
    assert parsed.symbol == "EURUSD (OTC)"
    assert parsed.timeframe == "M1"
    assert parsed.direction == "put"


def test_parse_mt5_log_line_ignores_non_iceberg() -> None:
    line = (
        "ON\t0\t00:09:00.398\tCEREBRO_IA_V23_ONLINE (XAUUSD,M1)\t"
        "Alert: MAESTRO | XAUUSD: Engolfo de Baixa | Reversão baixista confirmada | Força: 94%"
    )
    parsed = parse_mt5_log_line(line, log_date=dt.date(2026, 5, 29))
    assert parsed is None


def test_build_payload_accepts_robot_id_override() -> None:
    signal = ParsedMt5IcebergSignal(
        indicator_name="CEREBRO_IA_V23_ONLINE",
        symbol="XAUUSD",
        timeframe="M1",
        direction="call",
        timestamp=float(dt.datetime(2026, 5, 29, 12, 0, 0).timestamp()),
        confidence_percent=99.0,
        eff_value=None,
        message="Alert: ICEBERG | XAUUSD | ABSORCAO COMPRA (Iceberg) | Conf: 99%",
        raw_line="raw",
    )
    payload = _build_payload(BotConfig(), signal, robot_id="ui-robot")
    assert payload["robot_id"] == "ui-robot"


def test_panel_headers_accepts_direct_api_key_override() -> None:
    headers = _panel_headers(BotConfig(), api_key="secret-token")
    assert headers["Authorization"] == "Bearer secret-token"
