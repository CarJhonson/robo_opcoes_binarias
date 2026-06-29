from __future__ import annotations

import json
import logging
import os
import sys
import time
import traceback
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

try:
    import tomllib
except Exception as e:
    raise RuntimeError("Python sem tomllib. Use Python 3.11+ para rodar a UI.") from e

from .mend_publisher import run_publisher, test_mt4_alert_ocr
from .ui import ConfigTomlEditor, _WinCtrlHook
from .win_input import find_window_client_rect, find_window_rect, get_cursor_pos


def _parse_roi_text(value: str) -> list[int]:
    raw = str(value or "").strip()
    if not raw:
        return []
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise RuntimeError("ROI do alerta deve estar no formato x,y,w,h.")
    try:
        roi = [int(p) for p in parts]
    except Exception as e:
        raise RuntimeError("ROI do alerta deve conter apenas numeros inteiros.") from e
    if roi[2] <= 0 or roi[3] <= 0:
        raise RuntimeError("ROI do alerta precisa ter largura e altura maiores que zero.")
    return roi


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


class PublisherWorker(QtCore.QThread):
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
        publisher_logger = logging.getLogger("robo.mend_publisher")
        try:
            run_publisher(
                config_path=str(self._params.get("config_path") or "config.toml"),
                log_level="INFO",
                bridge_path=str(self._params.get("bridge_path") or ""),
                source_name=str(self._params.get("source_name") or "samuel"),
                startup_tail_kb=int(self._params.get("startup_tail_kb") or 256),
                from_start=bool(self._params.get("from_start")),
                dry_run=bool(self._params.get("dry_run")),
                api_key_override=str(self._params.get("api_key") or ""),
                alert_popup_roi=self._params.get("alert_popup_roi"),
                alert_read_mode=str(self._params.get("alert_read_mode") or "popup"),
                send_arm_signals=bool(self._params.get("send_arm_enabled", True)),
                on_signal=self._on_signal,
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
                    publisher_logger.removeHandler(self._handler)
                except Exception:
                    pass

    def _on_signal(self, signal: dict, stage: str) -> None:
        self.signal_detected.emit(dict(signal), str(stage or ""))


class OcrTestWorker(QtCore.QThread):
    result_ready = QtCore.Signal(dict)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict[str, object], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._params = dict(params)

    def run(self) -> None:
        try:
            result = test_mt4_alert_ocr(
                config_path=str(self._params.get("config_path") or "config.toml"),
                alert_popup_roi=self._params.get("alert_popup_roi"),
                output_dir=str(self._params.get("output_dir") or "").strip() or None,
            )
            self.result_ready.emit(dict(result))
        except Exception:
            self.failed.emit(traceback.format_exc())


class MendPublisherWindow(QtWidgets.QMainWindow):
    def __init__(self, config_path: str) -> None:
        super().__init__()
        self._config_path = Path(config_path).resolve()
        self._editor = ConfigTomlEditor(str(self._config_path))
        self._settings_path = self._config_path.parent / "mend_publisher_ui.json"
        self._worker: PublisherWorker | None = None
        self._ocr_test_worker: OcrTestWorker | None = None
        self._capture_target_kind: str | None = None
        self._last_ctrl_capture_at = 0.0
        self._roi_capture_stage = 0
        self._ctrl_hook: _WinCtrlHook | None = None

        self.setWindowTitle("MEND Signal Publisher")
        self.resize(980, 720)

        self._status_value = QtWidgets.QLabel("Parado")
        self._last_signal_value = QtWidgets.QLabel("-")
        self._config_value = QtWidgets.QLineEdit(str(self._config_path))
        self._config_value.setReadOnly(True)
        self._base_url = QtWidgets.QLineEdit()
        self._robot_id = QtWidgets.QLineEdit()
        self._api_key_env = QtWidgets.QLineEdit("ROBO_PANEL_API_KEY")
        self._api_key = QtWidgets.QLineEdit()
        self._api_key.setEchoMode(QtWidgets.QLineEdit.Password)
        self._source_name = QtWidgets.QLineEdit("samuel")
        self._log_path = QtWidgets.QLineEdit()
        self._alert_read_mode = QtWidgets.QComboBox()
        self._alert_read_mode.addItem("Popup", "popup")
        self._alert_read_mode.addItem("OCR", "ocr")
        self._alert_popup_roi = QtWidgets.QLineEdit()
        self._alert_popup_roi.setPlaceholderText("ex.: 120,20,520,120")
        self._alert_roi_x1 = QtWidgets.QLineEdit()
        self._alert_roi_y1 = QtWidgets.QLineEdit()
        self._alert_roi_x2 = QtWidgets.QLineEdit()
        self._alert_roi_y2 = QtWidgets.QLineEdit()
        for widget in (self._alert_roi_x1, self._alert_roi_y1, self._alert_roi_x2, self._alert_roi_y2):
            widget.setMaximumWidth(70)
        self._cursor_value = QtWidgets.QLabel("Cursor: x=0 y=0")
        self._hotkeys_value = QtWidgets.QLabel("Atalho: foque no campo da ROI e pressione Ctrl")
        self._btn_capture_alert_p1 = QtWidgets.QPushButton("Capturar P1")
        self._btn_capture_alert_p2 = QtWidgets.QPushButton("Capturar P2")
        self._btn_calc_alert_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_alert_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_ocr = QtWidgets.QPushButton("Testar OCR")
        self._startup_tail_kb = QtWidgets.QSpinBox()
        self._startup_tail_kb.setRange(1, 4096)
        self._startup_tail_kb.setValue(256)
        self._from_start = QtWidgets.QCheckBox("Ler desde o inicio")
        self._dry_run = QtWidgets.QCheckBox("Nao enviar para o painel (dry run)")
        self._beep_enabled = QtWidgets.QCheckBox("Apitar ao detectar sinal")
        self._beep_enabled.setChecked(True)
        self._send_arm_enabled = QtWidgets.QCheckBox("Enviar sinais ARM")
        self._send_arm_enabled.setChecked(True)
        self._btn_browse_log_dir = QtWidgets.QPushButton("Selecionar pasta")
        self._btn_browse_log_file = QtWidgets.QPushButton("Selecionar arquivo")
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

        source_row = QtWidgets.QHBoxLayout()
        source_row.addWidget(self._source_name)
        source_row.addWidget(QtWidgets.QLabel("Tail KB"))
        source_row.addWidget(self._startup_tail_kb)
        form.addRow("Fonte sinal", source_row)

        log_row = QtWidgets.QHBoxLayout()
        log_row.addWidget(self._log_path, 1)
        log_row.addWidget(self._btn_browse_log_dir)
        log_row.addWidget(self._btn_browse_log_file)
        form.addRow("Pasta/arquivo de log", log_row)

        form.addRow("Leitura alerta", self._alert_read_mode)
        form.addRow("ROI alerta OCR", self._alert_popup_roi)
        capture_row = QtWidgets.QHBoxLayout()
        capture_row.addWidget(QtWidgets.QLabel("x1"))
        capture_row.addWidget(self._alert_roi_x1)
        capture_row.addWidget(QtWidgets.QLabel("y1"))
        capture_row.addWidget(self._alert_roi_y1)
        capture_row.addSpacing(12)
        capture_row.addWidget(QtWidgets.QLabel("x2"))
        capture_row.addWidget(self._alert_roi_x2)
        capture_row.addWidget(QtWidgets.QLabel("y2"))
        capture_row.addWidget(self._alert_roi_y2)
        capture_row.addSpacing(12)
        capture_row.addWidget(self._btn_capture_alert_p1)
        capture_row.addWidget(self._btn_capture_alert_p2)
        capture_row.addWidget(self._btn_calc_alert_roi)
        capture_row.addWidget(self._btn_save_alert_roi)
        capture_row.addWidget(self._btn_test_ocr)
        form.addRow("Captura ROI", capture_row)
        form.addRow("Mouse", self._cursor_value)
        form.addRow("Atalho", self._hotkeys_value)

        flags_row = QtWidgets.QHBoxLayout()
        flags_row.addWidget(self._from_start)
        flags_row.addWidget(self._dry_run)
        flags_row.addWidget(self._beep_enabled)
        flags_row.addWidget(self._send_arm_enabled)
        form.addRow("Opcoes", flags_row)

        info_row = QtWidgets.QHBoxLayout()
        info_row.addWidget(QtWidgets.QLabel("Status:"))
        info_row.addWidget(self._status_value, 1)
        info_row.addWidget(QtWidgets.QLabel("Ultimo sinal:"))
        info_row.addWidget(self._last_signal_value, 2)
        form.addRow("Monitoramento", info_row)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self._btn_save)
        buttons.addStretch(1)
        buttons.addWidget(self._btn_start)
        buttons.addWidget(self._btn_stop)

        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self._log_tabs, 1)
        self.setCentralWidget(central)

        self._btn_browse_log_dir.clicked.connect(self._choose_log_dir)
        self._btn_browse_log_file.clicked.connect(self._choose_log_file)
        self._btn_save.clicked.connect(self._save_settings)
        self._btn_start.clicked.connect(self._start_worker)
        self._btn_stop.clicked.connect(self._stop_worker)
        self._btn_capture_alert_p1.clicked.connect(self._capture_alert_roi_p1)
        self._btn_capture_alert_p2.clicked.connect(self._capture_alert_roi_p2)
        self._btn_calc_alert_roi.clicked.connect(self._calc_alert_popup_roi)
        self._btn_save_alert_roi.clicked.connect(self._save_alert_popup_roi)
        self._btn_test_ocr.clicked.connect(self._test_ocr)

        for widget in (
            self._alert_popup_roi,
            self._alert_roi_x1,
            self._alert_roi_y1,
            self._alert_roi_x2,
            self._alert_roi_y2,
        ):
            widget.installEventFilter(self)

        self._cursor_timer = QtCore.QTimer(self)
        self._cursor_timer.timeout.connect(self._tick_cursor)
        self._cursor_timer.start(120)
        self._init_ctrl_hook()

        self._load_settings()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._stop_worker(wait=True)
        self._stop_ocr_test(wait=True)
        if self._ctrl_hook is not None:
            try:
                self._ctrl_hook.uninstall()
            except Exception:
                pass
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
        return any(
            token in raw
            for token in (
                "LINHA MEND LIDA",
                "MEND POSSIVEL DETECTADO",
                "MEND CONFIRMADO DETECTADO",
                "NAO RECONHECIDA PELO PARSER",
            )
        )

    def _is_panel_log(self, text: str) -> bool:
        raw = str(text or "").upper()
        return any(
            token in raw
            for token in (
                "PAINEL",
                "HTTP ",
                "DRY RUN",
                "MEND -> PAINEL",
                "PUBLICACAO PAINEL",
                "FALHA AO PUBLICAR",
            )
        )

    def _set_status(self, text: str) -> None:
        self._status_value.setText(str(text or "-"))

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        try:
            if event.type() == QtCore.QEvent.Type.KeyPress:
                try:
                    key = int(getattr(event, "key")())
                except Exception:
                    key = None
                if key == int(QtCore.Qt.Key.Key_Control):
                    if obj in (self._alert_roi_x1, self._alert_roi_y1):
                        self._arm_capture_target("alert_p1")
                    elif obj in (self._alert_roi_x2, self._alert_roi_y2):
                        self._arm_capture_target("alert_p2")
                    elif obj is self._alert_popup_roi:
                        self._arm_capture_target("alert_roi")
                    self._on_ctrl_capture()
                    return True
            if event.type() in (QtCore.QEvent.Type.FocusIn, QtCore.QEvent.Type.MouseButtonPress):
                if obj in (self._alert_roi_x1, self._alert_roi_y1):
                    self._arm_capture_target("alert_p1")
                elif obj in (self._alert_roi_x2, self._alert_roi_y2):
                    self._arm_capture_target("alert_p2")
                elif obj is self._alert_popup_roi:
                    self._arm_capture_target("alert_roi")
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def _arm_capture_target(self, kind: str) -> None:
        self._capture_target_kind = str(kind or "")
        if kind == "alert_p1":
            self._hotkeys_value.setText("Atalho: pressione Ctrl para capturar o ponto 1 da ROI")
        elif kind == "alert_p2":
            self._hotkeys_value.setText("Atalho: pressione Ctrl para capturar o ponto 2 da ROI")
        else:
            self._hotkeys_value.setText("Atalho: pressione Ctrl duas vezes no campo da ROI")

    def _init_ctrl_hook(self) -> None:
        if os.name != "nt":
            return
        self._ctrl_hook = _WinCtrlHook(self._on_ctrl_capture_request)
        ok = False
        try:
            ok = bool(self._ctrl_hook.install())
        except Exception:
            ok = False
        if not ok:
            self._append_log("Aviso: hook global do Ctrl nao foi instalado. Use Ctrl com foco no campo.")

    def _on_ctrl_capture_request(self) -> None:
        try:
            QtCore.QTimer.singleShot(0, self._on_ctrl_capture)
        except Exception:
            pass

    def _on_ctrl_capture(self) -> None:
        now = float(time.time())
        if (now - float(self._last_ctrl_capture_at)) < 0.20:
            return
        self._last_ctrl_capture_at = now
        kind = str(self._capture_target_kind or "").strip()
        if not kind:
            return
        if kind == "alert_p1":
            self._capture_alert_roi_p1()
            return
        if kind == "alert_p2":
            self._capture_alert_roi_p2()
            return
        if kind == "alert_roi":
            if self._roi_capture_stage == 0:
                self._capture_alert_roi_p1()
                self._roi_capture_stage = 1
                self._append_log("ROI alerta: ponto 1 capturado. Pressione Ctrl novamente para o ponto 2.")
            else:
                self._capture_alert_roi_p2()
                self._roi_capture_stage = 0
                self._calc_alert_popup_roi()
            return

    def _tick_cursor(self) -> None:
        try:
            x, y = get_cursor_pos()
            self._cursor_value.setText(f"Cursor: x={int(x)} y={int(y)}")
        except Exception:
            pass

    def _capture_alert_relative_point(self) -> tuple[int, int, bool]:
        x, y = get_cursor_pos()
        rect = None
        for window_name in ("Alerta", "Alert"):
            try:
                rect = find_window_client_rect(window_name)
            except Exception:
                rect = None
            if rect is None:
                try:
                    rect = find_window_rect(window_name)
                except Exception:
                    rect = None
            if rect is not None:
                break
        if rect is not None:
            rx = int(x) - int(rect[0])
            ry = int(y) - int(rect[1])
            return (int(rx), int(ry), True)
        return (int(x), int(y), False)

    def _capture_alert_roi_p1(self) -> None:
        try:
            x, y, relative = self._capture_alert_relative_point()
            self._alert_roi_x1.setText(str(int(x)))
            self._alert_roi_y1.setText(str(int(y)))
            self._append_log(
                f"Ponto 1 ROI alerta capturado: {int(x)},{int(y)}"
                + ("" if relative else " (absoluto; janela Alert nao encontrada)")
            )
        except Exception as e:
            self._append_log(f"Erro ao capturar ponto 1 da ROI do alerta: {e}")

    def _capture_alert_roi_p2(self) -> None:
        try:
            x, y, relative = self._capture_alert_relative_point()
            self._alert_roi_x2.setText(str(int(x)))
            self._alert_roi_y2.setText(str(int(y)))
            self._append_log(
                f"Ponto 2 ROI alerta capturado: {int(x)},{int(y)}"
                + ("" if relative else " (absoluto; janela Alert nao encontrada)")
            )
        except Exception as e:
            self._append_log(f"Erro ao capturar ponto 2 da ROI do alerta: {e}")

    def _calc_alert_popup_roi(self) -> None:
        try:
            x1 = int(self._alert_roi_x1.text().strip())
            y1 = int(self._alert_roi_y1.text().strip())
            x2 = int(self._alert_roi_x2.text().strip())
            y2 = int(self._alert_roi_y2.text().strip())
            rx = min(x1, x2)
            ry = min(y1, y2)
            rw = abs(x2 - x1)
            rh = abs(y2 - y1)
            roi_str = f"{rx},{ry},{rw},{rh}"
            self._alert_popup_roi.setText(roi_str)
            self._append_log(f"ROI alerta calculada: {roi_str}")
        except Exception:
            self._append_log("Erro ao calcular ROI do alerta. Verifique x1,y1,x2,y2.")

    def _save_alert_popup_roi(self) -> None:
        try:
            roi = _parse_roi_text(str(self._alert_popup_roi.text() or ""))
            self._editor.save_gui_kv({"alert_popup_ocr_roi": roi})
            self._append_log(f"ROI alerta salva: {','.join(str(int(v)) for v in roi)}")
        except Exception as e:
            self._append_log(f"Erro ao salvar ROI do alerta: {e}")

    def _test_ocr(self) -> None:
        if self._ocr_test_worker is not None and self._ocr_test_worker.isRunning():
            return
        try:
            self._save_settings()
            roi = _parse_roi_text(str(self._alert_popup_roi.text() or ""))
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Erro", str(e))
            return
        output_dir = self._config_path.parent / "ocr_debug"
        self._append_log(f"Teste OCR: iniciando com ROI {','.join(str(int(v)) for v in roi)}")
        self._append_log(f"Teste OCR: imagem de debug sera salva em {output_dir}")
        self._btn_test_ocr.setEnabled(False)
        self._ocr_test_worker = OcrTestWorker(
            {
                "config_path": str(self._config_path),
                "alert_popup_roi": list(roi),
                "output_dir": str(output_dir),
            },
            self,
        )
        self._ocr_test_worker.result_ready.connect(self._on_ocr_test_result)
        self._ocr_test_worker.failed.connect(self._on_ocr_test_failed)
        self._ocr_test_worker.finished.connect(self._on_ocr_test_finished)
        self._ocr_test_worker.start()

    def _stop_ocr_test(self, wait: bool = False) -> None:
        if self._ocr_test_worker is None:
            return
        if self._ocr_test_worker.isRunning():
            self._ocr_test_worker.requestInterruption()
            if wait:
                self._ocr_test_worker.wait(3000)
        self._btn_test_ocr.setEnabled(True)

    def _on_ocr_test_result(self, result: dict) -> None:
        tesseract_cmd = str(result.get("tesseract_cmd") or "").strip()
        window_name = str(result.get("window_name") or "").strip()
        image_path = str(result.get("image_path") or "").strip()
        raw_preview = str(result.get("raw_preview") or "").strip()
        error = str(result.get("error") or "").strip()
        raw_texts = result.get("raw_texts") if isinstance(result.get("raw_texts"), list) else []
        lines = result.get("lines") if isinstance(result.get("lines"), list) else []
        self._append_log(f"Teste OCR: tesseract={tesseract_cmd or '(nao resolvido)'}")
        self._append_log(f"Teste OCR: janela={window_name or '(nao encontrada)'} rect={result.get('window_rect')}")
        self._append_log(f"Teste OCR: roi={result.get('alert_popup_roi')} crop={result.get('crop_rect')}")
        if image_path:
            self._append_log(f"Teste OCR: imagem do recorte salva em {image_path}")
            self._show_ocr_debug_image(image_path)
        if raw_preview:
            self._append_log(f"Teste OCR: texto cru detectado -> {raw_preview}")
        else:
            self._append_log("Teste OCR: nenhum texto cru retornado pelo OCR.")
        for idx, chunk in enumerate(raw_texts[:4], start=1):
            cleaned = " ".join(str(chunk or "").split())
            if cleaned:
                self._append_log(f"Teste OCR bruto #{idx}: {cleaned[:500]}")
        if lines:
            self._append_log("Teste OCR: linhas MEND reconhecidas:")
            for line in lines[:6]:
                self._append_log(f"  {line}")
        elif error:
            self._append_log(f"Teste OCR: sem linhas MEND reconhecidas. Motivo: {error}")
        else:
            self._append_log("Teste OCR: sem linhas MEND reconhecidas pelo parser.")

    def _on_ocr_test_failed(self, traceback_text: str) -> None:
        self._append_log(traceback_text)
        self._btn_test_ocr.setEnabled(True)
        QtWidgets.QMessageBox.critical(self, "Erro no teste OCR", traceback_text)

    def _on_ocr_test_finished(self) -> None:
        self._btn_test_ocr.setEnabled(True)

    def _show_ocr_debug_image(self, image_path: str) -> None:
        pixmap = QtGui.QPixmap(str(image_path))
        if pixmap.isNull():
            return
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Recorte ROI do OCR")
        layout = QtWidgets.QVBoxLayout(dialog)
        info = QtWidgets.QLabel(str(image_path))
        info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        preview = QtWidgets.QLabel()
        preview.setPixmap(pixmap)
        preview.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        preview.setMinimumSize(320, 120)
        preview.setScaledContents(False)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(preview)
        scroll.setWidgetResizable(True)
        layout.addWidget(info)
        layout.addWidget(scroll, 1)
        dialog.resize(700, 320)
        dialog.exec()

    def _choose_log_dir(self) -> None:
        current = str(self._log_path.text() or "").strip() or str(self._config_path.parent)
        selected = QtWidgets.QFileDialog.getExistingDirectory(self, "Selecionar pasta de log", current)
        if selected:
            self._log_path.setText(selected)

    def _choose_log_file(self) -> None:
        current = str(self._log_path.text() or "").strip()
        start_dir = current
        try:
            p = Path(current)
            if p.is_file():
                start_dir = str(p.parent)
            elif not p.exists():
                start_dir = str(p.parent) if str(p.parent) not in {"", "."} else current
        except Exception:
            pass
        if not start_dir:
            start_dir = str(self._config_path.parent)
        selected, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Selecionar arquivo de log",
            start_dir,
            "Arquivos de log (*.log *.txt);;Todos os arquivos (*)",
        )
        if selected:
            self._log_path.setText(selected)

    def _current_alert_read_mode(self) -> str:
        value = str(self._alert_read_mode.currentData() or "").strip().lower()
        return value if value in {"popup", "ocr"} else "popup"

    def _set_alert_read_mode(self, mode: str) -> None:
        target = str(mode or "").strip().lower()
        if target not in {"popup", "ocr"}:
            target = "popup"
        index = self._alert_read_mode.findData(target)
        if index < 0:
            index = 0
        self._alert_read_mode.setCurrentIndex(index)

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
        self._log_path.setText(str(gui.get("mt5_bridge_path") or "").strip())
        alert_popup_ocr_roi = gui.get("alert_popup_ocr_roi") if isinstance(gui, dict) else None
        if isinstance(alert_popup_ocr_roi, (list, tuple)) and len(alert_popup_ocr_roi) == 4:
            roi_vals = [int(v) for v in alert_popup_ocr_roi]
            self._alert_popup_roi.setText(",".join(str(v) for v in roi_vals))
            self._alert_roi_x1.setText(str(int(roi_vals[0])))
            self._alert_roi_y1.setText(str(int(roi_vals[1])))
            self._alert_roi_x2.setText(str(int(roi_vals[0] + roi_vals[2])))
            self._alert_roi_y2.setText(str(int(roi_vals[1] + roi_vals[3])))
        else:
            self._alert_popup_roi.setText("")
            self._alert_roi_x1.setText("")
            self._alert_roi_y1.setText("")
            self._alert_roi_x2.setText("")
            self._alert_roi_y2.setText("")

        state = self._load_json_state()
        self._api_key.setText(str(state.get("api_key") or ""))
        self._source_name.setText(str(state.get("source_name") or "samuel"))
        self._startup_tail_kb.setValue(max(1, int(state.get("startup_tail_kb") or 256)))
        self._from_start.setChecked(bool(state.get("from_start", False)))
        self._dry_run.setChecked(bool(state.get("dry_run", False)))
        self._beep_enabled.setChecked(bool(state.get("beep_enabled", True)))
        self._send_arm_enabled.setChecked(bool(state.get("send_arm_enabled", True)))
        self._set_alert_read_mode(str(state.get("alert_read_mode") or "popup"))

    def _load_json_state(self) -> dict[str, object]:
        try:
            return json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_json_state(self) -> None:
        payload = {
            "api_key": str(self._api_key.text() or "").strip(),
            "source_name": str(self._source_name.text() or "").strip(),
            "startup_tail_kb": int(self._startup_tail_kb.value()),
            "from_start": bool(self._from_start.isChecked()),
            "dry_run": bool(self._dry_run.isChecked()),
            "beep_enabled": bool(self._beep_enabled.isChecked()),
            "send_arm_enabled": bool(self._send_arm_enabled.isChecked()),
            "alert_read_mode": self._current_alert_read_mode(),
        }
        self._settings_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _save_settings(self) -> None:
        base_url = str(self._base_url.text() or "").strip()
        robot_id = str(self._robot_id.text() or "").strip() or "default"
        api_key_env = str(self._api_key_env.text() or "").strip() or "ROBO_PANEL_API_KEY"
        log_path = str(self._log_path.text() or "").strip()
        alert_popup_roi = _parse_roi_text(str(self._alert_popup_roi.text() or ""))
        if not base_url:
            raise RuntimeError("Preencha a Base URL do painel.")
        if not log_path:
            raise RuntimeError("Preencha o caminho da pasta ou do arquivo de log.")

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
                "mt5_bridge_path": log_path,
                "alert_popup_ocr_roi": alert_popup_roi,
            }
        )
        self._save_json_state()
        self._append_log("Configuracoes salvas.")

    def _collect_params(self) -> dict[str, object]:
        self._save_settings()
        return {
            "config_path": str(self._config_path),
            "bridge_path": str(self._log_path.text() or "").strip(),
            "api_key": str(self._api_key.text() or "").strip(),
            "source_name": str(self._source_name.text() or "").strip() or "samuel",
            "startup_tail_kb": int(self._startup_tail_kb.value()),
            "from_start": bool(self._from_start.isChecked()),
            "dry_run": bool(self._dry_run.isChecked()),
            "send_arm_enabled": bool(self._send_arm_enabled.isChecked()),
            "alert_popup_roi": _parse_roi_text(str(self._alert_popup_roi.text() or "")),
            "alert_read_mode": self._current_alert_read_mode(),
        }

    def _start_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        try:
            params = self._collect_params()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Erro", str(e))
            return
        self._log_output.clear()
        self._signal_log_output.clear()
        self._panel_log_output.clear()
        self._append_log("Iniciando monitoramento MEND...")
        self._worker = PublisherWorker(params, self)
        self._worker.log_line.connect(self._append_log)
        self._worker.state_changed.connect(self._set_status)
        self._worker.signal_detected.connect(self._on_signal_detected)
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

    def _on_signal_detected(self, signal: dict, stage: str) -> None:
        symbol = str(signal.get("symbol") or "").strip().upper()
        direction = str(signal.get("direction") or "").strip().upper()
        timeframe = str(signal.get("timeframe") or "").strip().upper()
        action = str(signal.get("action") or "").strip().upper()
        self._last_signal_value.setText(f"{stage.upper()} | {action} | {symbol} | {direction} | {timeframe}")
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


def run_mend_publisher_ui(config_path: str) -> int:
    app = QtWidgets.QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
    window = MendPublisherWindow(config_path)
    window.show()
    if owns_app:
        return int(app.exec())
    return 0
