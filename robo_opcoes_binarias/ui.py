from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ModuleNotFoundError as e:
    if str(getattr(e, "name", "") or "") == "PySide6":
        raise RuntimeError("PySide6 não está instalado. Rode: pip install PySide6") from e
    raise
except ImportError as e:
    raise RuntimeError(
        "Falha ao carregar PySide6/Qt. Isso normalmente indica DLL nativa ausente "
        "ou Windows incompatível com a versão atual do Qt. Erro original: "
        f"{e}"
    ) from e

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

try:
    import tomllib
except Exception as e:
    raise RuntimeError("Python sem tomllib. Use Python 3.11+ para rodar a UI.") from e

from .icon_gen import default_icon_path, ensure_app_icon
from .win_input import get_cursor_pos

logger = logging.getLogger(__name__)


def _parse_bool(v: object, default: bool = False) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("1", "true", "yes", "y", "on"):
            return True
        if s in ("0", "false", "no", "n", "off"):
            return False
    return bool(default)


@dataclass
class LevelRow:
    enabled: bool
    iq_symbol: str
    api_symbol: str
    buy_price: str
    sell_price: str
    buy_condition: str
    sell_condition: str
    once: bool
    cooldown_seconds: str


class ConfigTomlEditor:
    def __init__(self, path: str):
        self.path = Path(path)

    def _read_text(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def _write_text(self, txt: str) -> None:
        self.path.write_text(txt, encoding="utf-8")

    def load_levels(self) -> list[LevelRow]:
        raw = tomllib.loads(self._read_text())
        api = raw.get("api") if isinstance(raw, dict) else None
        levels = (api.get("levels") if isinstance(api, dict) else None) or []
        out: list[LevelRow] = []
        if not isinstance(levels, list):
            return out
        for it in levels:
            if not isinstance(it, dict):
                continue
            out.append(
                LevelRow(
                    enabled=bool(it.get("enabled", True)),
                    iq_symbol=str(it.get("iq_symbol") or "").strip(),
                    api_symbol=str(it.get("api_symbol") or "").strip(),
                    buy_price=("" if it.get("buy_price") is None else str(it.get("buy_price"))),
                    sell_price=("" if it.get("sell_price") is None else str(it.get("sell_price"))),
                    buy_condition=str(it.get("buy_condition") or "touch").strip() or "touch",
                    sell_condition=str(it.get("sell_condition") or "touch").strip() or "touch",
                    once=bool(it.get("once", True)),
                    cooldown_seconds=("" if it.get("cooldown_seconds") is None else str(it.get("cooldown_seconds"))),
                )
            )
        return out

    def _replace_section(self, doc: str, section_header: str, lines: list[str]) -> str:
        src = doc.splitlines()
        hdr = section_header.strip()
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + [""] + [hdr] + lines
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            return out

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break
        out_lines = src[:start] + [hdr] + lines + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        return out

    def save_levels(self, levels: list[LevelRow]) -> None:
        blocks: list[str] = []
        for lv in levels:
            blocks.append("[[api.levels]]")
            blocks.append(f"enabled = {str(bool(lv.enabled)).lower()}")
            blocks.append(f'iq_symbol = "{str(lv.iq_symbol).strip()}"')
            if str(lv.api_symbol).strip():
                blocks.append(f'api_symbol = "{str(lv.api_symbol).strip()}"')
            if str(lv.buy_price).strip():
                blocks.append(f"buy_price = {str(lv.buy_price).strip()}")
            if str(lv.sell_price).strip():
                blocks.append(f"sell_price = {str(lv.sell_price).strip()}")
            blocks.append(f'buy_condition = "{str(lv.buy_condition).strip() or "touch"}"')
            blocks.append(f'sell_condition = "{str(lv.sell_condition).strip() or "touch"}"')
            blocks.append(f"once = {str(bool(lv.once)).lower()}")
            if str(lv.cooldown_seconds).strip():
                blocks.append(f"cooldown_seconds = {str(lv.cooldown_seconds).strip()}")
            blocks.append("")

        txt = self._read_text()
        out = self._remove_api_levels_blocks(txt)
        out = self._ensure_api_header(out)
        out = self._insert_levels_after_api_header(out, blocks)
        self._write_text(out)

    def _remove_api_levels_blocks(self, doc: str) -> str:
        src = doc.splitlines()
        out: list[str] = []
        skipping = False
        for ln in src:
            s = ln.strip()
            if s == "[[api.levels]]":
                skipping = True
                continue
            if skipping:
                if s.startswith("[") and s.endswith("]"):
                    skipping = False
                    out.append(ln)
                else:
                    continue
            else:
                out.append(ln)
        txt = "\n".join(out)
        if not txt.endswith("\n"):
            txt += "\n"
        return txt

    def _ensure_api_header(self, doc: str) -> str:
        for ln in doc.splitlines():
            if ln.strip() == "[api]":
                return doc
        out = doc.rstrip("\n") + "\n\n[api]\n"
        return out

    def _insert_levels_after_api_header(self, doc: str, new_levels_lines: list[str]) -> str:
        src = doc.splitlines()
        out: list[str] = []
        inserted = False
        for i, ln in enumerate(src):
            out.append(ln)
            if (not inserted) and ln.strip() == "[api]":
                if out and out[-1].strip() == "[api]":
                    out.append("")
                out += list(new_levels_lines)
                inserted = True
        txt = "\n".join(out)
        if not txt.endswith("\n"):
            txt += "\n"
        return txt

    def _extract_api_section_with_levels(self, new_levels_lines: list[str]) -> list[str]:
        raw = tomllib.loads(self._read_text())
        api = raw.get("api") if isinstance(raw, dict) else {}
        if not isinstance(api, dict):
            api = {}
        lines: list[str] = []
        for k, v in api.items():
            if k == "levels":
                continue
            if isinstance(v, bool):
                lines.append(f"{k} = {str(v).lower()}")
            elif isinstance(v, (int, float)):
                lines.append(f"{k} = {v}")
            elif isinstance(v, str):
                lines.append(f'{k} = "{v}"')
        if lines and lines[-1] != "":
            lines.append("")
        lines += new_levels_lines
        return lines

    def load_gui_points(self) -> dict[str, Any]:
        raw = tomllib.loads(self._read_text())
        gui = raw.get("gui") if isinstance(raw, dict) else {}
        return gui if isinstance(gui, dict) else {}

    def load_api_price(self) -> dict[str, Any]:
        raw = tomllib.loads(self._read_text())
        api = raw.get("api") if isinstance(raw, dict) else {}
        if not isinstance(api, dict):
            return {}
        price = api.get("price") if isinstance(api, dict) else {}
        return price if isinstance(price, dict) else {}

    def save_gui_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[gui]"
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + ["", hdr]
            for k, v in kv.items():
                out_lines.append(_toml_kv(k, v))
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            self._write_text(out)
            return

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break

        section = src[start + 1 : end]
        keep: list[str] = []
        for ln in section:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                keep.append(ln)
                continue
            key = s.split("=", 1)[0].strip()
            if key in kv:
                continue
            keep.append(ln)
        for k, v in kv.items():
            keep.append(_toml_kv(k, v))

        out_lines = src[: start + 1] + keep + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        self._write_text(out)

    def save_api_price_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[api.price]"
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + ["", hdr]
            for k, v in kv.items():
                out_lines.append(_toml_kv(k, v))
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            self._write_text(out)
            return

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break

        section = src[start + 1 : end]
        keep: list[str] = []
        for ln in section:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                keep.append(ln)
                continue
            key = s.split("=", 1)[0].strip()
            if key in kv:
                continue
            keep.append(ln)
        for k, v in kv.items():
            keep.append(_toml_kv(k, v))

        out_lines = src[: start + 1] + keep + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        self._write_text(out)

    def save_pusher_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[api.pusher]"
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + ["", hdr]
            for k, v in kv.items():
                out_lines.append(_toml_kv(k, v))
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            self._write_text(out)
            return

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break

        section = src[start + 1 : end]
        keep: list[str] = []
        for ln in section:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                keep.append(ln)
                continue
            key = s.split("=", 1)[0].strip()
            if key in kv:
                continue
            keep.append(ln)
        for k, v in kv.items():
            keep.append(_toml_kv(k, v))

        out_lines = src[: start + 1] + keep + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        self._write_text(out)

    def save_api_panel_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[api.panel]"
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + ["", hdr]
            for k, v in kv.items():
                out_lines.append(_toml_kv(k, v))
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            self._write_text(out)
            return

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break

        section = src[start + 1 : end]
        keep: list[str] = []
        for ln in section:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                keep.append(ln)
                continue
            key = s.split("=", 1)[0].strip()
            if key in kv:
                continue
            keep.append(ln)
        for k, v in kv.items():
            keep.append(_toml_kv(k, v))

        out_lines = src[: start + 1] + keep + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        self._write_text(out)

    def save_strategy_state_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[strategy_state]"
        start = None
        for i, ln in enumerate(src):
            if ln.strip() == hdr:
                start = i
                break
        if start is None:
            out_lines = src + ["", hdr]
            for k, v in kv.items():
                out_lines.append(_toml_kv(k, v))
            out = "\n".join(out_lines)
            if not out.endswith("\n"):
                out += "\n"
            self._write_text(out)
            return

        end = len(src)
        for j in range(start + 1, len(src)):
            if src[j].startswith("[") and src[j].endswith("]"):
                end = j
                break

        section = src[start + 1 : end]
        keep: list[str] = []
        for ln in section:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                keep.append(ln)
                continue
            key = s.split("=", 1)[0].strip()
            if key in kv:
                continue
            keep.append(ln)
        for k, v in kv.items():
            keep.append(_toml_kv(k, v))

        out_lines = src[: start + 1] + keep + src[end:]
        out = "\n".join(out_lines)
        if not out.endswith("\n"):
            out += "\n"
        self._write_text(out)


def _toml_kv(k: str, v: Any) -> str:
    key = str(k).strip()
    if isinstance(v, bool):
        return f"{key} = {str(v).lower()}"
    if isinstance(v, (int, float)):
        return f"{key} = {v}"
    if isinstance(v, str):
        if v == "":
            return f"{key} = \"\""
        # Escapa barras invertidas para o TOML
        escaped_v = v.replace("\\", "\\\\")
        return f"{key} = \"{escaped_v}\""
    if isinstance(v, (list, tuple)):
        inner = ", ".join(str(int(x)) for x in v)
        return f"{key} = [{inner}]"
    # Escapa o fallback também
    escaped_str_v = str(v).replace("\\", "\\\\")
    return f"{key} = \"{escaped_str_v}\""


class _WinCtrlHook:
    def __init__(self, on_ctrl: callable, on_f8: callable | None = None):
        self._on_ctrl = on_ctrl
        self._on_f8 = on_f8
        self._hook = None
        self._cb = None

    def install(self) -> bool:
        if os.name != "nt":
            return False
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        WH_KEYBOARD_LL = 13
        WM_KEYDOWN = 0x0100
        WM_SYSKEYDOWN = 0x0104
        VK_CONTROL = 0x11
        VK_LCONTROL = 0xA2
        VK_RCONTROL = 0xA3
        VK_F8 = 0x77

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [
                ("vkCode", ctypes.c_uint32),
                ("scanCode", ctypes.c_uint32),
                ("flags", ctypes.c_uint32),
                ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_void_p),
            ]

        WPARAM = getattr(ctypes.wintypes, "WPARAM", ctypes.c_size_t)
        LPARAM = getattr(ctypes.wintypes, "LPARAM", ctypes.c_ssize_t)
        LRESULT = getattr(ctypes.wintypes, "LRESULT", ctypes.c_ssize_t)

        LowLevelKeyboardProc = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)

        def _proc(nCode: int, wParam: int, lParam: int) -> int:
            try:
                if int(nCode) == 0 and int(wParam) in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    kb = KBDLLHOOKSTRUCT.from_address(int(lParam))
                    vk = int(kb.vkCode)
                    if vk in (VK_CONTROL, VK_LCONTROL, VK_RCONTROL):
                        self._on_ctrl()
                    if (vk == VK_F8) and (self._on_f8 is not None):
                        self._on_f8()
            except Exception:
                pass
            try:
                return int(user32.CallNextHookEx(self._hook, nCode, wParam, lParam))
            except Exception:
                return 0

        self._cb = LowLevelKeyboardProc(_proc)
        hmod = kernel32.GetModuleHandleW(None)
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._cb, hmod, 0)
        return bool(self._hook)

    def uninstall(self) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
        except Exception:
            return
        if self._hook:
            try:
                user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass
        self._hook = None
        self._cb = None


