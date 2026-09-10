"""Janela de status ao vivo da análise IQ Chart (Bollinger via API)."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from PySide6 import QtCore, QtGui, QtWidgets

from .iq_chart_status import load_status, status_path, winrate


def _fmt_ts(ts: float | int | None) -> str:
    try:
        v = float(ts or 0.0)
    except Exception:
        return "-"
    if v <= 0:
        return "-"
    try:
        return datetime.fromtimestamp(v).strftime("%H:%M:%S")
    except Exception:
        return "-"


def _fmt_wr(wins: int, losses: int) -> str:
    wr = winrate(wins, losses)
    total = int(wins) + int(losses)
    if wr is None:
        return "—"
    return f"{wr:.0f}% ({wins}W/{losses}L · {total})"


class IqChartStatusWindow(QtWidgets.QDialog):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Status — Análise candles IQ (API)")
        self.setWindowFlag(QtCore.Qt.WindowType.Window, True)
        self.resize(920, 560)
        self.setMinimumSize(720, 420)
        self._apply_theme()

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        header = QtWidgets.QHBoxLayout()
        self._title = QtWidgets.QLabel("Análise IQ Chart")
        self._title.setStyleSheet("font-size: 18px; font-weight: 700; color: #e8edf7;")
        header.addWidget(self._title, 1)
        self._btn_refresh = QtWidgets.QPushButton("Atualizar")
        self._btn_refresh.clicked.connect(self.refresh)
        header.addWidget(self._btn_refresh)
        root.addLayout(header)

        self._lbl_running = QtWidgets.QLabel("Status: ocioso")
        self._lbl_running.setStyleSheet("font-weight: 700; color: #ef5350;")
        root.addWidget(self._lbl_running)

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self._lbl_current = QtWidgets.QLabel("—")
        self._lbl_progress = QtWidgets.QLabel("—")
        self._lbl_cycle = QtWidgets.QLabel("—")
        self._lbl_tf = QtWidgets.QLabel("—")
        self._lbl_phase = QtWidgets.QLabel("—")
        self._lbl_updated = QtWidgets.QLabel("—")
        self._lbl_last_signal = QtWidgets.QLabel("—")
        self._lbl_message = QtWidgets.QLabel("—")
        for w in (
            self._lbl_current,
            self._lbl_progress,
            self._lbl_cycle,
            self._lbl_tf,
            self._lbl_phase,
            self._lbl_updated,
            self._lbl_last_signal,
            self._lbl_message,
        ):
            w.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            w.setStyleSheet("color: #d7deea;")

        rows = [
            ("Ativo atual:", self._lbl_current),
            ("Progresso do ciclo:", self._lbl_progress),
            ("Ciclo:", self._lbl_cycle),
            ("Timeframe / escopo:", self._lbl_tf),
            ("Fase:", self._lbl_phase),
            ("Último sinal:", self._lbl_last_signal),
            ("Mensagem:", self._lbl_message),
            ("Arquivo atualizado:", self._lbl_updated),
        ]
        for i, (label, widget) in enumerate(rows):
            lab = QtWidgets.QLabel(label)
            lab.setStyleSheet("color: #9aa3b5;")
            grid.addWidget(lab, i, 0)
            grid.addWidget(widget, i, 1)
        root.addLayout(grid)

        self._progress = QtWidgets.QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setTextVisible(True)
        root.addWidget(self._progress)

        hint = QtWidgets.QLabel(
            "Paper = acerto da vela de entrada (close vs open), mesmo sem operar. "
            "Real = WIN/LOSS das ordens executadas via API."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8b93a7; font-size: 12px;")
        root.addWidget(hint)

        self._table = QtWidgets.QTableWidget(0, 9)
        self._table.setHorizontalHeaderLabels(
            [
                "Ativo",
                "Scans",
                "Sinais",
                "Paper",
                "Real",
                "Último",
                "Dir.",
                "Padrão",
                "Scan",
            ]
        )
        self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for col in range(1, 9):
            hdr.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self._table, 1)

        self._path_lbl = QtWidgets.QLabel("")
        self._path_lbl.setStyleSheet("color: #6f778a; font-size: 11px;")
        self._path_lbl.setWordWrap(True)
        root.addWidget(self._path_lbl)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QDialog { background: #12161f; color: #e8edf7; }
            QPushButton {
                background: #1e2636; color: #e8edf7; border: 1px solid #2d374b;
                border-radius: 6px; padding: 6px 12px;
            }
            QPushButton:hover { background: #273247; }
            QProgressBar {
                border: 1px solid #2d374b; border-radius: 6px; background: #1a2030;
                text-align: center; color: #e8edf7; min-height: 18px;
            }
            QProgressBar::chunk { background: #1976d2; border-radius: 5px; }
            QTableWidget {
                background: #161b27; alternate-background-color: #1a2030;
                gridline-color: #2a3347; border: 1px solid #2a3347; border-radius: 8px;
                color: #d7deea;
            }
            QHeaderView::section {
                background: #1e2636; color: #9aa3b5; border: 0px;
                padding: 6px; border-bottom: 1px solid #2a3347;
            }
            """
        )

    def showEvent(self, event: QtGui.QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()
        self.refresh()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802
        self._timer.stop()
        super().closeEvent(event)

    def refresh(self) -> None:
        st = load_status()
        self._path_lbl.setText(f"Arquivo: {status_path()}")
        running = bool(st.get("running"))
        phase = str(st.get("phase") or "idle")
        if running:
            self._lbl_running.setText("Status: EM EXECUÇÃO")
            self._lbl_running.setStyleSheet("font-weight: 700; color: #66bb6a;")
        else:
            self._lbl_running.setText("Status: parado / ocioso")
            self._lbl_running.setStyleSheet("font-weight: 700; color: #ef5350;")

        current = str(st.get("current_asset") or "").strip() or "—"
        idx = int(st.get("assets_index") or 0)
        total = int(st.get("assets_total") or 0)
        cycle = int(st.get("cycle") or 0)
        tf = str(st.get("tf") or "—")
        scope = str(st.get("scope") or "—")
        self._lbl_current.setText(current)
        self._lbl_progress.setText(f"{idx}/{total}" if total > 0 else "—")
        self._lbl_cycle.setText(str(cycle) if cycle else "—")
        self._lbl_tf.setText(f"{tf} · escopo={scope}")
        self._lbl_phase.setText(phase)
        self._lbl_updated.setText(_fmt_ts(st.get("updated_at")))
        self._lbl_message.setText(str(st.get("message") or "—"))

        last = st.get("last_signal")
        if isinstance(last, dict) and last:
            self._lbl_last_signal.setText(
                f"{last.get('symbol', '?')} {str(last.get('direction') or '').upper()} "
                f"· {last.get('pattern') or '-'} · {_fmt_ts(last.get('ts'))}"
            )
        else:
            self._lbl_last_signal.setText("—")

        if total > 0:
            pct = int(max(0, min(100, round(100.0 * float(idx) / float(total)))))
            self._progress.setRange(0, 100)
            self._progress.setValue(pct)
            self._progress.setFormat(f"{idx}/{total} ({pct}%)")
        else:
            self._progress.setRange(0, 100)
            self._progress.setValue(0)
            self._progress.setFormat("sem ciclo")

        assets = st.get("assets") if isinstance(st.get("assets"), dict) else {}
        rows: list[tuple[str, dict[str, Any]]] = []
        for sym, bucket in assets.items():
            if isinstance(bucket, dict):
                rows.append((str(sym), bucket))
        # Ordena: com operação/sinal primeiro por total real+paper, depois alfa
        def sort_key(item: tuple[str, dict[str, Any]]) -> tuple:
            sym, b = item
            pw, pl = int(b.get("paper_wins") or 0), int(b.get("paper_losses") or 0)
            rw, rl = int(b.get("real_wins") or 0), int(b.get("real_losses") or 0)
            sigs = int(b.get("signals") or 0)
            return (-(rw + rl + pw + pl), -sigs, sym)

        rows.sort(key=sort_key)

        self._table.setRowCount(len(rows))
        current_u = current.upper()
        for r, (sym, b) in enumerate(rows):
            pw, pl = int(b.get("paper_wins") or 0), int(b.get("paper_losses") or 0)
            rw, rl = int(b.get("real_wins") or 0), int(b.get("real_losses") or 0)
            pending = int(b.get("paper_pending") or 0)
            paper_txt = _fmt_wr(pw, pl)
            if pending:
                paper_txt = f"{paper_txt} · pend."
            last_res = str(b.get("last_result") or "").upper()
            kind = str(b.get("last_result_kind") or "")
            if last_res and kind:
                last_txt = f"{last_res} ({kind})"
            else:
                last_txt = last_res or "—"

            values = [
                sym,
                str(int(b.get("scans") or 0)),
                str(int(b.get("signals") or 0)),
                paper_txt,
                _fmt_wr(rw, rl),
                last_txt,
                str(b.get("last_direction") or "").upper() or "—",
                str(b.get("last_pattern") or "") or "—",
                _fmt_ts(b.get("last_scan_at")),
            ]
            for c, val in enumerate(values):
                item = QtWidgets.QTableWidgetItem(val)
                if sym.upper() == current_u and current_u != "—":
                    item.setBackground(QtGui.QColor("#1e3a5f"))
                if c in {3, 4, 5}:
                    if "WIN" in str(val).upper() and "LOSS" not in str(val).upper().split("WIN")[0]:
                        pass
                    if str(b.get("last_result") or "").lower() == "win" and c == 5:
                        item.setForeground(QtGui.QColor("#66bb6a"))
                    elif str(b.get("last_result") or "").lower() == "loss" and c == 5:
                        item.setForeground(QtGui.QColor("#ef5350"))
                self._table.setItem(r, c, item)

        # Se o arquivo está velho e running=true, avisar visualmente
        try:
            age = time.time() - float(st.get("updated_at") or 0.0)
        except Exception:
            age = 9999.0
        if running and age > 20:
            self._lbl_running.setText("Status: sem atualização recente (processo travado?)")
            self._lbl_running.setStyleSheet("font-weight: 700; color: #ffa726;")
