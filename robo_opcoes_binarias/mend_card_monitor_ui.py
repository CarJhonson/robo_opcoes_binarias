from __future__ import annotations

import json
import logging
import os
import sys
import traceback
from pathlib import Path

from PySide6 import QtCore, QtWidgets

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

try:
    import tomllib
except Exception as e:
    raise RuntimeError("Python sem tomllib. Use Python 3.11+ para rodar a UI.") from e

from .mend_card_monitor import (
    MendWebCard,
    MendWebResult,
    run_mend_card_monitor,
    test_mend_card_capture,
)
from .ui import ConfigTomlEditor


def _ensure_playwright_available(parent: QtWidgets.QWidget | None = None) -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except Exception as e:
        msg = (
            "O pacote playwright nao esta instalado neste Python.\n\n"
            f"Detalhe: {e}\n\n"
            "Execute no terminal:\n"
            "  .venv\\Scripts\\python.exe -m pip install playwright\n\n"
            "Ou rode novamente o abrir_mend_card_monitor.bat."
        )
        if parent is not None:
            QtWidgets.QMessageBox.critical(parent, "Playwright ausente", msg)
        return False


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


class CardMonitorWorker(QtCore.QThread):
    log_line = QtCore.Signal(str)
    state_changed = QtCore.Signal(str)
    signal_detected = QtCore.Signal(dict, dict)
    result_detected = QtCore.Signal(dict, dict)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict[str, object], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._params = dict(params)
        self._handler: _QtLogHandler | None = None
        self.execute_advance_seconds = float(self._params.get("execute_advance_seconds") or 0.0)

    def run(self) -> None:
        self.state_changed.emit("Rodando")
        self._handler = _QtLogHandler(self.log_line.emit)
        monitor_logger = logging.getLogger("robo.mend_card_monitor")
        try:
            run_mend_card_monitor(
                config_path=str(self._params.get("config_path") or "config.toml"),
                log_level="INFO",
                poll_interval=float(self._params.get("poll_interval") or 0.5),
                signal_max_age_seconds=float(self._params.get("signal_max_age_seconds") or 120.0),
                default_timeframe=str(self._params.get("default_timeframe") or "M1"),
                source_name=str(self._params.get("source_name") or "mend-web"),
                cdp_url=str(self._params.get("cdp_url") or "http://127.0.0.1:9222"),
                site_url_match=str(self._params.get("site_url_match") or "mendindicador.com"),
                execute_advance_seconds=lambda: float(self.execute_advance_seconds or 0.0),
                dry_run=bool(self._params.get("dry_run")),
                api_key_override=str(self._params.get("api_key") or ""),
                state_path=str(self._params.get("state_path") or ""),
                on_signal=self._on_signal,
                on_result=self._on_result,
                stop_requested=self.isInterruptionRequested,
                log_handler=self._handler,
            )
            self.state_changed.emit("Parado")
        except Exception:
            self.state_changed.emit("Erro")
            self.failed.emit(traceback.format_exc())
        finally:
            if self._handler is not None:
                try:
                    monitor_logger.removeHandler(self._handler)
                except Exception:
                    pass

    def _on_signal(self, signal: dict, card: MendWebCard) -> None:
        self.signal_detected.emit(dict(signal), card.to_dict())

    def _on_result(self, payload: dict, result: MendWebResult) -> None:
        self.result_detected.emit(dict(payload), result.to_dict())


class CardTestWorker(QtCore.QThread):
    result_ready = QtCore.Signal(dict)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict[str, object], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._params = dict(params)

    def run(self) -> None:
        try:
            result = test_mend_card_capture(
                config_path=str(self._params.get("config_path") or "config.toml"),
                cdp_url=str(self._params.get("cdp_url") or "http://127.0.0.1:9222"),
                site_url_match=str(self._params.get("site_url_match") or "mendindicador.com"),
            )
            self.result_ready.emit(dict(result))
        except Exception:
            self.failed.emit(traceback.format_exc())