class RoboManagerWindow(QtWidgets.QMainWindow):
    _LOG_PRICE_RE = re.compile(r"(API ping:|tick:|WS sem tick)", re.IGNORECASE)
    _LOG_TOUCH_RE = re.compile(r"(?:\bSinal:\b|\bAPI sinal:\b|\bGRID cell=\b|\bMULTI idx=\b|TOQUE DETECTADO|Sinal MT5|MT5 sinal)", re.IGNORECASE)

    def __init__(self, config_path: str):
        super().__init__()
        self._config_path = str(config_path)
        self._dotenv_loaded = False
        self._try_load_dotenv()
        self._editor = ConfigTomlEditor(self._config_path)

        self._proc: subprocess.Popen | None = None
        self._proc_thread: threading.Thread | None = None
        self._stop_evt = threading.Event()

        self._last_beep_at = 0.0
        self._sound_enabled = True
        self._last_mode: str | None = None
        self._last_dry_run: bool = False

        self._capture_target_kind: str | None = None
        self._capture_target_key: str | None = None
        self._last_ctrl_capture_at = 0.0
        self._last_balloon_test_at = 0.0
        self._roi_stage = 0
        self._grid_roi_stage = 0
        self._timer_roi_stage = 0
        self._ctrl_hook: _WinCtrlHook | None = None
        self._f8_hotkey_id = 1008
        self._f8_hotkey_registered = False

        self.setWindowTitle("Robô Opções Binárias - Manager")
        self.resize(1100, 720)

        self._tabs = QtWidgets.QTabWidget()
        self.setCentralWidget(self._tabs)

        self._build_tab_control()
        self._build_tab_levels()
        self._build_tab_mt5()
        self._build_tab_strategies()
        self._build_tab_config()
        self._build_tab_tests()
        self._build_tab_logs()

        self._refresh_levels()
        self._refresh_gui()
        self._refresh_env()
        self._refresh_api_price()
        self._refresh_strategy_state()
        self._refresh_sidebar_roi()
        self._refresh_mt5_config()
        self._refresh_timer_roi()
        self._refresh_history_roi()
        self._refresh_expiry_menu_roi()

        self._cursor_timer = QtCore.QTimer(self)
        self._cursor_timer.timeout.connect(self._tick_cursor)
        self._cursor_timer.start(120)

        # Timer para atualizar o estado da estratégia (lucro da sessão, etc) a cada 5s
        self._strategy_timer = QtCore.QTimer(self)
        self._strategy_timer.timeout.connect(self._refresh_strategy_state)
        self._strategy_timer.start(5000)

        self._init_ctrl_hook()
        self._register_hotkey_f8()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._stop_robot()
        self._teardown_ctrl_hook()
        self._unregister_hotkey_f8()
        super().closeEvent(event)

    def nativeEvent(self, eventType: bytes, message: int) -> tuple[bool, int]:
        try:
            if os.name == "nt" and eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if int(msg.message) == 0x0312:
                    if int(msg.wParam) == int(self._f8_hotkey_id):
                        self._on_balloon_hotkey_request()
                        return (True, 0)
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    def _build_tab_control(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        row1 = QtWidgets.QHBoxLayout()
        row1.addWidget(QtWidgets.QLabel("API (preço via API):"))
        self._btn_start_api = QtWidgets.QPushButton("Iniciar")
        self._btn_start_api_dry = QtWidgets.QPushButton("Iniciar (Dry-run)")
        row1.addWidget(self._btn_start_api)
        row1.addWidget(self._btn_start_api_dry)
        row1.addSpacing(16)
        row1.addWidget(QtWidgets.QLabel("Delay troca ativo:"))
        self._api_asset_step_delay = QtWidgets.QDoubleSpinBox()
        self._api_asset_step_delay.setRange(0.0, 10.0)
        self._api_asset_step_delay.setDecimals(3)
        self._api_asset_step_delay.setSingleStep(0.050)
        self._api_asset_step_delay.setSuffix(" s")
        row1.addWidget(self._api_asset_step_delay)
        row1.addWidget(QtWidgets.QLabel("Após abrir:"))
        self._api_asset_after_open_delay = QtWidgets.QDoubleSpinBox()
        self._api_asset_after_open_delay.setRange(0.0, 10.0)
        self._api_asset_after_open_delay.setDecimals(3)
        self._api_asset_after_open_delay.setSingleStep(0.050)
        self._api_asset_after_open_delay.setSuffix(" s")
        row1.addWidget(self._api_asset_after_open_delay)
        self._btn_save_api_delays = QtWidgets.QPushButton("Salvar delay API")
        row1.addWidget(self._btn_save_api_delays)
        row1.addSpacing(16)
        row1.addWidget(QtWidgets.QLabel("Visão (1 tela):"))
        self._btn_start_gui = QtWidgets.QPushButton("Iniciar")
        self._btn_start_gui_dry = QtWidgets.QPushButton("Iniciar (Dry-run)")
        self._chk_gui_no_alerts = QtWidgets.QCheckBox("Ignorar alertas")
        self._chk_gui_no_alerts.setChecked(True)
        row1.addWidget(self._btn_start_gui)
        row1.addWidget(self._btn_start_gui_dry)
        row1.addWidget(self._chk_gui_no_alerts)
        row1.addStretch(1)
        lay.addLayout(row1)

        row2 = QtWidgets.QHBoxLayout()
        row2.addWidget(QtWidgets.QLabel("Mosaico 4 telas:"))
        self._btn_start_grid = QtWidgets.QPushButton("Iniciar")
        self._btn_start_grid_dry = QtWidgets.QPushButton("Iniciar (Dry-run)")
        self._chk_grid_auto_adjust = QtWidgets.QCheckBox("Auto-ajustar linhas (pode clicar)")
        self._chk_grid_auto_adjust.setChecked(False)
        row2.addWidget(self._btn_start_grid)
        row2.addWidget(self._btn_start_grid_dry)
        row2.addWidget(self._chk_grid_auto_adjust)
        row2.addSpacing(16)
        row2.addWidget(QtWidgets.QLabel("Multi ROIs:"))
        self._btn_start_multi = QtWidgets.QPushButton("Iniciar")
        self._btn_start_multi_dry = QtWidgets.QPushButton("Iniciar (Dry-run)")
        row2.addWidget(self._btn_start_multi)
        row2.addWidget(self._btn_start_multi_dry)
        row2.addStretch(1)
        lay.addLayout(row2)

        row3 = QtWidgets.QHBoxLayout()
        row3.addWidget(QtWidgets.QLabel("Teste IQ:"))
        self._btn_test_open_assets = QtWidgets.QPushButton("Abrir ativos (níveis)")
        self._btn_test_open_assets_dry = QtWidgets.QPushButton("Abrir ativos (Dry-run)")
        row3.addWidget(self._btn_test_open_assets)
        row3.addWidget(self._btn_test_open_assets_dry)
        row3.addSpacing(16)
        self._chk_sound = QtWidgets.QCheckBox("Som ao tocar")
        self._chk_sound.setChecked(True)
        self._chk_minimize_on_start = QtWidgets.QCheckBox("Minimizar manager ao iniciar")
        self._chk_minimize_on_start.setChecked(True)
        self._btn_sound_test = QtWidgets.QPushButton("Testar som")
        row3.addWidget(self._chk_sound)
        row3.addWidget(self._chk_minimize_on_start)
        row3.addWidget(self._btn_sound_test)
        row3.addSpacing(16)
        self._btn_reset_levels = QtWidgets.QPushButton("Reset níveis")
        self._btn_restart_iq = QtWidgets.QPushButton("Reiniciar IQ Option")
        self._btn_restart_iq.setStyleSheet("background-color: #4a148c; color: white; font-weight: bold;")
        self._btn_export_config = QtWidgets.QPushButton("Exportar Config")
        self._btn_import_config = QtWidgets.QPushButton("Importar Config")
        self._btn_export_config.setStyleSheet("background-color: #1b5e20; color: white; font-weight: bold;")
        self._btn_import_config.setStyleSheet("background-color: #b71c1c; color: white; font-weight: bold;")
        
        row3.addWidget(self._btn_reset_levels)
        row3.addWidget(self._btn_restart_iq)
        row3.addWidget(self._btn_export_config)
        row3.addWidget(self._btn_import_config)
        row3.addStretch(1)
        lay.addLayout(row3)

        # Nova linha exclusiva para Credenciais para evitar cortes nos campos
        row_env = QtWidgets.QHBoxLayout()
        row_env.addWidget(QtWidgets.QLabel("Credenciais:"))
        
        self._env_panel_key = QtWidgets.QLineEdit()
        self._env_panel_key.setPlaceholderText("API Key Painel")
        self._env_panel_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self._env_panel_key.setMinimumWidth(300)
        
        self._btn_env_save = QtWidgets.QPushButton("Salvar API Key Painel (.env)")
        self._btn_env_save.setStyleSheet("background-color: #388E3C; color: white; font-weight: bold;")
        
        row_env.addWidget(self._env_panel_key, 1)
        row_env.addWidget(self._btn_env_save)
        
        row_env.addSpacing(20)
        self._btn_stop = QtWidgets.QPushButton("PARAR ROBÔ")
        self._btn_stop.setStyleSheet("background-color: #D32F2F; color: white; font-weight: bold; padding: 5px 15px;")
        row_env.addWidget(self._btn_stop)
        
        row_env.addStretch(1)
        lay.addLayout(row_env)

        row_env2 = QtWidgets.QHBoxLayout()
        row_env2.addWidget(QtWidgets.QLabel("Robot ID:"))
        self._panel_robot_id = QtWidgets.QLineEdit()
        self._panel_robot_id.setPlaceholderText("robot_id (licença)")
        self._panel_robot_id.setMinimumWidth(240)
        self._btn_panel_robot_id_save = QtWidgets.QPushButton("Salvar Robot ID")
        self._btn_panel_robot_id_save.setStyleSheet("background-color: #1976D2; color: white; font-weight: bold;")
        row_env2.addWidget(self._panel_robot_id, 1)
        row_env2.addWidget(self._btn_panel_robot_id_save)
        row_env2.addStretch(1)
        lay.addLayout(row_env2)

        self._status = QtWidgets.QLabel("Status: parado")
        self._status.setStyleSheet("font-size: 14px; font-weight: bold; color: #555; margin-top: 5px;")
        lay.addWidget(self._status)

        self._btn_start_api.clicked.connect(lambda: self._start_mode("api", dry_run=False))
        self._btn_start_api_dry.clicked.connect(lambda: self._start_mode("api", dry_run=True))
        self._btn_start_gui.clicked.connect(lambda: self._start_mode("gui", dry_run=False))
        self._btn_start_gui_dry.clicked.connect(lambda: self._start_mode("gui", dry_run=True))
        self._btn_start_grid.clicked.connect(lambda: self._start_mode("grid", dry_run=False))
        self._btn_start_grid_dry.clicked.connect(lambda: self._start_mode("grid", dry_run=True))
        self._btn_start_multi.clicked.connect(lambda: self._start_mode("multi", dry_run=False))
        self._btn_start_multi_dry.clicked.connect(lambda: self._start_mode("multi", dry_run=True))
        self._btn_test_open_assets.clicked.connect(lambda: self._start_mode("asset-cycle", dry_run=False))
        self._btn_test_open_assets_dry.clicked.connect(lambda: self._start_mode("asset-cycle", dry_run=True))
        self._btn_stop.clicked.connect(self._stop_robot)
        self._chk_sound.stateChanged.connect(self._on_sound_toggle)
        self._btn_sound_test.clicked.connect(self._beep)
        self._btn_reset_levels.clicked.connect(self._reset_levels)
        self._btn_restart_iq.clicked.connect(self._restart_iq_option)
        self._btn_export_config.clicked.connect(self._export_config_pack)
        self._btn_import_config.clicked.connect(self._import_config_pack)
        self._btn_panel_robot_id_save.clicked.connect(self._save_panel_robot_id)
        self._btn_env_save.clicked.connect(self._save_env)
        self._btn_save_api_delays.clicked.connect(self._save_api_delays)

        lay.addStretch(1)
        self._tabs.addTab(w, "Controle")

    def _build_tab_levels(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        btns = QtWidgets.QHBoxLayout()
        self._btn_levels_reload = QtWidgets.QPushButton("Recarregar")
        self._btn_levels_add = QtWidgets.QPushButton("Adicionar")
        self._btn_levels_del = QtWidgets.QPushButton("Remover selecionado")
        self._btn_levels_save = QtWidgets.QPushButton("Salvar no config.toml")
        btns.addWidget(self._btn_levels_reload)
        btns.addWidget(self._btn_levels_add)
        btns.addWidget(self._btn_levels_del)
        btns.addWidget(self._btn_levels_save)
        btns.addStretch(1)
        lay.addLayout(btns)

        self._levels_tbl = QtWidgets.QTableWidget()
        self._levels_tbl.setColumnCount(9)
        self._levels_tbl.setHorizontalHeaderLabels(
            [
                "enabled",
                "iq_symbol",
                "api_symbol",
                "buy_price",
                "sell_price",
                "buy_condition",
                "sell_condition",
                "once",
                "cooldown_seconds",
            ]
        )
        self._levels_tbl.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self._levels_tbl)

        self._btn_levels_reload.clicked.connect(self._reload_levels)
        self._btn_levels_add.clicked.connect(self._add_level_row)
        self._btn_levels_del.clicked.connect(self._del_level_row)
        self._btn_levels_save.clicked.connect(self._save_levels)

        self._tabs.addTab(w, "Níveis")

    def _build_tab_strategies(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        
        header = QtWidgets.QLabel("Gestão de Banca e Estratégias")
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #E91E63; margin-bottom: 10px;")
        lay.addWidget(header)

        form = QtWidgets.QFormLayout()
        
        self._strat_initial_stake = QtWidgets.QDoubleSpinBox()
        self._strat_initial_stake.setRange(1.0, 10000.0)
        self._strat_initial_stake.setValue(2.0)
        self._strat_initial_stake.setPrefix("$ ")
        form.addRow("Valor Inicial da Entrada:", self._strat_initial_stake)
        
        self._strat_status_label = QtWidgets.QLabel("Status: Estratégia Desativada")
        self._strat_status_label.setStyleSheet("font-weight: bold; color: #666;")
        form.addRow("Andamento:", self._strat_status_label)

        self._strat_next_val_label = QtWidgets.QLabel("Próxima Entrada: -")
        form.addRow("Próximo Passo:", self._strat_next_val_label)

        self._strat_restart_after = QtWidgets.QCheckBox("Reiniciar IQ Option após cada trade (Limpeza)")
        self._strat_restart_after.setToolTip("Encerra e abre o IQ Option automaticamente após o clique para limpar o cache da plataforma.")
        form.addRow("", self._strat_restart_after)

        self._strat_gale1_enabled = QtWidgets.QCheckBox("Ativar Reentrada (Gale 1) no Copy Trader")
        self._strat_gale1_enabled.setToolTip("Se desativado, após LOSS o robô não faz Re-entrada (Gale 1) automaticamente.")
        form.addRow("", self._strat_gale1_enabled)

        self._strat_recovery_enabled = QtWidgets.QCheckBox("Ativar mão de Recuperação (+50%)")
        self._strat_recovery_enabled.setToolTip("Se desativado, após 4 LOSS seguidos o robô mantém o valor base e não entra em recuperação.")
        form.addRow("", self._strat_recovery_enabled)

        self._strat_accept_otc = QtWidgets.QCheckBox("Aceitar OTC")
        self._strat_accept_otc.setToolTip("Se ativado, o robô pode operar sinais OTC. Se desativado, tenta evitar OTC quando o sinal não pedir OTC.")
        form.addRow("", self._strat_accept_otc)

        self._strat_first_half_hour_only = QtWidgets.QCheckBox("Operar apenas nos primeiros 30 min de cada hora")
        self._strat_first_half_hour_only.setToolTip("Se ativado: minuto 00-29 opera, minuto 30-59 ignora todos os sinais.")
        form.addRow("", self._strat_first_half_hour_only)

        self._strat_tf_pref = QtWidgets.QComboBox()
        self._strat_tf_pref.addItems(["Automático", "M1", "M5", "M15"])
        form.addRow("Tempo da operação:", self._strat_tf_pref)

        self._strat_signal_source_filter = QtWidgets.QComboBox()
        self._strat_signal_source_filter.setEditable(True)
        self._strat_signal_source_filter.addItems(["", "brabo", "suporte_resistencia", "samuel"])
        if self._strat_signal_source_filter.lineEdit() is not None:
            self._strat_signal_source_filter.lineEdit().setPlaceholderText("Ex.: brabo")
        form.addRow("Fonte dos sinais (opcional):", self._strat_signal_source_filter)
        
        self._strat_stop_win = QtWidgets.QDoubleSpinBox()
        self._strat_stop_win.setRange(0.0, 100000.0)
        self._strat_stop_win.setValue(0.0)
        self._strat_stop_win.setPrefix("$ ")
        self._strat_stop_win.setSpecialValueText("Desativado")
        form.addRow("Meta de Win (Sessão):", self._strat_stop_win)

        self._strat_stop_loss = QtWidgets.QDoubleSpinBox()
        self._strat_stop_loss.setRange(0.0, 100000.0)
        self._strat_stop_loss.setValue(0.0)
        self._strat_stop_loss.setPrefix("$ ")
        self._strat_stop_loss.setSpecialValueText("Desativado")
        form.addRow("Meta de Loss (Sessão):", self._strat_stop_loss)

        self._strat_session_profit_label = QtWidgets.QLabel("Lucro Sessão: $ 0.00")
        self._strat_session_profit_label.setStyleSheet("font-weight: bold;")
        form.addRow("Resultado Atual:", self._strat_session_profit_label)

        lay.addLayout(form)

        row_btns = QtWidgets.QHBoxLayout()
        self._btn_strat_toggle = QtWidgets.QPushButton("LIGAR ESTRATÉGIA")
        self._btn_strat_reset = QtWidgets.QPushButton("Resetar Ciclo")
        
        self._btn_strat_toggle.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        self._btn_strat_reset.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 10px;")
        
        row_btns.addWidget(self._btn_strat_toggle)
        row_btns.addWidget(self._btn_strat_reset)
        lay.addLayout(row_btns)

        self._strat_rules_info = QtWidgets.QLabel()
        self._strat_rules_info.setWordWrap(True)
        self._strat_rules_info.setStyleSheet("color: #555; background-color: #f5f5f5; padding: 10px; border-radius: 5px; margin-top: 10px;")
        lay.addWidget(self._strat_rules_info)
        self._update_strategy_rules_text()

        lay.addStretch(1)
        self._tabs.addTab(w, "Estratégias")
        
        self._btn_strat_toggle.clicked.connect(self._toggle_strategy)
        self._btn_strat_reset.clicked.connect(self._reset_strategy_cycle)
        self._strat_initial_stake.valueChanged.connect(self._save_strategy_initial_stake)
        self._strat_restart_after.toggled.connect(self._save_strategy_restart_after)
        self._strat_gale1_enabled.toggled.connect(self._save_strategy_gale1_enabled)
        self._strat_recovery_enabled.toggled.connect(self._save_strategy_recovery_enabled)
        self._strat_accept_otc.toggled.connect(self._save_strategy_accept_otc)
        self._strat_first_half_hour_only.toggled.connect(self._save_strategy_first_half_hour_only)
        self._strat_tf_pref.currentIndexChanged.connect(self._save_strategy_tf_pref)
        self._strat_signal_source_filter.currentIndexChanged.connect(self._save_strategy_signal_source_filter)
        if self._strat_signal_source_filter.lineEdit() is not None:
            self._strat_signal_source_filter.lineEdit().editingFinished.connect(self._save_strategy_signal_source_filter)
        self._strat_stop_win.valueChanged.connect(self._save_strategy_targets)
        self._strat_stop_loss.valueChanged.connect(self._save_strategy_targets)

    def _save_strategy_gale1_enabled(self) -> None:
        try:
            val = bool(self._strat_gale1_enabled.isChecked())
            self._editor.save_strategy_state_kv({"gale1_enabled": val})
            self._append_ui_log(f"[ui] gale 1 {'ativado' if val else 'desativado'}")
        except Exception as e:
            logger.error("Erro ao salvar gale1_enabled via UI: %s", e)

    def _save_strategy_recovery_enabled(self) -> None:
        try:
            from .config import load_config

            val = bool(self._strat_recovery_enabled.isChecked())
            kv = {"recovery_enabled": val}
            if not val:
                cfg = load_config(self._config_path)
                state = cfg.strategy_state
                if bool(getattr(state, "recovery_mode", False)):
                    kv.update(
                        {
                            "current_stake": float(state.initial_stake),
                            "recovery_mode": False,
                            "recovery_step": 0,
                            "soros_pending": False,
                            "next_step_description": "Recuperação desativada. Voltando ao valor base",
                        }
                    )
            self._editor.save_strategy_state_kv(kv)
            self._update_strategy_rules_text()
            self._append_ui_log(f"[ui] mão de recuperação {'ativada' if val else 'desativada'}")
            self._refresh_strategy_state()
        except Exception as e:
            logger.error("Erro ao salvar recovery_enabled via UI: %s", e)

    def _save_strategy_accept_otc(self) -> None:
        try:
            val = bool(self._strat_accept_otc.isChecked())
            self._editor.save_gui_kv({"asset_avoid_otc": not val})
            if hasattr(self, "_asset_avoid_otc"):
                try:
                    self._asset_avoid_otc.blockSignals(True)
                    self._asset_avoid_otc.setChecked(not val)
                    self._asset_avoid_otc.blockSignals(False)
                except Exception:
                    pass
            self._append_ui_log(f"[ui] OTC {'aceito' if val else 'bloqueado'}")
        except Exception as e:
            logger.error("Erro ao salvar asset_avoid_otc via UI da estratégia: %s", e)

    def _save_strategy_first_half_hour_only(self) -> None:
        try:
            val = bool(self._strat_first_half_hour_only.isChecked())
            self._editor.save_strategy_state_kv({"first_half_hour_only": val})
            self._append_ui_log(
                f"[ui] filtro 30min/h {'ativado' if val else 'desativado'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar first_half_hour_only via UI: %s", e)

    def _save_strategy_tf_pref(self) -> None:
        try:
            idx = int(self._strat_tf_pref.currentIndex())
            mapping = {0: "auto", 1: "m1", 2: "m5", 3: "m15"}
            val = mapping.get(idx, "auto")
            self._editor.save_strategy_state_kv({"timeframe_preference": val})
            self._append_ui_log(f"[ui] tempo da operação: {val}")
        except Exception as e:
            logger.error("Erro ao salvar timeframe_preference via UI: %s", e)

    def _save_strategy_signal_source_filter(self) -> None:
        try:
            val = str(self._strat_signal_source_filter.currentText() or "").strip()
            self._editor.save_strategy_state_kv({"signal_source_filter": val})
            self._append_ui_log(
                f"[ui] fonte dos sinais: {val if val else 'todas'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar signal_source_filter via UI: %s", e)

    def _update_strategy_rules_text(self) -> None:
        recovery_enabled = False
        try:
            recovery_enabled = bool(self._strat_recovery_enabled.isChecked())
        except Exception:
            recovery_enabled = False

        if recovery_enabled:
            item4 = "4. Se a Recuperação estiver ativada e houver 4 LOSS seguidos: Entra em Recuperação."
            item5 = "5. Recuperação: Valor base = Valor original + 50%."
            item6 = "6. Se WIN na Recuperação: Próxima entrada = Recuperação + 80% (Soros)."
            item7 = "7. Se WIN também na entrada Soros da Recuperação: Volta ao valor original."
        else:
            item4 = "4. Se a Recuperação estiver desativada e houver 4 LOSS seguidos: Mantém o valor base e não entra em Recuperação."
            item5 = "5. Recuperação: desativada nesta estratégia."
            item6 = "6. Se a Recuperação for ativada: após WIN na Recuperação, a próxima entrada usa Soros (+80%)."
            item7 = "7. Se a Recuperação for ativada e o Soros da Recuperação vencer: volta ao valor original."

        self._strat_rules_info.setText(
            "Regras da Estratégia:\n"
            "1. Primeira entrada: Valor definido.\n"
            "2. Se WIN no valor base: Próxima entrada = Valor base + 80% (Soros).\n"
            "3. Após a entrada Soros (Win ou Loss): Volta ao valor base.\n"
            f"{item4}\n"
            f"{item5}\n"
            f"{item6}\n"
            f"{item7}"
        )

    def _save_strategy_targets(self) -> None:
        """Salva as metas de stop win/loss no config.toml."""
        try:
            win = float(self._strat_stop_win.value())
            loss = float(self._strat_stop_loss.value())
            
            # Se for 0.0, salvamos como None (desativado)
            kv = {
                "stop_win_target": win if win > 0 else None,
                "stop_loss_target": loss if loss > 0 else None
            }
            self._editor.save_strategy_state_kv(kv)
            self._append_ui_log(f"[ui] metas atualizadas: win=$ {win:.2f}, loss=$ {loss:.2f}")
        except Exception as e:
            logger.error("Erro ao salvar metas via UI: %s", e)

    def _save_strategy_restart_after(self) -> None:
        """Salva a opção de reiniciar o IQ Option no config.toml sempre que for alterada."""
        try:
            val = bool(self._strat_restart_after.isChecked())
            self._editor.save_gui_kv({"restart_after_trade": val})
            self._append_ui_log(f"[ui] reiniciar IQ Option {'ativado' if val else 'desativado'}")
        except Exception as e:
            logger.error("Erro ao salvar restart_after_trade via UI: %s", e)

    def _save_strategy_initial_stake(self) -> None:
        """Salva o valor inicial da entrada no config.toml sempre que for alterado."""
        try:
            val = float(self._strat_initial_stake.value())
            from .config import load_config
            cfg = load_config(self._config_path)
            state = cfg.strategy_state
            
            # Sincroniza tanto o valor da estratégia quanto o valor global do GUI
            # Isso garante que se o usuário esquecer de ligar a estratégia, 
            # o robô use o valor que ele está vendo na tela.
            kv_strat = {"initial_stake": val}
            
            if float(state.current_stake) == float(state.initial_stake) or state.current_stake <= 0:
                kv_strat["current_stake"] = val
                kv_strat["next_step_description"] = "Primeira entrada (Valor atualizado)"
                
            self._editor.save_strategy_state_kv(kv_strat)
            self._editor.save_gui_kv({"stake_value": val})
            
            # Atualiza a label do próximo passo se houver mudança no current_stake
            if "current_stake" in kv_strat:
                self._strat_next_val_label.setText(f"Próxima Entrada: $ {val:.2f} (Valor atualizado)")
            
            self._append_ui_log(f"[ui] valor de entrada atualizado para $ {val:.2f} (Sincronizado)")
        except Exception as e:
            logger.error("Erro ao salvar initial_stake via UI: %s", e)

    def _refresh_strategy_state(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            state = cfg.strategy_state
            
            # Bloqueia sinais para evitar loop ao carregar do arquivo
            self._strat_initial_stake.blockSignals(True)
            self._strat_initial_stake.setValue(float(state.initial_stake))
            self._strat_initial_stake.blockSignals(False)

            self._strat_stop_win.blockSignals(True)
            self._strat_stop_win.setValue(float(state.stop_win_target or 0.0))
            self._strat_stop_win.blockSignals(False)

            self._strat_stop_loss.blockSignals(True)
            self._strat_stop_loss.setValue(float(state.stop_loss_target or 0.0))
            self._strat_stop_loss.blockSignals(False)

            profit = float(state.session_profit)
            self._strat_session_profit_label.setText(f"Resultado Atual: $ {profit:.2f}")
            if profit > 0: self._strat_session_profit_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
            elif profit < 0: self._strat_session_profit_label.setStyleSheet("font-weight: bold; color: #f44336;")
            else: self._strat_session_profit_label.setStyleSheet("font-weight: bold; color: #666;")
            
            if state.enabled:
                self._btn_strat_toggle.setText("DESLIGAR ESTRATÉGIA")
                self._btn_strat_toggle.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
                self._strat_status_label.setText(f"Status: EM EXECUÇÃO")
                self._strat_status_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
            else:
                self._btn_strat_toggle.setText("LIGAR ESTRATÉGIA")
                self._btn_strat_toggle.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
                self._strat_status_label.setText("Status: Estratégia Desativada")
                self._strat_status_label.setStyleSheet("font-weight: bold; color: #666;")
            
            self._strat_next_val_label.setText(f"Próxima Entrada: $ {state.current_stake:.2f} ({state.next_step_description})")
            
            # Carrega checkbox de restart (está no gui_cfg)
            self._strat_restart_after.setChecked(bool(cfg.gui.restart_after_trade))

            try:
                self._strat_gale1_enabled.blockSignals(True)
                self._strat_gale1_enabled.setChecked(bool(getattr(state, "gale1_enabled", True)))
                self._strat_gale1_enabled.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_recovery_enabled.blockSignals(True)
                self._strat_recovery_enabled.setChecked(bool(getattr(state, "recovery_enabled", False)))
                self._strat_recovery_enabled.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_first_half_hour_only.blockSignals(True)
                self._strat_first_half_hour_only.setChecked(bool(getattr(state, "first_half_hour_only", False)))
                self._strat_first_half_hour_only.blockSignals(False)
            except Exception:
                pass
            try:
                combo = self._strat_signal_source_filter
                editor = combo.lineEdit()
                editing_source_filter = bool(editor is not None and editor.hasFocus())
                if not editing_source_filter:
                    combo.blockSignals(True)
                    combo.setCurrentText(str(getattr(state, "signal_source_filter", "") or ""))
                    combo.blockSignals(False)
            except Exception:
                pass
            try:
                tf = str(getattr(state, "timeframe_preference", "auto") or "auto").lower()
                idx = {"auto": 0, "m1": 1, "m5": 2, "m15": 3}.get(tf, 0)
                self._strat_tf_pref.blockSignals(True)
                self._strat_tf_pref.setCurrentIndex(int(idx))
                self._strat_tf_pref.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_accept_otc.blockSignals(True)
                self._strat_accept_otc.setChecked(not bool(getattr(cfg.gui, "asset_avoid_otc", True)))
                self._strat_accept_otc.blockSignals(False)
            except Exception:
                pass
            self._update_strategy_rules_text()
        except Exception as e:
            logger.error("Erro ao atualizar UI da estratégia: %s", e)

    def _toggle_strategy(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            current_enabled = cfg.strategy_state.enabled
            new_enabled = not current_enabled
            
            initial_val = float(self._strat_initial_stake.value())
            
            kv = {
                "enabled": new_enabled,
                "initial_stake": initial_val
            }
            
            # Se estiver ligando agora, inicia nova sessão e define o inicial se necessário
            if new_enabled:
                # --- VERIFICA LICENÇA ANTES DE LIGAR ---
                from .gui_bot import IqOptionGuiBot
                checker = IqOptionGuiBot(cfg)
                if not checker._check_license():
                    self._append_ui_log("[ui] erro: Licença inválida ou expirada. Robô não pode ser ligado.")
                    return
                
                kv["session_profit"] = 0.0
                if cfg.strategy_state.current_stake <= 0:
                    kv["current_stake"] = initial_val
                    kv["next_step_description"] = "Primeira entrada"
                self._append_ui_log("[ui] monitoramento ligado: Iniciando nova sessão de lucro")
            else:
                self._append_ui_log("[ui] monitoramento desligado")
            
            self._editor.save_strategy_state_kv(kv)
            
            # Também salva a config de restart (que fica no gui)
            self._editor.save_gui_kv({"restart_after_trade": self._strat_restart_after.isChecked()})
            
            self._refresh_strategy_state()
            self._append_ui_log(f"[ui] estratégia {'ligada' if new_enabled else 'desligada'}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao alternar estratégia: {e}")

    def _reset_strategy_cycle(self) -> None:
        try:
            initial_val = float(self._strat_initial_stake.value())
            kv = {
                "current_stake": initial_val,
                "consecutive_losses": 0,
                "consecutive_wins": 0,
                "soros_pending": False,
                "recovery_mode": False,
                "recovery_step": 0,
                "total_loss_sum": 0.0,
                "last_result": "",
                "next_step_description": "Ciclo resetado - Primeira entrada",
                "session_profit": 0.0
            }
            self._editor.save_strategy_state_kv(kv)
            self._refresh_strategy_state()
            self._append_ui_log("[ui] ciclo e lucro da sessão resetados")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao resetar estratégia: {e}")

    def _build_tab_config(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        scroll.setWidget(content)
        lay.addWidget(scroll)
        content_lay = QtWidgets.QVBoxLayout(content)
        form = QtWidgets.QFormLayout()

        self._lbl_cursor = QtWidgets.QLabel("Cursor: x=0 y=0")
        form.addRow("Mouse", self._lbl_cursor)

        self._lbl_hotkeys = QtWidgets.QLabel("Atalhos: clique no campo e pressione Ctrl (ROI/grid: 2x para sup esq/inf dir)")
        form.addRow("Atalhos", self._lbl_hotkeys)

        self._roi_edit = QtWidgets.QLineEdit()
        self._btn_roi_save = QtWidgets.QPushButton("Salvar ROI")
        roi_row = QtWidgets.QHBoxLayout()
        roi_row.addWidget(self._roi_edit)
        roi_row.addWidget(self._btn_roi_save)
        form.addRow("ROI (x,y,w,h)", roi_row)

        roi_calc_row = QtWidgets.QHBoxLayout()
        self._roi_x1 = QtWidgets.QLineEdit()
        self._roi_y1 = QtWidgets.QLineEdit()
        self._roi_x2 = QtWidgets.QLineEdit()
        self._roi_y2 = QtWidgets.QLineEdit()
        for ed in (self._roi_x1, self._roi_y1, self._roi_x2, self._roi_y2):
            ed.setFixedWidth(70)
        roi_calc_row.addWidget(QtWidgets.QLabel("x1"))
        roi_calc_row.addWidget(self._roi_x1)
        roi_calc_row.addWidget(QtWidgets.QLabel("y1"))
        roi_calc_row.addWidget(self._roi_y1)
        roi_calc_row.addWidget(QtWidgets.QLabel("x2"))
        roi_calc_row.addWidget(self._roi_x2)
        roi_calc_row.addWidget(QtWidgets.QLabel("y2"))
        roi_calc_row.addWidget(self._roi_y2)
        self._btn_roi_calc = QtWidgets.QPushButton("Calcular ROI")
        roi_calc_row.addWidget(self._btn_roi_calc)
        form.addRow("ROI por cantos", roi_calc_row)

        self._pt_fields: dict[str, QtWidgets.QLineEdit] = {}
        for key in [
            "invest_click",
            "expiry_click",
            "expiry_option_click",
            "call_click",
            "put_click",
            "options_plus_click",
            "asset_search_click",
            "asset_watchlist_click",
            "asset_first_result_click",
            "trading_history_click",
        ]:
            ed = QtWidgets.QLineEdit()
            row = QtWidgets.QHBoxLayout()
            row.addWidget(ed)
            form.addRow(key, row)
            self._pt_fields[key] = ed
            ed.installEventFilter(self)

        self._btn_points_save = QtWidgets.QPushButton("Salvar coordenadas")
        form.addRow("", self._btn_points_save)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Histórico (Último Trade) ---"))
        self._history_roi_edit = QtWidgets.QLineEdit()
        self._history_roi_edit.setPlaceholderText("x,y,w,h (área do último trade no histórico)")
        form.addRow("ROI Histórico:", self._history_roi_edit)

        history_capture_row = QtWidgets.QHBoxLayout()
        self._roi_history_x1 = QtWidgets.QLineEdit()
        self._roi_history_x1.setPlaceholderText("X1")
        self._roi_history_y1 = QtWidgets.QLineEdit()
        self._roi_history_y1.setPlaceholderText("Y1")
        self._roi_history_x2 = QtWidgets.QLineEdit()
        self._roi_history_x2.setPlaceholderText("X2")
        self._roi_history_y2 = QtWidgets.QLineEdit()
        self._roi_history_y2.setPlaceholderText("Y2")

        self._btn_capture_history_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_history_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_history_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_history_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_history_roi = QtWidgets.QPushButton("Testar Histórico")

        history_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        history_capture_row.addWidget(self._roi_history_x1)
        history_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        history_capture_row.addWidget(self._roi_history_y1)
        history_capture_row.addWidget(self._btn_capture_history_p1)
        history_capture_row.addSpacing(10)
        history_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        history_capture_row.addWidget(self._roi_history_x2)
        history_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        history_capture_row.addWidget(self._roi_history_y2)
        history_capture_row.addWidget(self._btn_capture_history_p2)
        history_capture_row.addSpacing(10)
        history_capture_row.addWidget(self._btn_calc_history_roi)
        history_capture_row.addWidget(self._btn_save_history_roi)
        history_capture_row.addWidget(self._btn_test_history_roi)
        form.addRow("Captura ROI Histórico:", history_capture_row)

        form.addRow("", QtWidgets.QLabel("Mosaico (grid 2x2)"))

        self._grid_roi_edit = QtWidgets.QLineEdit()
        self._btn_grid_roi_save = QtWidgets.QPushButton("Salvar grid ROI")
        grid_roi_row = QtWidgets.QHBoxLayout()
        grid_roi_row.addWidget(self._grid_roi_edit)
        grid_roi_row.addWidget(self._btn_grid_roi_save)
        form.addRow("grid_roi (x,y,w,h)", grid_roi_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Cronômetro ---"))
        self._timer_roi_edit = QtWidgets.QLineEdit()
        self._timer_roi_edit.setPlaceholderText("x,y,w,h (ex: 1200,50,100,40)")
        form.addRow("ROI Cronômetro:", self._timer_roi_edit)

        timer_capture_row = QtWidgets.QHBoxLayout()
        self._roi_timer_x1 = QtWidgets.QLineEdit()
        self._roi_timer_x1.setPlaceholderText("X1")
        self._roi_timer_y1 = QtWidgets.QLineEdit()
        self._roi_timer_y1.setPlaceholderText("Y1")
        self._roi_timer_x2 = QtWidgets.QLineEdit()
        self._roi_timer_x2.setPlaceholderText("X2")
        self._roi_timer_y2 = QtWidgets.QLineEdit()
        self._roi_timer_y2.setPlaceholderText("Y2")
        
        self._btn_capture_timer_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_timer_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_timer_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_timer_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_timer_roi = QtWidgets.QPushButton("Testar ROI")
        
        timer_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        timer_capture_row.addWidget(self._roi_timer_x1)
        timer_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        timer_capture_row.addWidget(self._roi_timer_y1)
        timer_capture_row.addWidget(self._btn_capture_timer_p1)
        timer_capture_row.addSpacing(10)
        timer_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        timer_capture_row.addWidget(self._roi_timer_x2)
        timer_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        timer_capture_row.addWidget(self._roi_timer_y2)
        timer_capture_row.addWidget(self._btn_capture_timer_p2)
        timer_capture_row.addSpacing(10)
        timer_capture_row.addWidget(self._btn_calc_timer_roi)
        timer_capture_row.addWidget(self._btn_save_timer_roi)
        timer_capture_row.addWidget(self._btn_test_timer_roi)
        form.addRow("Captura ROI Timer:", timer_capture_row)


        form.addRow("", QtWidgets.QLabel("--- Captura ROI Menu Expiração (Opções de tempo) ---"))
        self._expiry_menu_roi_edit = QtWidgets.QLineEdit()
        self._expiry_menu_roi_edit.setPlaceholderText("x,y,w,h (área da lista de tempos, ex: 1350,120,520,620)")
        form.addRow("ROI Menu Expiração:", self._expiry_menu_roi_edit)

        expiry_menu_capture_row = QtWidgets.QHBoxLayout()
        self._roi_expiry_menu_x1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_x1.setPlaceholderText("X1")
        self._roi_expiry_menu_y1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_y1.setPlaceholderText("Y1")
        self._roi_expiry_menu_x2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_x2.setPlaceholderText("X2")
        self._roi_expiry_menu_y2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_y2.setPlaceholderText("Y2")
        self._btn_capture_expiry_menu_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_expiry_menu_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_expiry_menu_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_expiry_menu_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_expiry_menu_roi = QtWidgets.QPushButton("Testar OCR+Clique")

        expiry_menu_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        expiry_menu_capture_row.addWidget(self._roi_expiry_menu_x1)
        expiry_menu_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        expiry_menu_capture_row.addWidget(self._roi_expiry_menu_y1)
        expiry_menu_capture_row.addWidget(self._btn_capture_expiry_menu_p1)
        expiry_menu_capture_row.addSpacing(10)
        expiry_menu_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        expiry_menu_capture_row.addWidget(self._roi_expiry_menu_x2)
        expiry_menu_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        expiry_menu_capture_row.addWidget(self._roi_expiry_menu_y2)
        expiry_menu_capture_row.addWidget(self._btn_capture_expiry_menu_p2)
        expiry_menu_capture_row.addSpacing(10)
        expiry_menu_capture_row.addWidget(self._btn_calc_expiry_menu_roi)
        expiry_menu_capture_row.addWidget(self._btn_save_expiry_menu_roi)
        expiry_menu_capture_row.addWidget(self._btn_test_expiry_menu_roi)
        form.addRow("Captura ROI Expiração:", expiry_menu_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Teste Balão RESULTADO (L/P) ---"))
        balloon_row = QtWidgets.QHBoxLayout()
        self._btn_test_result_balloon_cv = QtWidgets.QPushButton("Testar Balão (Visão)")
        self._btn_test_result_balloon_ocr = QtWidgets.QPushButton("Testar Balão (OCR)")
        balloon_row.addWidget(self._btn_test_result_balloon_cv)
        balloon_row.addWidget(self._btn_test_result_balloon_ocr)
        balloon_row.addWidget(QtWidgets.QLabel("Atalho global: F8"))
        balloon_row.addStretch(1)
        form.addRow("Balão:", balloon_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Nome Ativo ---"))
        self._asset_name_roi_edit = QtWidgets.QLineEdit()
        self._asset_name_roi_edit.setPlaceholderText("x,y,w,h (ex: 50,45,200,30)")
        form.addRow("ROI Nome Ativo:", self._asset_name_roi_edit)

        roi_capture_row = QtWidgets.QHBoxLayout()
        self._roi_asset_x1 = QtWidgets.QLineEdit()
        self._roi_asset_x1.setPlaceholderText("X1")
        self._roi_asset_y1 = QtWidgets.QLineEdit()
        self._roi_asset_y1.setPlaceholderText("Y1")
        self._roi_asset_x2 = QtWidgets.QLineEdit()
        self._roi_asset_x2.setPlaceholderText("X2")
        self._roi_asset_y2 = QtWidgets.QLineEdit()
        self._roi_asset_y2.setPlaceholderText("Y2")
        
        self._btn_capture_asset_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_asset_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_asset_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_asset_roi = QtWidgets.QPushButton("Salvar ROI")
        
        roi_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        roi_capture_row.addWidget(self._roi_asset_x1)
        roi_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        roi_capture_row.addWidget(self._roi_asset_y1)
        roi_capture_row.addWidget(self._btn_capture_asset_p1)
        roi_capture_row.addSpacing(10)
        roi_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        roi_capture_row.addWidget(self._roi_asset_x2)
        roi_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        roi_capture_row.addWidget(self._roi_asset_y2)
        roi_capture_row.addWidget(self._btn_capture_asset_p2)
        roi_capture_row.addSpacing(10)
        roi_capture_row.addWidget(self._btn_calc_asset_roi)
        roi_capture_row.addWidget(self._btn_save_asset_roi)
        form.addRow("Captura ROI Ativo:", roi_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Menu Lateral (Watchlist/Digital) ---"))
        self._asset_sidebar_roi_edit = QtWidgets.QLineEdit()
        self._asset_sidebar_roi_edit.setPlaceholderText("x,y,w,h (ex: 0,100,300,600)")
        form.addRow("ROI Menu Lateral:", self._asset_sidebar_roi_edit)

        sidebar_capture_row = QtWidgets.QHBoxLayout()
        self._roi_sidebar_x1 = QtWidgets.QLineEdit()
        self._roi_sidebar_x1.setPlaceholderText("X1")
        self._roi_sidebar_y1 = QtWidgets.QLineEdit()
        self._roi_sidebar_y1.setPlaceholderText("Y1")
        self._roi_sidebar_x2 = QtWidgets.QLineEdit()
        self._roi_sidebar_x2.setPlaceholderText("X2")
        self._roi_sidebar_y2 = QtWidgets.QLineEdit()
        self._roi_sidebar_y2.setPlaceholderText("Y2")
        
        self._btn_capture_sidebar_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_sidebar_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_sidebar_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_sidebar_roi = QtWidgets.QPushButton("Salvar ROI")
        
        sidebar_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        sidebar_capture_row.addWidget(self._roi_sidebar_x1)
        sidebar_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        sidebar_capture_row.addWidget(self._roi_sidebar_y1)
        sidebar_capture_row.addWidget(self._btn_capture_sidebar_p1)
        sidebar_capture_row.addSpacing(10)
        sidebar_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        sidebar_capture_row.addWidget(self._roi_sidebar_x2)
        sidebar_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        sidebar_capture_row.addWidget(self._roi_sidebar_y2)
        sidebar_capture_row.addWidget(self._btn_capture_sidebar_p2)
        sidebar_capture_row.addSpacing(10)
        sidebar_capture_row.addWidget(self._btn_calc_sidebar_roi)
        sidebar_capture_row.addWidget(self._btn_save_sidebar_roi)
        self._btn_test_sidebar_ocr = QtWidgets.QPushButton("Testar OCR Sidebar")
        sidebar_capture_row.addWidget(self._btn_test_sidebar_ocr)
        form.addRow("Captura ROI Menu:", sidebar_capture_row)

        self._grid_seam_edit = QtWidgets.QLineEdit()
        self._grid_pad_edit = QtWidgets.QLineEdit()
        self._grid_split_edit = QtWidgets.QLineEdit()
        self._grid_midx_edit = QtWidgets.QLineEdit()
        self._grid_midy_edit = QtWidgets.QLineEdit()
        self._btn_grid_params_save = QtWidgets.QPushButton("Salvar parâmetros grid")

        for ed in (
            self._roi_edit,
            self._grid_roi_edit,
            self._timer_roi_edit,
            self._grid_midx_edit,
            self._grid_midy_edit,
            self._roi_x1,
            self._roi_y1,
            self._roi_x2,
            self._roi_y2,
            self._roi_timer_x1,
            self._roi_timer_y1,
            self._roi_timer_x2,
            self._roi_timer_y2,
            self._roi_asset_x1,
            self._roi_asset_y1,
            self._roi_asset_x2,
            self._roi_asset_y2,
            self._roi_sidebar_x1,
            self._roi_sidebar_y1,
            self._roi_sidebar_x2,
            self._roi_sidebar_y2,
            self._roi_expiry_menu_x1,
            self._roi_expiry_menu_y1,
            self._roi_expiry_menu_x2,
            self._roi_expiry_menu_y2,
        ):
            ed.installEventFilter(self)
        for ed in (self._expiry_menu_roi_edit,):
            ed.installEventFilter(self)

        row_params = QtWidgets.QHBoxLayout()
        row_params.addWidget(QtWidgets.QLabel("seam_px"))
        row_params.addWidget(self._grid_seam_edit)
        row_params.addWidget(QtWidgets.QLabel("padding_px"))
        row_params.addWidget(self._grid_pad_edit)
        row_params.addWidget(QtWidgets.QLabel("split"))
        row_params.addWidget(self._grid_split_edit)
        row_params.addWidget(QtWidgets.QLabel("mid_x"))
        row_params.addWidget(self._grid_midx_edit)
        row_params.addWidget(QtWidgets.QLabel("mid_y"))
        row_params.addWidget(self._grid_midy_edit)
        row_params.addWidget(self._btn_grid_params_save)
        form.addRow("", row_params)

        self._grid_base_fields: dict[str, QtWidgets.QLineEdit] = {}
        for key in [
            "grid_base_invest_click",
            "grid_base_expiry_click",
            "grid_base_expiry_option_click",
            "grid_base_call_click",
            "grid_base_put_click",
        ]:
            ed = QtWidgets.QLineEdit()
            form.addRow(key, ed)
            self._grid_base_fields[key] = ed
            ed.installEventFilter(self)

        self._grid_cells_preview = QtWidgets.QPlainTextEdit()
        self._grid_cells_preview.setReadOnly(True)
        self._grid_cells_preview.setMinimumHeight(110)
        form.addRow("ROIs das 4 telas", self._grid_cells_preview)

        content_lay.addLayout(form)
        content_lay.addStretch(1)
        self._tabs.addTab(w, "Config IQ")

        self._btn_roi_save.clicked.connect(self._save_roi)
        self._btn_points_save.clicked.connect(self._save_points)
        self._btn_grid_roi_save.clicked.connect(self._save_grid_roi)
        self._btn_grid_params_save.clicked.connect(self._save_grid_params)
        self._btn_roi_calc.clicked.connect(self._calc_and_apply_roi)
        
        self._btn_capture_timer_p1.clicked.connect(self._capture_timer_roi_p1)
        self._btn_capture_timer_p2.clicked.connect(self._capture_timer_roi_p2)
        self._btn_calc_timer_roi.clicked.connect(self._calc_timer_roi)
        self._btn_save_timer_roi.clicked.connect(self._save_timer_roi)
        self._btn_test_timer_roi.clicked.connect(self._test_timer_roi)
        self._btn_capture_history_p1.clicked.connect(self._capture_history_roi_p1)
        self._btn_capture_history_p2.clicked.connect(self._capture_history_roi_p2)
        self._btn_calc_history_roi.clicked.connect(self._calc_history_roi)
        self._btn_save_history_roi.clicked.connect(self._save_history_roi)
        self._btn_test_history_roi.clicked.connect(self._test_history_roi)
        self._btn_capture_expiry_menu_p1.clicked.connect(self._capture_expiry_menu_roi_p1)
        self._btn_capture_expiry_menu_p2.clicked.connect(self._capture_expiry_menu_roi_p2)
        self._btn_calc_expiry_menu_roi.clicked.connect(self._calc_expiry_menu_roi)
        self._btn_save_expiry_menu_roi.clicked.connect(self._save_expiry_menu_roi)
        self._btn_test_expiry_menu_roi.clicked.connect(self._test_expiry_menu_roi)
        self._btn_test_result_balloon_cv.clicked.connect(self._test_result_balloon_cv)
        self._btn_test_result_balloon_ocr.clicked.connect(self._test_result_balloon_ocr)

        self._btn_capture_asset_p1.clicked.connect(self._capture_asset_roi_p1)
        self._btn_capture_asset_p2.clicked.connect(self._capture_asset_roi_p2)
        self._btn_calc_asset_roi.clicked.connect(self._calc_asset_roi)
        self._btn_save_asset_roi.clicked.connect(self._save_mt5_config)
        
        self._btn_capture_sidebar_p1.clicked.connect(self._capture_sidebar_roi_p1)
        self._btn_capture_sidebar_p2.clicked.connect(self._capture_sidebar_roi_p2)
        self._btn_calc_sidebar_roi.clicked.connect(self._calc_sidebar_roi)
        self._btn_save_sidebar_roi.clicked.connect(self._save_sidebar_config)
        self._btn_test_sidebar_ocr.clicked.connect(self._test_sidebar_ocr)

    def _build_tab_mt5(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        
        header = QtWidgets.QLabel("Monitoramento de Sinais MetaTrader 5")
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #2196F3; margin-bottom: 10px;")
        lay.addWidget(header)

        form = QtWidgets.QFormLayout()
        
        self._mt5_port = QtWidgets.QSpinBox()
        self._mt5_port.setRange(1024, 65535)
        self._mt5_port.setValue(8080)
        form.addRow("Porta do Servidor Local:", self._mt5_port)
        
        self._mt5_action = QtWidgets.QComboBox()
        self._mt5_action.addItems(["Executar Direto", "Apenas Armar (Aguardar Toque)"])
        form.addRow("Ação ao receber sinal:", self._mt5_action)

        self._signal_source = QtWidgets.QComboBox()
        self._signal_source.addItems(["MetaTrader (Arquivos Locais)", "WebSockets (Painel/Nuvem)"])
        form.addRow("Origem dos Sinais:", self._signal_source)

        self._mt5_bridge_path = QtWidgets.QLineEdit()
        self._mt5_bridge_path.setPlaceholderText("Cole aqui o caminho da 'Pasta de Dados' do MT4")
        form.addRow("Pasta do MetaTrader:", self._mt5_bridge_path)

        self._tesseract_path = QtWidgets.QLineEdit()
        self._tesseract_path.setPlaceholderText(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        form.addRow("Caminho Tesseract:", self._tesseract_path)

        self._mt5_ignore_pings = QtWidgets.QCheckBox("Ignorar Pings (Melhora Performance)")
        form.addRow("", self._mt5_ignore_pings)

        self._signal_max_age = QtWidgets.QSpinBox()
        self._signal_max_age.setRange(1, 300)
        self._signal_max_age.setValue(20)
        form.addRow("Atraso máx do sinal (s):", self._signal_max_age)

        self._asset_avoid_otc = QtWidgets.QCheckBox("Evitar OTC (Detectar via OCR)")
        self._asset_avoid_otc.setToolTip("Se o sinal não for OTC e o robô abrir um OTC por engano, ele tentará corrigir.")
        form.addRow("", self._asset_avoid_otc)

        self._asset_input_click_edit = QtWidgets.QLineEdit()
        self._asset_input_click_edit.setPlaceholderText("x,y (ex: 216,517)")
        form.addRow("Clique Foco Busca:", self._asset_input_click_edit)
        
        lay.addLayout(form)

        row_btns = QtWidgets.QHBoxLayout()
        self._btn_mt5_start = QtWidgets.QPushButton("Ligar Monitoramento Sinais")
        self._btn_mt5_start_dry = QtWidgets.QPushButton("Ligar Sinais (Dry-run)")
        self._btn_mt5_stop = QtWidgets.QPushButton("Parar")
        self._btn_mt5_save = QtWidgets.QPushButton("Salvar Config Sinais/OCR")
        
        self._btn_mt5_start.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 8px;")
        self._btn_mt5_start_dry.setStyleSheet("background-color: #64B5F6; color: white; font-weight: bold; padding: 8px;")
        self._btn_mt5_stop.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 8px;")
        self._btn_mt5_save.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 8px;")
        
        row_btns.addWidget(self._btn_mt5_start)
        row_btns.addWidget(self._btn_mt5_start_dry)
        row_btns.addWidget(self._btn_mt5_stop)
        row_btns.addWidget(self._btn_mt5_save)
        lay.addLayout(row_btns)

        self._mt5_status_label = QtWidgets.QLabel("Status: Desconectado")
        self._mt5_status_label.setStyleSheet("font-weight: bold; color: #f44336; margin-top: 5px;")
        lay.addWidget(self._mt5_status_label)

        self._mt5_info_label = QtWidgets.QLabel("")
        self._mt5_info_label.setStyleSheet("color: #666; font-style: italic; margin-top: 10px;")
        self._mt5_info_label.setWordWrap(True)
        lay.addWidget(self._mt5_info_label)
        
        # Inicializa o texto informativo baseado na seleção atual
        self._update_how_it_works_text()

        lay.addStretch(1)
        self._tabs.addTab(w, "Copy Trader Sinais")
        
        self._btn_mt5_start.clicked.connect(lambda: self._start_mt5_monitor(dry_run=False))
        self._btn_mt5_start_dry.clicked.connect(lambda: self._start_mt5_monitor(dry_run=True))
        self._btn_mt5_stop.clicked.connect(self._stop_robot)
        self._btn_mt5_save.clicked.connect(self._save_mt5_config)
        self._signal_source.currentIndexChanged.connect(self._on_signal_source_changed)

    def _update_how_it_works_text(self) -> None:
        """Atualiza o texto explicativo baseado no modo selecionado (Local vs WebSocket)."""
        is_pusher = (self._signal_source.currentIndex() == 1)
        if is_pusher:
            text = (
                "Como funciona (Modo Nuvem/WebSocket):\n"
                "1. O robô conecta-se ao servidor de sinais via WebSockets (Pusher).\n"
                "2. Ao receber um sinal da nuvem, ele valida sua licença e executa no IQ Option.\n"
                "3. Este modo ignora arquivos locais e garante execução em tempo real."
            )
        else:
            text = (
                "Como funciona (Modo Local/MetaTrader):\n"
                "1. O robô monitora arquivos .signal na pasta do MetaTrader configurada acima.\n"
                "2. Ao detectar um novo arquivo, ele lê os dados e troca o ativo no IQ Option.\n"
                "3. O robô executa a operação direto ou aguarda o toque visual (Armar)."
            )
        self._mt5_info_label.setText(text)

    def _on_signal_source_changed(self, index: int) -> None:
        """Mostra/esconde campos baseados na origem do sinal."""
        is_pusher = (index == 1)
        self._mt5_bridge_path.setEnabled(not is_pusher)
        self._mt5_port.setEnabled(not is_pusher)
        self._update_how_it_works_text()

    def _capture_timer_roi_p1(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_timer_x1.setText(str(int(rx)))
                self._roi_timer_y1.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Cronômetro: {int(rx)},{int(ry)}")
            else:
                self._roi_timer_x1.setText(str(int(x)))
                self._roi_timer_y1.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Cronômetro (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 1 timer: %s", e)

    def _capture_timer_roi_p2(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_timer_x2.setText(str(int(rx)))
                self._roi_timer_y2.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Cronômetro: {int(rx)},{int(ry)}")
            else:
                self._roi_timer_x2.setText(str(int(x)))
                self._roi_timer_y2.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Cronômetro (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 2 timer: %s", e)

    def _calc_timer_roi(self) -> None:
        try:
            x1 = int(self._roi_timer_x1.text().strip())
            y1 = int(self._roi_timer_y1.text().strip())
            x2 = int(self._roi_timer_x2.text().strip())
            y2 = int(self._roi_timer_y2.text().strip())
            
            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)
            
            roi_str = f"{rx},{ry},{w},{h}"
            self._timer_roi_edit.setText(roi_str)
            self._append_ui_log(f"[ui] ROI Cronômetro calculado: {roi_str}")
        except Exception:
            self._append_ui_log("[ui] Erro ao calcular ROI Cronômetro")

    def _save_timer_roi(self) -> None:
        try:
            roi_str = self._timer_roi_edit.text().strip()
            if not roi_str:
                return
            
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) == 4:
                self._editor.save_gui_kv({"timer_roi": roi})
                self._append_ui_log(f"[ui] ROI Cronômetro salvo: {roi_str}")
            else:
                self._append_ui_log("[ui] Formato de ROI inválido (x,y,w,h)")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao salvar ROI Cronômetro: {e}")

    def _refresh_timer_roi(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            roi = cfg.gui.timer_roi
            if roi:
                # O timer_roi pode vir como um objeto Rect ou lista
                if hasattr(roi, 'left'):
                    self._timer_roi_edit.setText(f"{roi.left},{roi.top},{roi.width},{roi.height}")
                elif isinstance(roi, list) and len(roi) == 4:
                    self._timer_roi_edit.setText(",".join(map(str, roi)))
        except Exception as e:
            logger.error("Erro ao atualizar Timer ROI na UI: %s", e)

    def _capture_history_roi_p1(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_history_x1.setText(str(int(rx)))
                self._roi_history_y1.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Histórico: {int(rx)},{int(ry)}")
            else:
                self._roi_history_x1.setText(str(int(x)))
                self._roi_history_y1.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Histórico (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 1 histórico: %s", e)

    def _capture_history_roi_p2(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_history_x2.setText(str(int(rx)))
                self._roi_history_y2.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Histórico: {int(rx)},{int(ry)}")
            else:
                self._roi_history_x2.setText(str(int(x)))
                self._roi_history_y2.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Histórico (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 2 histórico: %s", e)

    def _calc_history_roi(self) -> None:
        try:
            x1 = int(self._roi_history_x1.text().strip())
            y1 = int(self._roi_history_y1.text().strip())
            x2 = int(self._roi_history_x2.text().strip())
            y2 = int(self._roi_history_y2.text().strip())

            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)

            roi_str = f"{rx},{ry},{w},{h}"
            self._history_roi_edit.setText(roi_str)
            self._append_ui_log(f"[ui] ROI Histórico calculado: {roi_str}")
        except Exception:
            self._append_ui_log("[ui] Erro ao calcular ROI Histórico")

    def _save_history_roi(self) -> None:
        try:
            roi_str = self._history_roi_edit.text().strip()
            if not roi_str:
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) == 4:
                self._editor.save_gui_kv({"trading_history_roi": roi})
                self._append_ui_log(f"[ui] ROI Histórico salvo: {roi_str}")
            else:
                self._append_ui_log("[ui] Formato de ROI inválido (x,y,w,h)")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao salvar ROI Histórico: {e}")

    def _refresh_history_roi(self) -> None:
        try:
            from .config import load_config

            cfg = load_config(self._config_path)
            roi = getattr(cfg.gui, "trading_history_roi", None)
            if roi:
                if hasattr(roi, "left"):
                    self._history_roi_edit.setText(f"{roi.left},{roi.top},{roi.width},{roi.height}")
                elif isinstance(roi, list) and len(roi) == 4:
                    self._history_roi_edit.setText(",".join(map(str, roi)))
        except Exception as e:
            logger.error("Erro ao atualizar History ROI na UI: %s", e)

    def _test_history_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências: {e}")
            return
        try:
            import os
            import time

            self._save_history_roi()
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)

            if cfg.gui.trading_history_click is None:
                self._append_ui_log("[ui] Erro: trading_history_click não configurado")
                return
            if getattr(cfg.gui, "trading_history_roi", None) is None:
                self._append_ui_log("[ui] Erro: trading_history_roi não configurado")
                return

            tag = str(int(time.time()))
            res = bot._detect_last_trade_from_history_roi(cfg.gui, debug_tag=tag)
            if not res:
                self._append_ui_log("[ui] Histórico: não foi possível ler o último trade (ROI)")
            else:
                self._append_ui_log(
                    f"[ui] Histórico (ROI): result={res.get('result')} profit={res.get('profit')} profit_text={str(res.get('profit_text') or '').strip()} text={str(res.get('text') or '').strip()}"
                )

            try:
                dbg_dir = os.path.join(os.getcwd(), "debug_images")
                for fn in (
                    f"history_roi_{tag}.png",
                    f"history_row_{tag}.png",
                    f"history_profit_{tag}.png",
                    f"history_mask_g_{tag}.png",
                    f"history_mask_r_{tag}.png",
                    f"history_thr_{tag}.png",
                ):
                    p = os.path.join(dbg_dir, fn)
                    if os.path.exists(p):
                        self._append_ui_log(f"[ui] Debug histórico: {fn}")
                        try:
                            os.startfile(p)
                        except Exception:
                            pass
            except Exception:
                pass
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do histórico: {e}")

    def _capture_expiry_menu_roi_p1(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_expiry_menu_x1.setText(str(int(rx)))
                self._roi_expiry_menu_y1.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Menu Expiração: {int(rx)},{int(ry)}")
            else:
                self._roi_expiry_menu_x1.setText(str(int(x)))
                self._roi_expiry_menu_y1.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Menu Expiração (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 1 expiração: %s", e)

    def _capture_expiry_menu_roi_p2(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_expiry_menu_x2.setText(str(int(rx)))
                self._roi_expiry_menu_y2.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Menu Expiração: {int(rx)},{int(ry)}")
            else:
                self._roi_expiry_menu_x2.setText(str(int(x)))
                self._roi_expiry_menu_y2.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Menu Expiração (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 2 expiração: %s", e)

    def _calc_expiry_menu_roi(self) -> None:
        try:
            x1 = int(self._roi_expiry_menu_x1.text().strip())
            y1 = int(self._roi_expiry_menu_y1.text().strip())
            x2 = int(self._roi_expiry_menu_x2.text().strip())
            y2 = int(self._roi_expiry_menu_y2.text().strip())

            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)

            roi_str = f"{rx},{ry},{w},{h}"
            self._expiry_menu_roi_edit.setText(roi_str)
            self._append_ui_log(f"[ui] ROI Menu Expiração calculado: {roi_str}")
        except Exception:
            self._append_ui_log("[ui] Erro ao calcular ROI Menu Expiração")

    def _save_expiry_menu_roi(self) -> None:
        try:
            roi_str = self._expiry_menu_roi_edit.text().strip()
            if not roi_str:
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) == 4:
                self._editor.save_gui_kv({"expiry_menu_roi": roi})
                self._append_ui_log(f"[ui] ROI Menu Expiração salvo: {roi_str}")
            else:
                self._append_ui_log("[ui] Formato de ROI inválido (x,y,w,h)")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao salvar ROI Menu Expiração: {e}")

    def _refresh_expiry_menu_roi(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            roi = getattr(cfg.gui, "expiry_menu_roi", None)
            if roi:
                if hasattr(roi, "left"):
                    self._expiry_menu_roi_edit.setText(f"{roi.left},{roi.top},{roi.width},{roi.height}")
                elif isinstance(roi, list) and len(roi) == 4:
                    self._expiry_menu_roi_edit.setText(",".join(map(str, roi)))
        except Exception as e:
            logger.error("Erro ao atualizar Expiry Menu ROI na UI: %s", e)

    def _test_expiry_menu_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências: {e}")
            return
        try:
            import os
            import time
            from .win_input import activate_window, left_click, send_escape

            self._save_expiry_menu_roi()
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)

            roi_str = self._expiry_menu_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: ROI do menu de expiração vazio")
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI do menu de expiração inválido")
                return

            if cfg.gui.expiry_click is None:
                self._append_ui_log("[ui] Erro: expiry_click não configurado")
                return

            self._append_ui_log(f"[ui] Teste: abrindo menu de expiração e buscando '{cfg.gui.expiry_label}' por OCR...")
            activate_window("iq option")
            time.sleep(0.2)
            left_click(int(cfg.gui.expiry_click.x), int(cfg.gui.expiry_click.y))
            time.sleep(0.85)

            filename = f"test_expiry_menu_{int(time.time())}.png"
            img_path = bot._save_roi_debug_image(cfg.gui, roi, filename)
            if img_path:
                self._append_ui_log(f"[ui] Debug ROI expiração salvo: {filename}")
                try:
                    os.startfile(img_path)
                except Exception:
                    pass

            pt = bot._find_expiry_option_point(cfg.gui)
            if pt is None:
                self._append_ui_log("[ui] OCR Expiração: não encontrou a opção alvo no ROI.")
                try:
                    send_escape()
                except Exception:
                    pass
                return

            self._append_ui_log(f"[ui] OCR Expiração: encontrado em x={pt.x} y={pt.y}. Clicando...")
            left_click(int(pt.x), int(pt.y))
            time.sleep(0.2)
            try:
                send_escape()
            except Exception:
                pass
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do menu de expiração: {e}")

    def _test_timer_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            import os
            import time
            
            self._save_timer_roi() # Garante que salvou antes de testar
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            
            roi_str = self._timer_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: ROI do cronômetro vazio")
                return
                
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI do cronômetro inválido")
                return
            
            self._append_ui_log(f"[ui] Capturando área do cronômetro ({roi_str})...")
            filename = f"test_timer_{int(time.time())}.png"
            img_path = bot._save_roi_debug_image(cfg.gui, roi, filename)
            
            if img_path:
                self._append_ui_log(f"[ui] SUCESSO: Imagem salva em {filename}. Abrindo...")
                try:
                    os.startfile(img_path)
                except Exception:
                    pass
                
                # Tenta ler o texto também para dar um feedback imediato
                txt = bot._read_timer_text()
                if txt:
                    self._append_ui_log(f"[ui] OCR: O robô conseguiu ler: '{txt}'")
                else:
                    self._append_ui_log("[ui] OCR: O robô NÃO conseguiu ler texto nesta área.")
            else:
                self._append_ui_log("[ui] FALHA: Não foi possível capturar a imagem.")
                
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste de timer: {e}")

    def _beep_result_outcome(self, result: str) -> None:
        try:
            if not bool(self._sound_enabled):
                return
        except Exception:
            return
        r = str(result or "").strip().lower()
        if r not in ("win", "loss"):
            return
        n = 2 if r == "win" else 3
        freq = 1300 if r == "win" else 900
        if winsound is not None:
            try:
                for _ in range(int(n)):
                    winsound.Beep(int(freq), 220)  # type: ignore[attr-defined]
                    time.sleep(0.12)
                return
            except Exception:
                pass
        try:
            for _ in range(int(n)):
                QtWidgets.QApplication.beep()
                time.sleep(0.12)
        except Exception:
            pass

    def _test_result_balloon_ocr(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências: {e}")
            return
        try:
            import os
            import time
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            tag = str(int(time.time()))
            res = bot._detect_result_balloon_ocr_only(cfg.gui, debug_tag=tag)
            try:
                dbg_dir = os.path.join(os.getcwd(), "debug_images")
                for fn in (
                    f"balloon_roi_{tag}.png",
                    f"balloon_candidate_{tag}.png",
                    f"balloon_candidate_thr_{tag}.png",
                ):
                    p = os.path.join(dbg_dir, fn)
                    if os.path.exists(p):
                        self._append_ui_log(f"[ui] Debug balão: {fn}")
                        try:
                            os.startfile(p)
                        except Exception:
                            pass
            except Exception:
                pass
            if res:
                self._append_ui_log(f"[ui] Balão RESULTADO (OCR): {res.upper()}")
                self._beep_result_outcome(res)
            else:
                self._append_ui_log("[ui] Balão RESULTADO (OCR): não detectado")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do balão: {e}")

    def _test_result_balloon_cv(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências: {e}")
            return
        try:
            import os
            import time
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            tag = str(int(time.time()))
            res = bot._detect_result_balloon_cv_only(cfg.gui, debug_tag=tag)
            try:
                dbg_dir = os.path.join(os.getcwd(), "debug_images")
                for fn in (
                    f"balloon_roi_{tag}.png",
                    f"balloon_mask_{tag}.png",
                    f"balloon_mask_g_{tag}.png",
                    f"balloon_mask_r_{tag}.png",
                    f"balloon_roi_box_{tag}.png",
                    f"balloon_candidate_{tag}.png",
                    f"balloon_candidate_mask_g_{tag}.png",
                    f"balloon_candidate_mask_r_{tag}.png",
                ):
                    p = os.path.join(dbg_dir, fn)
                    if os.path.exists(p):
                        self._append_ui_log(f"[ui] Debug balão: {fn}")
                        try:
                            os.startfile(p)
                        except Exception:
                            pass
            except Exception:
                pass
            if res:
                self._append_ui_log(f"[ui] Balão RESULTADO (Visão): {res.upper()}")
                self._beep_result_outcome(res)
            else:
                self._append_ui_log("[ui] Balão RESULTADO (Visão): não detectado")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do balão: {e}")

    def _capture_asset_roi_p1(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                # Converte para coordenadas relativas à janela
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_asset_x1.setText(str(int(rx)))
                self._roi_asset_y1.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Ativo: {int(rx)},{int(ry)}")
            else:
                self._roi_asset_x1.setText(str(int(x)))
                self._roi_asset_y1.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 1 ROI Ativo (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 1: %s", e)

    def _capture_asset_roi_p2(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                # Converte para coordenadas relativas à janela
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_asset_x2.setText(str(int(rx)))
                self._roi_asset_y2.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Ativo: {int(rx)},{int(ry)}")
            else:
                self._roi_asset_x2.setText(str(int(x)))
                self._roi_asset_y2.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 2 ROI Ativo (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 2: %s", e)

    def _calc_asset_roi(self) -> None:
        try:
            x1 = int(self._roi_asset_x1.text().strip())
            y1 = int(self._roi_asset_y1.text().strip())
            x2 = int(self._roi_asset_x2.text().strip())
            y2 = int(self._roi_asset_y2.text().strip())
            
            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)
            
            roi_str = f"{rx},{ry},{w},{h}"
            self._asset_name_roi_edit.setText(roi_str)
            self._append_ui_log(f"[ui] ROI Ativo calculado: {roi_str}")
        except Exception:
            self._append_ui_log("[ui] Erro ao calcular ROI: Verifique se X1,Y1,X2,Y2 são números válidos")

    def _capture_sidebar_roi_p1(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_sidebar_x1.setText(str(int(rx)))
                self._roi_sidebar_y1.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 1 Sidebar ROI: {int(rx)},{int(ry)}")
            else:
                self._roi_sidebar_x1.setText(str(int(x)))
                self._roi_sidebar_y1.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 1 Sidebar ROI (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 1 sidebar: %s", e)

    def _capture_sidebar_roi_p2(self) -> None:
        from .win_input import get_cursor_pos, find_window_rect
        try:
            x, y = get_cursor_pos()
            rect = find_window_rect("iq option")
            if rect:
                rx = x - int(rect[0])
                ry = y - int(rect[1])
                self._roi_sidebar_x2.setText(str(int(rx)))
                self._roi_sidebar_y2.setText(str(int(ry)))
                self._append_ui_log(f"[ui] Ponto 2 Sidebar ROI: {int(rx)},{int(ry)}")
            else:
                self._roi_sidebar_x2.setText(str(int(x)))
                self._roi_sidebar_y2.setText(str(int(y)))
                self._append_ui_log(f"[ui] Ponto 2 Sidebar ROI (Absoluto): {int(x)},{int(y)}")
        except Exception as e:
            logger.error("Erro ao capturar ponto 2 sidebar: %s", e)

    def _calc_sidebar_roi(self) -> None:
        try:
            x1 = int(self._roi_sidebar_x1.text().strip())
            y1 = int(self._roi_sidebar_y1.text().strip())
            x2 = int(self._roi_sidebar_x2.text().strip())
            y2 = int(self._roi_sidebar_y2.text().strip())
            
            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)
            
            roi_str = f"{rx},{ry},{w},{h}"
            self._asset_sidebar_roi_edit.setText(roi_str)
            self._append_ui_log(f"[ui] Sidebar ROI calculado: {roi_str}")
        except Exception:
            self._append_ui_log("[ui] Erro ao calcular Sidebar ROI")

    def _save_sidebar_config(self) -> None:
        try:
            roi_str = self._asset_sidebar_roi_edit.text().strip()
            if not roi_str:
                return
            
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) == 4:
                self._editor.save_gui_kv({"asset_sidebar_roi": roi})
                self._append_ui_log(f"[ui] Sidebar ROI salvo: {roi_str}")
            else:
                self._append_ui_log("[ui] Formato de ROI inválido (x,y,w,h)")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao salvar Sidebar ROI: {e}")

    def _refresh_sidebar_roi(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            roi = cfg.gui.asset_sidebar_roi
            if roi and len(roi) == 4:
                self._asset_sidebar_roi_edit.setText(",".join(map(str, roi)))
        except Exception as e:
            logger.error("Erro ao atualizar sidebar ROI na UI: %s", e)

    def _test_sidebar_ocr(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            from .win_input import left_click, move_mouse
            import time
            import os
            
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            
            self._append_ui_log("[ui] Iniciando teste completo de navegação...")
            
            # 1. Clica no botão de busca (lupa)
            search_pt = cfg.gui.asset_search_click
            if search_pt:
                self._append_ui_log(f"[ui] Abrindo lista de ativos (clique em {search_pt.x}, {search_pt.y})...")
                left_click(search_pt.x, search_pt.y)
                time.sleep(1.5) # Aguarda menu abrir
            else:
                self._append_ui_log("[ui] Erro: asset_search_click não configurado")
                return

            # 2. Tenta encontrar 'Watchlist' via OCR
            self._append_ui_log("[ui] Procurando 'Watchlist' ou 'Digital' via OCR...")
            pt = bot._find_watchlist_menu_point(cfg.gui)
            
            if pt:
                self._append_ui_log(f"[ui] Menu encontrado em {pt.x}, {pt.y}. Clicando...")
                left_click(pt.x, pt.y)
                time.sleep(1.0) # Aguarda clique processar
                
                # 3. Tira print do ROI para validação
                roi = cfg.gui.asset_sidebar_roi
                if roi and len(roi) == 4:
                    filename = f"test_sidebar_{int(time.time())}.png"
                    img_path = bot._save_roi_debug_image(cfg.gui, roi, filename)
                    if img_path:
                        self._append_ui_log(f"[ui] SUCESSO: Imagem de validação salva em: {filename}")
                        # Abre a imagem automaticamente para o usuário validar
                        try:
                            os.startfile(img_path)
                        except Exception:
                            pass
                    else:
                        self._append_ui_log("[ui] SUCESSO: Mas falhou ao salvar imagem de debug")
                
                self._append_ui_log(f"[ui] OCR SUCESSO: Menu localizado e clicado.")
            else:
                self._append_ui_log("[ui] OCR FALHA: Não encontrou o menu na área do ROI após abrir a busca.")
                
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste de OCR: {e}")
            logger.exception("Erro no _test_sidebar_ocr")

    def _save_mt5_config(self) -> None:
        try:
            mt5_path = self._mt5_bridge_path.text().strip()
            tess_path = self._tesseract_path.text().strip()
            ignore_pings = self._mt5_ignore_pings.isChecked()
            max_age = int(self._signal_max_age.value())
            avoid_otc = self._asset_avoid_otc.isChecked()
            roi_str = self._asset_name_roi_edit.text().strip()
            input_pt_str = self._asset_input_click_edit.text().strip()
            
            # Pusher Config
            pusher_enabled = (self._signal_source.currentIndex() == 1)

            gui_kv = {
                "mt5_bridge_path": mt5_path,
                "tesseract_cmd": tess_path,
                "ignore_pings": ignore_pings,
                "signal_max_age_seconds": int(max_age),
                "asset_avoid_otc": avoid_otc
            }
            
            pusher_kv = {
                "enabled": pusher_enabled
            }

            if roi_str:
                try:
                    roi = [int(x.strip()) for x in roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["asset_name_roi"] = roi
                except Exception:
                    pass

            if input_pt_str:
                try:
                    pt = [int(x.strip()) for x in input_pt_str.split(",")]
                    if len(pt) == 2:
                        gui_kv["asset_input_click"] = pt
                except Exception:
                    pass

            self._editor.save_gui_kv(gui_kv)
            self._editor.save_pusher_kv(pusher_kv)
            self._append_ui_log("[ui] configurações de MetaTrader, Tesseract e Pusher salvas")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao salvar configurações: {e}")

    def _refresh_mt5_config(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            self._mt5_bridge_path.setText(cfg.gui.mt5_bridge_path or "")
            self._tesseract_path.setText(cfg.gui.tesseract_cmd or "")
            self._mt5_ignore_pings.setChecked(cfg.gui.ignore_pings)
            try:
                self._signal_max_age.setValue(int(getattr(cfg.gui, "signal_max_age_seconds", 20.0) or 20.0))
            except Exception:
                self._signal_max_age.setValue(20)
            self._asset_avoid_otc.setChecked(cfg.gui.asset_avoid_otc)
            
            if cfg.gui.asset_name_roi:
                self._asset_name_roi_edit.setText(",".join(map(str, cfg.gui.asset_name_roi)))
            
            if cfg.gui.asset_input_click:
                self._asset_input_click_edit.setText(f"{cfg.gui.asset_input_click.x},{cfg.gui.asset_input_click.y}")
            
            # Pusher
            self._signal_source.setCurrentIndex(1) # Força WebSockets por padrão na UI
            self._on_signal_source_changed(1)

        except Exception as e:
            logger.error("Erro ao atualizar MT5 config na UI: %s", e)

    def _build_tab_logs(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self._logs_tabs = QtWidgets.QTabWidget()
        lay.addWidget(self._logs_tabs)

        self._log_prices = QtWidgets.QPlainTextEdit()
        self._log_prices.setReadOnly(True)
        self._logs_tabs.addTab(self._log_prices, "Preços (ping)")

        self._log_events = QtWidgets.QPlainTextEdit()
        self._log_events.setReadOnly(True)
        self._logs_tabs.addTab(self._log_events, "Eventos")

        self._tabs.addTab(w, "Logs")
    def _build_tab_tests(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        form = QtWidgets.QFormLayout()
        self._test_symbol = QtWidgets.QLineEdit()
        self._test_symbol.setPlaceholderText("Ex.: USD/CAD ou USDCAD")
        self._test_panel_price = QtWidgets.QLineEdit()
        self._test_panel_price.setPlaceholderText("Preço do painel (opcional)")
        self._test_direction = QtWidgets.QComboBox()
        self._test_direction.addItems(["auto", "call", "put"])
        self._test_step_delay = QtWidgets.QDoubleSpinBox()
        self._test_step_delay.setRange(0.0, 5.0)
        self._test_step_delay.setDecimals(3)
        self._test_step_delay.setSingleStep(0.050)
        self._test_step_delay.setSuffix(" s")
        self._test_stage_delay = QtWidgets.QDoubleSpinBox()
        self._test_stage_delay.setRange(0.0, 5.0)
        self._test_stage_delay.setDecimals(3)
        self._test_stage_delay.setSingleStep(0.050)
        self._test_stage_delay.setSuffix(" s")
        self._test_touch_timeout = QtWidgets.QDoubleSpinBox()
        self._test_touch_timeout.setRange(5.0, 600.0)
        self._test_touch_timeout.setDecimals(1)
        self._test_touch_timeout.setSingleStep(5.0)
        self._test_touch_timeout.setSuffix(" s")
        self._test_touch_log_interval = QtWidgets.QDoubleSpinBox()
        self._test_touch_log_interval.setRange(0.2, 10.0)
        self._test_touch_log_interval.setDecimals(1)
        self._test_touch_log_interval.setSingleStep(0.2)
        self._test_touch_log_interval.setSuffix(" s")
        self._test_touch_log_interval.setValue(1.0)
        self._test_use_levels = QtWidgets.QCheckBox("Usar níveis (api.levels)")
        self._test_price_tolerance = QtWidgets.QDoubleSpinBox()
        self._test_price_tolerance.setRange(0.0, 5.0)
        self._test_price_tolerance.setDecimals(6)
        self._test_price_tolerance.setSingleStep(0.00005)
        self._test_price_tolerance.setValue(0.0)
        self._test_price_tolerance_auto = True
        self._test_poll_interval = QtWidgets.QDoubleSpinBox()
        self._test_poll_interval.setRange(0.0, 10.0)
        self._test_poll_interval.setDecimals(2)
        self._test_poll_interval.setSingleStep(0.05)
        self._test_poll_interval.setSuffix(" s")
        self._test_poll_interval.setValue(0.0)
        self._test_price_timeout = QtWidgets.QDoubleSpinBox()
        self._test_price_timeout.setRange(0.0, 3600.0)
        self._test_price_timeout.setDecimals(0)
        self._test_price_timeout.setSingleStep(10.0)
        self._test_price_timeout.setSuffix(" s")
        self._test_price_timeout.setValue(0.0)
        self._test_auto_adjust = QtWidgets.QCheckBox("Auto-adjust")
        self._test_debug = QtWidgets.QCheckBox("Debug")
        self._test_dry_run = QtWidgets.QCheckBox("Dry-run")
        form.addRow("Símbolo", self._test_symbol)
        form.addRow("Preço painel", self._test_panel_price)
        form.addRow("Direção", self._test_direction)
        form.addRow("Step delay", self._test_step_delay)
        form.addRow("Stage delay", self._test_stage_delay)
        form.addRow("Touch timeout", self._test_touch_timeout)
        form.addRow("Touch log", self._test_touch_log_interval)
        form.addRow("Armar por níveis", self._test_use_levels)
        form.addRow("Tolerância preço", self._test_price_tolerance)
        form.addRow("Poll preço", self._test_poll_interval)
        form.addRow("Timeout preço", self._test_price_timeout)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._test_auto_adjust)
        row.addWidget(self._test_debug)
        row.addWidget(self._test_dry_run)
        row.addStretch(1)
        form.addRow("Opções", row)
        lay.addLayout(form)
        self._btn_test_run = QtWidgets.QPushButton("Executar teste (arm-vision)")
        lay.addWidget(self._btn_test_run)

        vis_row = QtWidgets.QHBoxLayout()
        self._btn_vision_snap = QtWidgets.QPushButton("Ver ROI (snapshot)")
        self._chk_vision_overlay = QtWidgets.QCheckBox("Mostrar linhas (suporte/resistência/preço)")
        self._chk_vision_live = QtWidgets.QCheckBox("Tempo real")
        self._vision_fps = QtWidgets.QDoubleSpinBox()
        self._vision_fps.setRange(0.5, 10.0)
        self._vision_fps.setDecimals(1)
        self._vision_fps.setSingleStep(0.5)
        self._vision_fps.setSuffix(" FPS")
        self._vision_fps.setValue(2.0)
        vis_row.addWidget(self._btn_vision_snap)
        vis_row.addWidget(self._chk_vision_overlay)
        vis_row.addWidget(self._chk_vision_live)
        vis_row.addWidget(self._vision_fps)
        vis_row.addStretch(1)
        lay.addLayout(vis_row)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self._vision_img = QtWidgets.QLabel("Sem imagem")
        self._vision_img.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._vision_img.setMinimumHeight(260)
        self._vision_img.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self._vision_img.installEventFilter(self)
        split.addWidget(self._vision_img)
        self._test_log = QtWidgets.QPlainTextEdit()
        self._test_log.setReadOnly(True)
        self._test_log.setMaximumBlockCount(5000)
        split.addWidget(self._test_log)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)

        lay.addStretch(1)
        self._tabs.addTab(w, "Testes")
        try:
            self._test_step_delay.setValue(float(self._api_asset_step_delay.value()))
            self._test_stage_delay.setValue(float(self._api_asset_after_open_delay.value()))
            self._test_touch_timeout.setValue(120.0)
        except Exception:
            pass
        self._btn_test_run.clicked.connect(self._run_asset_open_test)
        self._btn_vision_snap.clicked.connect(self._render_vision_snapshot)
        self._chk_vision_live.stateChanged.connect(self._on_vision_live_toggle)
        self._vision_fps.valueChanged.connect(self._on_vision_live_rate_change)
        self._test_symbol.textChanged.connect(self._on_test_symbol_change)
        self._test_price_tolerance.valueChanged.connect(self._on_test_price_tolerance_change)
        self._test_use_levels.stateChanged.connect(self._on_test_use_levels_toggle)
        self._vision_timer = QtCore.QTimer(self)
        self._vision_timer.timeout.connect(self._tick_vision_live)
        self._vision_live_inflight = False
        self._on_test_symbol_change()
        self._on_test_use_levels_toggle()

    def _suggest_price_tolerance(self, symbol: str) -> float:
        s = str(symbol or "").strip().upper()
        if "JPY" in s:
            return 0.020000
        return 0.000150

    def _on_test_symbol_change(self) -> None:
        if not bool(getattr(self, "_test_price_tolerance_auto", True)):
            return
        try:
            sym = self._test_symbol.text()
        except Exception:
            sym = ""
        suggested = self._suggest_price_tolerance(sym)
        try:
            self._test_price_tolerance.setValue(float(suggested))
        except Exception:
            pass

    def _on_test_price_tolerance_change(self) -> None:
        try:
            if bool(self._test_price_tolerance.hasFocus()):
                self._test_price_tolerance_auto = False
        except Exception:
            pass

    def _on_test_use_levels_toggle(self) -> None:
        try:
            enabled = bool(self._test_use_levels.isChecked())
        except Exception:
            enabled = False
        if enabled:
            try:
                self._test_direction.setCurrentText("auto")
            except Exception:
                pass
            try:
                self._test_debug.setChecked(True)
            except Exception:
                pass

    def _run_asset_open_test(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._stop_robot()
        self._stop_evt.clear()
        sym = self._test_symbol.text().strip()
        direction_txt = self._test_direction.currentText().strip().lower()
        pp = self._test_panel_price.text().strip()
        if direction_txt in ("call", "put"):
            cmd = "asset-open"
        else:
            cmd = "arm-vision"
        if cmd == "asset-open" and not sym:
            self._append_ui_log("[ui] teste: símbolo vazio")
            return
        if cmd == "arm-vision" and (not bool(self._test_use_levels.isChecked())) and (not sym):
            self._append_ui_log("[ui] teste: símbolo vazio (ou marque 'Usar níveis')")
            return

        if getattr(sys, "frozen", False):
            args = [sys.executable, "__cli__", "--config", self._config_path, cmd]
        else:
            args = [sys.executable, "-m", "robo_opcoes_binarias.cli", "--config", self._config_path, cmd]

        if cmd == "asset-open":
            args += ["--symbol", sym]
            if pp:
                args += ["--panel-price", pp]
        else:
            if bool(self._test_use_levels.isChecked()):
                args += ["--from-levels"]
                if sym:
                    args += ["--iq-symbol", sym]
                args += ["--continuous"]
            elif pp:
                args += ["--symbol", sym, "--target-price", pp]
            else:
                args += ["--from-levels", "--iq-symbol", sym]
        try:
            if cmd == "asset-open":
                args += ["--step-delay", f"{float(self._test_step_delay.value()):.3f}"]
                args += ["--stage-delay", f"{float(self._test_stage_delay.value()):.3f}"]
                args += ["--touch-timeout", f"{float(self._test_touch_timeout.value()):.1f}"]
                args += ["--touch-log-interval", f"{float(self._test_touch_log_interval.value()):.1f}"]
            else:
                args += ["--asset-step-delay", f"{float(self._test_step_delay.value()):.3f}"]
                args += ["--asset-stage-delay", f"{float(self._test_stage_delay.value()):.3f}"]
                args += ["--touch-timeout", f"{float(self._test_touch_timeout.value()):.1f}"]
                args += ["--touch-log-interval", f"{float(self._test_touch_log_interval.value()):.1f}"]
        except Exception:
            pass
        if cmd == "arm-vision":
            try:
                pt = float(self._test_price_tolerance.value())
                if pt > 0.0:
                    args += ["--price-tolerance", f"{pt:.6f}"]
            except Exception:
                pass
            try:
                pi = float(self._test_poll_interval.value())
                if pi > 0.0:
                    args += ["--poll-interval", f"{pi:.2f}"]
            except Exception:
                pass
            try:
                pto = float(self._test_price_timeout.value())
                if pto > 0.0:
                    args += ["--price-timeout", f"{pto:.0f}"]
            except Exception:
                pass
        if cmd == "asset-open" and direction_txt in ("call", "put"):
            args += ["--direction", direction_txt]
        if self._test_auto_adjust.isChecked():
            args += ["--auto-adjust"]
        if self._test_debug.isChecked():
            args += ["--debug"]
        if self._test_dry_run.isChecked():
            args += ["--dry-run"]
        self._append_ui_log(f"[ui] start: {' '.join(args)}")
        try:
            self._test_log.clear()
        except Exception:
            pass
        env = os.environ.copy()
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self._proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=str(Path(self._config_path).parent),
            text=True,
            bufsize=1,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self._status.setText(f"Status: rodando ({cmd})")
        def _reader() -> None:
            out = self._proc.stdout if self._proc is not None else None
            if out is None:
                return
            for ln in out:
                if self._stop_evt.is_set():
                    break
                method = "_append_event_log"
                if self._LOG_PRICE_RE.search(str(ln)):
                    method = "_append_price_log"
                QtCore.QMetaObject.invokeMethod(
                    self,
                    method,
                    QtCore.Qt.ConnectionType.QueuedConnection,
                    QtCore.Q_ARG(str, ln),
                )
                try:
                    QtCore.QMetaObject.invokeMethod(
                        self,
                        "_append_test_log",
                        QtCore.Qt.ConnectionType.QueuedConnection,
                        QtCore.Q_ARG(str, ln),
                    )
                except Exception:
                    pass
                if self._LOG_TOUCH_RE.search(str(ln)):
                    # Só bipa se for um trade real (não bipa em pings)
                    is_ping = "PING recebido" in str(ln)
                    if not is_ping:
                        QtCore.QMetaObject.invokeMethod(self, "_beep", QtCore.Qt.ConnectionType.QueuedConnection)
            try:
                if self._proc is not None:
                    self._proc.wait(timeout=1)
            except Exception:
                pass
            QtCore.QMetaObject.invokeMethod(self, "_on_proc_exit", QtCore.Qt.ConnectionType.QueuedConnection)
        self._proc_thread = threading.Thread(target=_reader, daemon=True)
        self._proc_thread.start()

    @QtCore.Slot(str)
    def _append_test_log(self, line: str) -> None:
        try:
            if self._LOG_PRICE_RE.search(str(line)):
                return
        except Exception:
            pass
        try:
            self._test_log.appendPlainText(str(line).rstrip("\n"))
        except Exception:
            pass

    def _env_path(self) -> Path:
        return Path(self._config_path).resolve().parent / ".env"

    def _read_env_file(self) -> dict[str, str]:
        p = self._env_path()
        if not p.exists():
            return {}
        out: dict[str, str] = {}
        for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
        return out

    def _write_env_file(self, kv: dict[str, str]) -> None:
        p = self._env_path()
        existing = self._read_env_file()
        existing.update({k: v for k, v in kv.items() if v is not None})
        lines = [f"{k}={existing[k]}" for k in existing]
        txt = "\n".join(lines) + "\n"
        p.write_text(txt, encoding="utf-8")

    def _refresh_env(self) -> None:
        env = self._read_env_file()
        panel_key = env.get("ROBO_PANEL_API_KEY") or os.environ.get("ROBO_PANEL_API_KEY", "")
        try:
            self._env_panel_key.setText(str(panel_key))
        except Exception:
            pass
        try:
            raw = tomllib.loads(Path(self._config_path).read_text(encoding="utf-8"))
            api = raw.get("api") if isinstance(raw, dict) else None
            panel = (api.get("panel") if isinstance(api, dict) else None) if api is not None else None
            rid = str(panel.get("robot_id") if isinstance(panel, dict) else "") if panel is not None else ""
            self._panel_robot_id.setText(str(rid or ""))
        except Exception:
            pass

    def _inject_env_from_ui(self) -> None:
        pk = self._env_panel_key.text().strip()
        if pk:
            os.environ["ROBO_PANEL_API_KEY"] = pk

    def _save_env(self) -> None:
        self._inject_env_from_ui()
        kv: dict[str, str] = {}
        if self._env_panel_key.text().strip():
            kv["ROBO_PANEL_API_KEY"] = self._env_panel_key.text().strip()
        try:
            if kv:
                # Remove chaves antigas do .env se existirem
                existing = self._read_env_file()
                existing.pop("ROBO_PRICE_PROVIDER", None)
                existing.pop("FINNHUB_API_KEY", None)
                existing.pop("ROBO_PRICE_API_KEY", None)
                
                p = self._env_path()
                existing.update(kv)
                lines = [f"{k}={existing[k]}" for k in existing]
                txt = "\n".join(lines) + "\n"
                p.write_text(txt, encoding="utf-8")
                
            self._append_ui_log("[ui] API Key do Painel salva (.env)")
        except Exception as e:
            self._append_ui_log(f"[ui] falha ao salvar .env: {e}")

    def _save_panel_robot_id(self) -> None:
        try:
            rid = self._panel_robot_id.text().strip()
            if not rid:
                self._append_ui_log("[ui] Robot ID vazio. Informe o robot_id da licença.")
                return
            self._editor.save_api_panel_kv({"robot_id": rid})
            self._append_ui_log(f"[ui] Robot ID salvo no config.toml: {rid}")
        except Exception as e:
            self._append_ui_log(f"[ui] falha ao salvar Robot ID: {e}")

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        try:
            if event.type() == QtCore.QEvent.Type.Resize:
                if hasattr(self, "_vision_img") and obj is getattr(self, "_vision_img", None):
                    self._update_vision_pixmap()
            if event.type() == QtCore.QEvent.Type.KeyPress:
                try:
                    key = int(getattr(event, "key")())
                except Exception:
                    key = None
                if key == int(QtCore.Qt.Key.Key_Control):
                    try:
                        if obj in (getattr(self, "_roi_x1", None), getattr(self, "_roi_y1", None)):
                            self._arm_capture_target("roi_p1", None)
                        elif obj in (getattr(self, "_roi_x2", None), getattr(self, "_roi_y2", None)):
                            self._arm_capture_target("roi_p2", None)
                        elif obj in (getattr(self, "_roi_timer_x1", None), getattr(self, "_roi_timer_y1", None)):
                            self._arm_capture_target("timer_p1", None)
                        elif obj in (getattr(self, "_roi_timer_x2", None), getattr(self, "_roi_timer_y2", None)):
                            self._arm_capture_target("timer_p2", None)
                        elif obj in (getattr(self, "_roi_asset_x1", None), getattr(self, "_roi_asset_y1", None)):
                            self._arm_capture_target("asset_p1", None)
                        elif obj in (getattr(self, "_roi_asset_x2", None), getattr(self, "_roi_asset_y2", None)):
                            self._arm_capture_target("asset_p2", None)
                        elif obj in (getattr(self, "_roi_sidebar_x1", None), getattr(self, "_roi_sidebar_y1", None)):
                            self._arm_capture_target("sidebar_p1", None)
                        elif obj in (getattr(self, "_roi_sidebar_x2", None), getattr(self, "_roi_sidebar_y2", None)):
                            self._arm_capture_target("sidebar_p2", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_x1", None), getattr(self, "_roi_expiry_menu_y1", None)):
                            self._arm_capture_target("expiry_menu_p1", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_x2", None), getattr(self, "_roi_expiry_menu_y2", None)):
                            self._arm_capture_target("expiry_menu_p2", None)
                        elif obj is self._roi_edit:
                            self._arm_capture_target("roi", None)
                        elif obj is self._grid_roi_edit:
                            self._arm_capture_target("grid_roi", None)
                        elif obj is self._timer_roi_edit:
                            self._arm_capture_target("timer_roi", None)
                        elif hasattr(self, "_expiry_menu_roi_edit") and obj is self._expiry_menu_roi_edit:
                            self._arm_capture_target("expiry_menu_roi", None)
                        elif obj is self._grid_midx_edit:
                            self._arm_capture_target("grid_midx", None)
                        elif obj is self._grid_midy_edit:
                            self._arm_capture_target("grid_midy", None)
                        else:
                            for k, ed in self._pt_fields.items():
                                if obj is ed:
                                    self._arm_capture_target("pt", k)
                                    break
                            for k, ed in self._grid_base_fields.items():
                                if obj is ed:
                                    self._arm_capture_target("grid_base", k)
                                    break
                    except Exception:
                        pass
                    try:
                        self._on_ctrl_capture()
                    except Exception:
                        pass
                    return True
            if event.type() in (QtCore.QEvent.Type.FocusIn, QtCore.QEvent.Type.MouseButtonPress):
                if obj is self._roi_edit:
                    self._arm_capture_target("roi", None)
                    self._roi_stage = 0
                elif obj is self._grid_roi_edit:
                    self._arm_capture_target("grid_roi", None)
                    self._grid_roi_stage = 0
                elif obj is self._timer_roi_edit:
                    self._arm_capture_target("timer_roi", None)
                    self._timer_roi_stage = 0
                elif hasattr(self, "_expiry_menu_roi_edit") and obj is self._expiry_menu_roi_edit:
                    self._arm_capture_target("expiry_menu_roi", None)
                elif obj is self._grid_midx_edit:
                    self._arm_capture_target("grid_midx", None)
                elif obj is self._grid_midy_edit:
                    self._arm_capture_target("grid_midy", None)
                else:
                    for k, ed in self._pt_fields.items():
                        if obj is ed:
                            self._arm_capture_target("pt", k)
                            break
                    for k, ed in self._grid_base_fields.items():
                        if obj is ed:
                            self._arm_capture_target("grid_base", k)
                            break
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def _arm_capture_target(self, kind: str, key: str | None) -> None:
        self._capture_target_kind = str(kind)
        self._capture_target_key = key
        try:
            k = str(kind)
            if key:
                self._lbl_hotkeys.setText(f"Atalhos: clique no campo e pressione Ctrl (ativo: {k}.{key})")
            else:
                self._lbl_hotkeys.setText(f"Atalhos: clique no campo e pressione Ctrl (ativo: {k})")
        except Exception:
            pass

    def _init_ctrl_hook(self) -> None:
        if os.name != "nt":
            return
        self._ctrl_hook = _WinCtrlHook(self._on_ctrl_capture_request, self._on_balloon_hotkey_request)
        ok = self._ctrl_hook.install()
        if not ok:
            try:
                self._append_ui_log("[ui] Aviso: hook global do Ctrl não foi instalado. Use Ctrl com foco no campo.")
            except Exception:
                pass

    def _register_hotkey_f8(self) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            MOD_NOREPEAT = 0x4000
            VK_F8 = 0x77
            ok = bool(user32.RegisterHotKey(hwnd, int(self._f8_hotkey_id), int(MOD_NOREPEAT), int(VK_F8)))
            self._f8_hotkey_registered = ok
            if ok:
                try:
                    self._append_ui_log("[ui] Atalho global: F8 habilitado (teste do balão)")
                except Exception:
                    pass
            else:
                try:
                    self._append_ui_log("[ui] Falha ao registrar atalho global F8")
                except Exception:
                    pass
        except Exception:
            self._f8_hotkey_registered = False

    def _unregister_hotkey_f8(self) -> None:
        if os.name != "nt":
            return
        if not bool(self._f8_hotkey_registered):
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            user32.UnregisterHotKey(hwnd, int(self._f8_hotkey_id))
        except Exception:
            pass
        self._f8_hotkey_registered = False

    def _try_load_dotenv(self, dotenv_path: str = ".env") -> None:
        if self._dotenv_loaded:
            return
        self._dotenv_loaded = True

        # Tenta no diretório atual e no diretório do config.toml
        candidates = [dotenv_path]
        cfg_dir = str(Path(self._config_path).parent)
        if cfg_dir and cfg_dir != ".":
            candidates.append(str(Path(cfg_dir) / dotenv_path))
        
        path = ""
        for c in candidates:
            if os.path.exists(c):
                path = c
                break
        
        if not path:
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
                if not os.environ.get(key):
                    os.environ[key] = val

    def _teardown_ctrl_hook(self) -> None:
        if self._ctrl_hook is not None:
            self._ctrl_hook.uninstall()
        self._ctrl_hook = None

    def _on_ctrl_capture_request(self) -> None:
        try:
            QtCore.QMetaObject.invokeMethod(self, "_on_ctrl_capture", QtCore.Qt.ConnectionType.QueuedConnection)
        except Exception:
            try:
                self._on_ctrl_capture()
            except Exception:
                pass

    def _on_balloon_hotkey_request(self) -> None:
        try:
            QtCore.QMetaObject.invokeMethod(self, "_on_balloon_hotkey", QtCore.Qt.ConnectionType.QueuedConnection)
        except Exception:
            try:
                self._on_balloon_hotkey()
            except Exception:
                pass

    @QtCore.Slot()
    def _on_balloon_hotkey(self) -> None:
        now = time.monotonic()
        if now - float(self._last_balloon_test_at) < 0.6:
            return
        self._last_balloon_test_at = now
        try:
            self._test_result_balloon_cv()
        except Exception:
            pass

    @QtCore.Slot()
    def _on_ctrl_capture(self) -> None:
        now = time.monotonic()
        if now - float(self._last_ctrl_capture_at) < 0.25:
            return
        self._last_ctrl_capture_at = now

        x, y = get_cursor_pos()
        try:
            from .win_input import find_window_rect
            rect = find_window_rect("iq option")
        except Exception:
            rect = None
        if rect:
            try:
                left = int(rect[0])
                top = int(rect[1])
                x = int(x) - left
                y = int(y) - top
            except Exception:
                pass
        kind = str(self._capture_target_kind or "")
        key = self._capture_target_key

        if kind == "roi_p1":
            try:
                self._roi_x1.setText(str(int(x)))
                self._roi_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "roi_p2":
            try:
                self._roi_x2.setText(str(int(x)))
                self._roi_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "timer_p1":
            try:
                self._roi_timer_x1.setText(str(int(x)))
                self._roi_timer_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "timer_p2":
            try:
                self._roi_timer_x2.setText(str(int(x)))
                self._roi_timer_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_p1":
            try:
                self._roi_asset_x1.setText(str(int(x)))
                self._roi_asset_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_p2":
            try:
                self._roi_asset_x2.setText(str(int(x)))
                self._roi_asset_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "sidebar_p1":
            try:
                self._roi_sidebar_x1.setText(str(int(x)))
                self._roi_sidebar_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "sidebar_p2":
            try:
                self._roi_sidebar_x2.setText(str(int(x)))
                self._roi_sidebar_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "expiry_menu_p1":
            try:
                self._roi_expiry_menu_x1.setText(str(int(x)))
                self._roi_expiry_menu_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "expiry_menu_p2":
            try:
                self._roi_expiry_menu_x2.setText(str(int(x)))
                self._roi_expiry_menu_y2.setText(str(int(y)))
            except Exception:
                pass
            return

        if kind == "pt" and key in self._pt_fields:
            self._pt_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "grid_base" and key in self._grid_base_fields:
            self._grid_base_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "grid_midx":
            self._capture_grid_midx()
            return
        if kind == "grid_midy":
            self._capture_grid_midy()
            return
        if kind == "roi":
            if int(self._roi_stage) == 0:
                self._roi_tl = (int(x), int(y))
                self._append_ui_log(f"[ui] ROI sup esq = {self._roi_tl}")
                self._roi_stage = 1
                return
            self._roi_br = (int(x), int(y))
            self._append_ui_log(f"[ui] ROI inf dir = {self._roi_br}")
            self._update_roi_text_from_points()
            self._roi_stage = 0
            return
        if kind == "grid_roi":
            if int(self._grid_roi_stage) == 0:
                self._grid_roi_tl = (int(x), int(y))
                self._append_ui_log(f"[ui] grid ROI sup esq = {self._grid_roi_tl}")
                self._grid_roi_stage = 1
                return
            self._grid_roi_br = (int(x), int(y))
            self._append_ui_log(f"[ui] grid ROI inf dir = {self._grid_roi_br}")
            self._update_grid_roi_text_from_points()
            self._grid_roi_stage = 0
            return
        if kind == "timer_roi":
            if int(self._timer_roi_stage) == 0:
                self._timer_roi_tl = (int(x), int(y))
                self._append_ui_log(f"[ui] timer ROI sup esq = {self._timer_roi_tl}")
                self._timer_roi_stage = 1
                return
            self._timer_roi_br = (int(x), int(y))
            self._append_ui_log(f"[ui] timer ROI inf dir = {self._timer_roi_br}")
            self._update_timer_roi_text_from_points()
            self._timer_roi_stage = 0
            return
        if kind == "expiry_menu_roi":
            try:
                if not hasattr(self, "_expiry_menu_roi_edit"):
                    return
                if int(getattr(self, "_expiry_menu_roi_stage", 0) or 0) == 0:
                    self._expiry_menu_roi_tl = (int(x), int(y))
                    self._append_ui_log(f"[ui] expiry menu ROI sup esq = {self._expiry_menu_roi_tl}")
                    self._expiry_menu_roi_stage = 1
                    return
                self._expiry_menu_roi_br = (int(x), int(y))
                self._append_ui_log(f"[ui] expiry menu ROI inf dir = {self._expiry_menu_roi_br}")
                try:
                    x1, y1 = self._expiry_menu_roi_tl
                    x2, y2 = self._expiry_menu_roi_br
                    rx = min(int(x1), int(x2))
                    ry = min(int(y1), int(y2))
                    w = abs(int(x2) - int(x1))
                    h = abs(int(y2) - int(y1))
                    self._expiry_menu_roi_edit.setText(f"{rx},{ry},{w},{h}")
                except Exception:
                    pass
                self._expiry_menu_roi_stage = 0
            except Exception:
                pass
            return

    def _tick_cursor(self) -> None:
        try:
            x, y = get_cursor_pos()
            self._lbl_cursor.setText(f"Cursor: x={int(x)} y={int(y)}")
        except Exception:
            pass

    @QtCore.Slot(str)
    def _append_price_log(self, line: str) -> None:
        self._log_prices.appendPlainText(line.rstrip("\n"))

    @QtCore.Slot(str)
    def _append_event_log(self, line: str) -> None:
        self._log_events.appendPlainText(line.rstrip("\n"))

    @QtCore.Slot()
    def _beep(self) -> None:
        now = time.monotonic()
        if now - float(self._last_beep_at) < 0.35:
            return
        self._last_beep_at = now
        if not bool(self._sound_enabled):
            return
        if winsound is not None:
            try:
                winsound.MessageBeep()  # type: ignore[attr-defined]
            except Exception:
                pass
            try:
                winsound.Beep(1200, 180)  # type: ignore[attr-defined]
            except Exception:
                pass
            return
        QtWidgets.QApplication.beep()

    @QtCore.Slot()
    def _on_sound_toggle(self) -> None:
        try:
            self._sound_enabled = bool(self._chk_sound.isChecked())
        except Exception:
            self._sound_enabled = True

    def _append_ui_log(self, line: str) -> None:
        self._append_event_log(line)

    def _parse_roi_text(self) -> tuple[int, int, int, int] | None:
        txt = self._roi_edit.text().strip()
        if not txt or "," not in txt:
            return None
        parts = [p.strip() for p in txt.split(",")]
        if len(parts) != 4:
            return None
        try:
            x = int(float(parts[0]))
            y = int(float(parts[1]))
            w = int(float(parts[2]))
            h = int(float(parts[3]))
        except Exception:
            return None
        return (x, y, w, h)

    def _render_vision_snapshot(self) -> None:
        roi = self._parse_roi_text()
        if roi is None:
            self._append_ui_log("[ui] visão: ROI inválido")
            return
        try:
            from .config import Rect
            from .screen_capture import ScreenCapturer
        except Exception as e:
            self._append_ui_log(f"[ui] visão: dependências faltando para captura ({e})")
            return
        try:
            rect = Rect(left=int(roi[0]), top=int(roi[1]), width=int(roi[2]), height=int(roi[3]))
            cap = ScreenCapturer(rect)
            bgr = cap.grab_bgr()
        except Exception as e:
            self._append_ui_log(f"[ui] visão: falha na captura ({e})")
            return
        try:
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            self._append_ui_log(f"[ui] visão: numpy ausente ({e})")
            return
        try:
            rgb = bgr[:, :, ::-1].copy()
            h, w = rgb.shape[:2]
            qimg = QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format.Format_RGB888)
            pix = QtGui.QPixmap.fromImage(qimg)
            if bool(self._chk_vision_overlay.isChecked()):
                try:
                    from .vision import analyze_frame
                    from .config import GuiConfig
                except Exception:
                    analyze_frame = None  # type: ignore[assignment]
                if analyze_frame is not None:
                    try:
                        cfg = self._cfg.gui if hasattr(self, "_cfg") and getattr(self, "_cfg", None) else None
                    except Exception:
                        cfg = None
                    try:
                        if cfg is None:
                            from .config import load_config
                            cfg = load_config(self._config_path).gui
                    except Exception:
                        cfg = None
                    if cfg is not None:
                        try:
                            vr = analyze_frame(bgr, cfg)
                            painter = QtGui.QPainter(pix)
                            pen = QtGui.QPen(QtGui.QColor(255, 200, 0))
                            pen.setWidth(2)
                            painter.setPen(pen)
                            if vr.price_y is not None:
                                painter.drawLine(0, int(vr.price_y), w, int(vr.price_y))
                            pen = QtGui.QPen(QtGui.QColor(0, 220, 0))
                            pen.setWidth(2)
                            painter.setPen(pen)
                            if vr.support_y is not None:
                                painter.drawLine(0, int(vr.support_y), w, int(vr.support_y))
                            pen = QtGui.QPen(QtGui.QColor(220, 60, 60))
                            pen.setWidth(2)
                            painter.setPen(pen)
                            if vr.resistance_y is not None:
                                painter.drawLine(0, int(vr.resistance_y), w, int(vr.resistance_y))
                            painter.end()
                        except Exception:
                            pass
            self._vision_pixmap_src = pix
            self._update_vision_pixmap()
            self._append_ui_log("[ui] visão: snapshot atualizado")
        except Exception as e:
            self._append_ui_log(f"[ui] visão: falha ao renderizar ({e})")

    def _on_vision_live_toggle(self) -> None:
        try:
            enabled = bool(self._chk_vision_live.isChecked())
        except Exception:
            enabled = False
        if enabled:
            self._update_vision_live_timer()
            self._tick_vision_live()
        else:
            try:
                self._vision_timer.stop()
            except Exception:
                pass

    def _on_vision_live_rate_change(self) -> None:
        try:
            if bool(self._chk_vision_live.isChecked()):
                self._update_vision_live_timer()
        except Exception:
            pass

    def _update_vision_live_timer(self) -> None:
        try:
            fps = float(self._vision_fps.value())
        except Exception:
            fps = 2.0
        fps = max(0.5, min(10.0, float(fps)))
        interval_ms = int(1000.0 / float(fps))
        interval_ms = max(50, interval_ms)
        try:
            self._vision_timer.setInterval(int(interval_ms))
            self._vision_timer.start()
        except Exception:
            pass

    def _tick_vision_live(self) -> None:
        try:
            if not bool(self._chk_vision_live.isChecked()):
                return
        except Exception:
            return
        if bool(getattr(self, "_vision_live_inflight", False)):
            return
        self._vision_live_inflight = True
        try:
            self._render_vision_snapshot()
        finally:
            self._vision_live_inflight = False

    def _update_vision_pixmap(self) -> None:
        try:
            pix = getattr(self, "_vision_pixmap_src", None)
            if pix is None:
                return
            if not hasattr(self, "_vision_img"):
                return
            lbl = getattr(self, "_vision_img", None)
            if lbl is None:
                return
            sz = lbl.size()
            if sz.width() <= 10 or sz.height() <= 10:
                return
            scaled = pix.scaled(
                sz,
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
            lbl.setPixmap(scaled)
        except Exception:
            pass

    @QtCore.Slot()
    def _start_mt5_monitor(self, dry_run: bool = False) -> None:
        # Primeiro salva a configuração atual (importante para o modo Nuvem/Local)
        self._save_mt5_config()
        
        port = int(self._mt5_port.value())
        action_idx = int(self._mt5_action.currentIndex())
        action = "execute" if action_idx == 0 else "arm"
        bridge_path = str(self._mt5_bridge_path.text()).strip()
        
        args = ["mt5-monitor", "--port", str(port)]
        if dry_run:
            args.append("--dry-run")
        if bridge_path:
            args.extend(["--bridge-path", bridge_path])
        
        # Passa os delays configurados na aba Controle
        step_delay = float(self._api_asset_step_delay.value())
        after_open_delay = float(self._api_asset_after_open_delay.value())
        args.extend(["--asset-step-delay", str(step_delay)])
        args.extend(["--asset-stage-delay", str(after_open_delay)])
        
        self._append_ui_log(f"[ui] iniciando monitor MT5 na porta {port} (ação={action})")
        self._start_mode_with_args(args, dry_run=dry_run)

    def _start_mode_with_args(self, cmd_args: list[str], dry_run: bool = False) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._stop_robot()
        self._stop_evt.clear()

        self._last_mode = str(cmd_args[0] if cmd_args else "unknown")
        self._last_dry_run = bool(dry_run)

        if getattr(sys, "frozen", False):
            args = [sys.executable, "__cli__", "--config", self._config_path] + cmd_args
        else:
            args = [sys.executable, "-m", "robo_opcoes_binarias.cli", "--config", self._config_path] + cmd_args
            
        self._status.setText(f"Status: rodando {self._last_mode}")
        self._append_ui_log(f"[ui] executando: {' '.join(args)}")
        env = os.environ.copy()
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self._proc = subprocess.Popen(
            args, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT, 
            text=True, 
            bufsize=1, 
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self._proc_thread = threading.Thread(target=self._log_reader_worker, daemon=True)
        self._proc_thread.start()

    def _log_reader_worker(self) -> None:
        out = self._proc.stdout if self._proc is not None else None
        if out is None:
            return
        for ln in out:
            if self._stop_evt.is_set():
                break
            line_str = str(ln)
            method = "_append_event_log"
            if self._LOG_PRICE_RE.search(line_str):
                method = "_append_price_log"
            
            # Atualiza status do MT5 se for um sinal/ping ou conexão WebSocket
            if "MT5 sinal" in line_str or "CONEXÃO ESTABELECIDA" in line_str:
                QtCore.QMetaObject.invokeMethod(self, "_update_mt5_status_online", QtCore.Qt.ConnectionType.QueuedConnection)
            elif "Erro na conexão WebSocket" in line_str:
                QtCore.QMetaObject.invokeMethod(self, "_update_mt5_status_offline", QtCore.Qt.ConnectionType.QueuedConnection)

            QtCore.QMetaObject.invokeMethod(
                self,
                method,
                QtCore.Qt.ConnectionType.QueuedConnection,
                QtCore.Q_ARG(str, line_str),
            )
            
            # Só bipa se for um trade real (não bipa em pings)
            is_ping = "PING recebido" in line_str
            if self._LOG_TOUCH_RE.search(line_str) and not is_ping:
                QtCore.QMetaObject.invokeMethod(self, "_beep", QtCore.Qt.ConnectionType.QueuedConnection)
        try:
            if self._proc is not None:
                self._proc.wait(timeout=1)
        except Exception:
            pass
        QtCore.QMetaObject.invokeMethod(self, "_on_proc_exit", QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot()
    def _update_mt5_status_online(self) -> None:
        is_pusher = (self._signal_source.currentIndex() == 1)
        if is_pusher:
            self._mt5_status_label.setText("Status: CONECTADO À NUVEM (WebSocket)")
        else:
            self._mt5_status_label.setText("Status: CONECTADO (Recebendo Sinais/Pings)")
            
        self._mt5_status_label.setStyleSheet("font-weight: bold; color: #4CAF50; margin-top: 5px;")
        
        # Se for local, volta para aguardando em 15s (timeout de ping). 
        # Se for nuvem, mantemos o status até que ocorra um erro de conexão.
        if not is_pusher:
            QtCore.QTimer.singleShot(15000, self._update_mt5_status_offline)

    @QtCore.Slot()
    def _update_mt5_status_offline(self) -> None:
        self._mt5_status_label.setText("Status: Aguardando sinal/ping...")
        self._mt5_status_label.setStyleSheet("font-weight: bold; color: #FF9800; margin-top: 5px;")

    def _start_mode(self, mode: str, dry_run: bool) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._stop_robot()
        self._stop_evt.clear()

        mode_norm = str(mode or "").strip().lower()
        self._last_mode = mode_norm
        self._last_dry_run = bool(dry_run)

        if getattr(sys, "frozen", False):
            args = [sys.executable, "__cli__", "--config", self._config_path, mode_norm]
        else:
            args = [sys.executable, "-m", "robo_opcoes_binarias.cli", "--config", self._config_path, mode_norm]
        if mode_norm == "api":
            self._sync_levels_from_panel()
            args += ["--ping", "--ping-interval", "10"]
            try:
                step = float(self._api_asset_step_delay.value())
                after = float(self._api_asset_after_open_delay.value())
                args += ["--asset-step-delay", f"{step:.3f}", "--asset-after-open-delay", f"{after:.3f}"]
            except Exception:
                pass
            if dry_run:
                args += ["--dry-run"]
        elif mode_norm == "gui":
            if dry_run:
                args += ["--dry-run"]
            try:
                if bool(self._chk_gui_no_alerts.isChecked()):
                    args += ["--no-alerts"]
            except Exception:
                pass
        elif mode_norm == "grid":
            if dry_run:
                args += ["--dry-run"]
            if self._chk_grid_auto_adjust.isChecked():
                args += ["--auto-adjust"]
        elif mode_norm == "asset-cycle":
            try:
                step = float(self._api_asset_step_delay.value())
                after = float(self._api_asset_after_open_delay.value())
                args += ["--loops", "1", "--interval", "2.5", "--step-delay", f"{step:.3f}", "--stage-delay", f"{after:.3f}"]
            except Exception:
                args += ["--loops", "1", "--interval", "2.5"]
            if dry_run:
                args += ["--dry-run"]
        else:
            if dry_run:
                args += ["--dry-run"]

        self._append_ui_log(f"[ui] start: {' '.join(args)}")
        env = os.environ.copy()
        env.setdefault("PYTHONUTF8", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self._proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=str(Path(self._config_path).parent),
            text=True,
            bufsize=1,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self._status.setText(f"Status: rodando ({mode_norm})")
        try:
            if bool(getattr(self, "_chk_minimize_on_start", None) is not None) and bool(self._chk_minimize_on_start.isChecked()):
                self.showMinimized()
        except Exception:
            pass

        self._proc_thread = threading.Thread(target=self._log_reader_worker, daemon=True)
        self._proc_thread.start()

    def _sync_levels_from_panel(self) -> None:
        try:
            raw = tomllib.loads(Path(self._config_path).read_text(encoding="utf-8"))
        except Exception:
            return
        api = raw.get("api") if isinstance(raw, dict) else None
        panel = (api.get("panel") if isinstance(api, dict) else None) if api is not None else None
        if not isinstance(panel, dict) or not bool(panel.get("enabled", False)):
            return
        base_url = str(panel.get("base_url") or "").strip().rstrip("/")
        if not base_url:
            return
        levels_path = str(panel.get("levels_path") or "/api/robot/levels").strip()
        robot_id = str(panel.get("robot_id") or "default").strip()
        api_key_env = str(panel.get("api_key_env") or "ROBO_PANEL_API_KEY").strip()
        api_key = str(os.environ.get(api_key_env, "") or "").strip()

        q = urllib.parse.urlencode({"robot_id": robot_id}) if robot_id else ""
        url = f"{base_url}{levels_path}"
        if q:
            url = f"{url}?{q}"
        headers = {"Accept": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=float(panel.get("timeout_seconds", 1.5) or 1.5)) as resp:
                raw_body = resp.read()
        except Exception as e:
            self._append_ui_log(f"[ui] sync níveis painel: falhou GET levels ({e})")
            return
        try:
            import json

            obj = json.loads(raw_body.decode("utf-8", errors="ignore"))
        except Exception:
            self._append_ui_log("[ui] sync níveis painel: resposta inválida (json)")
            return
        levels = obj.get("levels") if isinstance(obj, dict) else None
        if not isinstance(levels, list):
            self._append_ui_log("[ui] sync níveis painel: resposta sem 'levels'")
            return
        out_levels: list[LevelRow] = []
        for it in levels:
            if not isinstance(it, dict):
                continue
            out_levels.append(
                LevelRow(
                    enabled=bool(it.get("enabled", True)),
                    iq_symbol=str(it.get("iq_symbol") or "").strip(),
                    api_symbol=str(it.get("api_symbol") or "").strip(),
                    buy_price=("" if it.get("buy_price") is None else str(it.get("buy_price"))),
                    sell_price=("" if it.get("sell_price") is None else str(it.get("sell_price"))),
                    buy_condition=str(it.get("buy_condition") or "touch").strip() or "touch",
                    sell_condition=str(it.get("sell_condition") or "touch").strip() or "touch",
                    once=bool(it.get("once", True)),
                    cooldown_seconds=("" if it.get("cooldown_seconds") is None else str(it.get("cooldown_seconds"))),
                )
            )
        if not out_levels:
            self._append_ui_log("[ui] sync níveis painel: nenhum nível retornado")
            return
        try:
            self._editor.save_levels(out_levels)
            self._refresh_levels()
            self._append_ui_log(f"[ui] sync níveis painel: OK ({len(out_levels)} níveis) robot_id={robot_id}")
        except Exception as e:
            self._append_ui_log(f"[ui] sync níveis painel: falhou ao salvar no config.toml ({e})")

    @QtCore.Slot()
    def _reset_levels(self) -> None:
        mode = str(self._last_mode or "").strip()
        if not mode:
            self._append_ui_log("[ui] reset níveis: nenhum modo anterior para reiniciar")
            return
        self._append_ui_log(f"[ui] reset níveis: reiniciando modo={mode} dry_run={self._last_dry_run}")
        self._stop_robot()
        time.sleep(0.15)
        self._start_mode(mode, dry_run=bool(self._last_dry_run))

    @QtCore.Slot()
    def _restart_iq_option(self) -> None:
        from .gui_bot import IqOptionGuiBot
        from .config import load_config
        
        self._append_ui_log("[ui] solicitando reinicialização da IQ Option...")
        try:
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            ok = bot.restart_iq_option()
            if ok:
                self._append_ui_log("[ui] comando de reinicialização enviado.")
            else:
                self._append_ui_log("[ui] falha ao reiniciar IQ Option (executável não encontrado).")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao reiniciar IQ Option: {e}")

    @QtCore.Slot()
    def _export_config_pack(self) -> None:
        import json
        import base64
        from datetime import datetime
        
        target_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exportar Configurações", 
            f"robo_config_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            "JSON Files (*.json)"
        )
        if not target_path:
            return
            
        try:
            pack = {}
            # 1. config.toml
            if Path(self._config_path).exists():
                pack["config_toml"] = Path(self._config_path).read_text(encoding="utf-8")
            
            # 2. .env
            env_path = self._env_path()
            if env_path.exists():
                pack["env"] = env_path.read_text(encoding="utf-8")
            
            # 3. multi_assets.generated.toml (se existir)
            multi_gen = Path(self._config_path).parent / "multi_assets.generated.toml"
            if multi_gen.exists():
                pack["multi_assets_gen"] = multi_gen.read_text(encoding="utf-8")

            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(pack, f, indent=2, ensure_ascii=False)
                
            self._append_ui_log(f"[ui] configurações exportadas com sucesso para: {target_path}")
            QtWidgets.QMessageBox.information(self, "Exportar", "Configurações exportadas com sucesso!")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao exportar configurações: {e}")
            QtWidgets.QMessageBox.critical(self, "Erro", f"Falha ao exportar: {e}")

    @QtCore.Slot()
    def _import_config_pack(self) -> None:
        import json
        
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Importar Configurações", "", "JSON Files (*.json)"
        )
        if not file_path:
            return
            
        confirm = QtWidgets.QMessageBox.warning(
            self, "Confirmar Importação",
            "Isso irá sobrescrever seu config.toml e .env atuais.\nDeseja continuar?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        )
        if confirm != QtWidgets.QMessageBox.StandardButton.Yes:
            return

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                pack = json.load(f)
            
            # 1. Restaura config.toml
            if "config_toml" in pack:
                Path(self._config_path).write_text(pack["config_toml"], encoding="utf-8")
            
            # 2. Restaura .env
            if "env" in pack:
                self._env_path().write_text(pack["env"], encoding="utf-8")
            
            # 3. Restaura multi_assets.generated.toml
            if "multi_assets_gen" in pack:
                multi_gen = Path(self._config_path).parent / "multi_assets.generated.toml"
                multi_gen.write_text(pack["multi_assets_gen"], encoding="utf-8")

            self._append_ui_log(f"[ui] configurações importadas de: {file_path}")
            
            # Recarrega a UI para refletir as mudanças
            self._refresh_levels()
            self._refresh_gui()
            self._refresh_env()
            self._refresh_api_price()
            
            QtWidgets.QMessageBox.information(self, "Importar", "Configurações importadas com sucesso!\nAlgumas mudanças podem exigir reiniciar o robô.")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao importar configurações: {e}")
            QtWidgets.QMessageBox.critical(self, "Erro", f"Falha ao importar: {e}")

    @QtCore.Slot()
    def _on_proc_exit(self) -> None:
        self._status.setText("Status: parado")
        self._proc = None
        self._proc_thread = None

    def _stop_robot(self) -> None:
        self._stop_evt.set()
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
                try:
                    proc.wait(timeout=1.5)
                except Exception:
                    pass
            try:
                if proc.poll() is None and proc.pid:
                    subprocess.run(
                        ["taskkill", "/PID", str(int(proc.pid)), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                    )
            except Exception:
                pass
        self._proc = None
        self._status.setText("Status: parado")
        self._append_ui_log("[ui] stop")

    def _refresh_levels(self) -> None:
        levels = self._editor.load_levels()
        self._levels_tbl.setRowCount(len(levels))
        for r, lv in enumerate(levels):
            self._levels_tbl.setItem(r, 0, QtWidgets.QTableWidgetItem("1" if lv.enabled else "0"))
            self._levels_tbl.setItem(r, 1, QtWidgets.QTableWidgetItem(lv.iq_symbol))
            self._levels_tbl.setItem(r, 2, QtWidgets.QTableWidgetItem(lv.api_symbol))
            self._levels_tbl.setItem(r, 3, QtWidgets.QTableWidgetItem(lv.buy_price))
            self._levels_tbl.setItem(r, 4, QtWidgets.QTableWidgetItem(lv.sell_price))
            self._levels_tbl.setItem(r, 5, QtWidgets.QTableWidgetItem(lv.buy_condition))
            self._levels_tbl.setItem(r, 6, QtWidgets.QTableWidgetItem(lv.sell_condition))
            self._levels_tbl.setItem(r, 7, QtWidgets.QTableWidgetItem("1" if lv.once else "0"))
            self._levels_tbl.setItem(r, 8, QtWidgets.QTableWidgetItem(lv.cooldown_seconds))

    def _reload_levels(self) -> None:
        try:
            self._sync_levels_from_panel()
        except Exception:
            pass
        self._refresh_levels()

    def _add_level_row(self) -> None:
        r = int(self._levels_tbl.rowCount())
        self._levels_tbl.insertRow(r)
        for c in range(self._levels_tbl.columnCount()):
            self._levels_tbl.setItem(r, c, QtWidgets.QTableWidgetItem(""))
        self._levels_tbl.setItem(r, 0, QtWidgets.QTableWidgetItem("1"))
        self._levels_tbl.setItem(r, 5, QtWidgets.QTableWidgetItem("touch"))
        self._levels_tbl.setItem(r, 6, QtWidgets.QTableWidgetItem("touch"))
        self._levels_tbl.setItem(r, 7, QtWidgets.QTableWidgetItem("1"))
        self._levels_tbl.scrollToBottom()

    def _del_level_row(self) -> None:
        idx = self._levels_tbl.currentRow()
        if idx >= 0:
            self._levels_tbl.removeRow(idx)

    def _save_levels(self) -> None:
        out: list[LevelRow] = []
        for r in range(self._levels_tbl.rowCount()):
            vals = []
            for c in range(self._levels_tbl.columnCount()):
                it = self._levels_tbl.item(r, c)
                vals.append("" if it is None else it.text())
            out.append(
                LevelRow(
                    enabled=_parse_bool(vals[0], True),
                    iq_symbol=str(vals[1]).strip(),
                    api_symbol=str(vals[2]).strip(),
                    buy_price=str(vals[3]).strip(),
                    sell_price=str(vals[4]).strip(),
                    buy_condition=str(vals[5]).strip() or "touch",
                    sell_condition=str(vals[6]).strip() or "touch",
                    once=_parse_bool(vals[7], True),
                    cooldown_seconds=str(vals[8]).strip(),
                )
            )
        self._editor.save_levels(out)
        self._append_ui_log("[ui] níveis salvos no config.toml")

    def _refresh_gui(self) -> None:
        gui = self._editor.load_gui_points()
        roi = gui.get("roi")
        if isinstance(roi, list) and len(roi) == 4:
            self._roi_edit.setText(",".join(str(int(x)) for x in roi))
        grid_roi = gui.get("grid_roi")
        if isinstance(grid_roi, list) and len(grid_roi) == 4:
            self._grid_roi_edit.setText(",".join(str(int(x)) for x in grid_roi))

        self._grid_seam_edit.setText(str(gui.get("grid_seam_px", 4)))
        self._grid_pad_edit.setText(str(gui.get("grid_cell_padding_px", 10)))
        self._grid_split_edit.setText(str(gui.get("grid_split_mode", "fixed")))
        self._grid_midx_edit.setText("" if gui.get("grid_mid_x_px") is None else str(gui.get("grid_mid_x_px")))
        self._grid_midy_edit.setText("" if gui.get("grid_mid_y_px") is None else str(gui.get("grid_mid_y_px")))

        for k, ed in self._pt_fields.items():
            v = gui.get(k)
            if isinstance(v, list) and len(v) == 2:
                ed.setText(f"{int(v[0])},{int(v[1])}")
        for k, ed in self._grid_base_fields.items():
            v = gui.get(k)
            if isinstance(v, list) and len(v) == 2:
                ed.setText(f"{int(v[0])},{int(v[1])}")
        self._update_grid_preview()

        # Atualiza campos da aba MetaTrader/OCR
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            gui_cfg = cfg.gui
            self._mt5_bridge_path.setText(str(gui_cfg.mt5_bridge_path or ""))
            self._tesseract_path.setText(str(gui_cfg.tesseract_cmd or ""))
            self._mt5_ignore_pings.setChecked(bool(gui_cfg.ignore_pings))
            self._asset_avoid_otc.setChecked(bool(gui_cfg.asset_avoid_otc))
            roi = gui_cfg.asset_name_roi
            if isinstance(roi, list) and len(roi) == 4:
                self._asset_name_roi_edit.setText(",".join(map(str, roi)))
            
            input_pt = gui_cfg.asset_input_click
            if isinstance(input_pt, list) and len(input_pt) == 2:
                self._asset_input_click_edit.setText(",".join(map(str, input_pt)))
        except Exception as e:
            logger.error("Erro ao carregar configurações MT5/OCR na UI: %s", e)

    def _refresh_api_price(self) -> None:
        price = self._editor.load_api_price()
        try:
            step = float(price.get("asset_step_delay_seconds", 0.0) or 0.0)
        except Exception:
            step = 0.0
        try:
            after = float(price.get("asset_after_open_delay_seconds", 0.0) or 0.0)
        except Exception:
            after = 0.0
        if step <= 0.0:
            try:
                gui = self._editor.load_gui_points()
                step = float(gui.get("click_delay_seconds", 0.0) or 0.0)
            except Exception:
                step = 0.0
        try:
            self._api_asset_step_delay.setValue(float(step))
            self._api_asset_after_open_delay.setValue(float(after))
        except Exception:
            pass

    def _save_api_delays(self) -> None:
        try:
            step = float(self._api_asset_step_delay.value())
            after = float(self._api_asset_after_open_delay.value())
        except Exception:
            return
        try:
            self._editor.save_api_price_kv(
                {"asset_step_delay_seconds": float(step), "asset_after_open_delay_seconds": float(after)}
            )
            self._append_ui_log(f"[ui] delay API salvo: step={step:.3f}s after={after:.3f}s")
        except Exception as e:
            self._append_ui_log(f"[ui] delay API: falha ao salvar ({e})")

    def _update_roi_text_from_points(self) -> None:
        tl = getattr(self, "_roi_tl", None)
        br = getattr(self, "_roi_br", None)
        if tl is None or br is None:
            return
        x1, y1 = tl
        x2, y2 = br
        w = max(1, int(x2) - int(x1))
        h = max(1, int(y2) - int(y1))
        self._roi_edit.setText(f"{x1},{y1},{w},{h}")

    def _calc_and_apply_roi(self) -> None:
        try:
            x1 = int(float(self._roi_x1.text().strip()))
            y1 = int(float(self._roi_y1.text().strip()))
            x2 = int(float(self._roi_x2.text().strip()))
            y2 = int(float(self._roi_y2.text().strip()))
        except Exception:
            self._append_ui_log("[ui] ROI: valores inválidos (use inteiros em x1,y1,x2,y2)")
            return
        w = max(1, int(x2) - int(x1))
        h = max(1, int(y2) - int(y1))
        self._roi_edit.setText(f"{int(x1)},{int(y1)},{int(w)},{int(h)}")
        self._save_roi()

    def _update_grid_roi_text_from_points(self) -> None:
        tl = getattr(self, "_grid_roi_tl", None)
        br = getattr(self, "_grid_roi_br", None)
        if tl is None or br is None:
            return
        x1, y1 = tl
        x2, y2 = br
        w = max(1, int(x2) - int(x1))
        h = max(1, int(y2) - int(y1))
        self._grid_roi_edit.setText(f"{x1},{y1},{w},{h}")
        self._update_grid_preview()

    def _update_timer_roi_text_from_points(self) -> None:
        from .win_input import find_window_rect
        tl = getattr(self, "_timer_roi_tl", None)
        br = getattr(self, "_timer_roi_br", None)
        if tl is None or br is None:
            return
        
        rect = find_window_rect("iq option")
        x1, y1 = tl
        x2, y2 = br
        
        if rect:
            # Converte para coordenadas relativas à janela
            rx1, ry1 = x1 - int(rect[0]), y1 - int(rect[1])
            rx2, ry2 = x2 - int(rect[0]), y2 - int(rect[1])
            w = abs(rx2 - rx1)
            h = abs(ry2 - ry1)
            rx = min(rx1, rx2)
            ry = min(ry1, ry2)
            self._timer_roi_edit.setText(f"{int(rx)},{int(ry)},{int(w)},{int(h)}")
        else:
            w = abs(x2 - x1)
            h = abs(y2 - y1)
            rx = min(x1, x2)
            ry = min(y1, y2)
            self._timer_roi_edit.setText(f"{int(rx)},{int(ry)},{int(w)},{int(h)}")

    def _save_roi(self) -> None:
        txt = self._roi_edit.text().strip()
        parts = [p.strip() for p in txt.split(",") if p.strip()]
        if len(parts) != 4:
            return
        try:
            x, y, w, h = [int(float(p)) for p in parts]
        except Exception:
            return
        self._editor.save_gui_kv({"roi": [x, y, w, h]})
        self._append_ui_log("[ui] ROI salvo")

    def _save_points(self) -> None:
        kv: dict[str, Any] = {}
        for k, ed in self._pt_fields.items():
            txt = ed.text().strip()
            parts = [p.strip() for p in txt.split(",") if p.strip()]
            if len(parts) != 2:
                continue
            try:
                x, y = [int(float(p)) for p in parts]
            except Exception:
                continue
            kv[k] = [x, y]
        if kv:
            self._editor.save_gui_kv(kv)
            self._append_ui_log("[ui] coordenadas salvas")

    def _save_grid_roi(self) -> None:
        txt = self._grid_roi_edit.text().strip()
        parts = [p.strip() for p in txt.split(",") if p.strip()]
        if len(parts) != 4:
            return
        try:
            x, y, w, h = [int(float(p)) for p in parts]
        except Exception:
            return
        self._editor.save_gui_kv({"grid_roi": [x, y, w, h]})
        self._append_ui_log("[ui] grid_roi salvo")
        self._update_grid_preview()

    def _capture_grid_midx(self) -> None:
        txt = self._grid_roi_edit.text().strip()
        parts = [p.strip() for p in txt.split(",") if p.strip()]
        if len(parts) != 4:
            return
        try:
            x0, y0, w, h = [int(float(p)) for p in parts]
        except Exception:
            return
        x, _ = get_cursor_pos()
        mid_x = int(x) - int(x0)
        if 0 < mid_x < int(w):
            self._grid_midx_edit.setText(str(int(mid_x)))
            self._append_ui_log(f"[ui] grid_mid_x_px = {int(mid_x)}")
            self._update_grid_preview()

    def _capture_grid_midy(self) -> None:
        txt = self._grid_roi_edit.text().strip()
        parts = [p.strip() for p in txt.split(",") if p.strip()]
        if len(parts) != 4:
            return
        try:
            x0, y0, w, h = [int(float(p)) for p in parts]
        except Exception:
            return
        _, y = get_cursor_pos()
        mid_y = int(y) - int(y0)
        if 0 < mid_y < int(h):
            self._grid_midy_edit.setText(str(int(mid_y)))
            self._append_ui_log(f"[ui] grid_mid_y_px = {int(mid_y)}")
            self._update_grid_preview()

    def _save_grid_params(self) -> None:
        kv: dict[str, Any] = {}
        try:
            kv["grid_seam_px"] = int(float(self._grid_seam_edit.text().strip()))
        except Exception:
            pass
        try:
            kv["grid_cell_padding_px"] = int(float(self._grid_pad_edit.text().strip()))
        except Exception:
            pass
        split = str(self._grid_split_edit.text().strip() or "fixed").strip().lower()
        kv["grid_split_mode"] = split

        midx_txt = self._grid_midx_edit.text().strip()
        midy_txt = self._grid_midy_edit.text().strip()
        if midx_txt:
            try:
                kv["grid_mid_x_px"] = int(float(midx_txt))
            except Exception:
                pass
        if midy_txt:
            try:
                kv["grid_mid_y_px"] = int(float(midy_txt))
            except Exception:
                pass

        for k, ed in self._grid_base_fields.items():
            txt = ed.text().strip()
            parts = [p.strip() for p in txt.split(",") if p.strip()]
            if len(parts) != 2:
                continue
            try:
                x, y = [int(float(p)) for p in parts]
            except Exception:
                continue
            kv[k] = [x, y]

        if kv:
            self._editor.save_gui_kv(kv)
            self._append_ui_log("[ui] parâmetros grid salvos")
        self._update_grid_preview()

    def _update_grid_preview(self) -> None:
        txt = self._grid_roi_edit.text().strip()
        parts = [p.strip() for p in txt.split(",") if p.strip()]
        if len(parts) != 4:
            self._grid_cells_preview.setPlainText("")
            return
        try:
            x, y, w, h = [int(float(p)) for p in parts]
        except Exception:
            self._grid_cells_preview.setPlainText("")
            return
        try:
            seam = int(float(self._grid_seam_edit.text().strip() or "0"))
        except Exception:
            seam = 0
        try:
            pad = int(float(self._grid_pad_edit.text().strip() or "0"))
        except Exception:
            pad = 0
        try:
            mid_x = int(float(self._grid_midx_edit.text().strip() or (w // 2)))
        except Exception:
            mid_x = int(w // 2)
        try:
            mid_y = int(float(self._grid_midy_edit.text().strip() or (h // 2)))
        except Exception:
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

        cells = [
            (0, x + x0a + pad, y + y0a + pad, (x1a - x0a) - 2 * pad, (y1a - y0a) - 2 * pad),
            (1, x + x0b + pad, y + y0a + pad, (x1b - x0b) - 2 * pad, (y1a - y0a) - 2 * pad),
            (2, x + x0a + pad, y + y0b + pad, (x1a - x0a) - 2 * pad, (y1b - y0b) - 2 * pad),
            (3, x + x0b + pad, y + y0b + pad, (x1b - x0b) - 2 * pad, (y1b - y0b) - 2 * pad),
        ]
        lines: list[str] = []
        for idx, cx, cy, cw, ch in cells:
            if int(cw) <= 0 or int(ch) <= 0:
                lines.append(f"TELA{idx}: inválido")
            else:
                lines.append(f"TELA{idx}: roi=[{int(cx)}, {int(cy)}, {int(cw)}, {int(ch)}]")
        self._grid_cells_preview.setPlainText("\n".join(lines))


def run_ui(config_path: str) -> int:
    app = QtWidgets.QApplication(sys.argv)
    try:
        prev_handler = QtCore.qInstallMessageHandler(None)
    except Exception:
        prev_handler = None
    try:
        def _qt_msg_handler(msg_type, context, message):  # type: ignore[no-untyped-def]
            try:
                msg = str(message or "")
            except Exception:
                msg = ""
            try:
                msg_l = msg.lower()
            except Exception:
                msg_l = msg
            if "qwindowsbackingstore::flush: getdc failed" in msg_l:
                return
            if prev_handler is not None:
                try:
                    prev_handler(msg_type, context, message)
                    return
                except Exception:
                    pass
            try:
                sys.stderr.write(msg + "\n")
            except Exception:
                pass
        QtCore.qInstallMessageHandler(_qt_msg_handler)
    except Exception:
        pass
    icon_path = ensure_app_icon(default_icon_path())
    if icon_path:
        try:
            app.setWindowIcon(QtGui.QIcon(icon_path))
        except Exception:
            pass
    w = RoboManagerWindow(config_path=config_path)
    if icon_path:
        try:
            w.setWindowIcon(QtGui.QIcon(icon_path))
        except Exception:
            pass
    w.show()
    return int(app.exec())
