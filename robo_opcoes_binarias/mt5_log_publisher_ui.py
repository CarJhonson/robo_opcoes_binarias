from __future__ import annotations

import csv
import json
import logging
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6 import QtCore, QtWidgets

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

from .config import load_config
from .mt5_log_publisher import (
    ParsedMt5IcebergSignal,
    _parse_whatsapp_targets,
    _send_whatsapp_via_zapi,
    run_mt5_log_publisher,
)


class _QtLogHandler(logging.Handler):
    def __init__(self, emit_line) -> None:
        super().__init__()
        self._emit_line = emit_line
        self.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._emit_line(self.format(record))
        except Exception:
            pass


class Mt5LogPublisherWorker(QtCore.QThread):
    log_line = QtCore.Signal(str)
    state_changed = QtCore.Signal(str)
    signal_detected = QtCore.Signal(dict, str)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict[str, object], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._params = dict(params)
        self._handler: _QtLogHandler | None = None

    def run(self) -> None:
        self.state_changed.emit("Rodando")
        self._handler = _QtLogHandler(self.log_line.emit)
        worker_logger = logging.getLogger("robo.mt5_log_publisher")
        worker_logger.addHandler(self._handler)
        try:
            config_path = str(self._params.get("config_path") or "").strip() or None
            cfg = load_config(config_path)
            run_mt5_log_publisher(
                cfg,
                logs_dir=str(self._params.get("logs_dir") or "").strip() or None,
                target_url=str(self._params.get("target_url") or "").strip() or None,
                panel_robot_id=str(self._params.get("robot_id") or "").strip() or None,
                panel_api_key=str(self._params.get("api_key") or "").strip() or None,
                panel_api_key_env=str(self._params.get("api_key_env") or "").strip() or None,
                panel_timeout_seconds=float(self._params.get("timeout_seconds") or 1.5),
                source_filter=str(self._params.get("source_filter") or "CEREBRO_IA_V23_ONLINE"),
                min_confidence_percent=float(self._params.get("min_confidence") or 98.0),
                poll_seconds=float(self._params.get("poll_seconds") or 0.5),
                heartbeat_seconds=float(self._params.get("heartbeat_seconds") or 3.0),
                raw_log_mode=str(self._params.get("raw_log_mode") or "all"),
                start_from_end=not bool(self._params.get("from_start")),
                dry_run=bool(self._params.get("dry_run")),
                enable_signal_publish=bool(self._params.get("enable_signal_publish", True)),
                enable_whatsapp_send=bool(self._params.get("enable_whatsapp_send")),
                whatsapp_numbers_csv=str(self._params.get("whatsapp_numbers_csv") or "").strip() or None,
                zapi_base_url=str(self._params.get("zapi_base_url") or "").strip() or None,
                zapi_verify_ssl=bool(self._params.get("zapi_verify_ssl")),
                zapi_instance_id=str(self._params.get("zapi_instance_id") or "").strip() or None,
                zapi_instance_token=str(self._params.get("zapi_instance_token") or "").strip() or None,
                zapi_client_token=str(self._params.get("zapi_client_token") or "").strip() or None,
                stop_requested=self.isInterruptionRequested,
                on_signal=self._on_signal,
            )
            self.state_changed.emit("Parado")
        except Exception:
            self.state_changed.emit("Erro")
            self.failed.emit(traceback.format_exc())
        finally:
            if self._handler is not None:
                try:
                    worker_logger.removeHandler(self._handler)
                except Exception:
                    pass

    def _on_signal(self, signal: ParsedMt5IcebergSignal, payload: dict, stage: str) -> None:
        obj = dict(payload or {})
        obj["message"] = signal.message
        obj["raw_line"] = signal.raw_line
        obj["stage"] = str(stage or "")
        self.signal_detected.emit(obj, str(stage or ""))


