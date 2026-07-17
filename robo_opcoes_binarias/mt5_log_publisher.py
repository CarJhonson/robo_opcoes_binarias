from __future__ import annotations

import datetime as dt
import hashlib
import logging
import os
import re
import time
import unicodedata
from codecs import BOM_UTF16_BE, BOM_UTF16_LE, BOM_UTF8
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

import requests

from .config import BotConfig

logger = logging.getLogger("robo.mt5_log_publisher")

_SOURCE_RE = re.compile(r"^(?P<name>.+?)\s+\((?P<symbol>[^,]+),(?P<timeframe>[^)]+)\)$")
_CONF_RE = re.compile(r"CONF:\s*(?P<value>\d+(?:[.,]\d+)?)\s*%", re.IGNORECASE)
_EFF_RE = re.compile(r"EFF:\s*(?P<value>-?\d+(?:[.,]\d+)?)", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedMt5IcebergSignal:
    indicator_name: str
    symbol: str
    timeframe: str
    direction: str
    timestamp: float
    confidence_percent: float
    eff_value: float | None
    message: str
    raw_line: str


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _normalize_text(text: str) -> str:
    return _strip_accents(str(text or "")).upper().strip()


def _normalize_symbol(text: str) -> str:
    raw = _normalize_text(text)
    compact = re.sub(r"[^A-Z0-9]", "", raw)
    for suffix in ("OTCIQO", "OTCIQ", "OTC"):
        if compact.endswith(suffix):
            base = compact[: -len(suffix)].strip()
            if base:
                return f"{base} (OTC)"
    return compact


def _normalize_timeframe(text: str) -> str:
    raw = _normalize_text(text).replace(" ", "")
    if raw.startswith("PERIOD_"):
        raw = raw[7:]
    return raw


def _matches_source_filter(source_filter: str, source_txt: str, message_txt: str) -> bool:
    filt = _normalize_text(source_filter)
    if not filt:
        return True
    return filt in _normalize_text(source_txt) or filt in _normalize_text(message_txt)


def _should_log_raw_line(raw_line: str, raw_log_mode: str) -> bool:
    mode = str(raw_log_mode or "all").strip().lower()
    if mode == "iceberg":
        normalized = _normalize_text(raw_line)
        return "ICEBERG" in normalized
    return True


def _signal_hash_suffix(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8", errors="ignore")).hexdigest()[:6]


def build_signal_key(symbol: str, direction: str, timeframe: str, signal_ts: float, message: str) -> str:
    sym = _normalize_symbol(symbol).lower()
    tf = _normalize_timeframe(timeframe).lower()
    direction_norm = str(direction or "").strip().lower()
    ts_int = int(float(signal_ts))
    seed = f"{sym}|{direction_norm}|{tf}|{ts_int}|{message}"
    return f"sig_{sym}_{direction_norm}_{tf}_{ts_int}_{_signal_hash_suffix(seed)}"


def parse_mt5_log_line(raw_line: str, log_date: dt.date, source_filter: str = "CEREBRO_IA_V23_ONLINE") -> ParsedMt5IcebergSignal | None:
    line = str(raw_line or "").rstrip("\r\n")
    if not line:
        return None

    parts = line.split("\t")
    if len(parts) < 5:
        return None

    time_txt = str(parts[2]).strip()
    source_txt = str(parts[3]).strip()
    message_txt = str(parts[4]).strip()
    if not time_txt or not source_txt or not message_txt:
        return None

    if not _matches_source_filter(source_filter, source_txt, message_txt):
        return None

    message_norm = _normalize_text(message_txt)
    if "ICEBERG" not in message_norm:
        return None
    if "ABSOR" not in message_norm:
        return None

    source_match = _SOURCE_RE.match(source_txt)
    if not source_match:
        return None

    direction = ""
    if "COMPRA" in message_norm:
        direction = "call"
    elif "VENDA" in message_norm:
        direction = "put"
    if not direction:
        return None

    symbol = _normalize_symbol(source_match.group("symbol"))
    timeframe = _normalize_timeframe(source_match.group("timeframe"))
    if not symbol or not timeframe:
        return None

    conf_match = _CONF_RE.search(message_norm)
    if not conf_match:
        return None
    try:
        confidence_percent = float(conf_match.group("value").replace(",", "."))
    except Exception:
        return None

    eff_value: float | None = None
    eff_match = _EFF_RE.search(message_norm)
    if eff_match:
        try:
            eff_value = float(eff_match.group("value").replace(",", "."))
        except Exception:
            eff_value = None

    try:
        time_value = dt.datetime.strptime(time_txt, "%H:%M:%S.%f").time()
    except ValueError:
        try:
            time_value = dt.datetime.strptime(time_txt, "%H:%M:%S").time()
        except ValueError:
            return None

    ts_dt = dt.datetime.combine(log_date, time_value)
    return ParsedMt5IcebergSignal(
        indicator_name=str(source_match.group("name") or "").strip(),
        symbol=symbol,
        timeframe=timeframe,
        direction=direction,
        timestamp=float(ts_dt.timestamp()),
        confidence_percent=confidence_percent,
        eff_value=eff_value,
        message=message_txt,
        raw_line=line,
    )


def _resolve_panel_api_key(
    config: BotConfig,
    *,
    api_key: str | None = None,
    api_key_env: str | None = None,
) -> str:
    direct_value = str(api_key or "").strip()
    if direct_value:
        return direct_value
    env_name = str(api_key_env or "").strip()
    if not env_name:
        panel_cfg = config.api.panel
        env_name = str(getattr(panel_cfg, "api_key_env", "") or "").strip()
    if not env_name:
        return ""
    return os.environ.get(env_name, "").strip()


def _panel_headers(
    config: BotConfig,
    *,
    api_key: str | None = None,
    api_key_env: str | None = None,
) -> dict[str, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    resolved_api_key = _resolve_panel_api_key(config, api_key=api_key, api_key_env=api_key_env)
    if resolved_api_key:
        headers["Authorization"] = f"Bearer {resolved_api_key}"
    return headers


def _resolve_target_url(config: BotConfig, override_url: str | None = None) -> str:
    if override_url and str(override_url).strip():
        return str(override_url).strip()
    panel_cfg = config.api.panel
    base_url = str(getattr(panel_cfg, "base_url", "") or "").strip().rstrip("/")
    path = str(getattr(panel_cfg, "signals_path", "/api/robot/signals") or "/api/robot/signals").strip()
    if not base_url:
        raise ValueError("api.panel.base_url nao configurado no config.toml")
    if not path.startswith("/"):
        path = "/" + path
    return base_url + path


def _sleep_with_stop(seconds: float, stop_requested: Callable[[], bool] | None = None) -> bool:
    end_at = time.monotonic() + max(0.0, float(seconds))
    while time.monotonic() < end_at:
        if callable(stop_requested):
            try:
                if bool(stop_requested()):
                    return True
            except Exception:
                pass
        time.sleep(min(0.2, max(0.01, end_at - time.monotonic())))
    return False


def _resolve_panel_robot_id(config: BotConfig, robot_id: str | None = None) -> str:
    override_value = str(robot_id or "").strip()
    if override_value:
        return override_value
    return str(getattr(config.api.panel, "robot_id", "default") or "default").strip()


def _resolve_panel_timeout(config: BotConfig, timeout_seconds: float | None = None) -> float:
    if timeout_seconds is not None:
        try:
            return float(timeout_seconds)
        except Exception:
            pass
    return float(getattr(config.api.panel, "timeout_seconds", 1.5) or 1.5)


def _normalize_whatsapp_number(number: str) -> str:
    raw = str(number or "").strip()
    if not raw:
        return ""
    compact = re.sub(r"\s+", "", raw)
    lower = compact.lower()
    if lower.endswith("-group"):
        digits = re.sub(r"\D+", "", compact[:-6])
        return f"{digits}-group" if digits else ""
    if lower.endswith("@g.us"):
        digits = re.sub(r"\D+", "", compact.split("@", 1)[0])
        return f"{digits}@g.us" if digits else ""
    return re.sub(r"\D+", "", compact)


def _parse_whatsapp_targets(numbers_csv: str | None) -> list[str]:
    targets: list[str] = []
    seen: set[str] = set()
    for raw in str(numbers_csv or "").split(","):
        normalized = _normalize_whatsapp_number(raw)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        targets.append(normalized)
    return targets


def _normalize_base_url(base_url: str) -> str:
    raw = str(base_url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    return raw.rstrip("/")


def _resolve_zapi_url(base_url: str, instance_id: str, instance_token: str) -> str:
    normalized_base = _normalize_base_url(base_url)
    if not normalized_base:
        raise ValueError("ZAPI_BASE_URL nao configurado")
    instance_id_norm = str(instance_id or "").strip().strip("/")
    instance_token_norm = str(instance_token or "").strip().strip("/")
    if not instance_id_norm:
        raise ValueError("ZAPI_INSTANCE_ID nao configurado")
    if not instance_token_norm:
        raise ValueError("ZAPI_INSTANCE_TOKEN nao configurado")

    parsed = urlsplit(normalized_base)
    path = parsed.path.rstrip("/")
    if not path.endswith("/instances"):
        path = path + "/instances"
    path = f"{path}/{instance_id_norm}/token/{instance_token_norm}/send-text"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _build_whatsapp_message(signal: ParsedMt5IcebergSignal) -> str:
    direction_label = "COMPRA" if str(signal.direction or "").strip().lower() == "call" else "VENDA"
    return (
        f"ATIVO {signal.symbol} ICEBERG DE {direction_label} "
        f"{float(signal.confidence_percent):.2f}% de confianca"
    )


def _send_whatsapp_via_zapi(
    *,
    base_url: str,
    verify_ssl: bool,
    instance_id: str,
    instance_token: str,
    client_token: str,
    target_numbers: list[str],
    message: str,
    timeout_seconds: float,
) -> tuple[int, int]:
    if not target_numbers:
        raise ValueError("Nenhum numero de WhatsApp configurado")
    request_url = _resolve_zapi_url(base_url, instance_id, instance_token)
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    client_token_norm = str(client_token or "").strip()
    if client_token_norm:
        headers["Client-Token"] = client_token_norm

    sent_count = 0
    error_count = 0
    for target in target_numbers:
        try:
            response = requests.post(
                request_url,
                json={"phone": target, "message": message},
                headers=headers,
                timeout=max(1.0, float(timeout_seconds)),
                verify=bool(verify_ssl),
            )
            if 200 <= int(response.status_code) < 300:
                sent_count += 1
                logger.info("WhatsApp ICEBERG enviado via Z-API para %s", target)
            else:
                error_count += 1
                logger.error("HTTP %s ao enviar WhatsApp ICEBERG para %s: %s", response.status_code, target, response.text)
        except Exception as exc:
            error_count += 1
            logger.error("Falha enviando WhatsApp ICEBERG para %s: %s", target, exc)
    return sent_count, error_count


def _build_payload(
    config: BotConfig,
    signal: ParsedMt5IcebergSignal,
    *,
    robot_id: str | None = None,
) -> dict:
    signal_key = build_signal_key(
        symbol=signal.symbol,
        direction=signal.direction,
        timeframe=signal.timeframe,
        signal_ts=signal.timestamp,
        message=signal.message,
    )
    payload = {
        "robot_id": _resolve_panel_robot_id(config, robot_id),
        "symbol": signal.symbol,
        "direction": signal.direction,
        "timeframe": signal.timeframe,
        "timestamp": int(signal.timestamp),
        "action": "execute",
        "event": "signal",
        "source": "iceberg",
        "fonte": "iceberg",
        "signal_key": signal_key,
        "indicator_name": signal.indicator_name,
        "indicator_event": "iceberg",
        "confidence_percent": float(signal.confidence_percent),
        "message": signal.message,
        "published": True,
    }
    if signal.eff_value is not None:
        payload["eff_value"] = float(signal.eff_value)
    return payload


def _find_mt5_log_dirs(manual_path: str | None = None) -> list[Path]:
    if manual_path:
        p = Path(manual_path).expanduser()
        if p.is_file():
            return [p.parent]
        if (p / "MQL5" / "Logs").exists():
            return [p / "MQL5" / "Logs"]
        if (p / "Logs").exists():
            return [p / "Logs"]
        return [p]

    base = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal"
    if not base.exists():
        return []
    dirs = [p for p in base.glob("*/MQL5/Logs") if p.exists()]
    return sorted(dirs, key=lambda item: item.stat().st_mtime, reverse=True)


class _LogFollower:
    def __init__(self, log_path: Path, start_from_end: bool) -> None:
        self.log_path = log_path
        self.start_from_end = start_from_end
        self._position = 0
        self._encoding = "utf-8"
        self._bom_size = 0
        self._pending_text = ""
        self._initialized = False

    def open(self) -> None:
        with open(self.log_path, "rb") as fh:
            head = fh.read(512)
            fh.seek(0, os.SEEK_END)
            current_size = fh.tell()
        self._encoding, self._bom_size = self._detect_encoding(head)
        self._pending_text = ""
        self._position = current_size if self.start_from_end else self._bom_size
        self._initialized = True

    def _detect_encoding(self, head: bytes) -> tuple[str, int]:
        if head.startswith(BOM_UTF8):
            return "utf-8", len(BOM_UTF8)
        if head.startswith(BOM_UTF16_LE):
            return "utf-16-le", len(BOM_UTF16_LE)
        if head.startswith(BOM_UTF16_BE):
            return "utf-16-be", len(BOM_UTF16_BE)
        if b"\x00" in head:
            even_zeros = head[0::2].count(0)
            odd_zeros = head[1::2].count(0)
            return ("utf-16-le", 0) if odd_zeros >= even_zeros else ("utf-16-be", 0)
        return "utf-8", 0

    def _decode_bytes(self, raw: bytes) -> str:
        encodings = [self._encoding, "utf-8", "cp1252", "latin-1"]
        tried: set[str] = set()
        for encoding in encodings:
            if not encoding or encoding in tried:
                continue
            tried.add(encoding)
            try:
                return raw.decode(encoding)
            except Exception:
                continue
        return raw.decode(self._encoding, errors="replace")

    def read_new_lines(self) -> list[str]:
        try:
            current_size = self.log_path.stat().st_size
        except FileNotFoundError:
            return []

        if not self._initialized:
            self.open()
            return []

        if current_size < self._position:
            self.open()
            if not self.start_from_end:
                self._position = self._bom_size

        with open(self.log_path, "rb") as fh:
            fh.seek(self._position)
            raw = fh.read()
            self._position = fh.tell()
        if not raw:
            return []

        text = self._pending_text + self._decode_bytes(raw)
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if normalized.endswith("\n"):
            self._pending_text = ""
            return [line for line in normalized.split("\n") if line]
        parts = normalized.split("\n")
        self._pending_text = parts.pop() if parts else normalized
        return [line for line in parts if line]

    def close(self) -> None:
        self._pending_text = ""
        self._initialized = False

    @property
    def position(self) -> int:
        return int(self._position)


def run_mt5_log_publisher(
    config: BotConfig,
    *,
    logs_dir: str | None = None,
    target_url: str | None = None,
    panel_robot_id: str | None = None,
    panel_api_key: str | None = None,
    panel_api_key_env: str | None = None,
    panel_timeout_seconds: float | None = None,
    source_filter: str = "CEREBRO_IA_V23_ONLINE",
    min_confidence_percent: float = 98.0,
    poll_seconds: float = 0.5,
    heartbeat_seconds: float = 3.0,
    raw_log_mode: str = "all",
    start_from_end: bool = True,
    dry_run: bool = False,
    enable_signal_publish: bool = True,
    enable_whatsapp_send: bool = False,
    whatsapp_numbers_csv: str | None = None,
    zapi_base_url: str | None = None,
    zapi_verify_ssl: bool = False,
    zapi_instance_id: str | None = None,
    zapi_instance_token: str | None = None,
    zapi_client_token: str | None = None,
    stop_requested: Callable[[], bool] | None = None,
    on_signal: Callable[[ParsedMt5IcebergSignal, dict, str], None] | None = None,
) -> int:
    dirs = _find_mt5_log_dirs(logs_dir)
    if not dirs:
        logger.error("Nenhuma pasta MQL5\\Logs encontrada.")
        return 1

    selected_dir = dirs[0]
    logger.info("Monitorando MQL5\\Logs em %s", selected_dir)
    resolved_target = ""
    if bool(enable_signal_publish):
        try:
            resolved_target = _resolve_target_url(config, target_url)
        except Exception as exc:
            logger.error("Falha ao resolver endpoint de sinais: %s", exc)
            return 1
        logger.info("Destino dos sinais: %s", resolved_target)
    else:
        logger.info("Envio ao painel desabilitado pela UI.")
    whatsapp_targets = _parse_whatsapp_targets(whatsapp_numbers_csv)
    logger.info(
        "Filtro: indicador=%s iceberg conf>=%.2f start_from_end=%s dry_run=%s raw_log_mode=%s painel=%s whatsapp=%s",
        source_filter,
        float(min_confidence_percent),
        bool(start_from_end),
        bool(dry_run),
        str(raw_log_mode or "all"),
        bool(enable_signal_publish),
        bool(enable_whatsapp_send),
    )
    if enable_whatsapp_send:
        logger.info("WhatsApp configurado para %d destino(s); SSL verify=%s", len(whatsapp_targets), bool(zapi_verify_ssl))

    sent_recent: deque[str] = deque(maxlen=2000)
    sent_recent_set: set[str] = set()
    follower: _LogFollower | None = None
    current_log_path: Path | None = None
    last_heartbeat_at = 0.0

    def _remember(key: str) -> None:
        if key in sent_recent_set:
            return
        if len(sent_recent) == sent_recent.maxlen:
            oldest = sent_recent.popleft()
            sent_recent_set.discard(oldest)
        sent_recent.append(key)
        sent_recent_set.add(key)

    def _maybe_log_heartbeat(new_lines_count: int = 0) -> None:
        nonlocal last_heartbeat_at
        if float(heartbeat_seconds) <= 0:
            return
        now = time.monotonic()
        if (now - last_heartbeat_at) < float(heartbeat_seconds):
            return
        last_heartbeat_at = now
        file_name = current_log_path.name if current_log_path is not None else "-"
        logger.info(
            "Heartbeat MT5 log: arquivo=%s pos=%d novas_linhas=%d monitorando_tempo_real=true",
            file_name,
            follower.position if follower is not None else 0,
            int(new_lines_count),
        )

    while True:
        if callable(stop_requested):
            try:
                if bool(stop_requested()):
                    logger.info("Monitoramento MT5 log interrompido por solicitacao externa.")
                    return 0
            except Exception:
                pass
        today_name = dt.datetime.now().strftime("%Y%m%d") + ".log"
        desired_path = selected_dir / today_name
        if current_log_path != desired_path:
            if follower is not None:
                follower.close()
            current_log_path = desired_path
            follower = _LogFollower(desired_path, start_from_end=start_from_end)
            if desired_path.exists():
                try:
                    follower.open()
                    logger.info("Acompanhando arquivo %s", desired_path)
                except Exception as exc:
                    logger.warning("Falha ao abrir %s: %s", desired_path, exc)
            else:
                logger.info("Aguardando criacao do arquivo %s", desired_path)

        if follower is None or not desired_path.exists():
            _maybe_log_heartbeat(0)
            if _sleep_with_stop(max(0.2, float(poll_seconds)), stop_requested):
                logger.info("Monitoramento MT5 log interrompido por solicitacao externa.")
                return 0
            continue

        try:
            new_lines = follower.read_new_lines()
        except Exception as exc:
            logger.warning("Falha lendo %s: %s", desired_path, exc)
            _maybe_log_heartbeat(0)
            if _sleep_with_stop(max(0.2, float(poll_seconds)), stop_requested):
                logger.info("Monitoramento MT5 log interrompido por solicitacao externa.")
                return 0
            continue

        if not new_lines:
            _maybe_log_heartbeat(0)
            if _sleep_with_stop(max(0.2, float(poll_seconds)), stop_requested):
                logger.info("Monitoramento MT5 log interrompido por solicitacao externa.")
                return 0
            continue

        _maybe_log_heartbeat(len(new_lines))
        log_date = dt.datetime.strptime(desired_path.stem, "%Y%m%d").date()
        for raw_line in new_lines:
            raw_line_clean = str(raw_line or "").rstrip("\r\n")
            if raw_line_clean and _should_log_raw_line(raw_line_clean, raw_log_mode):
                logger.info("LINHA MT5 NOVA: %s", raw_line_clean)
            parsed = parse_mt5_log_line(raw_line, log_date=log_date, source_filter=source_filter)
            if parsed is None:
                continue
            if float(parsed.confidence_percent) < float(min_confidence_percent):
                logger.info(
                    "ICEBERG ignorado abaixo do minimo: %s %s conf=%.2f%%",
                    parsed.symbol,
                    parsed.direction,
                    float(parsed.confidence_percent),
                )
                continue

            dedupe_key = hashlib.sha1(parsed.raw_line.encode("utf-8", errors="ignore")).hexdigest()
            if dedupe_key in sent_recent_set:
                continue

            payload = _build_payload(config, parsed, robot_id=panel_robot_id)
            if dry_run:
                logger.info("DRY-RUN ICEBERG: %s", payload)
                _remember(dedupe_key)
                if callable(on_signal):
                    try:
                        on_signal(parsed, payload, "dry_run")
                    except Exception:
                        pass
                continue

            panel_stage = "panel_disabled"
            panel_sent_ok = False
            if bool(enable_signal_publish):
                try:
                    response = requests.post(
                        resolved_target,
                        json=payload,
                        headers=_panel_headers(
                            config,
                            api_key=panel_api_key,
                            api_key_env=panel_api_key_env,
                        ),
                        timeout=_resolve_panel_timeout(config, panel_timeout_seconds),
                    )
                except Exception as exc:
                    logger.error(
                        "Falha enviando ICEBERG %s %s conf=%.2f%%: %s",
                        parsed.symbol,
                        parsed.direction,
                        float(parsed.confidence_percent),
                        exc,
                    )
                    panel_stage = "panel_error"
                else:
                    if 200 <= int(response.status_code) < 300:
                        logger.info(
                            "ICEBERG enviado via log: %s %s %s conf=%.2f%% signal_key=%s",
                            parsed.symbol,
                            parsed.direction,
                            parsed.timeframe,
                            float(parsed.confidence_percent),
                            str(payload.get("signal_key") or ""),
                        )
                        panel_sent_ok = True
                        panel_stage = "published"
                    else:
                        logger.error(
                            "HTTP %s ao enviar ICEBERG via log: %s",
                            response.status_code,
                            response.text,
                        )
                        panel_stage = "http_error"
            else:
                logger.info(
                    "Envio ao painel desabilitado: %s %s %s conf=%.2f%%",
                    parsed.symbol,
                    parsed.direction,
                    parsed.timeframe,
                    float(parsed.confidence_percent),
                )

            whatsapp_stage = "whatsapp_disabled"
            whatsapp_sent_ok = False
            if bool(enable_whatsapp_send):
                message = _build_whatsapp_message(parsed)
                try:
                    sent_count, error_count = _send_whatsapp_via_zapi(
                        base_url=str(zapi_base_url or ""),
                        verify_ssl=bool(zapi_verify_ssl),
                        instance_id=str(zapi_instance_id or ""),
                        instance_token=str(zapi_instance_token or ""),
                        client_token=str(zapi_client_token or ""),
                        target_numbers=whatsapp_targets,
                        message=message,
                        timeout_seconds=max(2.0, float(_resolve_panel_timeout(config, panel_timeout_seconds))),
                    )
                    whatsapp_sent_ok = sent_count > 0 and error_count == 0
                    payload["whatsapp_message"] = message
                    payload["whatsapp_targets"] = list(whatsapp_targets)
                    payload["whatsapp_sent_count"] = sent_count
                    payload["whatsapp_error_count"] = error_count
                    if sent_count > 0:
                        whatsapp_stage = "whatsapp_sent"
                    elif error_count > 0:
                        whatsapp_stage = "whatsapp_error"
                    else:
                        whatsapp_stage = "whatsapp_skipped"
                except Exception as exc:
                    logger.error(
                        "Falha preparando/enviano WhatsApp ICEBERG %s %s conf=%.2f%%: %s",
                        parsed.symbol,
                        parsed.direction,
                        float(parsed.confidence_percent),
                        exc,
                    )
                    whatsapp_stage = "whatsapp_error"
            else:
                logger.info(
                    "Envio WhatsApp desabilitado: %s %s %s conf=%.2f%%",
                    parsed.symbol,
                    parsed.direction,
                    parsed.timeframe,
                    float(parsed.confidence_percent),
                )

            if panel_sent_ok or whatsapp_sent_ok or (not enable_signal_publish and not enable_whatsapp_send):
                _remember(dedupe_key)

            final_stage = panel_stage
            if whatsapp_stage == "whatsapp_sent" and panel_stage == "published":
                final_stage = "published+whatsapp"
            elif whatsapp_stage == "whatsapp_sent":
                final_stage = "whatsapp_sent"
            elif panel_stage == "panel_disabled" and whatsapp_stage == "whatsapp_disabled":
                final_stage = "detected_only"
            elif panel_stage == "panel_disabled" and whatsapp_stage not in ("whatsapp_disabled", ""):
                final_stage = whatsapp_stage
            elif panel_stage in ("panel_error", "http_error") and whatsapp_stage == "whatsapp_sent":
                final_stage = "whatsapp_sent"

            if callable(on_signal):
                try:
                    on_signal(parsed, payload, final_stage)
                except Exception:
                    pass