class MendCardMonitorWindow(QtWidgets.QMainWindow):
    def __init__(self, config_path: str) -> None:
        super().__init__()
        self._config_path = Path(config_path).resolve()
        self._editor = ConfigTomlEditor(str(self._config_path))
        self._settings_path = self._config_path.parent / "mend_card_monitor_ui.json"
        self._worker: CardMonitorWorker | None = None
        self._test_worker: CardTestWorker | None = None

        self.setWindowTitle("MEND Card Monitor (DOM)")
        self.resize(920, 680)

        self._status_value = QtWidgets.QLabel("Parado")
        self._last_signal_value = QtWidgets.QLabel("-")
        self._last_result_value = QtWidgets.QLabel("-")
        self._config_value = QtWidgets.QLineEdit(str(self._config_path))
        self._config_value.setReadOnly(True)
        self._base_url = QtWidgets.QLineEdit()
        self._robot_id = QtWidgets.QLineEdit()
        self._api_key_env = QtWidgets.QLineEdit("ROBO_PANEL_API_KEY")
        self._api_key = QtWidgets.QLineEdit()
        self._api_key.setEchoMode(QtWidgets.QLineEdit.Password)
        self._cdp_url = QtWidgets.QLineEdit("http://127.0.0.1:9222")
        self._site_url_match = QtWidgets.QLineEdit("mendindicador.com")
        self._source_name = QtWidgets.QLineEdit("mend-web")
        self._default_timeframe = QtWidgets.QLineEdit("M1")
        self._poll_seconds = QtWidgets.QDoubleSpinBox()
        self._poll_seconds.setRange(0.1, 10.0)
        self._poll_seconds.setSingleStep(0.1)
        self._poll_seconds.setValue(0.5)
        self._signal_max_age = QtWidgets.QDoubleSpinBox()
        self._signal_max_age.setRange(10.0, 3600.0)
        self._signal_max_age.setSingleStep(10.0)
        self._signal_max_age.setValue(120.0)
        self._execute_advance = QtWidgets.QSpinBox()
        self._execute_advance.setRange(0, 300)
        self._execute_advance.setSingleStep(5)
        self._execute_advance.setValue(0)
        self._execute_advance.setSuffix(" s")
        self._execute_advance.setToolTip(
            "Antecedencia do EXECUTE: envia o sinal N segundos antes do horario/countdown normal.\n"
            "Ex.: 20 = execute 20s antes do que enviaria sem antecedencia."
        )
        self._recovery_enabled = QtWidgets.QCheckBox("Recuperacao de loss (ajusta lote automaticamente)")
        self._recovery_base_stake = QtWidgets.QDoubleSpinBox()
        self._recovery_base_stake.setRange(0.01, 100000.0)
        self._recovery_base_stake.setDecimals(2)
        self._recovery_base_stake.setSingleStep(0.5)
        self._recovery_base_stake.setValue(2.0)
        self._recovery_payout = QtWidgets.QDoubleSpinBox()
        self._recovery_payout.setRange(0.0, 0.99)
        self._recovery_payout.setDecimals(2)
        self._recovery_payout.setSingleStep(0.01)
        self._recovery_payout.setValue(0.0)
        self._recovery_payout.setToolTip("0 = usa payout global do config.toml")
        self._recovery_target_profit = QtWidgets.QDoubleSpinBox()
        self._recovery_target_profit.setRange(0.0, 100000.0)
        self._recovery_target_profit.setDecimals(2)
        self._recovery_target_profit.setSingleStep(0.5)
        self._recovery_target_profit.setValue(0.0)
        self._recovery_target_profit.setToolTip(
            "Lucro alvo da operacao atual (alem de cobrir o prejuizo). 0 = base * payout."
        )
        self._recovery_max_stake = QtWidgets.QDoubleSpinBox()
        self._recovery_max_stake.setRange(0.01, 1000000.0)
        self._recovery_max_stake.setDecimals(2)
        self._recovery_max_stake.setSingleStep(10.0)
        self._recovery_max_stake.setValue(500.0)
        self._recovery_loss_label = QtWidgets.QLabel("Prejuizo a recuperar: $ 0.00")
        self._recovery_loss_label.setStyleSheet("font-weight: bold; color: #c62828;")
        self._btn_recovery_reset = QtWidgets.QPushButton("Zerar prejuizo acumulado")
        self._dry_run = QtWidgets.QCheckBox("Nao enviar para o painel (dry run)")
        self._beep_enabled = QtWidgets.QCheckBox("Apitar ao detectar sinal")
        self._beep_enabled.setChecked(True)
        self._btn_test = QtWidgets.QPushButton("Testar leitura DOM")
        self._btn_save = QtWidgets.QPushButton("Salvar")
        self._btn_start = QtWidgets.QPushButton("Iniciar")
        self._btn_stop = QtWidgets.QPushButton("Parar")
        self._btn_stop.setEnabled(False)
        self._log_tabs = QtWidgets.QTabWidget()
        self._log_output = self._make_log_view()
        self._signal_log_output = self._make_log_view()
        self._panel_log_output = self._make_log_view()
        self._log_tabs.addTab(self._log_output, "Geral")
        self._log_tabs.addTab(self._signal_log_output, "Sinais")
        self._log_tabs.addTab(self._panel_log_output, "Painel")

        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        form = QtWidgets.QFormLayout()
        form.addRow("Config TOML", self._config_value)
        form.addRow("Base URL painel", self._base_url)
        form.addRow("Robot ID", self._robot_id)
        form.addRow("Nome env API key", self._api_key_env)
        form.addRow("API key painel", self._api_key)
        form.addRow("URL CDP Chrome", self._cdp_url)
        form.addRow("Filtro URL site", self._site_url_match)
        form.addRow("Fonte sinal", self._source_name)
        form.addRow("Timeframe padrao", self._default_timeframe)

        poll_row = QtWidgets.QHBoxLayout()
        poll_row.addWidget(QtWidgets.QLabel("Poll (s)"))
        poll_row.addWidget(self._poll_seconds)
        poll_row.addWidget(QtWidgets.QLabel("Reenvio (s)"))
        poll_row.addWidget(self._signal_max_age)
        poll_row.addWidget(QtWidgets.QLabel("Antecedencia EXECUTE"))
        poll_row.addWidget(self._execute_advance)
        poll_row.addWidget(self._btn_test)
        form.addRow("Intervalos", poll_row)

        recovery_row1 = QtWidgets.QHBoxLayout()
        recovery_row1.addWidget(self._recovery_enabled)
        recovery_row1.addStretch(1)
        recovery_row1.addWidget(self._recovery_loss_label)
        recovery_row1.addWidget(self._btn_recovery_reset)
        form.addRow("Recuperacao", recovery_row1)

        recovery_row2 = QtWidgets.QHBoxLayout()
        recovery_row2.addWidget(QtWidgets.QLabel("Mao base $"))
        recovery_row2.addWidget(self._recovery_base_stake)
        recovery_row2.addWidget(QtWidgets.QLabel("Payout"))
        recovery_row2.addWidget(self._recovery_payout)
        recovery_row2.addWidget(QtWidgets.QLabel("Alvo op. $"))
        recovery_row2.addWidget(self._recovery_target_profit)
        recovery_row2.addWidget(QtWidgets.QLabel("Max $"))
        recovery_row2.addWidget(self._recovery_max_stake)
        form.addRow("", recovery_row2)

        recovery_tip = QtWidgets.QLabel(
            "A cada LOSS soma o valor perdido. No proximo sinal calcula: "
            "lote = (prejuizo + lucro alvo) / payout. WIN zera o prejuizo."
        )
        recovery_tip.setWordWrap(True)
        recovery_tip.setStyleSheet("color: #666;")
        form.addRow("", recovery_tip)

        form.addRow("", self._dry_run)
        form.addRow("", self._beep_enabled)

        info_row = QtWidgets.QHBoxLayout()
        info_row.addWidget(QtWidgets.QLabel("Status:"))
        info_row.addWidget(self._status_value, 1)
        info_row.addWidget(QtWidgets.QLabel("Ultimo sinal:"))
        info_row.addWidget(self._last_signal_value, 2)
        form.addRow("Monitoramento", info_row)
        result_row = QtWidgets.QHBoxLayout()
        result_row.addWidget(QtWidgets.QLabel("Ultimo resultado:"))
        result_row.addWidget(self._last_result_value, 1)
        form.addRow("", result_row)

        hint = QtWidgets.QLabel(
            "Raspagem via DOM dos cards #big-alert (sinal) e #result-card (win/loss).\n"
            "Atalho: execute abrir_mend_card_monitor.bat na pasta do projeto.\n"
            "Ou abra manualmente o Chrome com --remote-debugging-port=9222 e acesse mendindicador.com."
        )
        hint.setWordWrap(True)
        form.addRow("Como usar", hint)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self._btn_save)
        buttons.addStretch(1)
        buttons.addWidget(self._btn_start)
        buttons.addWidget(self._btn_stop)

        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self._log_tabs, 1)
        self.setCentralWidget(central)

        self._btn_save.clicked.connect(self._save_settings)
        self._btn_start.clicked.connect(self._start_worker)
        self._btn_stop.clicked.connect(self._stop_worker)
        self._btn_test.clicked.connect(self._test_capture)
        self._execute_advance.valueChanged.connect(self._on_execute_advance_changed)
        self._btn_recovery_reset.clicked.connect(self._reset_recovery_loss)
        self._load_settings()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._stop_worker(wait=True)
        self._stop_test(wait=True)
        super().closeEvent(event)

    def _make_log_view(self) -> QtWidgets.QPlainTextEdit:
        widget = QtWidgets.QPlainTextEdit()
        widget.setReadOnly(True)
        widget.setMaximumBlockCount(3000)
        return widget

    def _append_log(self, message: str) -> None:
        if not message:
            return
        text = str(message)
        self._append_to_view(self._log_output, text)
        if self._is_signal_log(text):
            self._append_to_view(self._signal_log_output, text)
        if self._is_panel_log(text):
            self._append_to_view(self._panel_log_output, text)

    def _append_to_view(self, view: QtWidgets.QPlainTextEdit, text: str) -> None:
        view.appendPlainText(str(text))
        scrollbar = view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _is_signal_log(self, text: str) -> bool:
        raw = str(text or "").upper()
        return any(token in raw for token in ("MEND CARD", "CARD ->", "DOM MEND", "RESULTADO DETECTADO", "RESULTADO ->"))

    def _is_panel_log(self, text: str) -> bool:
        raw = str(text or "").upper()
        return any(
            token in raw
            for token in ("PAINEL", "HTTP ", "DRY RUN", "PUBLICACAO", "FALHA AO PUBLICAR", "-> PAINEL")
        )

    def _set_status(self, text: str) -> None:
        self._status_value.setText(str(text or "-"))

    def _load_settings(self) -> None:
        raw = {}
        try:
            raw = tomllib.loads(self._config_path.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        api = raw.get("api", {}) if isinstance(raw, dict) else {}
        panel = api.get("panel", {}) if isinstance(api, dict) else {}
        gui = raw.get("gui", {}) if isinstance(raw, dict) else {}

        self._base_url.setText(str(panel.get("base_url") or "").strip())
        self._robot_id.setText(str(panel.get("robot_id") or "default").strip())
        self._api_key_env.setText(str(panel.get("api_key_env") or "ROBO_PANEL_API_KEY").strip() or "ROBO_PANEL_API_KEY")
        self._cdp_url.setText(str(gui.get("mend_card_cdp_url") or "http://127.0.0.1:9222").strip())
        self._site_url_match.setText(str(gui.get("mend_card_site_url_match") or "mendindicador.com").strip())
        self._default_timeframe.setText(str(gui.get("mend_card_default_timeframe") or "M1").strip())
        self._poll_seconds.setValue(float(gui.get("mend_card_poll_seconds") or 0.5))
        self._signal_max_age.setValue(float(gui.get("mend_card_signal_max_age_seconds") or 120.0))
        self._execute_advance.setValue(int(float(gui.get("mend_card_execute_advance_seconds") or 0.0)))

        state = self._load_json_state()
        self._api_key.setText(str(state.get("api_key") or ""))
        self._source_name.setText(str(state.get("source_name") or gui.get("mend_card_source_name") or "mend-web"))
        self._dry_run.setChecked(bool(state.get("dry_run", False)))
        self._beep_enabled.setChecked(bool(state.get("beep_enabled", True)))
        if "execute_advance_seconds" in state:
            self._execute_advance.setValue(int(float(state.get("execute_advance_seconds") or 0.0)))

        self._recovery_enabled.setChecked(bool(gui.get("mend_recovery_enabled", False)))
        self._recovery_base_stake.setValue(float(gui.get("mend_recovery_base_stake") or 2.0))
        self._recovery_payout.setValue(float(gui.get("mend_recovery_payout_rate") or 0.0))
        self._recovery_target_profit.setValue(float(gui.get("mend_recovery_target_profit") or 0.0))
        self._recovery_max_stake.setValue(float(gui.get("mend_recovery_max_stake") or 500.0))
        self._refresh_recovery_loss_label()

    def _recovery_state_path(self) -> Path:
        return self._config_path.parent / "mend_card_monitor_state.json"

    def _refresh_recovery_loss_label(self) -> None:
        loss = 0.0
        try:
            from .mend_card_monitor import MendCardMonitorStateStore

            store = MendCardMonitorStateStore(self._recovery_state_path())
            loss = float(store.get_recovery().loss_to_recover or 0.0)
        except Exception:
            loss = 0.0
        self._recovery_loss_label.setText(f"Prejuizo a recuperar: $ {loss:.2f}")

    def _reset_recovery_loss(self) -> None:
        try:
            from .mend_card_monitor import MendCardMonitorStateStore, MendRecoveryState

            store = MendCardMonitorStateStore(self._recovery_state_path())
            state = store.get_recovery()
            store.set_recovery(
                MendRecoveryState(
                    loss_to_recover=0.0,
                    last_stake=state.last_stake,
                    last_result=state.last_result,
                    ops_count=state.ops_count,
                )
            )
            self._refresh_recovery_loss_label()
            self._append_log("[ui] MEND recovery: prejuizo acumulado zerado.")
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Erro", f"Falha ao zerar prejuizo: {e}")

    def _load_json_state(self) -> dict[str, object]:
        try:
            return json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_json_state(self) -> None:
        payload = {
            "api_key": str(self._api_key.text() or "").strip(),
            "source_name": str(self._source_name.text() or "").strip(),
            "dry_run": bool(self._dry_run.isChecked()),
            "beep_enabled": bool(self._beep_enabled.isChecked()),
            "execute_advance_seconds": int(self._execute_advance.value()),
        }
        self._settings_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _on_execute_advance_changed(self, value: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.execute_advance_seconds = float(value)
            self._append_log(f"Antecedencia EXECUTE atualizada para {int(value)}s (ao vivo).")

    def _save_settings(self) -> None:
        base_url = str(self._base_url.text() or "").strip()
        robot_id = str(self._robot_id.text() or "").strip() or "default"
        api_key_env = str(self._api_key_env.text() or "").strip() or "ROBO_PANEL_API_KEY"
        if not base_url:
            raise RuntimeError("Preencha a Base URL do painel.")

        self._editor.save_api_panel_kv(
            {
                "enabled": True,
                "base_url": base_url,
                "robot_id": robot_id,
                "api_key_env": api_key_env,
            }
        )
        self._editor.save_gui_kv(
            {
                "mend_card_read_mode": "dom",
                "mend_card_poll_seconds": float(self._poll_seconds.value()),
                "mend_card_signal_max_age_seconds": float(self._signal_max_age.value()),
                "mend_card_execute_advance_seconds": float(self._execute_advance.value()),
                "mend_card_default_timeframe": str(self._default_timeframe.text() or "M1").strip().upper(),
                "mend_card_source_name": str(self._source_name.text() or "mend-web").strip(),
                "mend_card_cdp_url": str(self._cdp_url.text() or "http://127.0.0.1:9222").strip(),
                "mend_card_site_url_match": str(self._site_url_match.text() or "mendindicador.com").strip(),
                "mend_recovery_enabled": bool(self._recovery_enabled.isChecked()),
                "mend_recovery_base_stake": float(self._recovery_base_stake.value()),
                "mend_recovery_payout_rate": float(self._recovery_payout.value()),
                "mend_recovery_target_profit": float(self._recovery_target_profit.value()),
                "mend_recovery_max_stake": float(self._recovery_max_stake.value()),
            }
        )
        self._save_json_state()
        self._refresh_recovery_loss_label()
        self._append_log("Configuracoes salvas.")

    def _collect_params(self) -> dict[str, object]:
        self._save_settings()
        return {
            "config_path": str(self._config_path),
            "state_path": str(self._config_path.parent / "mend_card_monitor_state.json"),
            "poll_interval": float(self._poll_seconds.value()),
            "signal_max_age_seconds": float(self._signal_max_age.value()),
            "execute_advance_seconds": float(self._execute_advance.value()),
            "default_timeframe": str(self._default_timeframe.text() or "M1").strip().upper(),
            "source_name": str(self._source_name.text() or "mend-web").strip(),
            "cdp_url": str(self._cdp_url.text() or "http://127.0.0.1:9222").strip(),
            "site_url_match": str(self._site_url_match.text() or "mendindicador.com").strip(),
            "api_key": str(self._api_key.text() or "").strip(),
            "dry_run": bool(self._dry_run.isChecked()),
        }

    def _start_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        if not _ensure_playwright_available(self):
            return
        if not bool(self._dry_run.isChecked()) and not str(self._api_key.text() or "").strip():
            QtWidgets.QMessageBox.warning(
                self,
                "API key ausente",
                "Preencha o campo 'API key painel' antes de iniciar.\n\n"
                "Sem a chave, o painel retorna HTTP 401 (Unauthorized).",
            )
            return
        try:
            params = self._collect_params()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Erro", str(e))
            return
        self._log_output.clear()
        self._signal_log_output.clear()
        self._panel_log_output.clear()
        self._append_log("Iniciando raspagem DOM do card Mend...")
        self._worker = CardMonitorWorker(params, self)
        self._worker.log_line.connect(self._append_log)
        self._worker.state_changed.connect(self._set_status)
        self._worker.signal_detected.connect(self._on_signal_detected)
        self._worker.result_detected.connect(self._on_result_detected)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._btn_start.setEnabled(False)
        self._btn_stop.setEnabled(True)
        self._worker.start()

    def _stop_worker(self, wait: bool = False) -> None:
        if self._worker is None:
            return
        if self._worker.isRunning():
            self._worker.requestInterruption()
            if wait:
                self._worker.wait(3000)
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)

    def _test_capture(self) -> None:
        if self._test_worker is not None and self._test_worker.isRunning():
            return
        if not _ensure_playwright_available(self):
            return
        try:
            self._save_settings()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Erro", str(e))
            return
        self._append_log("Teste DOM: iniciando...")
        self._btn_test.setEnabled(False)
        self._test_worker = CardTestWorker(
            {
                "config_path": str(self._config_path),
                "cdp_url": str(self._cdp_url.text() or "http://127.0.0.1:9222").strip(),
                "site_url_match": str(self._site_url_match.text() or "mendindicador.com").strip(),
            },
            self,
        )
        self._test_worker.result_ready.connect(self._on_test_result)
        self._test_worker.failed.connect(self._on_test_failed)
        self._test_worker.finished.connect(self._on_test_finished)
        self._test_worker.start()

    def _stop_test(self, wait: bool = False) -> None:
        if self._test_worker is None:
            return
        if self._test_worker.isRunning():
            self._test_worker.requestInterruption()
            if wait:
                self._test_worker.wait(3000)
        self._btn_test.setEnabled(True)

    def _on_test_result(self, result: dict) -> None:
        parsed = result.get("parsed")
        error = str(result.get("error") or "").strip()
        if error:
            self._append_log(f"Teste DOM: erro={error}")
        if isinstance(parsed, dict):
            self._append_log(
                f"Card detectado: {parsed.get('symbol')} {parsed.get('direction')} "
                f"entrada={parsed.get('entry_time')} gale={parsed.get('gale_time') or '-'}"
            )
        result_dom = result.get("result_dom")
        if isinstance(result_dom, dict):
            from .mend_card_monitor import build_panel_result_label

            result_txt = build_panel_result_label(
                result=str(result_dom.get("result") or ""),
                win_on_gale=bool(result_dom.get("win_on_gale")),
                gale_level=int(result_dom.get("gale_level") or 0),
            )
            self._append_log(
                f"Resultado detectado: {result_dom.get('symbol')} {result_dom.get('direction')} {result_txt}"
            )
        elif not isinstance(parsed, dict):
            dom = result.get("dom")
            if isinstance(dom, dict) and dom.get("symbol"):
                self._append_log(
                    f"DOM parcial: symbol={dom.get('symbol')} dir={dom.get('direction_text')} "
                    f"entry={dom.get('entry')}"
                )
            else:
                self._append_log("Nenhum card #big-alert visivel no momento. Aguarde o proximo sinal.")

    def _on_test_failed(self, traceback_text: str) -> None:
        self._append_log(traceback_text)
        QtWidgets.QMessageBox.critical(self, "Erro no teste", traceback_text)

    def _on_test_finished(self) -> None:
        self._btn_test.setEnabled(True)

    def _on_result_detected(self, payload: dict, result: dict) -> None:
        symbol = str(result.get("symbol") or payload.get("symbol") or "").strip().upper()
        direction = str(result.get("direction") or payload.get("direction") or "").strip().upper()
        outcome = str(
            payload.get("result_label")
            or result.get("result_label")
            or result.get("result")
            or payload.get("result")
            or ""
        ).strip().upper()
        if not outcome:
            outcome = "?"
        self._last_result_value.setText(f"{outcome} | {direction} | {symbol}")
        if self._beep_enabled.isChecked():
            self._beep()
        self._refresh_recovery_loss_label()

    def _on_signal_detected(self, signal: dict, card: dict) -> None:
        symbol = str(signal.get("symbol") or card.get("symbol") or "").strip().upper()
        direction = str(signal.get("direction") or card.get("direction") or "").strip().upper()
        entry_time = str(signal.get("entry_time") or card.get("entry_time") or "").strip()
        timeframe = str(signal.get("timeframe") or "").strip().upper()
        action = str(signal.get("action") or "execute").strip().upper()
        self._last_signal_value.setText(
            f"{action} | {direction} | {symbol} | entrada {entry_time} | {timeframe}"
        )
        if self._beep_enabled.isChecked():
            self._beep()

    def _beep(self) -> None:
        try:
            if winsound is not None:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            else:
                QtWidgets.QApplication.beep()
        except Exception:
            QtWidgets.QApplication.beep()

    def _on_worker_failed(self, traceback_text: str) -> None:
        self._append_log(traceback_text)
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)
        QtWidgets.QMessageBox.critical(self, "Erro no monitoramento", traceback_text)

    def _on_worker_finished(self) -> None:
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)


def run_mend_card_monitor_ui(config_path: str) -> int:
    app = QtWidgets.QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
    window = MendCardMonitorWindow(config_path)
    window.show()
    if owns_app:
        return int(app.exec())
    return 0