class Mt5LogPublisherWindow(QtWidgets.QMainWindow):
    def __init__(self, config_path: str | None) -> None:
        super().__init__()
        config_path_str = str(config_path or "").strip()
        self._config_path = Path(config_path_str).resolve() if config_path_str else None
        settings_base_dir = self._config_path.parent if self._config_path is not None else Path.cwd()
        self._settings_path = settings_base_dir / "mt5_log_publisher_ui.json"
        self._worker: Mt5LogPublisherWorker | None = None

        self.setWindowTitle("MT5 Log Publisher")
        self.resize(980, 700)

        self._status_value = QtWidgets.QLabel("Parado")
        self._last_signal_value = QtWidgets.QLabel("-")
        self._config_value = QtWidgets.QLineEdit(str(self._config_path) if self._config_path is not None else "")
        self._config_value.setReadOnly(True)
        self._config_value.setPlaceholderText("Opcional: config.toml usado apenas como fallback")
        self._logs_dir = QtWidgets.QLineEdit()
        self._target_url = QtWidgets.QLineEdit()
        self._robot_id = QtWidgets.QLineEdit()
        self._api_key_env = QtWidgets.QLineEdit("ROBO_PANEL_API_KEY")
        self._api_key = QtWidgets.QLineEdit()
        self._api_key.setEchoMode(QtWidgets.QLineEdit.Password)
        self._source_filter = QtWidgets.QLineEdit("CEREBRO_IA_V23_ONLINE")
        self._mt5_bridge_enabled = QtWidgets.QCheckBox("Enviar sinal ao MT5 por arquivo")
        self._mt5_bridge_enabled.setChecked(True)
        self._mt5_tp_points = QtWidgets.QSpinBox()
        self._mt5_tp_points.setRange(0, 100000)
        self._mt5_tp_points.setValue(800)
        self._mt5_sl_points = QtWidgets.QSpinBox()
        self._mt5_sl_points.setRange(0, 100000)
        self._mt5_sl_points.setValue(400)
        self._mt5_allowed_symbols = QtWidgets.QLineEdit()
        self._mt5_allowed_symbols.setPlaceholderText("EURUSD, GBPUSD ou vazio para qualquer ativo")
        self._mt5_start_time = QtWidgets.QTimeEdit()
        self._mt5_start_time.setDisplayFormat("HH:mm")
        self._mt5_start_time.setTime(QtCore.QTime(22, 0))
        self._mt5_daily_limit = QtWidgets.QSpinBox()
        self._mt5_daily_limit.setRange(1, 100)
        self._mt5_daily_limit.setValue(1)
        self._mt5_min_confidence = QtWidgets.QDoubleSpinBox()
        self._mt5_min_confidence.setRange(0.0, 100.0)
        self._mt5_min_confidence.setDecimals(2)
        self._mt5_min_confidence.setValue(98.0)
        self._mt5_test_symbol = QtWidgets.QLineEdit("EURUSD")
        self._mt5_test_direction = QtWidgets.QComboBox()
        self._mt5_test_direction.addItem("Compra", "call")
        self._mt5_test_direction.addItem("Venda", "put")
        self._mt5_test_timeframe = QtWidgets.QComboBox()
        for tf in ("M1", "M5", "M15", "M30", "H1"):
            self._mt5_test_timeframe.addItem(tf, tf)
        self._btn_test_mt5_bridge = QtWidgets.QPushButton("Gravar Sinal Teste MT5")
        self._signal_publish_enabled = QtWidgets.QCheckBox("Enviar sinais ao painel")
        self._signal_publish_enabled.setChecked(True)
        self._whatsapp_enabled = QtWidgets.QCheckBox("Enviar WhatsApp via Z-API")
        self._whatsapp_numbers = QtWidgets.QLineEdit()
        self._whatsapp_numbers.setPlaceholderText("5511999999999,5511888888888")
        self._zapi_base_url = QtWidgets.QLineEdit()
        self._zapi_verify_ssl = QtWidgets.QCheckBox("Verificar SSL no Z-API")
        self._zapi_verify_ssl.setChecked(False)
        self._zapi_instance_id = QtWidgets.QLineEdit()
        self._zapi_instance_token = QtWidgets.QLineEdit()
        self._zapi_instance_token.setEchoMode(QtWidgets.QLineEdit.Password)
        self._zapi_client_token = QtWidgets.QLineEdit()
        self._zapi_client_token.setEchoMode(QtWidgets.QLineEdit.Password)
        self._min_confidence = QtWidgets.QDoubleSpinBox()
        self._min_confidence.setRange(0.0, 100.0)
        self._min_confidence.setDecimals(2)
        self._min_confidence.setValue(98.0)
        self._timeout_seconds = QtWidgets.QDoubleSpinBox()
        self._timeout_seconds.setRange(0.1, 60.0)
        self._timeout_seconds.setDecimals(2)
        self._timeout_seconds.setValue(1.5)
        self._poll_seconds = QtWidgets.QDoubleSpinBox()
        self._poll_seconds.setRange(0.1, 10.0)
        self._poll_seconds.setDecimals(2)
        self._poll_seconds.setValue(0.5)
        self._heartbeat_seconds = QtWidgets.QDoubleSpinBox()
        self._heartbeat_seconds.setRange(0.0, 60.0)
        self._heartbeat_seconds.setDecimals(2)
        self._heartbeat_seconds.setValue(3.0)
        self._raw_log_mode = QtWidgets.QComboBox()
        self._raw_log_mode.addItem("Todas as linhas", "all")
        self._raw_log_mode.addItem("Somente ICEBERG", "iceberg")
        self._from_start = QtWidgets.QCheckBox("Ler desde o inicio do arquivo")
        self._dry_run = QtWidgets.QCheckBox("Dry run (nao enviar ao painel)")
        self._sound_enabled = QtWidgets.QCheckBox("Tocar som ao detectar ICEBERG")
        self._sound_enabled.setChecked(True)
        self._btn_browse_logs = QtWidgets.QPushButton("Selecionar pasta")
        self._btn_save = QtWidgets.QPushButton("Salvar")
        self._btn_save_credentials = QtWidgets.QPushButton("Salvar Credenciais")
        self._btn_export_credentials = QtWidgets.QPushButton("Exportar Credenciais")
        self._btn_test_whatsapp = QtWidgets.QPushButton("Testar WhatsApp")
        self._btn_start = QtWidgets.QPushButton("Iniciar")
        self._btn_stop = QtWidgets.QPushButton("Parar")
        self._btn_stop.setEnabled(False)
        self._log_output = self._make_log_view()
        self._iceberg_output = self._make_log_view()
        self._other_output = self._make_log_view()
        self._panel_output = self._make_log_view()
        self._tabs = QtWidgets.QTabWidget()
        self._tabs.addTab(self._log_output, "Geral")
        self._tabs.addTab(self._iceberg_output, "Iceberg")
        self._tabs.addTab(self._other_output, "Outros")
        self._tabs.addTab(self._panel_output, "Painel")

        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        self._settings_tabs = QtWidgets.QTabWidget()

        monitor_page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(monitor_page)
        form.addRow("Config TOML fallback", self._config_value)

        logs_row = QtWidgets.QHBoxLayout()
        logs_row.addWidget(self._logs_dir, 1)
        logs_row.addWidget(self._btn_browse_logs)
        form.addRow("Pasta MQL5 Logs", logs_row)
        form.addRow("Endpoint de sinais", self._target_url)
        form.addRow("Robot ID", self._robot_id)
        form.addRow("Nome env API key", self._api_key_env)
        form.addRow("API key painel", self._api_key)
        form.addRow("Filtro da fonte", self._source_filter)

        options_row = QtWidgets.QHBoxLayout()
        options_row.addWidget(QtWidgets.QLabel("Conf. minima"))
        options_row.addWidget(self._min_confidence)
        options_row.addSpacing(12)
        options_row.addWidget(QtWidgets.QLabel("Timeout (s)"))
        options_row.addWidget(self._timeout_seconds)
        options_row.addSpacing(12)
        options_row.addWidget(QtWidgets.QLabel("Polling (s)"))
        options_row.addWidget(self._poll_seconds)
        options_row.addSpacing(12)
        options_row.addWidget(QtWidgets.QLabel("Heartbeat (s)"))
        options_row.addWidget(self._heartbeat_seconds)
        options_row.addSpacing(12)
        options_row.addWidget(QtWidgets.QLabel("Log bruto"))
        options_row.addWidget(self._raw_log_mode)
        options_row.addStretch(1)
        form.addRow("Parametros", options_row)

        flags_row = QtWidgets.QHBoxLayout()
        flags_row.addWidget(self._signal_publish_enabled)
        flags_row.addWidget(self._whatsapp_enabled)
        flags_row.addWidget(self._from_start)
        flags_row.addWidget(self._dry_run)
        flags_row.addWidget(self._sound_enabled)
        flags_row.addStretch(1)
        form.addRow("Opcoes", flags_row)

        info_row = QtWidgets.QHBoxLayout()
        info_row.addWidget(QtWidgets.QLabel("Status:"))
        info_row.addWidget(self._status_value, 1)
        info_row.addWidget(QtWidgets.QLabel("Ultimo sinal:"))
        info_row.addWidget(self._last_signal_value, 2)
        form.addRow("Monitoramento", info_row)

        mt5_bridge_row = QtWidgets.QHBoxLayout()
        mt5_bridge_row.addWidget(self._mt5_bridge_enabled)
        mt5_bridge_row.addSpacing(12)
        mt5_bridge_row.addWidget(QtWidgets.QLabel("TP pts"))
        mt5_bridge_row.addWidget(self._mt5_tp_points)
        mt5_bridge_row.addSpacing(12)
        mt5_bridge_row.addWidget(QtWidgets.QLabel("SL pts"))
        mt5_bridge_row.addWidget(self._mt5_sl_points)
        mt5_bridge_row.addStretch(1)
        form.addRow("Execucao MT5", mt5_bridge_row)

        mt5_bridge_rules_row = QtWidgets.QHBoxLayout()
        mt5_bridge_rules_row.addWidget(QtWidgets.QLabel("Ativos MT5"))
        mt5_bridge_rules_row.addWidget(self._mt5_allowed_symbols, 1)
        mt5_bridge_rules_row.addSpacing(8)
        mt5_bridge_rules_row.addWidget(QtWidgets.QLabel("A partir de"))
        mt5_bridge_rules_row.addWidget(self._mt5_start_time)
        mt5_bridge_rules_row.addSpacing(8)
        mt5_bridge_rules_row.addWidget(QtWidgets.QLabel("Conf. min. MT5"))
        mt5_bridge_rules_row.addWidget(self._mt5_min_confidence)
        mt5_bridge_rules_row.addSpacing(8)
        mt5_bridge_rules_row.addWidget(QtWidgets.QLabel("Qtd/dia"))
        mt5_bridge_rules_row.addWidget(self._mt5_daily_limit)
        mt5_bridge_rules_row.addStretch(1)
        form.addRow("Filtro MT5", mt5_bridge_rules_row)

        mt5_test_row = QtWidgets.QHBoxLayout()
        mt5_test_row.addWidget(QtWidgets.QLabel("Ativo"))
        mt5_test_row.addWidget(self._mt5_test_symbol)
        mt5_test_row.addSpacing(8)
        mt5_test_row.addWidget(QtWidgets.QLabel("Direcao"))
        mt5_test_row.addWidget(self._mt5_test_direction)
        mt5_test_row.addSpacing(8)
        mt5_test_row.addWidget(QtWidgets.QLabel("TF"))
        mt5_test_row.addWidget(self._mt5_test_timeframe)
        mt5_test_row.addSpacing(12)
        mt5_test_row.addWidget(self._btn_test_mt5_bridge)
        mt5_test_row.addStretch(1)
        form.addRow("Teste MT5", mt5_test_row)

        credentials_page = QtWidgets.QWidget()
        credentials_form = QtWidgets.QFormLayout(credentials_page)
        credentials_form.addRow("WhatsApps destino", self._whatsapp_numbers)
        credentials_form.addRow("ZAPI_BASE_URL", self._zapi_base_url)
        credentials_form.addRow("ZAPI_VERIFY_SSL", self._zapi_verify_ssl)
        credentials_form.addRow("ZAPI_INSTANCE_ID", self._zapi_instance_id)
        credentials_form.addRow("ZAPI_INSTANCE_TOKEN", self._zapi_instance_token)
        credentials_form.addRow("ZAPI_CLIENT_TOKEN", self._zapi_client_token)
        credentials_buttons = QtWidgets.QHBoxLayout()
        credentials_buttons.addWidget(self._btn_save_credentials)
        credentials_buttons.addWidget(self._btn_export_credentials)
        credentials_buttons.addWidget(self._btn_test_whatsapp)
        credentials_buttons.addStretch(1)
        credentials_form.addRow("Teste", credentials_buttons)

        self._settings_tabs.addTab(monitor_page, "Monitoramento")
        self._settings_tabs.addTab(credentials_page, "Credenciais")

        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self._btn_save)
        buttons.addStretch(1)
        buttons.addWidget(self._btn_start)
        buttons.addWidget(self._btn_stop)

        layout.addWidget(self._settings_tabs)
        layout.addLayout(buttons)
        layout.addWidget(self._tabs, 1)
        self.setCentralWidget(central)

        self._btn_browse_logs.clicked.connect(self._choose_logs_dir)
        self._btn_save.clicked.connect(self._save_settings)
        self._btn_save_credentials.clicked.connect(self._save_settings)
        self._btn_export_credentials.clicked.connect(self._export_credentials)
        self._btn_test_whatsapp.clicked.connect(self._test_whatsapp)
        self._btn_test_mt5_bridge.clicked.connect(self._write_test_signal_to_mt5_bridge)
        self._btn_start.clicked.connect(self._start_worker)
        self._btn_stop.clicked.connect(self._stop_worker)

        self._load_config_defaults()
        self._load_settings()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._stop_worker(wait=True)
        try:
            self._save_settings()
        except Exception:
            pass
        super().closeEvent(event)

    def _make_log_view(self) -> QtWidgets.QPlainTextEdit:
        widget = QtWidgets.QPlainTextEdit()
        widget.setReadOnly(True)
        widget.setMaximumBlockCount(3000)
        return widget

    def _append_to_view(self, view: QtWidgets.QPlainTextEdit, text: str) -> None:
        view.appendPlainText(str(text))
        bar = view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _append_log(self, text: str) -> None:
        if not text:
            return
        raw = str(text)
        self._append_to_view(self._log_output, raw)
        is_iceberg = self._is_iceberg_log(raw)
        is_panel = self._is_panel_log(raw)
        if is_iceberg:
            self._append_to_view(self._iceberg_output, raw)
        if not is_iceberg and not is_panel:
            self._append_to_view(self._other_output, raw)
        if is_panel:
            self._append_to_view(self._panel_output, raw)

    def _is_iceberg_log(self, text: str) -> bool:
        raw = str(text or "").upper()
        return any(
            token in raw
            for token in (
                "ICEBERG",
                "ABSOR",
                "SIGNAL_KEY",
                "DRY-RUN ICEBERG",
                "ICEBERG IGNORADO",
            )
        )

    def _is_panel_log(self, text: str) -> bool:
        raw = str(text or "").upper()
        return any(
            token in raw
            for token in (
                "HTTP ",
                "DESTINO DOS SINAIS",
                "ENVIADO VIA LOG",
                "FALHA ENVIANDO",
                "WHATSAPP",
                "Z-API",
            )
        )

    def _set_status(self, text: str) -> None:
        self._status_value.setText(str(text or "-"))

    def _load_config_defaults(self) -> None:
        if self._config_path is None:
            return
        try:
            cfg = load_config(str(self._config_path))
        except Exception as exc:
            self._append_log(f"Falha carregando config.toml: {exc}")
            return
        panel_cfg = cfg.api.panel
        base_url = str(getattr(panel_cfg, "base_url", "") or "").strip().rstrip("/")
        path = str(getattr(panel_cfg, "signals_path", "/api/robot/signals") or "/api/robot/signals").strip()
        if base_url and path:
            if not path.startswith("/"):
                path = "/" + path
            self._target_url.setText(base_url + path)
        self._robot_id.setText(str(getattr(panel_cfg, "robot_id", "default") or "default").strip())
        self._api_key_env.setText(str(getattr(panel_cfg, "api_key_env", "ROBO_PANEL_API_KEY") or "ROBO_PANEL_API_KEY").strip())
        try:
            self._timeout_seconds.setValue(float(getattr(panel_cfg, "timeout_seconds", 1.5) or 1.5))
        except Exception:
            pass

    def _load_settings(self) -> None:
        if not self._settings_path.exists():
            return
        try:
            data = json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, dict):
            return
        self._logs_dir.setText(str(data.get("logs_dir") or ""))
        self._target_url.setText(str(data.get("target_url") or self._target_url.text()))
        self._robot_id.setText(str(data.get("robot_id") or self._robot_id.text()))
        self._api_key_env.setText(str(data.get("api_key_env") or self._api_key_env.text()))
        self._api_key.setText(str(data.get("api_key") or ""))
        self._source_filter.setText(str(data.get("source_filter") or self._source_filter.text()))
        self._mt5_bridge_enabled.setChecked(bool(data.get("mt5_bridge_enabled", self._mt5_bridge_enabled.isChecked())))
        self._mt5_tp_points.setValue(int(data.get("mt5_tp_points") or self._mt5_tp_points.value()))
        self._mt5_sl_points.setValue(int(data.get("mt5_sl_points") or self._mt5_sl_points.value()))
        self._mt5_allowed_symbols.setText(str(data.get("mt5_allowed_symbols") or ""))
        mt5_start_time_raw = str(data.get("mt5_start_time") or "22:00").strip() or "22:00"
        mt5_start_time = QtCore.QTime.fromString(mt5_start_time_raw, "HH:mm")
        if mt5_start_time.isValid():
            self._mt5_start_time.setTime(mt5_start_time)
        try:
            self._mt5_min_confidence.setValue(float(data.get("mt5_min_confidence") or self._mt5_min_confidence.value()))
        except Exception:
            pass
        self._mt5_daily_limit.setValue(int(data.get("mt5_daily_limit") or self._mt5_daily_limit.value()))
        self._mt5_test_symbol.setText(str(data.get("mt5_test_symbol") or self._mt5_test_symbol.text()))
        self._select_combo_data(self._mt5_test_direction, str(data.get("mt5_test_direction") or self._mt5_test_direction.currentData() or "call"))
        self._select_combo_data(self._mt5_test_timeframe, str(data.get("mt5_test_timeframe") or self._mt5_test_timeframe.currentData() or "M1"))
        self._signal_publish_enabled.setChecked(bool(data.get("signal_publish_enabled", self._signal_publish_enabled.isChecked())))
        self._whatsapp_enabled.setChecked(bool(data.get("whatsapp_enabled", self._whatsapp_enabled.isChecked())))
        self._whatsapp_numbers.setText(str(data.get("whatsapp_numbers") or ""))
        self._zapi_base_url.setText(str(data.get("zapi_base_url") or ""))
        self._zapi_verify_ssl.setChecked(bool(data.get("zapi_verify_ssl", self._zapi_verify_ssl.isChecked())))
        self._zapi_instance_id.setText(str(data.get("zapi_instance_id") or ""))
        self._zapi_instance_token.setText(str(data.get("zapi_instance_token") or ""))
        self._zapi_client_token.setText(str(data.get("zapi_client_token") or ""))
        try:
            self._min_confidence.setValue(float(data.get("min_confidence") or self._min_confidence.value()))
        except Exception:
            pass
        try:
            self._timeout_seconds.setValue(float(data.get("timeout_seconds") or self._timeout_seconds.value()))
        except Exception:
            pass
        try:
            self._poll_seconds.setValue(float(data.get("poll_seconds") or self._poll_seconds.value()))
        except Exception:
            pass
        try:
            self._heartbeat_seconds.setValue(float(data.get("heartbeat_seconds") or self._heartbeat_seconds.value()))
        except Exception:
            pass
        raw_log_mode = str(data.get("raw_log_mode") or "").strip().lower()
        idx = self._raw_log_mode.findData(raw_log_mode) if raw_log_mode else -1
        if idx >= 0:
            self._raw_log_mode.setCurrentIndex(idx)
        self._from_start.setChecked(bool(data.get("from_start")))
        self._dry_run.setChecked(bool(data.get("dry_run")))
        self._sound_enabled.setChecked(bool(data.get("sound_enabled", self._sound_enabled.isChecked())))

    def _save_settings(self) -> None:
        data: dict[str, object] = {}
        if self._settings_path.exists():
            try:
                loaded = json.loads(self._settings_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = dict(loaded)
            except Exception:
                data = {}
        data.update({
            "logs_dir": self._logs_dir.text().strip(),
            "target_url": self._target_url.text().strip(),
            "robot_id": self._robot_id.text().strip(),
            "api_key_env": self._api_key_env.text().strip(),
            "api_key": self._api_key.text().strip(),
            "source_filter": self._source_filter.text().strip(),
            "mt5_bridge_enabled": bool(self._mt5_bridge_enabled.isChecked()),
            "mt5_tp_points": int(self._mt5_tp_points.value()),
            "mt5_sl_points": int(self._mt5_sl_points.value()),
            "mt5_allowed_symbols": self._mt5_allowed_symbols.text().strip().upper(),
            "mt5_start_time": self._mt5_start_time.time().toString("HH:mm"),
            "mt5_min_confidence": float(self._mt5_min_confidence.value()),
            "mt5_daily_limit": int(self._mt5_daily_limit.value()),
            "mt5_test_symbol": self._mt5_test_symbol.text().strip(),
            "mt5_test_direction": str(self._mt5_test_direction.currentData() or "call"),
            "mt5_test_timeframe": str(self._mt5_test_timeframe.currentData() or "M1"),
            "signal_publish_enabled": bool(self._signal_publish_enabled.isChecked()),
            "whatsapp_enabled": bool(self._whatsapp_enabled.isChecked()),
            "whatsapp_numbers": self._whatsapp_numbers.text().strip(),
            "zapi_base_url": self._zapi_base_url.text().strip(),
            "zapi_verify_ssl": bool(self._zapi_verify_ssl.isChecked()),
            "zapi_instance_id": self._zapi_instance_id.text().strip(),
            "zapi_instance_token": self._zapi_instance_token.text().strip(),
            "zapi_client_token": self._zapi_client_token.text().strip(),
            "min_confidence": float(self._min_confidence.value()),
            "timeout_seconds": float(self._timeout_seconds.value()),
            "poll_seconds": float(self._poll_seconds.value()),
            "heartbeat_seconds": float(self._heartbeat_seconds.value()),
            "raw_log_mode": str(self._raw_log_mode.currentData() or "all"),
            "from_start": bool(self._from_start.isChecked()),
            "dry_run": bool(self._dry_run.isChecked()),
            "sound_enabled": bool(self._sound_enabled.isChecked()),
        })
        self._settings_path.write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding="utf-8")
        self._append_log(f"Configuracoes salvas em {self._settings_path}")

    def _credentials_payload(self) -> dict[str, object]:
        return {
            "whatsapp_numbers": self._whatsapp_numbers.text().strip(),
            "zapi_base_url": self._zapi_base_url.text().strip(),
            "zapi_verify_ssl": bool(self._zapi_verify_ssl.isChecked()),
            "zapi_instance_id": self._zapi_instance_id.text().strip(),
            "zapi_instance_token": self._zapi_instance_token.text().strip(),
            "zapi_client_token": self._zapi_client_token.text().strip(),
        }

    def _export_credentials(self) -> None:
        suggested_dir = str(self._settings_path.parent if self._settings_path is not None else Path.cwd())
        suggested_name = str((Path(suggested_dir) / "mt5_log_publisher_credentials.json").resolve())
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Exportar credenciais",
            suggested_name,
            "Arquivos JSON (*.json);;Todos os arquivos (*)",
        )
        if not file_path:
            return
        try:
            export_path = Path(file_path)
            export_path.write_text(
                json.dumps(self._credentials_payload(), indent=2, ensure_ascii=True),
                encoding="utf-8",
            )
            self._append_log(f"Credenciais exportadas em {export_path}")
            QtWidgets.QMessageBox.information(
                self,
                "Credenciais",
                f"Credenciais exportadas com sucesso para:\n{export_path}",
            )
        except Exception as exc:
            self._append_log(f"Falha ao exportar credenciais: {exc}")
            QtWidgets.QMessageBox.critical(
                self,
                "Credenciais",
                f"Falha ao exportar credenciais:\n{exc}",
            )

    def _choose_logs_dir(self) -> None:
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            "Selecionar pasta MQL5 Logs",
            self._logs_dir.text().strip() or str(self._config_path.parent if self._config_path is not None else Path.cwd()),
        )
        if path:
            self._logs_dir.setText(str(path))

    def _select_combo_data(self, combo: QtWidgets.QComboBox, value: str) -> None:
        wanted = str(value or "").strip()
        for idx in range(combo.count()):
            if str(combo.itemData(idx) or "").strip() == wanted:
                combo.setCurrentIndex(idx)
                return

    def _test_whatsapp(self) -> None:
        numbers_csv = self._whatsapp_numbers.text().strip()
        targets = _parse_whatsapp_targets(numbers_csv)
        if not targets:
            QtWidgets.QMessageBox.warning(
                self,
                "WhatsApp",
                "Informe pelo menos um numero de WhatsApp separado por virgula.",
            )
            return

        message = "Teste WhatsApp ICEBERG: integracao Z-API configurada com sucesso."
        self._btn_test_whatsapp.setEnabled(False)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            sent_count, error_count = _send_whatsapp_via_zapi(
                base_url=self._zapi_base_url.text().strip(),
                verify_ssl=bool(self._zapi_verify_ssl.isChecked()),
                instance_id=self._zapi_instance_id.text().strip(),
                instance_token=self._zapi_instance_token.text().strip(),
                client_token=self._zapi_client_token.text().strip(),
                target_numbers=targets,
                message=message,
                timeout_seconds=max(2.0, float(self._timeout_seconds.value())),
            )
            self._append_log(
                f"Teste WhatsApp finalizado: enviados={int(sent_count)} erros={int(error_count)} destinos={','.join(targets)}"
            )
            if sent_count > 0 and error_count == 0:
                QtWidgets.QMessageBox.information(
                    self,
                    "WhatsApp",
                    f"Mensagem de teste enviada com sucesso para {sent_count} destino(s).",
                )
            else:
                QtWidgets.QMessageBox.warning(
                    self,
                    "WhatsApp",
                    f"Teste concluido com enviados={sent_count} e erros={error_count}. Veja a aba Painel/Geral para detalhes.",
                )
        except Exception as exc:
            self._append_log(f"Falha no teste WhatsApp: {exc}")
            QtWidgets.QMessageBox.critical(self, "WhatsApp", f"Falha ao enviar mensagem de teste: {exc}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self._btn_test_whatsapp.setEnabled(True)

    def _mt5_common_files_dir(self) -> Path:
        return Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"

    def _mt5_bridge_file_path(self) -> Path:
        return self._mt5_common_files_dir() / "iceberg_ui_bridge.csv"

    def _mt5_signal_counter_state(self) -> dict[str, int | str]:
        if self._settings_path.exists():
            try:
                data = json.loads(self._settings_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {
                        "mt5_last_export_day": str(data.get("mt5_last_export_day") or ""),
                        "mt5_exports_today": int(data.get("mt5_exports_today") or 0),
                    }
            except Exception:
                pass
        return {"mt5_last_export_day": "", "mt5_exports_today": 0}

    def _save_mt5_signal_counter_state(self, export_day: str, exports_today: int) -> None:
        data: dict[str, object] = {}
        if self._settings_path.exists():
            try:
                loaded = json.loads(self._settings_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = dict(loaded)
            except Exception:
                data = {}
        data["mt5_last_export_day"] = str(export_day or "")
        data["mt5_exports_today"] = max(0, int(exports_today))
        self._settings_path.write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding="utf-8")

    def _normalized_mt5_allowed_symbols(self) -> list[str]:
        raw = self._mt5_allowed_symbols.text().strip().upper()
        if not raw:
            return []
        out: list[str] = []
        for item in raw.replace(";", ",").split(","):
            symbol = item.strip().upper()
            if symbol and symbol not in out:
                out.append(symbol)
        return out

    def _should_export_signal_to_mt5(self, payload: dict, stage: str) -> tuple[bool, str]:
        if str(stage or "").strip().lower() == "ui_test":
            return True, "teste manual liberado"
        if not self._mt5_bridge_enabled.isChecked():
            return False, "envio ao MT5 desativado"

        try:
            confidence = float(payload.get("confidence_percent") or 0.0)
        except Exception:
            confidence = 0.0
        mt5_min_confidence = float(self._mt5_min_confidence.value())
        if confidence < mt5_min_confidence:
            return False, f"confianca abaixo do minimo MT5 ({confidence:.2f}% < {mt5_min_confidence:.2f}%)"

        symbol = str(payload.get("symbol") or "").strip().upper()
        allowed_symbols = self._normalized_mt5_allowed_symbols()
        if allowed_symbols and symbol not in allowed_symbols:
            return False, f"ativo {symbol} fora do filtro MT5"

        now_local = QtCore.QTime.currentTime()
        start_time = self._mt5_start_time.time()
        if now_local < start_time:
            return False, f"janela MT5 ainda fechada; libera a partir de {start_time.toString('HH:mm')}"

        state = self._mt5_signal_counter_state()
        today_key = QtCore.QDate.currentDate().toString("yyyy-MM-dd")
        last_export_day = str(state.get("mt5_last_export_day") or "")
        exports_today = int(state.get("mt5_exports_today") or 0)
        if last_export_day != today_key:
            exports_today = 0

        daily_limit = max(1, int(self._mt5_daily_limit.value()))
        if exports_today >= daily_limit:
            return False, f"limite diario MT5 atingido ({exports_today}/{daily_limit})"
        return True, f"liberado para exportacao ({exports_today + 1}/{daily_limit})"

    def _export_signal_to_mt5_bridge(self, payload: dict, stage: str) -> None:
        allow_export, reason = self._should_export_signal_to_mt5(payload, stage)
        if not allow_export:
            self._append_log(f"MT5 bridge: sinal ignorado ({reason})")
            return
        signal_key = str(payload.get("signal_key") or "").strip()
        symbol = str(payload.get("symbol") or "").strip()
        direction = str(payload.get("direction") or "").strip()
        timeframe = str(payload.get("timeframe") or "").strip()
        if not signal_key or not symbol or direction not in ("call", "put"):
            return

        try:
            confidence = float(payload.get("confidence_percent") or 0.0)
        except Exception:
            confidence = 0.0
        try:
            signal_timestamp = int(float(payload.get("timestamp") or 0))
        except Exception:
            signal_timestamp = 0

        bridge_path = self._mt5_bridge_file_path()
        bridge_path.parent.mkdir(parents=True, exist_ok=True)
        file_exists = bridge_path.exists() and bridge_path.stat().st_size > 0
        exported_at = int(time.time())
        with bridge_path.open("a", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, delimiter=";")
            if not file_exists:
                writer.writerow(
                    [
                        "exported_at",
                        "signal_key",
                        "symbol",
                        "direction",
                        "timeframe",
                        "timestamp",
                        "confidence_percent",
                        "tp_points",
                        "sl_points",
                        "stage",
                    ]
                )
            writer.writerow(
                [
                    exported_at,
                    signal_key,
                    symbol,
                    direction,
                    timeframe,
                    signal_timestamp,
                    f"{confidence:.2f}",
                    int(self._mt5_tp_points.value()),
                    int(self._mt5_sl_points.value()),
                    str(stage or ""),
                ]
            )
        if str(stage or "").strip().lower() != "ui_test":
            today_key = QtCore.QDate.currentDate().toString("yyyy-MM-dd")
            state = self._mt5_signal_counter_state()
            exports_today = int(state.get("mt5_exports_today") or 0)
            if str(state.get("mt5_last_export_day") or "") != today_key:
                exports_today = 0
            self._save_mt5_signal_counter_state(today_key, exports_today + 1)
        self._append_log(
            f"MT5 bridge: sinal exportado key={signal_key} {symbol} {direction} conf={confidence:.2f}% tp={int(self._mt5_tp_points.value())} sl={int(self._mt5_sl_points.value())} arquivo={bridge_path} motivo={reason}"
        )

    def _write_test_signal_to_mt5_bridge(self) -> None:
        symbol = self._mt5_test_symbol.text().strip().upper()
        direction = str(self._mt5_test_direction.currentData() or "call").strip()
        timeframe = str(self._mt5_test_timeframe.currentData() or "M1").strip()
        if not symbol:
            QtWidgets.QMessageBox.warning(self, "Teste MT5", "Informe o ativo do sinal de teste.")
            return

        now_ts = int(time.time())
        payload = {
            "symbol": symbol,
            "direction": direction,
            "timeframe": timeframe,
            "confidence_percent": 99.99,
            "timestamp": now_ts,
            "signal_key": f"test_{symbol.lower()}_{direction}_{timeframe.lower()}_{now_ts}",
        }
        self._export_signal_to_mt5_bridge(payload, "ui_test")
        self._last_signal_value.setText(
            f"{symbol} {direction} {timeframe} conf=99.99 stage=ui_test key={payload['signal_key']}"
        )
        self._append_log(
            f"Teste MT5: sinal de teste gravado para {symbol} {direction.upper()} em {timeframe}. Aguarde o EA ler o arquivo ponte."
        )

    def _start_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        try:
            self._save_settings()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Erro", str(exc))
            return

        params = {
            "config_path": str(self._config_path) if self._config_path is not None else "",
            "robot_id": self._robot_id.text().strip(),
            "api_key_env": self._api_key_env.text().strip(),
            "api_key": self._api_key.text().strip(),
            "logs_dir": self._logs_dir.text().strip(),
            "target_url": self._target_url.text().strip(),
            "source_filter": self._source_filter.text().strip() or "CEREBRO_IA_V23_ONLINE",
            "enable_signal_publish": bool(self._signal_publish_enabled.isChecked()),
            "enable_whatsapp_send": bool(self._whatsapp_enabled.isChecked()),
            "whatsapp_numbers_csv": self._whatsapp_numbers.text().strip(),
            "zapi_base_url": self._zapi_base_url.text().strip(),
            "zapi_verify_ssl": bool(self._zapi_verify_ssl.isChecked()),
            "zapi_instance_id": self._zapi_instance_id.text().strip(),
            "zapi_instance_token": self._zapi_instance_token.text().strip(),
            "zapi_client_token": self._zapi_client_token.text().strip(),
            "min_confidence": float(self._min_confidence.value()),
            "timeout_seconds": float(self._timeout_seconds.value()),
            "poll_seconds": float(self._poll_seconds.value()),
            "heartbeat_seconds": float(self._heartbeat_seconds.value()),
            "raw_log_mode": str(self._raw_log_mode.currentData() or "all"),
            "from_start": bool(self._from_start.isChecked()),
            "dry_run": bool(self._dry_run.isChecked()),
            "sound_enabled": bool(self._sound_enabled.isChecked()),
        }
        self._worker = Mt5LogPublisherWorker(params, self)
        self._worker.log_line.connect(self._append_log)
        self._worker.state_changed.connect(self._set_status)
        self._worker.signal_detected.connect(self._on_signal_detected)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._btn_start.setEnabled(False)
        self._btn_stop.setEnabled(True)
        self._append_log("Iniciando monitor de logs MT5...")
        self._worker.start()

    def _stop_worker(self, wait: bool = False) -> None:
        if self._worker is None:
            return
        if self._worker.isRunning():
            self._worker.requestInterruption()
            self._append_log("Solicitando parada do monitor...")
            if wait:
                self._worker.wait(4000)
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)

    def _on_signal_detected(self, payload: dict, stage: str) -> None:
        symbol = str(payload.get("symbol") or "").strip()
        direction = str(payload.get("direction") or "").strip()
        timeframe = str(payload.get("timeframe") or "").strip()
        confidence = payload.get("confidence_percent")
        signal_key = str(payload.get("signal_key") or "").strip()
        self._last_signal_value.setText(
            f"{symbol} {direction} {timeframe} conf={confidence} stage={stage} key={signal_key}"
        )
        self._export_signal_to_mt5_bridge(payload, stage)
        if self._sound_enabled.isChecked():
            self._play_iceberg_sound(direction)

    def _play_iceberg_sound(self, direction: str) -> None:
        tone_direction = str(direction or "").strip().lower()

        def _play() -> None:
            try:
                if winsound is not None:
                    if tone_direction == "put":
                        winsound.Beep(1500, 90)
                        winsound.Beep(1100, 140)
                    else:
                        winsound.Beep(1100, 90)
                        winsound.Beep(1500, 140)
                    return
                app = QtWidgets.QApplication.instance()
                if app is not None:
                    app.beep()
            except Exception:
                pass

        threading.Thread(target=_play, daemon=True).start()

    def _on_worker_failed(self, traceback_text: str) -> None:
        self._append_log(traceback_text)
        QtWidgets.QMessageBox.critical(self, "Erro no MT5 Log Publisher", traceback_text)

    def _on_worker_finished(self) -> None:
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)
        self._worker = None

def run_mt5_log_publisher_ui(config_path: str | None = None) -> int:
    app = QtWidgets.QApplication.instance()
    created = app is None
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
    window = Mt5LogPublisherWindow(config_path)
    window.show()
    if created:
        return app.exec()
    return 0
