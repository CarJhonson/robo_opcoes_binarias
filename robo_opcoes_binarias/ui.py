from __future__ import annotations

import ctypes
import dataclasses
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import logging
from decimal import Decimal, ROUND_HALF_UP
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


def _merge_named_singleton_section(doc: str, section_name: str) -> str:
    hdr = f"[{str(section_name or '').strip()}]"
    if hdr == "[]":
        return doc
    lines = doc.splitlines()
    ranges: list[tuple[int, int]] = []
    for i, ln in enumerate(lines):
        if ln.strip() != hdr:
            continue
        end = len(lines)
        for j in range(i + 1, len(lines)):
            s = lines[j].strip()
            if s.startswith("[") and s.endswith("]"):
                end = j
                break
        ranges.append((i, end))
    if len(ranges) <= 1:
        return doc

    merged_kv: dict[str, str] = {}
    for start, end in ranges:
        for ln in lines[start + 1 : end]:
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            key = s.split("=", 1)[0].strip()
            if key:
                merged_kv[key] = s

    skip_lines: set[int] = set()
    for start, end in ranges:
        skip_lines.update(range(start, end))
    kept = [ln for idx, ln in enumerate(lines) if idx not in skip_lines]
    while kept and not kept[-1].strip():
        kept.pop()
    if kept:
        kept.append("")
    kept.append(hdr)
    kept.extend(merged_kv.values())
    out = "\n".join(kept)
    if doc.endswith("\n") or out:
        out += "\n"
    return out


def _safe_toml_loads(doc: str) -> dict[str, Any]:
    try:
        raw = tomllib.loads(doc)
        return raw if isinstance(raw, dict) else {}
    except tomllib.TOMLDecodeError as e:
        msg = str(e)
        if "strategy_state" not in msg.lower():
            raise
        sanitized = _merge_named_singleton_section(doc, "strategy_state")
        if sanitized == doc:
            raise
        logger.warning("TOML com [strategy_state] duplicado detectado; usando leitura consolidada.")
        raw = tomllib.loads(sanitized)
        return raw if isinstance(raw, dict) else {}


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
        raw = _safe_toml_loads(self._read_text())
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
        raw = _safe_toml_loads(self._read_text())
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
        raw = _safe_toml_loads(self._read_text())
        gui = raw.get("gui") if isinstance(raw, dict) else {}
        return gui if isinstance(gui, dict) else {}

    def load_api_price(self) -> dict[str, Any]:
        raw = _safe_toml_loads(self._read_text())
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

    def save_bot_kv(self, kv: dict[str, Any]) -> None:
        doc = self._read_text()
        src = doc.splitlines()
        hdr = "[bot]"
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
        doc = _merge_named_singleton_section(self._read_text(), "strategy_state")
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
        self._write_text(_merge_named_singleton_section(out, "strategy_state"))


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
        self._history_roi_stage = 0
        self._asset_closed_header_roi_stage = 0
        self._asset_first_result_roi_stage = 0
        self._asset_second_result_roi_stage = 0
        self._expiry_menu_binary_roi_stage = 0
        self._expiry_menu_binary_small_roi_stage = 0
        self._puma_asset_closed_roi_stage = 0
        self._quotex_name_roi_stage = 0
        self._quotex_payout_roi_stage = 0
        self._quotex_history_roi_stage = 0
        self._quotex_timer_roi_stage = 0
        self._ctrl_hook: _WinCtrlHook | None = None
        self._f8_hotkey_id = 1008
        self._f8_hotkey_registered = False

        self.setWindowTitle("Robô Opções Binárias - Manager")
        self.resize(1100, 720)
        self.setMinimumSize(820, 520)

        self._tabs = QtWidgets.QTabWidget()
        self._tabs.setUsesScrollButtons(True)
        self._tabs.tabBar().setExpanding(False)
        self._tabs.tabBar().setElideMode(QtCore.Qt.TextElideMode.ElideRight)
        self._tabs.setDocumentMode(True)
        self.setCentralWidget(self._tabs)

        self._build_tab_control()
        self._build_tab_levels()
        self._build_tab_mt5()
        self._build_tab_strategies()
        self._build_tab_meta_dias()
        self._build_tab_strategy_credentials()
        self._build_tab_config()
        self._build_tab_puma_config()
        self._build_tab_quotex_config()
        self._build_tab_tests()
        self._build_tab_logs()

        self._refresh_levels()
        self._refresh_gui()
        self._refresh_env()
        self._refresh_api_price()
        self._refresh_strategy_state()
        self._refresh_sidebar_roi()
        self._refresh_mt5_config()
        self._refresh_puma_config()
        self._refresh_quotex_config()
        self._refresh_timer_roi()
        self._refresh_history_roi()
        self._refresh_expiry_menu_roi()
        self._wire_history_result_read_mode_combos()

        self._cursor_timer = QtCore.QTimer(self)
        self._cursor_timer.timeout.connect(self._tick_cursor)
        self._cursor_timer.start(120)

        # Timer para atualizar o estado da estratégia (lucro da sessão, etc) a cada 5s
        self._strategy_timer = QtCore.QTimer(self)
        self._strategy_timer.timeout.connect(self._refresh_strategy_state)
        self._strategy_timer.start(5000)

        # Meta em dias: religamento automático na virada do dia (se o processo já parou)
        self._meta_resume_timer = QtCore.QTimer(self)
        self._meta_resume_timer.timeout.connect(self._tick_meta_dias_auto_resume)
        self._meta_resume_timer.start(30000)
        self._meta_auto_resume_inflight = False

        self._init_ctrl_hook()
        self._register_hotkey_f8()
        try:
            from .config import load_config

            cfg0 = load_config(self._config_path)
            gui0 = getattr(cfg0, "gui", None)
            mode0 = str(getattr(gui0, "last_robot_mode", "") or "").strip()
            if mode0:
                self._last_mode = mode0
                self._last_dry_run = bool(getattr(gui0, "last_robot_dry_run", False))
        except Exception:
            pass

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

        self._strat_management_mode = QtWidgets.QComboBox()
        self._strat_management_mode.addItem("Clássica", "classic")
        self._strat_management_mode.addItem("Soros Gale", "soros_gale")
        self._strat_management_mode.addItem("Soros 100%", "soros_100")
        self._strat_management_mode.addItem("Meta em dias", "meta_dias")
        self._strat_management_mode.setToolTip(
            "Seleciona qual gestão automática o robô vai usar sem apagar as regras já existentes."
        )
        form.addRow("Tipo de Gestão:", self._strat_management_mode)

        self._strat_soros_gale_enabled = QtWidgets.QCheckBox("Usar gestão Soros Gale automática")
        self._strat_soros_gale_enabled.setToolTip(
            "Quando ativado, substitui a estratégia atual por uma progressão Soros Gale."
        )
        form.addRow("", self._strat_soros_gale_enabled)
        self._strat_soros_gale_enabled.setVisible(False)

        self._strat_soros_gale_levels = QtWidgets.QSpinBox()
        self._strat_soros_gale_levels.setRange(1, 100)
        self._strat_soros_gale_levels.setValue(1)
        self._strat_soros_gale_levels.setToolTip(
            "Quantidade máxima de níveis do Soros Gale. Ao perder no último nível, o ciclo reinicia."
        )
        form.addRow("Níveis do Soros Gale:", self._strat_soros_gale_levels)

        self._strat_payout_percent = QtWidgets.QDoubleSpinBox()
        self._strat_payout_percent.setRange(0.0, 1000.0)
        self._strat_payout_percent.setDecimals(2)
        self._strat_payout_percent.setSingleStep(0.5)
        self._strat_payout_percent.setValue(85.0)
        self._strat_payout_percent.setSuffix(" %")
        self._strat_payout_percent.setToolTip(
            "Payout usado nos cálculos da Soros Gale. Ex.: 85 = 85%."
        )
        form.addRow("Payout Soros Gale:", self._strat_payout_percent)
        
        self._strat_status_label = QtWidgets.QLabel("Status: Estratégia Desativada")
        self._strat_status_label.setStyleSheet("font-weight: bold; color: #666;")
        form.addRow("Andamento:", self._strat_status_label)

        self._strat_next_val_label = QtWidgets.QLabel("Próxima Entrada: -")
        form.addRow("Próximo Passo:", self._strat_next_val_label)

        self._strat_restart_after = QtWidgets.QCheckBox("Reiniciar IQ Option após cada trade (Limpeza)")
        self._strat_restart_after.setToolTip("Encerra e abre o IQ Option automaticamente após o clique para limpar o cache da plataforma.")
        form.addRow("", self._strat_restart_after)

        self._strat_allow_overlap_trades = QtWidgets.QCheckBox("Permitir sobreposição de operações")
        self._strat_allow_overlap_trades.setToolTip(
            "Se ativado, o robô pode abrir uma nova operação antes do resultado da anterior. "
            "Nesse modo, a apuração do resultado passa a priorizar o painel após o vencimento do trade."
        )
        form.addRow("", self._strat_allow_overlap_trades)

        self._strat_gale1_enabled = QtWidgets.QCheckBox("Ativar Reentrada (Gale 1) no Copy Trader")
        self._strat_gale1_enabled.setToolTip(
            "Após LOSS, o robô clica CALL/PUT de novo no mesmo ativo (reentrada).\n"
            "PUMA: não altera valor/tempo — decide FAVOR/CONTRA perto do fim e dá 2 cliques.\n"
            "  • Cripto/híbrida (Próxima vela): antecipa N segundos (configurável).\n"
            "  • Demais ativos: antecipa 1s (configurável).\n"
            "Outros brokers: valor da reentrada = mão + bônus % (campo abaixo).\n"
            "Com Soros Gale: use a opção de subida de nível para escolher se sobe a cada LOSS "
            "ou somente no LOSS da reentrada."
        )
        form.addRow("", self._strat_gale1_enabled)

        self._strat_soros_gale_level_up_on = QtWidgets.QComboBox()
        self._strat_soros_gale_level_up_on.addItem(
            "Aumentar nível a cada LOSS (entrada ou reentrada)",
            "every_loss",
        )
        self._strat_soros_gale_level_up_on.addItem(
            "Aumentar nível somente no LOSS da reentrada (Gale 1)",
            "gale_loss_only",
        )
        self._strat_soros_gale_level_up_on.setToolTip(
            "Disponível com Soros Gale + Reentrada (Gale 1).\n"
            "• A cada LOSS: sobe de nível já na entrada perdida (reentrada usa mão + bônus %).\n"
            "• Somente na reentrada: LOSS na entrada mantém o nível; "
            "só sobe se a reentrada também der LOSS."
        )
        form.addRow("Subida de nível (Soros Gale):", self._strat_soros_gale_level_up_on)

        self._strat_gale1_bonus_percent = QtWidgets.QDoubleSpinBox()
        self._strat_gale1_bonus_percent.setRange(0.0, 500.0)
        self._strat_gale1_bonus_percent.setDecimals(2)
        self._strat_gale1_bonus_percent.setSingleStep(1.0)
        self._strat_gale1_bonus_percent.setValue(20.0)
        self._strat_gale1_bonus_percent.setSuffix(" %")
        self._strat_gale1_bonus_percent.setToolTip(
            "Valor da reentrada (Gale 1) = mão que deu LOSS + este percentual.\n"
            "Ex.: mão $ 5,00 e 20% => reentrada $ 6,00.\n"
            "No PUMA a reentrada antecipada não altera o valor na tela."
        )
        form.addRow("Bônus da reentrada (Gale 1):", self._strat_gale1_bonus_percent)

        self._strat_gale1_puma_crypto_early = QtWidgets.QSpinBox()
        self._strat_gale1_puma_crypto_early.setRange(1, 30)
        self._strat_gale1_puma_crypto_early.setValue(4)
        self._strat_gale1_puma_crypto_early.setSuffix(" s")
        self._strat_gale1_puma_crypto_early.setToolTip(
            "PUMA + Gale 1: em cripto/híbrida (apareceu Próxima vela), quantos segundos "
            "antes do fim usa FAVOR/CONTRA e reclica CALL/PUT (sem mudar valor/tempo)."
        )
        form.addRow("PUMA Gale — antecipação cripto/híbrida:", self._strat_gale1_puma_crypto_early)

        self._strat_gale1_puma_normal_early = QtWidgets.QSpinBox()
        self._strat_gale1_puma_normal_early.setRange(1, 15)
        self._strat_gale1_puma_normal_early.setValue(1)
        self._strat_gale1_puma_normal_early.setSuffix(" s")
        self._strat_gale1_puma_normal_early.setToolTip(
            "PUMA + Gale 1: em ativos sem Próxima vela, quantos segundos antes do fim "
            "usa FAVOR/CONTRA e reclica CALL/PUT (sem mudar valor/tempo)."
        )
        form.addRow("PUMA Gale — antecipação normal:", self._strat_gale1_puma_normal_early)

        self._strat_recovery_enabled = QtWidgets.QCheckBox("Ativar mão de Recuperação (+50%)")
        self._strat_recovery_enabled.setToolTip("Se desativado, após 4 LOSS seguidos o robô mantém o valor base e não entra em recuperação.")
        form.addRow("", self._strat_recovery_enabled)

        self._strat_accept_otc = QtWidgets.QCheckBox("Aceitar OTC")
        self._strat_accept_otc.setToolTip("Se ativado, o robô pode operar sinais OTC. Se desativado, tenta evitar OTC quando o sinal não pedir OTC.")
        form.addRow("", self._strat_accept_otc)

        self._strat_asset_name_ocr_confirm = QtWidgets.QCheckBox("Confirmar ativo via OCR do ROI Nome Ativo")
        self._strat_asset_name_ocr_confirm.setToolTip(
            "Se ativado, após selecionar o ativo o robô valida o nome no topo via OCR. "
            "Se desativado, prossegue mais rápido para o trade."
        )
        form.addRow("", self._strat_asset_name_ocr_confirm)

        self._strat_first_half_hour_only = QtWidgets.QCheckBox("Operar apenas nos primeiros 30 min de cada hora")
        self._strat_first_half_hour_only.setToolTip("Se ativado: minuto 00-29 opera, minuto 30-59 ignora todos os sinais.")
        form.addRow("", self._strat_first_half_hour_only)

        self._strat_single_active_mode = QtWidgets.QCheckBox("Modo ativo unico")
        self._strat_single_active_mode.setToolTip(
            "Otimiza a PUMA: no mesmo ativo, reaproveita ativo/tempo ja preparados e evita selecionar tudo de novo."
        )
        form.addRow("", self._strat_single_active_mode)

        self._strat_single_active_skip_asset = QtWidgets.QCheckBox("Modo ativo unico: nao selecionar ativo")
        self._strat_single_active_skip_asset.setToolTip(
            "Se ativado, no modo ativo unico o robô nao abre/reseleciona o ativo na corretora."
        )
        form.addRow("", self._strat_single_active_skip_asset)

        self._strat_single_active_skip_expiry = QtWidgets.QCheckBox("Modo ativo unico: nao selecionar tempo")
        self._strat_single_active_skip_expiry.setToolTip(
            "Se ativado, no modo ativo unico o robô nao altera a expiração/tempo na corretora."
        )
        form.addRow("", self._strat_single_active_skip_expiry)

        self._strat_single_active_value_only = QtWidgets.QCheckBox("Modo ativo unico: preparar somente valor")
        self._strat_single_active_value_only.setToolTip(
            "Se ativado, no modo ativo unico o preparo da entrada mexe apenas no valor, sem reaplicar tempo."
        )
        form.addRow("", self._strat_single_active_value_only)

        self._strat_single_active_ignore_timer_ocr = QtWidgets.QCheckBox("Modo ativo unico: ignorar OCR do cronometro")
        self._strat_single_active_ignore_timer_ocr.setToolTip(
            "Se ativado, no modo ativo unico o robô para de ler o cronômetro por OCR para iniciar a apuração do resultado."
        )
        form.addRow("", self._strat_single_active_ignore_timer_ocr)

        self._strat_single_active_internal_timer = QtWidgets.QCheckBox("Modo ativo unico: usar cronometro interno (+30s)")
        self._strat_single_active_internal_timer.setToolTip(
            "Se ativado, no modo ativo unico o robô usa o tempo configurado + 30s para liberar a checagem do resultado."
        )
        form.addRow("", self._strat_single_active_internal_timer)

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

        self._strat_cycle_status_label = QtWidgets.QLabel("Ciclo Soros Gale: nível 1/1 | mão 1/2 | zerado")
        self._strat_cycle_status_label.setWordWrap(True)
        self._strat_cycle_status_label.setStyleSheet("font-weight: bold; color: #666;")
        form.addRow("Ciclo Atual:", self._strat_cycle_status_label)

        self._strat_cycle_table = QtWidgets.QPlainTextEdit()
        self._strat_cycle_table.setReadOnly(True)
        self._strat_cycle_table.setMaximumHeight(150)
        self._strat_cycle_table.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self._strat_cycle_table.setStyleSheet("font-family: Consolas, 'Courier New', monospace; color: #444;")
        self._strat_cycle_table.setPlainText(">> = nível atual\nSoros Gale desativado")
        form.addRow("Tabela Ciclo:", self._strat_cycle_table)

        self._strat_whatsapp_status_label = QtWidgets.QLabel("WhatsApp Soros Gale: nenhum envio ainda")
        self._strat_whatsapp_status_label.setWordWrap(True)
        self._strat_whatsapp_status_label.setStyleSheet("color: #666;")
        form.addRow("Último WhatsApp:", self._strat_whatsapp_status_label)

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
        self._strat_management_mode.currentIndexChanged.connect(self._save_strategy_management_mode)
        self._strat_soros_gale_enabled.toggled.connect(self._save_strategy_soros_gale_enabled)
        self._strat_soros_gale_levels.valueChanged.connect(self._save_strategy_soros_gale_levels)
        self._strat_restart_after.toggled.connect(self._save_strategy_restart_after)
        self._strat_allow_overlap_trades.toggled.connect(self._save_strategy_allow_overlap_trades)
        self._strat_gale1_enabled.toggled.connect(self._save_strategy_gale1_enabled)
        self._strat_soros_gale_level_up_on.currentIndexChanged.connect(self._save_strategy_soros_gale_level_up_on)
        self._strat_gale1_bonus_percent.valueChanged.connect(self._save_strategy_gale1_bonus_percent)
        self._strat_gale1_puma_crypto_early.valueChanged.connect(self._save_strategy_gale1_puma_crypto_early)
        self._strat_gale1_puma_normal_early.valueChanged.connect(self._save_strategy_gale1_puma_normal_early)
        self._strat_recovery_enabled.toggled.connect(self._save_strategy_recovery_enabled)
        self._strat_accept_otc.toggled.connect(self._save_strategy_accept_otc)
        self._strat_asset_name_ocr_confirm.toggled.connect(self._save_strategy_asset_name_ocr_confirm)
        self._strat_first_half_hour_only.toggled.connect(self._save_strategy_first_half_hour_only)
        self._strat_single_active_mode.toggled.connect(self._save_strategy_single_active_mode)
        self._strat_single_active_skip_asset.toggled.connect(self._save_strategy_single_active_actions)
        self._strat_single_active_skip_expiry.toggled.connect(self._save_strategy_single_active_actions)
        self._strat_single_active_value_only.toggled.connect(self._save_strategy_single_active_actions)
        self._strat_single_active_ignore_timer_ocr.toggled.connect(self._save_strategy_single_active_actions)
        self._strat_single_active_internal_timer.toggled.connect(self._save_strategy_single_active_actions)
        self._strat_tf_pref.currentIndexChanged.connect(self._save_strategy_tf_pref)
        self._strat_signal_source_filter.currentIndexChanged.connect(self._save_strategy_signal_source_filter)
        if self._strat_signal_source_filter.lineEdit() is not None:
            self._strat_signal_source_filter.lineEdit().editingFinished.connect(self._save_strategy_signal_source_filter)
        self._strat_stop_win.valueChanged.connect(self._save_strategy_targets)
        self._strat_stop_loss.valueChanged.connect(self._save_strategy_targets)
        self._strat_payout_percent.valueChanged.connect(self._save_strategy_payout_percent)

    def _build_tab_strategy_credentials(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        header = QtWidgets.QLabel("Credenciais WhatsApp do Soros Gale")
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #3F51B5; margin-bottom: 10px;")
        lay.addWidget(header)

        info = QtWidgets.QLabel(
            "Estas credenciais ficam salvas no próprio robô e são usadas para enviar o status do ciclo "
            "Soros Gale sem depender do MT5 Log Publisher."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #555;")
        lay.addWidget(info)

        form = QtWidgets.QFormLayout()

        self._strat_whatsapp_numbers = QtWidgets.QLineEdit()
        self._strat_whatsapp_numbers.setPlaceholderText("5599999999999,5511999999999")
        form.addRow("Números WhatsApp:", self._strat_whatsapp_numbers)

        self._strat_zapi_base_url = QtWidgets.QLineEdit()
        self._strat_zapi_base_url.setPlaceholderText("https://gcsoftwares.com/api/zapi/send")
        form.addRow("ZAPI Base URL:", self._strat_zapi_base_url)

        self._strat_zapi_verify_ssl = QtWidgets.QCheckBox("Validar SSL no envio do WhatsApp")
        form.addRow("", self._strat_zapi_verify_ssl)

        self._strat_zapi_instance_id = QtWidgets.QLineEdit()
        form.addRow("ZAPI Instance ID:", self._strat_zapi_instance_id)

        self._strat_zapi_instance_token = QtWidgets.QLineEdit()
        self._strat_zapi_instance_token.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("ZAPI Instance Token:", self._strat_zapi_instance_token)

        self._strat_zapi_client_token = QtWidgets.QLineEdit()
        self._strat_zapi_client_token.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("ZAPI Client Token:", self._strat_zapi_client_token)

        lay.addLayout(form)
        credentials_buttons = QtWidgets.QHBoxLayout()
        self._btn_import_strategy_credentials = QtWidgets.QPushButton("Importar Credenciais")
        self._btn_export_strategy_credentials = QtWidgets.QPushButton("Exportar Credenciais")
        credentials_buttons.addWidget(self._btn_import_strategy_credentials)
        credentials_buttons.addWidget(self._btn_export_strategy_credentials)
        credentials_buttons.addStretch(1)
        lay.addLayout(credentials_buttons)
        lay.addStretch(1)
        self._tabs.addTab(w, "Credenciais WhatsApp")

        self._strat_whatsapp_numbers.editingFinished.connect(self._save_strategy_whatsapp_settings)
        self._strat_zapi_base_url.editingFinished.connect(self._save_strategy_whatsapp_settings)
        self._strat_zapi_verify_ssl.toggled.connect(self._save_strategy_whatsapp_settings)
        self._strat_zapi_instance_id.editingFinished.connect(self._save_strategy_whatsapp_settings)
        self._strat_zapi_instance_token.editingFinished.connect(self._save_strategy_whatsapp_settings)
        self._strat_zapi_client_token.editingFinished.connect(self._save_strategy_whatsapp_settings)
        self._btn_import_strategy_credentials.clicked.connect(self._import_strategy_whatsapp_credentials)
        self._btn_export_strategy_credentials.clicked.connect(self._export_strategy_whatsapp_credentials)

    def _build_tab_meta_dias(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        header = QtWidgets.QLabel("Gestão Meta em dias — de X até Y em N dias")
        header.setStyleSheet("font-size: 14px; font-weight: bold;")
        lay.addWidget(header)
        tip = QtWidgets.QLabel(
            "Informe banca inicial, meta final e dias. O robô calcula %/dia e valor da mão "
            "(mão + soros; Gale 1 conta como 1 operação). Ops/dia = 0 → opera até bater a meta do dia. "
            "Ao bater a meta do dia, desliga e no dia seguinte religa sozinho (WhatsApp incluso)."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #666;")
        lay.addWidget(tip)

        form = QtWidgets.QFormLayout()
        self._meta_bank_initial = QtWidgets.QDoubleSpinBox()
        self._meta_bank_initial.setRange(1.0, 10_000_000.0)
        self._meta_bank_initial.setDecimals(2)
        self._meta_bank_initial.setValue(1000.0)
        form.addRow("Banca inicial ($):", self._meta_bank_initial)

        self._meta_bank_target = QtWidgets.QDoubleSpinBox()
        self._meta_bank_target.setRange(1.0, 10_000_000.0)
        self._meta_bank_target.setDecimals(2)
        self._meta_bank_target.setValue(2000.0)
        form.addRow("Meta final ($):", self._meta_bank_target)

        self._meta_days = QtWidgets.QSpinBox()
        self._meta_days.setRange(1, 3650)
        self._meta_days.setValue(30)
        form.addRow("Quantidade de dias:", self._meta_days)

        self._meta_ops_per_day = QtWidgets.QSpinBox()
        self._meta_ops_per_day.setRange(0, 500)
        self._meta_ops_per_day.setValue(0)
        self._meta_ops_per_day.setSpecialValueText("Até bater a meta")
        self._meta_ops_per_day.setToolTip(
            "0 = sem limite de ops; opera até atingir a meta do dia.\n"
            "Se > 0, o valor da mão é calculado para essa quantidade de operações/dia."
        )
        form.addRow("Operações por dia:", self._meta_ops_per_day)
        lay.addLayout(form)

        btns = QtWidgets.QHBoxLayout()
        self._btn_meta_calc = QtWidgets.QPushButton("Recalcular plano")
        self._btn_meta_start = QtWidgets.QPushButton("Usar esta gestão e iniciar plano")
        self._btn_meta_start.setStyleSheet("background-color: #1976D2; color: white; font-weight: bold;")
        btns.addWidget(self._btn_meta_calc)
        btns.addWidget(self._btn_meta_start)
        btns.addStretch(1)
        lay.addLayout(btns)

        self._meta_report = QtWidgets.QPlainTextEdit()
        self._meta_report.setReadOnly(True)
        self._meta_report.setMinimumHeight(220)
        lay.addWidget(self._meta_report)
        lay.addStretch(1)
        self._tabs.addTab(w, "Gestão Meta Dias")

        self._btn_meta_calc.clicked.connect(self._recalc_meta_dias_plan)
        self._btn_meta_start.clicked.connect(self._start_meta_dias_plan)

    def _meta_dias_inputs(self) -> tuple[float, float, int, int]:
        bank0 = max(1.0, float(self._meta_bank_initial.value()))
        target = max(bank0, float(self._meta_bank_target.value()))
        days = max(1, int(self._meta_days.value()))
        ops = max(0, int(self._meta_ops_per_day.value()))
        return bank0, target, days, ops

    def _recalc_meta_dias_plan(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import _meta_dias_build_plan_kv, _meta_dias_daily_pct

            bank0, target, days, ops = self._meta_dias_inputs()
            cfg = load_config(self._config_path)
            payout = float(getattr(cfg, "payout", 0.85) or 0.85)
            kv = _meta_dias_build_plan_kv(
                bank_initial=bank0,
                bank_target=target,
                days=days,
                ops_per_day=ops,
                payout_rate=payout,
                reset_progress=False,
            )
            daily_pct = _meta_dias_daily_pct(bank0, target, days)
            self._meta_report.setPlainText(
                "Prévia do plano (ainda não iniciado)\n"
                f"- Banca inicial: $ {bank0:.2f}\n"
                f"- Meta final: $ {target:.2f}\n"
                f"- Dias: {days}\n"
                f"- Ops/dia: {'até a meta' if ops <= 0 else ops}\n"
                f"- % necessário por dia (composto): {daily_pct * 100:.3f}%\n"
                f"- Meta do 1º dia: $ {float(kv['meta_day_goal']):.2f}\n"
                f"- Mão base calculada: $ {float(kv['meta_base_stake']):.2f}\n"
                "- Clique em 'Usar esta gestão e iniciar plano' para gravar e zerar o andamento."
            )
            self._append_ui_log(
                f"[ui] Meta Dias prévia: {daily_pct * 100:.3f}%/dia | mão $ {float(kv['meta_base_stake']):.2f}"
            )
        except Exception as e:
            logger.error("Erro ao recalcular Meta Dias: %s", e)
            self._append_ui_log(f"[ui] erro ao recalcular Meta Dias: {e}")

    def _start_meta_dias_plan(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import _meta_dias_build_plan_kv

            bank0, target, days, ops = self._meta_dias_inputs()
            cfg = load_config(self._config_path)
            payout = float(getattr(cfg, "payout", 0.85) or 0.85)
            kv = _meta_dias_build_plan_kv(
                bank_initial=bank0,
                bank_target=target,
                days=days,
                ops_per_day=ops,
                payout_rate=payout,
                reset_progress=True,
            )
            # Mantém a estratégia ligada se já estava; só troca o modo/plano.
            kv["enabled"] = bool(getattr(cfg.strategy_state, "enabled", False))
            self._editor.save_strategy_state_kv(kv)
            self._strat_management_mode.blockSignals(True)
            self._strat_management_mode.setCurrentIndex(3)
            self._strat_management_mode.blockSignals(False)
            self._update_strategy_rules_text()
            self._refresh_strategy_state()
            self._append_ui_log(
                f"[ui] Meta Dias iniciada: $ {bank0:.2f} → $ {target:.2f} em {days} dias | "
                f"mão $ {float(kv['meta_base_stake']):.2f}"
            )
        except Exception as e:
            logger.error("Erro ao iniciar Meta Dias: %s", e)
            self._append_ui_log(f"[ui] erro ao iniciar Meta Dias: {e}")

    def _refresh_meta_dias_tab(self) -> None:
        if not hasattr(self, "_meta_report"):
            return
        try:
            from .config import load_config

            cfg = load_config(self._config_path)
            st = cfg.strategy_state
            self._meta_bank_initial.blockSignals(True)
            self._meta_bank_initial.setValue(float(getattr(st, "meta_bank_initial", 1000.0) or 1000.0))
            self._meta_bank_initial.blockSignals(False)
            self._meta_bank_target.blockSignals(True)
            self._meta_bank_target.setValue(float(getattr(st, "meta_bank_target", 2000.0) or 2000.0))
            self._meta_bank_target.blockSignals(False)
            self._meta_days.blockSignals(True)
            self._meta_days.setValue(int(getattr(st, "meta_days", 30) or 30))
            self._meta_days.blockSignals(False)
            self._meta_ops_per_day.blockSignals(True)
            self._meta_ops_per_day.setValue(int(getattr(st, "meta_ops_per_day", 0) or 0))
            self._meta_ops_per_day.blockSignals(False)

            if str(getattr(st, "strategy_mode", "") or "") != "meta_dias":
                self._meta_report.setPlainText(
                    "Modo atual não é 'Meta em dias'.\n"
                    "Ajuste os valores e clique em 'Usar esta gestão e iniciar plano',\n"
                    "ou selecione 'Meta em dias' na aba Estratégias."
                )
                return

            bank0 = float(getattr(st, "meta_bank_initial", 0) or 0)
            target = float(getattr(st, "meta_bank_target", 0) or 0)
            bank = float(getattr(st, "meta_current_bank", bank0) or bank0)
            day_profit = float(getattr(st, "meta_day_profit", 0) or 0)
            day_goal = float(getattr(st, "meta_day_goal", 0) or 0)
            day_pct = float(getattr(st, "meta_day_pct", 0) or 0)
            day_ops = int(getattr(st, "meta_day_ops", 0) or 0)
            ops_day = int(getattr(st, "meta_ops_per_day", 0) or 0)
            day_idx = int(getattr(st, "meta_day_index", 1) or 1)
            days = int(getattr(st, "meta_days", 30) or 30)
            base = float(getattr(st, "meta_base_stake", st.current_stake) or 0)
            day_done = bool(getattr(st, "meta_daily_done", False))
            plan_done = bool(getattr(st, "meta_plan_done", False))
            phase = "mão soros" if bool(getattr(st, "meta_soros_pending", False)) else (
                "aguardando gale" if bool(getattr(st, "meta_awaiting_gale", False)) else "mão base"
            )
            day_fill = 0.0 if day_goal <= 0 else (day_profit / day_goal) * 100.0
            total_need = max(0.01, target - bank0)
            total_fill = ((bank - bank0) / total_need) * 100.0
            status = "em andamento"
            if plan_done:
                status = "META TOTAL ATINGIDA — pausado"
            elif day_done:
                status = "meta do dia atingida — religa sozinho no próximo dia"
            ops_txt = f"{day_ops}" + (f"/{ops_day}" if ops_day > 0 else " (sem limite)")
            self._meta_report.setPlainText(
                "RELATÓRIO — Meta em dias\n"
                f"Status: {status}\n"
                f"Plano: $ {bank0:.2f} → $ {target:.2f} em {days} dias\n"
                f"Dia atual: {day_idx}/{days} | fase: {phase}\n"
                f"Meta do dia: $ {day_profit:.2f} / $ {day_goal:.2f} ({day_fill:.1f}%)\n"
                f"% do dia (composto): {day_pct * 100:.3f}%\n"
                f"Operações do dia: {ops_txt}\n"
                f"Banca atual: $ {bank:.2f}\n"
                f"Progresso total: {total_fill:.1f}% ($ {bank - bank0:.2f} de $ {total_need:.2f})\n"
                f"Próxima mão base: $ {base:.2f}\n"
                f"Próxima entrada: $ {float(st.current_stake):.2f}\n"
                f"Descrição: {st.next_step_description}"
            )
        except Exception as e:
            logger.error("Erro ao atualizar aba Meta Dias: %s", e)

    def _save_strategy_gale1_enabled(self) -> None:
        try:
            val = bool(self._strat_gale1_enabled.isChecked())
            self._editor.save_strategy_state_kv({"gale1_enabled": val})
            self._sync_gale1_options_enabled()
            self._update_strategy_rules_text()
            self._append_ui_log(f"[ui] gale 1 {'ativado' if val else 'desativado'}")
        except Exception as e:
            logger.error("Erro ao salvar gale1_enabled via UI: %s", e)

    def _get_soros_gale_level_up_on(self) -> str:
        try:
            value = str(self._strat_soros_gale_level_up_on.currentData() or "").strip().lower()
        except Exception:
            value = ""
        return "gale_loss_only" if value == "gale_loss_only" else "every_loss"

    def _sync_gale1_options_enabled(self) -> None:
        try:
            gale1_on = bool(self._strat_gale1_enabled.isChecked())
            self._strat_gale1_bonus_percent.setEnabled(gale1_on)
            self._strat_gale1_puma_crypto_early.setEnabled(gale1_on)
            self._strat_gale1_puma_normal_early.setEnabled(gale1_on)
            self._strat_soros_gale_level_up_on.setEnabled(
                gale1_on and self._get_strategy_management_mode() == "soros_gale"
            )
        except Exception:
            pass

    def _sync_soros_gale_level_up_on_enabled(self) -> None:
        self._sync_gale1_options_enabled()

    def _save_strategy_soros_gale_level_up_on(self) -> None:
        try:
            val = self._get_soros_gale_level_up_on()
            self._editor.save_strategy_state_kv({"soros_gale_level_up_on": val})
            self._update_strategy_rules_text()
            label = (
                "somente LOSS na reentrada (Gale 1)"
                if val == "gale_loss_only"
                else "a cada LOSS"
            )
            self._append_ui_log(f"[ui] subida de nível Soros Gale: {label}")
        except Exception as e:
            logger.error("Erro ao salvar soros_gale_level_up_on via UI: %s", e)

    def _save_strategy_gale1_bonus_percent(self) -> None:
        try:
            val = max(0.0, float(self._strat_gale1_bonus_percent.value()))
            self._editor.save_strategy_state_kv({"gale1_stake_bonus_percent": val})
            self._update_strategy_rules_text()
            self._append_ui_log(f"[ui] bônus da reentrada (Gale 1): {val:.2f}%")
        except Exception as e:
            logger.error("Erro ao salvar gale1_stake_bonus_percent via UI: %s", e)

    def _save_strategy_gale1_puma_crypto_early(self) -> None:
        try:
            val = max(1, min(30, int(self._strat_gale1_puma_crypto_early.value())))
            self._editor.save_strategy_state_kv({"gale1_puma_early_crypto_seconds": val})
            self._append_ui_log(f"[ui] PUMA Gale antecipação cripto/híbrida: {val}s")
        except Exception as e:
            logger.error("Erro ao salvar gale1_puma_early_crypto_seconds via UI: %s", e)

    def _save_strategy_gale1_puma_normal_early(self) -> None:
        try:
            val = max(1, min(15, int(self._strat_gale1_puma_normal_early.value())))
            self._editor.save_strategy_state_kv({"gale1_puma_early_normal_seconds": val})
            self._append_ui_log(f"[ui] PUMA Gale antecipação normal: {val}s")
        except Exception as e:
            logger.error("Erro ao salvar gale1_puma_early_normal_seconds via UI: %s", e)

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

    def _save_strategy_asset_name_ocr_confirm(self) -> None:
        try:
            val = bool(self._strat_asset_name_ocr_confirm.isChecked())
            self._editor.save_gui_kv({"asset_name_ocr_confirm_enabled": val})
            if hasattr(self, "_asset_name_ocr_confirm_enabled"):
                try:
                    self._asset_name_ocr_confirm_enabled.blockSignals(True)
                    self._asset_name_ocr_confirm_enabled.setChecked(val)
                    self._asset_name_ocr_confirm_enabled.blockSignals(False)
                except Exception:
                    pass
            self._append_ui_log(
                f"[ui] confirmação OCR do nome do ativo {'ativada' if val else 'desativada'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar asset_name_ocr_confirm_enabled via UI da estratégia: %s", e)

    def _save_asset_require_symbol_match(self) -> None:
        try:
            val = bool(self._asset_require_symbol_match.isChecked())
            self._editor.save_gui_kv({"asset_require_symbol_match": val})
            self._append_ui_log(
                f"[ui] match OCR do nome no resultado da busca IQ {'ativado' if val else 'desativado'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar asset_require_symbol_match via UI: %s", e)

    def _save_strategy_first_half_hour_only(self) -> None:
        try:
            val = bool(self._strat_first_half_hour_only.isChecked())
            self._editor.save_strategy_state_kv({"first_half_hour_only": val})
            self._append_ui_log(
                f"[ui] filtro 30min/h {'ativado' if val else 'desativado'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar first_half_hour_only via UI: %s", e)

    def _save_strategy_single_active_mode(self) -> None:
        try:
            val = bool(self._strat_single_active_mode.isChecked())
            self._editor.save_strategy_state_kv({"single_active_mode": val})
            self._append_ui_log(
                f"[ui] modo ativo unico {'ativado' if val else 'desativado'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar single_active_mode via UI: %s", e)

    def _save_strategy_single_active_actions(self) -> None:
        try:
            kv = {
                "single_active_skip_asset_selection": bool(self._strat_single_active_skip_asset.isChecked()),
                "single_active_skip_expiry_selection": bool(self._strat_single_active_skip_expiry.isChecked()),
                "single_active_prepare_value_only": bool(self._strat_single_active_value_only.isChecked()),
                "single_active_ignore_timer_ocr": bool(self._strat_single_active_ignore_timer_ocr.isChecked()),
                "single_active_use_internal_result_timer": bool(self._strat_single_active_internal_timer.isChecked()),
            }
            self._editor.save_strategy_state_kv(kv)
            self._append_ui_log(
                "[ui] acoes do modo ativo unico salvas: "
                f"ativo={'on' if kv['single_active_skip_asset_selection'] else 'off'} | "
                f"tempo={'on' if kv['single_active_skip_expiry_selection'] else 'off'} | "
                f"valor={'on' if kv['single_active_prepare_value_only'] else 'off'} | "
                f"ocr_timer={'off' if kv['single_active_ignore_timer_ocr'] else 'on'} | "
                f"timer_interno={'on' if kv['single_active_use_internal_result_timer'] else 'off'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar acoes single_active via UI: %s", e)

    def _save_strategy_tf_pref(self) -> None:
        try:
            idx = int(self._strat_tf_pref.currentIndex())
            mapping = {0: "auto", 1: "m1", 2: "m5", 3: "m15"}
            val = mapping.get(idx, "auto")
            self._editor.save_strategy_state_kv({"timeframe_preference": val})
            self._append_ui_log(f"[ui] tempo da operação: {val}")
        except Exception as e:
            logger.error("Erro ao salvar timeframe_preference via UI: %s", e)

    def _save_copy_trader_broker(self) -> None:
        try:
            broker = str(self._copy_trader_broker.currentData() or "iq_option").strip().lower()
            if broker not in {"iq_option", "puma", "quotex"}:
                broker = "iq_option"
            self._editor.save_gui_kv({"copy_trader_broker": broker})
            broker_label = "IQ OPTION"
            if broker == "puma":
                broker_label = "PUMA"
            elif broker == "quotex":
                broker_label = "QUOTEX"
            self._append_ui_log(f"[ui] corretora do copy trader salva: {broker_label}")
        except Exception as e:
            logger.error("Erro ao salvar copy_trader_broker via UI: %s", e)

    def _save_asset_use_options_flow_toggle(self) -> None:
        try:
            enabled = bool(self._asset_use_options_flow.isChecked())
            self._editor.save_gui_kv({"asset_use_options_flow": enabled})
            self._append_ui_log(
                "[ui] fluxo Opções > Digital/Binárias "
                + ("ativado" if enabled else "desativado")
            )
        except Exception as e:
            logger.error("Erro ao salvar asset_use_options_flow via UI: %s", e)

    def _save_strategy_signal_source_filter(self) -> None:
        try:
            val = str(self._strat_signal_source_filter.currentText() or "").strip()
            self._editor.save_strategy_state_kv({"signal_source_filter": val})
            self._append_ui_log(
                f"[ui] fonte dos sinais: {val if val else 'todas'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar signal_source_filter via UI: %s", e)

    def _build_strategy_cycle_defaults(
        self,
        initial_val: float,
        strategy_mode: str | None = None,
        soros_gale_enabled: bool | None = None,
        soros_gale_levels: int | None = None,
    ) -> dict[str, Any]:
        mode = (
            self._get_strategy_management_mode()
            if strategy_mode is None
            else str(strategy_mode or "").strip().lower()
        )
        if mode not in {"classic", "soros_gale", "soros_100", "meta_dias"}:
            mode = "soros_gale" if bool(soros_gale_enabled) else "classic"
        sg_enabled = mode == "soros_gale"
        sg_levels = max(
            1,
            int(
                self._strat_soros_gale_levels.value()
                if soros_gale_levels is None
                else soros_gale_levels
            ),
        )
        kv: dict[str, Any] = {
            "strategy_mode": mode,
            "soros_gale_enabled": bool(sg_enabled),
            "current_stake": float(initial_val),
            "consecutive_losses": 0,
            "consecutive_wins": 0,
            "soros_pending": False,
            "soros100_negative_cycles": 0,
            "soros100_pending": False,
            "recovery_mode": False,
            "recovery_step": 0,
            "total_loss_sum": 0.0,
            "last_result": "",
            "soros_gale_current_level": 1,
            "soros_gale_current_hand": 1,
            "meta_soros_pending": False,
            "meta_awaiting_gale": False,
            "meta_daily_done": False,
            "meta_plan_done": False,
        }
        if sg_enabled:
            kv["next_step_description"] = f"Soros Gale: Nível 1/{sg_levels} - aguardando 1a mão"
        elif mode == "soros_100":
            kv["next_step_description"] = "Soros 100%: aguardando mão base"
        elif mode == "meta_dias":
            kv["next_step_description"] = "Meta em dias: configure e inicie o plano na aba Gestão Meta Dias"
        else:
            kv["next_step_description"] = "Ciclo resetado - Primeira entrada"
        return kv

    def _get_strategy_management_mode(self) -> str:
        try:
            value = str(self._strat_management_mode.currentData() or "").strip().lower()
        except Exception:
            value = ""
        if value not in {"classic", "soros_gale", "soros_100", "meta_dias"}:
            value = "classic"
        return value

    def _save_strategy_management_mode(self) -> None:
        try:
            mode = self._get_strategy_management_mode()
            initial_val = float(self._strat_initial_stake.value())
            levels_val = max(1, int(self._strat_soros_gale_levels.value()))
            kv = {
                "strategy_mode": mode,
                "soros_gale_enabled": mode == "soros_gale",
                "session_profit": 0.0,
            }
            kv.update(
                self._build_strategy_cycle_defaults(
                    initial_val,
                    strategy_mode=mode,
                    soros_gale_levels=levels_val,
                )
            )
            self._editor.save_strategy_state_kv(kv)
            self._update_strategy_rules_text()
            self._refresh_strategy_state()
            try:
                self._refresh_meta_dias_tab()
            except Exception:
                pass
            mode_label = "Clássica"
            if mode == "soros_gale":
                mode_label = "Soros Gale"
            elif mode == "soros_100":
                mode_label = "Soros 100%"
            elif mode == "meta_dias":
                mode_label = "Meta em dias"
            self._append_ui_log(f"[ui] gestão selecionada: {mode_label}")
        except Exception as e:
            logger.error("Erro ao salvar strategy_mode via UI: %s", e)

    def _save_strategy_soros_gale_enabled(self) -> None:
        try:
            val = bool(self._strat_soros_gale_enabled.isChecked())
            initial_val = float(self._strat_initial_stake.value())
            levels_val = int(self._strat_soros_gale_levels.value())
            kv = {
                "strategy_mode": "soros_gale" if val else "classic",
                "soros_gale_enabled": val,
                "soros_gale_levels": max(1, levels_val),
            }
            kv.update(
                self._build_strategy_cycle_defaults(
                    initial_val,
                    strategy_mode=("soros_gale" if val else "classic"),
                    soros_gale_enabled=val,
                    soros_gale_levels=levels_val,
                )
            )
            self._editor.save_strategy_state_kv(kv)
            self._update_strategy_rules_text()
            self._refresh_strategy_state()
            self._append_ui_log(
                f"[ui] Soros Gale {'ativado' if val else 'desativado'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar soros_gale_enabled via UI: %s", e)

    def _save_strategy_soros_gale_levels(self) -> None:
        try:
            val = max(1, int(self._strat_soros_gale_levels.value()))
            kv = {"soros_gale_levels": val}
            if self._get_strategy_management_mode() == "soros_gale":
                kv.update(
                    self._build_strategy_cycle_defaults(
                        float(self._strat_initial_stake.value()),
                        strategy_mode="soros_gale",
                        soros_gale_enabled=True,
                        soros_gale_levels=val,
                    )
                )
            self._editor.save_strategy_state_kv(kv)
            self._update_strategy_rules_text()
            self._refresh_strategy_state()
            self._append_ui_log(f"[ui] níveis do Soros Gale: {val}")
        except Exception as e:
            logger.error("Erro ao salvar soros_gale_levels via UI: %s", e)

    def _save_strategy_payout_percent(self) -> None:
        try:
            payout_percent = max(0.0, float(self._strat_payout_percent.value()))
            payout_rate = float(payout_percent / 100.0)
            self._editor.save_bot_kv({"payout": payout_rate})
            self._update_strategy_rules_text()
            self._refresh_strategy_state()
            self._append_ui_log(
                f"[ui] payout da Soros Gale atualizado para {payout_percent:.2f}%"
            )
        except Exception as e:
            logger.error("Erro ao salvar payout da Soros Gale via UI: %s", e)

    def _update_strategy_rules_text(self) -> None:
        strategy_mode = self._get_strategy_management_mode()
        recovery_enabled = False
        soros_gale_levels = 1
        payout_percent = 85.0
        try:
            recovery_enabled = bool(self._strat_recovery_enabled.isChecked())
        except Exception:
            recovery_enabled = False
        try:
            soros_gale_levels = max(1, int(self._strat_soros_gale_levels.value()))
        except Exception:
            soros_gale_levels = 1
        try:
            payout_percent = float(self._strat_payout_percent.value())
        except Exception:
            payout_percent = 85.0

        if strategy_mode == "soros_gale":
            level_up_on = "every_loss"
            try:
                level_up_on = self._get_soros_gale_level_up_on()
            except Exception:
                level_up_on = "every_loss"
            gale1_on = False
            try:
                gale1_on = bool(self._strat_gale1_enabled.isChecked())
            except Exception:
                gale1_on = False
            gale1_bonus = 20.0
            try:
                gale1_bonus = max(0.0, float(self._strat_gale1_bonus_percent.value()))
            except Exception:
                gale1_bonus = 20.0
            if gale1_on and level_up_on == "gale_loss_only":
                level_rule = (
                    "3. Com reentrada ligada e 'somente LOSS na reentrada': LOSS na entrada "
                    f"NÃO sobe o nível (reentrada = mão + {gale1_bonus:.0f}%); "
                    "só sobe se a reentrada também der LOSS.\n"
                )
                reentry_rule = (
                    f"8. Com 'Ativar Reentrada (Gale 1)' ligado: após LOSS na entrada o robô "
                    f"clica CALL/PUT de novo com a mão perdida + {gale1_bonus:.0f}%. "
                    "Se a reentrada ganhar, mantém o nível; se perder, sobe de nível.\n"
                )
            elif gale1_on:
                level_rule = (
                    f"3. Se houver LOSS em qualquer mão/entrada, o robô sobe para o próximo nível "
                    f"até o máximo de {soros_gale_levels} nível(is). "
                    f"A reentrada imediata usa a mão perdida + {gale1_bonus:.0f}%.\n"
                )
                reentry_rule = (
                    f"8. Com 'Ativar Reentrada (Gale 1)' ligado, após LOSS o robô clica CALL/PUT de novo "
                    f"(mesmo ativo) com mão + {gale1_bonus:.0f}%. "
                    "Se a reentrada estiver desligada, espera o próximo sinal.\n"
                )
            else:
                level_rule = (
                    f"3. Se houver LOSS em qualquer mão, o robô sobe para o próximo nível "
                    f"até o máximo de {soros_gale_levels} nível(is).\n"
                )
                reentry_rule = (
                    "8. Com 'Ativar Reentrada (Gale 1)' ligado, após LOSS o robô clica CALL/PUT de novo na hora (mesmo ativo) "
                    f"com a mão perdida + bônus configurado.\n"
                )
            self._strat_rules_info.setText(
                "Regras da Estratégia Soros Gale:\n"
                "1. A 1a mão do nível 1 usa o valor inicial configurado.\n"
                f"2. Se WIN na 1a mão, a 2a mão do mesmo nível usa valor + lucro do payout configurado ({payout_percent:.2f}%).\n"
                f"{level_rule}"
                "4. Se houver LOSS na 2a mão, a perda líquida do nível continua sendo a 1a mão daquele nível.\n"
                "5. A 1a mão do próximo nível é calculada como metade do prejuízo acumulado das 1as mãos perdidas.\n"
                "6. Se vencer a 2a mão, fecha um nível completo no gain, volta para o nível 1 e continua operando.\n"
                "7. Se perder no último nível configurado, aceita o stop dos níveis, reinicia do nível 1 e continua operando.\n"
                f"{reentry_rule}"
                "9. O robô só para se atingir a Meta de Win/Loss da sessão, quando essas metas estiverem configuradas.\n"
                "10. Quando este modo está ativo, a mão de Soros/Recuperação antiga não é usada."
            )
            return

        if strategy_mode == "soros_100":
            self._strat_rules_info.setText(
                "Regras da Estratégia Soros 100%:\n"
                "1. A mão base começa com o valor inicial configurado.\n"
                f"2. Se WIN na mão base, a próxima entrada usa o retorno completo da operação (valor + payout de {payout_percent:.2f}%).\n"
                "3. Se WIN na mão Soros, o robô volta para a mão base.\n"
                "4. Se LOSS na mão base ou na mão Soros, conta 1 ciclo negativo.\n"
                "5. Do 1o ao 4o ciclo negativo a mão base fica no valor inicial.\n"
                "6. Do 5o ao 6o ciclo negativo a mão base sobe para 150% do valor inicial.\n"
                "7. Do 7o ao 8o ciclo negativo a mão base sobe para 200% do valor inicial.\n"
                "8. Ao atingir 8 ciclos negativos, a gestão para e o robô desliga a estratégia.\n"
                "9. Quando este modo está ativo, Recuperação, Soros antigo e Soros Gale não são usados."
            )
            return

        if strategy_mode == "meta_dias":
            gale1_on = False
            try:
                gale1_on = bool(self._strat_gale1_enabled.isChecked())
            except Exception:
                gale1_on = False
            self._strat_rules_info.setText(
                "Regras da Gestão Meta em dias:\n"
                "1. Informe banca inicial, meta final e quantidade de dias na aba 'Gestão Meta Dias'.\n"
                "2. O robô calcula o % necessário por dia (juros compostos) e a mão base.\n"
                "3. Cada operação = mão normal + mão de soros (se WIN na base).\n"
                "4. Com Gale 1 ligado, a reentrada (2 cliques no PUMA) ainda conta como 1 operação.\n"
                "5. Se ops/dia estiver definido, o valor da mão considera essa quantidade; "
                "se for 0, opera até bater a meta do dia.\n"
                "6. Ao bater a meta do dia (ou a total), o robô DESLIGA a estratégia, "
                "para o websocket e envia WhatsApp avisando.\n"
                f"7. Gale 1 está {'ligado' if gale1_on else 'desligado'} na aba Estratégias.\n"
                "8. O andamento diário/total entra em cada mensagem de resultado no WhatsApp.\n"
                "9. No próximo dia o robô RELIGA SOZINHO (estratégia + Copy Trader) "
                "e avisa no WhatsApp — deixe o Manager aberto ou o processo do Copy Trader rodando."
            )
            return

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
            f"{item7}\n"
            "8. Com 'Ativar Reentrada (Gale 1)' ligado, após LOSS o robô clica CALL/PUT de novo na hora no mesmo ativo "
            f"com a mão perdida + bônus configurado (padrão 20%)."
        )

    def _round_money(self, value: float) -> float:
        return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    def _build_soros_gale_cycle_preview(
        self,
        *,
        initial_stake: float,
        payout_rate: float,
        max_levels: int,
        current_level: int,
        current_hand: int,
    ) -> str:
        safe_initial = max(0.01, float(initial_stake))
        safe_payout = max(0.0, float(payout_rate))
        safe_levels = max(1, int(max_levels))
        safe_level = max(1, min(safe_levels, int(current_level)))
        safe_hand = 2 if int(current_hand) >= 2 else 1

        lines = [">> = nível atual"]
        accumulated_failed_first_hands = 0.0
        for level in range(1, safe_levels + 1):
            if level == 1:
                m1 = self._round_money(safe_initial)
            else:
                m1 = self._round_money(accumulated_failed_first_hands / 2.0)
            lucro1 = self._round_money(m1 * safe_payout)
            m2 = self._round_money(m1 + lucro1)
            marker = ">>" if level == safe_level else "  "
            hand_tag = f" <mão {safe_hand}>" if level == safe_level else ""
            lines.append(
                f"{marker} N{level:02d}: M1 $ {m1:>7.2f} | M2 $ {m2:>7.2f} | risco $ {m1:>7.2f}{hand_tag}"
            )
            accumulated_failed_first_hands += m1
        return "\n".join(lines)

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

    def _save_strategy_allow_overlap_trades(self) -> None:
        try:
            allow_overlap = bool(self._strat_allow_overlap_trades.isChecked())
            self._editor.save_gui_kv({"prevent_overlapping_trades": not allow_overlap})
            self._append_ui_log(
                f"[ui] sobreposição de operações {'ativada' if allow_overlap else 'desativada'}"
            )
        except Exception as e:
            logger.error("Erro ao salvar prevent_overlapping_trades via UI: %s", e)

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
            strategy_mode = str(getattr(state, "strategy_mode", "") or "").strip().lower()
            if strategy_mode not in {"classic", "soros_gale", "soros_100"}:
                strategy_mode = "soros_gale" if bool(getattr(state, "soros_gale_enabled", False)) else "classic"

            if strategy_mode == "soros_gale":
                kv_strat.update(
                    self._build_strategy_cycle_defaults(
                        val,
                        strategy_mode="soros_gale",
                        soros_gale_enabled=True,
                        soros_gale_levels=int(getattr(state, "soros_gale_levels", 1)),
                    )
                )
            elif strategy_mode == "soros_100":
                current_negative_cycles = max(0, int(getattr(state, "soros100_negative_cycles", 0)))
                if current_negative_cycles >= 6:
                    current_base = val * 2.0
                elif current_negative_cycles >= 4:
                    current_base = val * 1.5
                else:
                    current_base = val
                if bool(getattr(state, "soros100_pending", False)):
                    payout_rate = float(getattr(cfg, "payout", 0.85) or 0.85)
                    kv_strat["current_stake"] = self._round_money(current_base * (1.0 + payout_rate))
                    kv_strat["next_step_description"] = "Soros 100%: valor base atualizado e mão Soros recalculada"
                else:
                    kv_strat["current_stake"] = self._round_money(current_base)
                    kv_strat["next_step_description"] = "Soros 100%: valor base atualizado"
            elif float(state.current_stake) == float(state.initial_stake) or state.current_stake <= 0:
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

    def _save_strategy_whatsapp_settings(self) -> None:
        try:
            self._editor.save_gui_kv(
                {
                    "soros_gale_whatsapp_numbers_csv": self._strat_whatsapp_numbers.text().strip(),
                    "soros_gale_zapi_base_url": self._strat_zapi_base_url.text().strip(),
                    "soros_gale_zapi_verify_ssl": bool(self._strat_zapi_verify_ssl.isChecked()),
                    "soros_gale_zapi_instance_id": self._strat_zapi_instance_id.text().strip(),
                    "soros_gale_zapi_instance_token": self._strat_zapi_instance_token.text().strip(),
                    "soros_gale_zapi_client_token": self._strat_zapi_client_token.text().strip(),
                }
            )
            self._append_ui_log("[ui] configurações locais do WhatsApp Soros Gale salvas")
        except Exception as e:
            logger.error("Erro ao salvar configurações locais do WhatsApp Soros Gale: %s", e)

    def _strategy_whatsapp_credentials_payload(self) -> dict[str, object]:
        return {
            "whatsapp_numbers": self._strat_whatsapp_numbers.text().strip(),
            "zapi_base_url": self._strat_zapi_base_url.text().strip(),
            "zapi_verify_ssl": bool(self._strat_zapi_verify_ssl.isChecked()),
            "zapi_instance_id": self._strat_zapi_instance_id.text().strip(),
            "zapi_instance_token": self._strat_zapi_instance_token.text().strip(),
            "zapi_client_token": self._strat_zapi_client_token.text().strip(),
        }

    def _export_strategy_whatsapp_credentials(self) -> None:
        target_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Exportar Credenciais WhatsApp",
            "soros_gale_whatsapp_credentials.json",
            "JSON Files (*.json)",
        )
        if not target_path:
            return

        try:
            Path(target_path).write_text(
                json.dumps(self._strategy_whatsapp_credentials_payload(), indent=2, ensure_ascii=True),
                encoding="utf-8",
            )
            self._append_ui_log(f"[ui] credenciais WhatsApp exportadas para: {target_path}")
            QtWidgets.QMessageBox.information(
                self,
                "Exportar Credenciais",
                "Credenciais exportadas com sucesso!",
            )
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao exportar credenciais WhatsApp: {e}")
            QtWidgets.QMessageBox.critical(self, "Erro", f"Falha ao exportar credenciais: {e}")

    def _import_strategy_whatsapp_credentials(self) -> None:
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Importar Credenciais WhatsApp",
            "",
            "JSON Files (*.json)",
        )
        if not file_path:
            return

        try:
            payload = json.loads(Path(file_path).read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Arquivo de credenciais inválido.")

            self._strat_whatsapp_numbers.blockSignals(True)
            self._strat_zapi_base_url.blockSignals(True)
            self._strat_zapi_verify_ssl.blockSignals(True)
            self._strat_zapi_instance_id.blockSignals(True)
            self._strat_zapi_instance_token.blockSignals(True)
            self._strat_zapi_client_token.blockSignals(True)

            self._strat_whatsapp_numbers.setText(str(payload.get("whatsapp_numbers") or ""))
            self._strat_zapi_base_url.setText(str(payload.get("zapi_base_url") or ""))
            self._strat_zapi_verify_ssl.setChecked(bool(payload.get("zapi_verify_ssl", False)))
            self._strat_zapi_instance_id.setText(str(payload.get("zapi_instance_id") or ""))
            self._strat_zapi_instance_token.setText(str(payload.get("zapi_instance_token") or ""))
            self._strat_zapi_client_token.setText(str(payload.get("zapi_client_token") or ""))

            self._strat_whatsapp_numbers.blockSignals(False)
            self._strat_zapi_base_url.blockSignals(False)
            self._strat_zapi_verify_ssl.blockSignals(False)
            self._strat_zapi_instance_id.blockSignals(False)
            self._strat_zapi_instance_token.blockSignals(False)
            self._strat_zapi_client_token.blockSignals(False)

            self._save_strategy_whatsapp_settings()
            self._append_ui_log(f"[ui] credenciais WhatsApp importadas de: {file_path}")
            QtWidgets.QMessageBox.information(
                self,
                "Importar Credenciais",
                "Credenciais importadas com sucesso!",
            )
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao importar credenciais WhatsApp: {e}")
            QtWidgets.QMessageBox.critical(self, "Erro", f"Falha ao importar credenciais: {e}")

    def _refresh_strategy_state(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            state = cfg.strategy_state
            strategy_mode = str(getattr(state, "strategy_mode", "") or "").strip().lower()
            if strategy_mode not in {"classic", "soros_gale", "soros_100", "meta_dias"}:
                strategy_mode = "soros_gale" if bool(getattr(state, "soros_gale_enabled", False)) else "classic"
            
            # Bloqueia sinais para evitar loop ao carregar do arquivo
            self._strat_initial_stake.blockSignals(True)
            self._strat_initial_stake.setValue(float(state.initial_stake))
            self._strat_initial_stake.blockSignals(False)

            self._strat_management_mode.blockSignals(True)
            idx = {"classic": 0, "soros_gale": 1, "soros_100": 2, "meta_dias": 3}.get(strategy_mode, 0)
            self._strat_management_mode.setCurrentIndex(int(idx))
            self._strat_management_mode.blockSignals(False)

            self._strat_soros_gale_enabled.blockSignals(True)
            self._strat_soros_gale_enabled.setChecked(strategy_mode == "soros_gale")
            self._strat_soros_gale_enabled.blockSignals(False)

            self._strat_soros_gale_levels.blockSignals(True)
            self._strat_soros_gale_levels.setValue(max(1, int(getattr(state, "soros_gale_levels", 1))))
            self._strat_soros_gale_levels.blockSignals(False)

            self._strat_payout_percent.blockSignals(True)
            self._strat_payout_percent.setValue(float(getattr(cfg, "payout", 0.85) or 0.85) * 100.0)
            self._strat_payout_percent.blockSignals(False)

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

            soros_gale_enabled = strategy_mode == "soros_gale"
            if soros_gale_enabled:
                sg_levels = max(1, int(getattr(state, "soros_gale_levels", 1)))
                sg_level = max(1, int(getattr(state, "soros_gale_current_level", 1)))
                sg_hand = 2 if int(getattr(state, "soros_gale_current_hand", 1)) >= 2 else 1
                payout_rate = float(getattr(cfg, "payout", 0.85) or 0.85)
                if profit > 0:
                    profit_status = f"lucro $ {profit:.2f}"
                    cycle_color = "#4CAF50"
                elif profit < 0:
                    profit_status = f"prejuízo $ {abs(profit):.2f}"
                    cycle_color = "#f44336"
                else:
                    profit_status = "zerado"
                    cycle_color = "#666"
                self._strat_cycle_status_label.setText(
                    f"Ciclo Soros Gale: nível {sg_level}/{sg_levels} | mão {sg_hand}/2 | {profit_status}"
                )
                self._strat_cycle_status_label.setStyleSheet(f"font-weight: bold; color: {cycle_color};")
                self._strat_cycle_table.setPlainText(
                    self._build_soros_gale_cycle_preview(
                        initial_stake=float(state.initial_stake),
                        payout_rate=payout_rate,
                        max_levels=sg_levels,
                        current_level=sg_level,
                        current_hand=sg_hand,
                    )
                )
            elif strategy_mode == "soros_100":
                negative_cycles = max(0, int(getattr(state, "soros100_negative_cycles", 0)))
                soros_pending = bool(getattr(state, "soros100_pending", False))
                phase = "mão soros" if soros_pending else "mão base"
                if negative_cycles >= 6:
                    current_band = "200%"
                elif negative_cycles >= 4:
                    current_band = "150%"
                else:
                    current_band = "100%"
                if profit > 0:
                    cycle_color = "#4CAF50"
                elif profit < 0:
                    cycle_color = "#f44336"
                else:
                    cycle_color = "#666"
                self._strat_cycle_status_label.setText(
                    f"Ciclo Soros 100%: negativos {negative_cycles}/8 | fase {phase} | base {current_band}"
                )
                self._strat_cycle_status_label.setStyleSheet(f"font-weight: bold; color: {cycle_color};")
                self._strat_cycle_table.setPlainText(
                    "Escada Soros 100%\n"
                    f"- Faixa 1: 0-3 negativos -> base $ {float(state.initial_stake):.2f}\n"
                    f"- Faixa 2: 4-5 negativos -> base $ {float(state.initial_stake) * 1.5:.2f}\n"
                    f"- Faixa 3: 6-7 negativos -> base $ {float(state.initial_stake) * 2.0:.2f}\n"
                    "- No 8o negativo a gestão para"
                )
            elif strategy_mode == "meta_dias":
                day_profit = float(getattr(state, "meta_day_profit", 0.0) or 0.0)
                day_goal = float(getattr(state, "meta_day_goal", 0.0) or 0.0)
                day_ops = int(getattr(state, "meta_day_ops", 0) or 0)
                ops_day = int(getattr(state, "meta_ops_per_day", 0) or 0)
                day_idx = int(getattr(state, "meta_day_index", 1) or 1)
                days = int(getattr(state, "meta_days", 30) or 30)
                bank = float(getattr(state, "meta_current_bank", 0.0) or 0.0)
                target = float(getattr(state, "meta_bank_target", 0.0) or 0.0)
                pct = 0.0 if day_goal <= 0 else (day_profit / day_goal) * 100.0
                ops_txt = f"{day_ops}" + (f"/{ops_day}" if ops_day > 0 else "")
                color = "#4CAF50" if day_profit >= day_goal > 0 else ("#f44336" if day_profit < 0 else "#666")
                self._strat_cycle_status_label.setText(
                    f"Meta dias: dia {day_idx}/{days} | dia $ {day_profit:.2f}/$ {day_goal:.2f} ({pct:.0f}%) | ops {ops_txt}"
                )
                self._strat_cycle_status_label.setStyleSheet(f"font-weight: bold; color: {color};")
                phase = "mão soros" if bool(getattr(state, "meta_soros_pending", False)) else (
                    "aguardando gale" if bool(getattr(state, "meta_awaiting_gale", False)) else "mão base"
                )
                self._strat_cycle_table.setPlainText(
                    "Gestão Meta em dias\n"
                    f"- Fase: {phase}\n"
                    f"- Mão base: $ {float(getattr(state, 'meta_base_stake', state.current_stake) or 0):.2f}\n"
                    f"- Banca atual: $ {bank:.2f} → meta $ {target:.2f}\n"
                    f"- Meta do dia: $ {day_goal:.2f} ({float(getattr(state, 'meta_day_pct', 0) or 0) * 100:.2f}%/dia)\n"
                    "- Detalhes e relatório: aba Gestão Meta Dias"
                )
            else:
                self._strat_cycle_status_label.setText("Ciclo Clássico: sem progressão especial")
                self._strat_cycle_status_label.setStyleSheet("font-weight: bold; color: #666;")
                self._strat_cycle_table.setPlainText(">> = nível atual\nGestão clássica ativa")

            try:
                self._refresh_meta_dias_tab()
            except Exception:
                pass

            try:
                whatsapp_status_path = Path.cwd() / "soros_gale_whatsapp_status.json"
                if whatsapp_status_path.exists():
                    raw_status = json.loads(whatsapp_status_path.read_text(encoding="utf-8"))
                    if isinstance(raw_status, dict):
                        updated_at = str(raw_status.get("updated_at") or "").strip()
                        send_status = str(raw_status.get("status") or "").strip().lower()
                        detail = str(raw_status.get("detail") or "").strip()
                        sent_count = int(raw_status.get("sent_count") or 0)
                        error_count = int(raw_status.get("error_count") or 0)
                        if send_status == "enviado":
                            color = "#4CAF50"
                            label = f"{updated_at} | enviado ({sent_count} destino(s))"
                        elif send_status == "parcial":
                            color = "#FF9800"
                            label = f"{updated_at} | parcial ({sent_count} enviados / {error_count} erros)"
                        elif send_status.startswith("erro"):
                            color = "#f44336"
                            label = f"{updated_at} | erro ({detail or 'falha no envio'})"
                        elif send_status == "sem_destinos":
                            color = "#666"
                            label = f"{updated_at} | sem destinos configurados"
                        else:
                            color = "#666"
                            label = f"{updated_at} | {send_status or 'sem status'}"
                        self._strat_whatsapp_status_label.setText(f"WhatsApp Soros Gale: {label}")
                        self._strat_whatsapp_status_label.setStyleSheet(f"color: {color};")
                    else:
                        self._strat_whatsapp_status_label.setText("WhatsApp Soros Gale: nenhum envio ainda")
                        self._strat_whatsapp_status_label.setStyleSheet("color: #666;")
                else:
                    self._strat_whatsapp_status_label.setText("WhatsApp Soros Gale: nenhum envio ainda")
                    self._strat_whatsapp_status_label.setStyleSheet("color: #666;")
            except Exception:
                self._strat_whatsapp_status_label.setText("WhatsApp Soros Gale: status indisponível")
                self._strat_whatsapp_status_label.setStyleSheet("color: #666;")

            try:
                self._strat_whatsapp_numbers.blockSignals(True)
                self._strat_whatsapp_numbers.setText(str(getattr(cfg.gui, "soros_gale_whatsapp_numbers_csv", "") or ""))
                self._strat_whatsapp_numbers.blockSignals(False)
                self._strat_zapi_base_url.blockSignals(True)
                self._strat_zapi_base_url.setText(str(getattr(cfg.gui, "soros_gale_zapi_base_url", "") or ""))
                self._strat_zapi_base_url.blockSignals(False)
                self._strat_zapi_verify_ssl.blockSignals(True)
                self._strat_zapi_verify_ssl.setChecked(bool(getattr(cfg.gui, "soros_gale_zapi_verify_ssl", False)))
                self._strat_zapi_verify_ssl.blockSignals(False)
                self._strat_zapi_instance_id.blockSignals(True)
                self._strat_zapi_instance_id.setText(str(getattr(cfg.gui, "soros_gale_zapi_instance_id", "") or ""))
                self._strat_zapi_instance_id.blockSignals(False)
                self._strat_zapi_instance_token.blockSignals(True)
                self._strat_zapi_instance_token.setText(str(getattr(cfg.gui, "soros_gale_zapi_instance_token", "") or ""))
                self._strat_zapi_instance_token.blockSignals(False)
                self._strat_zapi_client_token.blockSignals(True)
                self._strat_zapi_client_token.setText(str(getattr(cfg.gui, "soros_gale_zapi_client_token", "") or ""))
                self._strat_zapi_client_token.blockSignals(False)
            except Exception:
                pass
            
            if state.enabled:
                self._btn_strat_toggle.setText("DESLIGAR ESTRATÉGIA")
                self._btn_strat_toggle.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
                mode_label = "Clássica"
                if strategy_mode == "soros_gale":
                    mode_label = "Soros Gale"
                elif strategy_mode == "soros_100":
                    mode_label = "Soros 100%"
                elif strategy_mode == "meta_dias":
                    mode_label = "Meta em dias"
                self._strat_status_label.setText(f"Status: EM EXECUÇÃO ({mode_label})")
                self._strat_status_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
            else:
                self._btn_strat_toggle.setText("LIGAR ESTRATÉGIA")
                self._btn_strat_toggle.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
                if strategy_mode == "soros_gale":
                    self._strat_status_label.setText("Status: Soros Gale configurado, mas a estratégia está desligada")
                    self._strat_status_label.setStyleSheet("font-weight: bold; color: #FF9800;")
                elif strategy_mode == "soros_100":
                    self._strat_status_label.setText("Status: Soros 100% configurado, mas a estratégia está desligada")
                    self._strat_status_label.setStyleSheet("font-weight: bold; color: #FF9800;")
                elif strategy_mode == "meta_dias":
                    self._strat_status_label.setText("Status: Meta em dias configurada, mas a estratégia está desligada")
                    self._strat_status_label.setStyleSheet("font-weight: bold; color: #FF9800;")
                else:
                    self._strat_status_label.setText("Status: Estratégia Desativada")
                    self._strat_status_label.setStyleSheet("font-weight: bold; color: #666;")
            
            self._strat_next_val_label.setText(f"Próxima Entrada: $ {state.current_stake:.2f} ({state.next_step_description})")
            
            # Carrega checkbox de restart (está no gui_cfg)
            self._strat_restart_after.setChecked(bool(cfg.gui.restart_after_trade))
            self._strat_allow_overlap_trades.blockSignals(True)
            self._strat_allow_overlap_trades.setChecked(not bool(getattr(cfg.gui, "prevent_overlapping_trades", True)))
            self._strat_allow_overlap_trades.blockSignals(False)

            try:
                self._strat_gale1_enabled.blockSignals(True)
                self._strat_gale1_enabled.setChecked(bool(getattr(state, "gale1_enabled", True)))
                self._strat_gale1_enabled.setEnabled(True)
                self._strat_gale1_enabled.blockSignals(False)
            except Exception:
                pass
            try:
                level_up_on = str(getattr(state, "soros_gale_level_up_on", "every_loss") or "every_loss").strip().lower()
                if level_up_on not in {"every_loss", "gale_loss_only"}:
                    level_up_on = "every_loss"
                self._strat_soros_gale_level_up_on.blockSignals(True)
                idx = self._strat_soros_gale_level_up_on.findData(level_up_on)
                self._strat_soros_gale_level_up_on.setCurrentIndex(idx if idx >= 0 else 0)
                self._strat_soros_gale_level_up_on.blockSignals(False)
            except Exception:
                pass
            try:
                bonus = max(0.0, float(getattr(state, "gale1_stake_bonus_percent", 20.0) or 20.0))
                self._strat_gale1_bonus_percent.blockSignals(True)
                self._strat_gale1_bonus_percent.setValue(bonus)
                self._strat_gale1_bonus_percent.blockSignals(False)
            except Exception:
                pass
            try:
                crypto_s = max(1, min(30, int(getattr(state, "gale1_puma_early_crypto_seconds", 4) or 4)))
                self._strat_gale1_puma_crypto_early.blockSignals(True)
                self._strat_gale1_puma_crypto_early.setValue(crypto_s)
                self._strat_gale1_puma_crypto_early.blockSignals(False)
            except Exception:
                pass
            try:
                normal_s = max(1, min(15, int(getattr(state, "gale1_puma_early_normal_seconds", 1) or 1)))
                self._strat_gale1_puma_normal_early.blockSignals(True)
                self._strat_gale1_puma_normal_early.setValue(normal_s)
                self._strat_gale1_puma_normal_early.blockSignals(False)
            except Exception:
                pass
            try:
                self._sync_gale1_options_enabled()
            except Exception:
                pass
            try:
                self._strat_recovery_enabled.blockSignals(True)
                self._strat_recovery_enabled.setChecked(bool(getattr(state, "recovery_enabled", False)))
                self._strat_recovery_enabled.setEnabled(strategy_mode == "classic")
                self._strat_recovery_enabled.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_soros_gale_levels.setEnabled(strategy_mode == "soros_gale")
            except Exception:
                pass
            try:
                self._strat_first_half_hour_only.blockSignals(True)
                self._strat_first_half_hour_only.setChecked(bool(getattr(state, "first_half_hour_only", False)))
                self._strat_first_half_hour_only.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_mode.blockSignals(True)
                self._strat_single_active_mode.setChecked(bool(getattr(state, "single_active_mode", False)))
                self._strat_single_active_mode.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_skip_asset.blockSignals(True)
                self._strat_single_active_skip_asset.setChecked(
                    bool(getattr(state, "single_active_skip_asset_selection", False))
                )
                self._strat_single_active_skip_asset.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_skip_expiry.blockSignals(True)
                self._strat_single_active_skip_expiry.setChecked(
                    bool(getattr(state, "single_active_skip_expiry_selection", False))
                )
                self._strat_single_active_skip_expiry.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_value_only.blockSignals(True)
                self._strat_single_active_value_only.setChecked(
                    bool(getattr(state, "single_active_prepare_value_only", False))
                )
                self._strat_single_active_value_only.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_ignore_timer_ocr.blockSignals(True)
                self._strat_single_active_ignore_timer_ocr.setChecked(
                    bool(getattr(state, "single_active_ignore_timer_ocr", False))
                )
                self._strat_single_active_ignore_timer_ocr.blockSignals(False)
            except Exception:
                pass
            try:
                self._strat_single_active_internal_timer.blockSignals(True)
                self._strat_single_active_internal_timer.setChecked(
                    bool(getattr(state, "single_active_use_internal_result_timer", False))
                )
                self._strat_single_active_internal_timer.blockSignals(False)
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
            try:
                self._strat_asset_name_ocr_confirm.blockSignals(True)
                self._strat_asset_name_ocr_confirm.setChecked(
                    bool(getattr(cfg.gui, "asset_name_ocr_confirm_enabled", False))
                )
                self._strat_asset_name_ocr_confirm.blockSignals(False)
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
            strategy_mode = self._get_strategy_management_mode()
            soros_gale_enabled = strategy_mode == "soros_gale"
            soros_gale_levels = max(1, int(self._strat_soros_gale_levels.value()))
            
            kv = {
                "enabled": new_enabled,
                "strategy_mode": strategy_mode,
                "initial_stake": initial_val,
                "soros_gale_enabled": soros_gale_enabled,
                "soros_gale_levels": soros_gale_levels,
                "soros_gale_level_up_on": self._get_soros_gale_level_up_on(),
                "gale1_stake_bonus_percent": max(0.0, float(self._strat_gale1_bonus_percent.value())),
                "gale1_puma_early_crypto_seconds": max(1, min(30, int(self._strat_gale1_puma_crypto_early.value()))),
                "gale1_puma_early_normal_seconds": max(1, min(15, int(self._strat_gale1_puma_normal_early.value()))),
            }
            
            meta_resume_wa = None
            # Se estiver ligando agora, inicia nova sessão e define o inicial se necessário
            if new_enabled:
                # --- VERIFICA LICENÇA ANTES DE LIGAR ---
                from .gui_bot import IqOptionGuiBot, clear_emergency_stop
                checker = IqOptionGuiBot(cfg)
                if not checker._check_license():
                    self._append_ui_log("[ui] erro: Licença inválida ou expirada. Robô não pode ser ligado.")
                    return
                
                try:
                    clear_emergency_stop()
                except Exception:
                    pass
                kv["session_profit"] = 0.0
                kv.update(
                    self._build_strategy_cycle_defaults(
                        initial_val,
                        strategy_mode=strategy_mode,
                        soros_gale_enabled=soros_gale_enabled,
                        soros_gale_levels=soros_gale_levels,
                    )
                )
                if strategy_mode == "meta_dias":
                    from .gui_bot import build_meta_dias_resume_kv

                    st0 = cfg.strategy_state
                    payout = float(getattr(cfg, "payout", 0.85) or 0.85)
                    meta_kv, meta_resume_wa = build_meta_dias_resume_kv(
                        st0, payout_rate=payout
                    )
                    kv.update(meta_kv)
                    # build_meta_dias_resume_kv já define enabled/stakes; mantém o resto do kv.
                self._append_ui_log("[ui] monitoramento ligado: Iniciando nova sessão de lucro")
            else:
                self._append_ui_log("[ui] monitoramento desligado")
            
            self._editor.save_strategy_state_kv(kv)
            
            # Também salva a config de restart (que fica no gui)
            self._editor.save_gui_kv({"restart_after_trade": self._strat_restart_after.isChecked()})

            if new_enabled and strategy_mode == "meta_dias" and meta_resume_wa:
                try:
                    from .gui_bot import _send_meta_dias_whatsapp_text

                    _send_meta_dias_whatsapp_text(meta_resume_wa)
                    self._append_ui_log("[ui] WhatsApp Meta Dias: aviso de religamento enviado")
                except Exception as wa_exc:
                    self._append_ui_log(f"[ui] WhatsApp Meta Dias (religar): {wa_exc}")
            
            self._refresh_strategy_state()
            self._append_ui_log(f"[ui] estratégia {'ligada' if new_enabled else 'desligada'}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao alternar estratégia: {e}")

    def _persist_last_robot_mode(self, mode: str, dry_run: bool = False) -> None:
        mode_norm = str(mode or "").strip().lower()
        if not mode_norm:
            return
        try:
            self._editor.save_gui_kv(
                {
                    "last_robot_mode": mode_norm,
                    "last_robot_dry_run": bool(dry_run),
                }
            )
        except Exception:
            pass

    def _tick_meta_dias_auto_resume(self) -> None:
        """Se o Copy Trader já parou, religa Meta em dias no próximo dia e reinicia o modo."""
        if bool(getattr(self, "_meta_auto_resume_inflight", False)):
            return
        try:
            proc = getattr(self, "_proc", None)
            if proc is not None and proc.poll() is None:
                # Processo ainda vivo (ex.: CLI aguardando virada do dia) — ele mesmo religa.
                return
        except Exception:
            pass
        self._meta_auto_resume_inflight = True
        try:
            from .gui_bot import try_auto_resume_meta_dias

            resumed = bool(try_auto_resume_meta_dias(self._config_path))
            if not resumed:
                return
            self._append_ui_log(
                "[ui] Meta Dias: religamento automático no novo dia — estratégia ligada"
            )
            try:
                self._refresh_strategy_state()
            except Exception:
                pass
            mode = str(getattr(self, "_last_mode", None) or "").strip().lower()
            if not mode:
                try:
                    from .config import load_config

                    gui = getattr(load_config(self._config_path), "gui", None)
                    mode = str(getattr(gui, "last_robot_mode", "") or "").strip().lower()
                    self._last_dry_run = bool(getattr(gui, "last_robot_dry_run", False))
                except Exception:
                    mode = ""
            if mode == "mt5-monitor":
                dry = bool(getattr(self, "_last_dry_run", False))
                self._append_ui_log("[ui] Meta Dias: reiniciando Copy Trader (mt5-monitor) após religamento")
                self._start_mt5_monitor(dry_run=dry)
            elif mode in {"api", "gui", "grid", "multi"}:
                dry = bool(getattr(self, "_last_dry_run", False))
                self._append_ui_log(f"[ui] Meta Dias: reiniciando modo '{mode}' após religamento")
                self._start_mode(mode, dry_run=dry)
            else:
                self._append_ui_log(
                    "[ui] Meta Dias: estratégia religada; inicie o Copy Trader manualmente se necessário"
                )
        except Exception as exc:
            self._append_ui_log(f"[ui] Meta Dias auto-religar: {exc}")
        finally:
            self._meta_auto_resume_inflight = False

    def _reset_strategy_cycle(self) -> None:
        try:
            initial_val = float(self._strat_initial_stake.value())
            kv = self._build_strategy_cycle_defaults(
                initial_val,
                strategy_mode=self._get_strategy_management_mode(),
                soros_gale_enabled=(self._get_strategy_management_mode() == "soros_gale"),
                soros_gale_levels=int(self._strat_soros_gale_levels.value()),
            )
            kv["session_profit"] = 0.0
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
        point_labels = {
            "asset_input_click": "Clique Foco Busca",
            "asset_options_click": "Clique Opções",
            "asset_trends_click": "Clique Tendências",
            "asset_digital_click": "Clique Digital",
            "asset_binary_click": "Clique Binárias",
            "asset_watchlist_click": "Clique Watchlist",
            "asset_first_result_click": "Clique 1o Resultado",
            "asset_second_result_click": "Clique 2o Resultado",
            "notification_close_click": "Fechar Card Notificacao (X)",
        }
        for key in [
            "invest_click",
            "expiry_click",
            "expiry_option_click",
            "call_click",
            "put_click",
            "options_plus_click",
            "asset_search_click",
            "asset_input_click",
            "asset_options_click",
            "asset_trends_click",
            "asset_digital_click",
            "asset_binary_click",
            "asset_watchlist_click",
            "asset_first_result_click",
            "asset_second_result_click",
            "trading_history_click",
            "notification_close_click",
        ]:
            ed = QtWidgets.QLineEdit()
            row = QtWidgets.QHBoxLayout()
            row.addWidget(ed)
            row_label = point_labels.get(key, key)
            if key == "asset_input_click":
                self._asset_input_click_edit = ed
                ed.setPlaceholderText("x,y (ex: 216,517)")
                self._btn_asset_input_capture = QtWidgets.QPushButton("Capturar")
                self._btn_asset_input_test = QtWidgets.QPushButton("Testar")
                row.addWidget(self._btn_asset_input_capture)
                row.addWidget(self._btn_asset_input_test)
            if key == "notification_close_click":
                self._notification_close_click_edit = ed
                self._btn_notification_close_capture = QtWidgets.QPushButton("Capturar X")
                self._btn_notification_close_test = QtWidgets.QPushButton("Testar X")
                row.addWidget(self._btn_notification_close_capture)
                row.addWidget(self._btn_notification_close_test)
            form.addRow(row_label, row)
            self._pt_fields[key] = ed
            ed.installEventFilter(self)

        self._asset_use_options_flow = QtWidgets.QCheckBox("Usar Opções > Digital/Binárias em vez da Watchlist")
        self._asset_use_options_flow.setToolTip(
            "Quando ligado, o robô usa o fluxo Opções > Digital/Binárias: tenta primeiro Digital e, se não encontrar "
            "ou estiver fechado, tenta Binárias. Quando desligado, mantém o fluxo antigo pela Watchlist."
        )
        form.addRow("", self._asset_use_options_flow)
        self._asset_use_options_flow.toggled.connect(self._save_asset_use_options_flow_toggle)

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

        self._history_result_read_mode = self._create_history_result_read_mode_combo()
        form.addRow("Leitura do resultado:", self._history_result_read_mode)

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


        self._iq_asset_mode = QtWidgets.QComboBox()
        self._iq_asset_mode.addItem("Digital", "digital")
        self._iq_asset_mode.addItem("Binaria", "binary")
        self._btn_test_iq_expiry_selector = QtWidgets.QPushButton("Testar Seletor Tempo IQ")
        iq_mode_row = QtWidgets.QHBoxLayout()
        iq_mode_row.addWidget(self._iq_asset_mode)
        iq_mode_row.addWidget(self._btn_test_iq_expiry_selector)
        iq_mode_row.addStretch(1)
        form.addRow("Modo ativo IQ:", iq_mode_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Menu Expiração Digital (Opções de tempo) ---"))
        self._expiry_menu_roi_edit = QtWidgets.QLineEdit()
        self._expiry_menu_roi_edit.setPlaceholderText("x,y,w,h (área da lista de tempos, ex: 1350,120,520,620)")
        form.addRow("ROI Menu Expiração Digital:", self._expiry_menu_roi_edit)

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
        self._btn_test_expiry_menu_roi = QtWidgets.QPushButton("Testar OCR Digital")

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
        form.addRow("Captura ROI Expiração Digital:", expiry_menu_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Menu Expiração Binaria (Lista de horários HH:MM) ---"))
        self._expiry_menu_binary_roi_edit = QtWidgets.QLineEdit()
        self._expiry_menu_binary_roi_edit.setPlaceholderText("x,y,w,h (área da lista de horários, ex: 1350,120,520,620)")
        form.addRow("ROI Menu Expiração Binaria:", self._expiry_menu_binary_roi_edit)

        expiry_menu_binary_capture_row = QtWidgets.QHBoxLayout()
        self._roi_expiry_menu_binary_x1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_x1.setPlaceholderText("X1")
        self._roi_expiry_menu_binary_y1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_y1.setPlaceholderText("Y1")
        self._roi_expiry_menu_binary_x2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_x2.setPlaceholderText("X2")
        self._roi_expiry_menu_binary_y2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_y2.setPlaceholderText("Y2")
        self._btn_capture_expiry_menu_binary_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_expiry_menu_binary_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_expiry_menu_binary_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_expiry_menu_binary_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_expiry_menu_binary_roi = QtWidgets.QPushButton("Testar OCR Binaria")

        expiry_menu_binary_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        expiry_menu_binary_capture_row.addWidget(self._roi_expiry_menu_binary_x1)
        expiry_menu_binary_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        expiry_menu_binary_capture_row.addWidget(self._roi_expiry_menu_binary_y1)
        expiry_menu_binary_capture_row.addWidget(self._btn_capture_expiry_menu_binary_p1)
        expiry_menu_binary_capture_row.addSpacing(10)
        expiry_menu_binary_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        expiry_menu_binary_capture_row.addWidget(self._roi_expiry_menu_binary_x2)
        expiry_menu_binary_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        expiry_menu_binary_capture_row.addWidget(self._roi_expiry_menu_binary_y2)
        expiry_menu_binary_capture_row.addWidget(self._btn_capture_expiry_menu_binary_p2)
        expiry_menu_binary_capture_row.addSpacing(10)
        expiry_menu_binary_capture_row.addWidget(self._btn_calc_expiry_menu_binary_roi)
        expiry_menu_binary_capture_row.addWidget(self._btn_save_expiry_menu_binary_roi)
        expiry_menu_binary_capture_row.addWidget(self._btn_test_expiry_menu_binary_roi)
        form.addRow("Captura ROI Expiração Binaria:", expiry_menu_binary_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Menu Expiração Binaria Menor (Layout compacto) ---"))
        self._expiry_menu_binary_small_roi_edit = QtWidgets.QLineEdit()
        self._expiry_menu_binary_small_roi_edit.setPlaceholderText("x,y,w,h (área menor da lista de horários, ex: 1500,220,180,360)")
        form.addRow("ROI Menu Expiração Binaria Menor:", self._expiry_menu_binary_small_roi_edit)

        expiry_menu_binary_small_capture_row = QtWidgets.QHBoxLayout()
        self._roi_expiry_menu_binary_small_x1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_small_x1.setPlaceholderText("X1")
        self._roi_expiry_menu_binary_small_y1 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_small_y1.setPlaceholderText("Y1")
        self._roi_expiry_menu_binary_small_x2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_small_x2.setPlaceholderText("X2")
        self._roi_expiry_menu_binary_small_y2 = QtWidgets.QLineEdit()
        self._roi_expiry_menu_binary_small_y2.setPlaceholderText("Y2")
        self._btn_capture_expiry_menu_binary_small_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_expiry_menu_binary_small_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_expiry_menu_binary_small_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_expiry_menu_binary_small_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_expiry_menu_binary_small_roi = QtWidgets.QPushButton("Testar OCR Binaria Menor")

        expiry_menu_binary_small_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        expiry_menu_binary_small_capture_row.addWidget(self._roi_expiry_menu_binary_small_x1)
        expiry_menu_binary_small_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        expiry_menu_binary_small_capture_row.addWidget(self._roi_expiry_menu_binary_small_y1)
        expiry_menu_binary_small_capture_row.addWidget(self._btn_capture_expiry_menu_binary_small_p1)
        expiry_menu_binary_small_capture_row.addSpacing(10)
        expiry_menu_binary_small_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        expiry_menu_binary_small_capture_row.addWidget(self._roi_expiry_menu_binary_small_x2)
        expiry_menu_binary_small_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        expiry_menu_binary_small_capture_row.addWidget(self._roi_expiry_menu_binary_small_y2)
        expiry_menu_binary_small_capture_row.addWidget(self._btn_capture_expiry_menu_binary_small_p2)
        expiry_menu_binary_small_capture_row.addSpacing(10)
        expiry_menu_binary_small_capture_row.addWidget(self._btn_calc_expiry_menu_binary_small_roi)
        expiry_menu_binary_small_capture_row.addWidget(self._btn_save_expiry_menu_binary_small_roi)
        expiry_menu_binary_small_capture_row.addWidget(self._btn_test_expiry_menu_binary_small_roi)
        form.addRow("Captura ROI Expiração Binaria Menor:", expiry_menu_binary_small_capture_row)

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
        self._asset_name_ocr_confirm_enabled = QtWidgets.QCheckBox("Confirmar ativo selecionado via OCR do ROI Nome Ativo")
        self._asset_name_ocr_confirm_enabled.setChecked(False)
        form.addRow("", self._asset_name_ocr_confirm_enabled)
        self._asset_require_symbol_match = QtWidgets.QCheckBox(
            "Exigir nome do ativo no OCR do primeiro resultado da busca (IQ)"
        )
        self._asset_require_symbol_match.setChecked(False)
        self._asset_require_symbol_match.setToolTip(
            "Desligado (padrao): seleciona o primeiro resultado aberto da busca sem comparar o texto OCR com o par do sinal.\n"
            "Ligado: cancela com result_not_matching_signal quando o OCR nao bater com o ativo (ex.: EURNZD vs YEURNZT)."
        )
        form.addRow("", self._asset_require_symbol_match)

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
        self._btn_test_asset_roi = QtWidgets.QPushButton("Testar ROI")
        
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
        roi_capture_row.addWidget(self._btn_test_asset_roi)
        form.addRow("Captura ROI Ativo:", roi_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Texto Fechado Superior ---"))
        self._asset_closed_header_roi_edit = QtWidgets.QLineEdit()
        self._asset_closed_header_roi_edit.setPlaceholderText("x,y,w,h (área superior onde pode aparecer 'Abre em')")
        form.addRow("ROI Fechado Superior:", self._asset_closed_header_roi_edit)

        closed_header_capture_row = QtWidgets.QHBoxLayout()
        self._roi_closed_header_x1 = QtWidgets.QLineEdit()
        self._roi_closed_header_x1.setPlaceholderText("X1")
        self._roi_closed_header_y1 = QtWidgets.QLineEdit()
        self._roi_closed_header_y1.setPlaceholderText("Y1")
        self._roi_closed_header_x2 = QtWidgets.QLineEdit()
        self._roi_closed_header_x2.setPlaceholderText("X2")
        self._roi_closed_header_y2 = QtWidgets.QLineEdit()
        self._roi_closed_header_y2.setPlaceholderText("Y2")
        self._btn_capture_closed_header_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_closed_header_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_closed_header_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_closed_header_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_closed_header_roi = QtWidgets.QPushButton("Testar ROI")
        closed_header_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        closed_header_capture_row.addWidget(self._roi_closed_header_x1)
        closed_header_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        closed_header_capture_row.addWidget(self._roi_closed_header_y1)
        closed_header_capture_row.addWidget(self._btn_capture_closed_header_p1)
        closed_header_capture_row.addSpacing(10)
        closed_header_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        closed_header_capture_row.addWidget(self._roi_closed_header_x2)
        closed_header_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        closed_header_capture_row.addWidget(self._roi_closed_header_y2)
        closed_header_capture_row.addWidget(self._btn_capture_closed_header_p2)
        closed_header_capture_row.addSpacing(10)
        closed_header_capture_row.addWidget(self._btn_calc_closed_header_roi)
        closed_header_capture_row.addWidget(self._btn_save_closed_header_roi)
        closed_header_capture_row.addWidget(self._btn_test_closed_header_roi)
        form.addRow("Captura ROI Fechado Superior:", closed_header_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Primeiro Resultado da Busca ---"))
        self._asset_first_result_roi_edit = QtWidgets.QLineEdit()
        self._asset_first_result_roi_edit.setPlaceholderText("x,y,w,h (ex: 40,120,420,60)")
        form.addRow("ROI Primeiro Resultado:", self._asset_first_result_roi_edit)

        first_result_capture_row = QtWidgets.QHBoxLayout()
        self._roi_first_result_x1 = QtWidgets.QLineEdit()
        self._roi_first_result_x1.setPlaceholderText("X1")
        self._roi_first_result_y1 = QtWidgets.QLineEdit()
        self._roi_first_result_y1.setPlaceholderText("Y1")
        self._roi_first_result_x2 = QtWidgets.QLineEdit()
        self._roi_first_result_x2.setPlaceholderText("X2")
        self._roi_first_result_y2 = QtWidgets.QLineEdit()
        self._roi_first_result_y2.setPlaceholderText("Y2")

        self._btn_capture_first_result_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_first_result_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_first_result_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_first_result_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_first_result_roi = QtWidgets.QPushButton("Testar ROI")

        first_result_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        first_result_capture_row.addWidget(self._roi_first_result_x1)
        first_result_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        first_result_capture_row.addWidget(self._roi_first_result_y1)
        first_result_capture_row.addWidget(self._btn_capture_first_result_p1)
        first_result_capture_row.addSpacing(10)
        first_result_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        first_result_capture_row.addWidget(self._roi_first_result_x2)
        first_result_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        first_result_capture_row.addWidget(self._roi_first_result_y2)
        first_result_capture_row.addWidget(self._btn_capture_first_result_p2)
        first_result_capture_row.addSpacing(10)
        first_result_capture_row.addWidget(self._btn_calc_first_result_roi)
        first_result_capture_row.addWidget(self._btn_save_first_result_roi)
        first_result_capture_row.addWidget(self._btn_test_first_result_roi)
        form.addRow("Captura ROI 1o Resultado:", first_result_capture_row)

        form.addRow("", QtWidgets.QLabel("--- Captura ROI Segundo Resultado da Busca ---"))
        self._asset_second_result_roi_edit = QtWidgets.QLineEdit()
        self._asset_second_result_roi_edit.setPlaceholderText("x,y,w,h (ex: 40,180,420,60)")
        form.addRow("ROI Segundo Resultado:", self._asset_second_result_roi_edit)

        second_result_capture_row = QtWidgets.QHBoxLayout()
        self._roi_second_result_x1 = QtWidgets.QLineEdit()
        self._roi_second_result_x1.setPlaceholderText("X1")
        self._roi_second_result_y1 = QtWidgets.QLineEdit()
        self._roi_second_result_y1.setPlaceholderText("Y1")
        self._roi_second_result_x2 = QtWidgets.QLineEdit()
        self._roi_second_result_x2.setPlaceholderText("X2")
        self._roi_second_result_y2 = QtWidgets.QLineEdit()
        self._roi_second_result_y2.setPlaceholderText("Y2")

        self._btn_capture_second_result_p1 = QtWidgets.QPushButton("Ponto 1")
        self._btn_capture_second_result_p2 = QtWidgets.QPushButton("Ponto 2")
        self._btn_calc_second_result_roi = QtWidgets.QPushButton("Calcular ROI")
        self._btn_save_second_result_roi = QtWidgets.QPushButton("Salvar ROI")
        self._btn_test_second_result_roi = QtWidgets.QPushButton("Testar ROI")

        second_result_capture_row.addWidget(QtWidgets.QLabel("X1:"))
        second_result_capture_row.addWidget(self._roi_second_result_x1)
        second_result_capture_row.addWidget(QtWidgets.QLabel("Y1:"))
        second_result_capture_row.addWidget(self._roi_second_result_y1)
        second_result_capture_row.addWidget(self._btn_capture_second_result_p1)
        second_result_capture_row.addSpacing(10)
        second_result_capture_row.addWidget(QtWidgets.QLabel("X2:"))
        second_result_capture_row.addWidget(self._roi_second_result_x2)
        second_result_capture_row.addWidget(QtWidgets.QLabel("Y2:"))
        second_result_capture_row.addWidget(self._roi_second_result_y2)
        second_result_capture_row.addWidget(self._btn_capture_second_result_p2)
        second_result_capture_row.addSpacing(10)
        second_result_capture_row.addWidget(self._btn_calc_second_result_roi)
        second_result_capture_row.addWidget(self._btn_save_second_result_roi)
        second_result_capture_row.addWidget(self._btn_test_second_result_roi)
        form.addRow("Captura ROI 2o Resultado:", second_result_capture_row)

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
        self._btn_test_sidebar_ocr = QtWidgets.QPushButton("Testar Fluxo Opções")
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
            self._history_roi_edit,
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
            self._roi_history_x1,
            self._roi_history_y1,
            self._roi_history_x2,
            self._roi_history_y2,
            self._roi_asset_x1,
            self._roi_asset_y1,
            self._roi_asset_x2,
            self._roi_asset_y2,
            self._roi_closed_header_x1,
            self._roi_closed_header_y1,
            self._roi_closed_header_x2,
            self._roi_closed_header_y2,
            self._roi_first_result_x1,
            self._roi_first_result_y1,
            self._roi_first_result_x2,
            self._roi_first_result_y2,
            self._roi_second_result_x1,
            self._roi_second_result_y1,
            self._roi_second_result_x2,
            self._roi_second_result_y2,
            self._roi_sidebar_x1,
            self._roi_sidebar_y1,
            self._roi_sidebar_x2,
            self._roi_sidebar_y2,
            self._roi_expiry_menu_x1,
            self._roi_expiry_menu_y1,
            self._roi_expiry_menu_x2,
            self._roi_expiry_menu_y2,
            self._roi_expiry_menu_binary_x1,
            self._roi_expiry_menu_binary_y1,
            self._roi_expiry_menu_binary_x2,
            self._roi_expiry_menu_binary_y2,
            self._roi_expiry_menu_binary_small_x1,
            self._roi_expiry_menu_binary_small_y1,
            self._roi_expiry_menu_binary_small_x2,
            self._roi_expiry_menu_binary_small_y2,
        ):
            ed.installEventFilter(self)
        for ed in (
            self._expiry_menu_roi_edit,
            self._expiry_menu_binary_roi_edit,
            self._expiry_menu_binary_small_roi_edit,
            self._asset_closed_header_roi_edit,
            self._asset_first_result_roi_edit,
            self._asset_second_result_roi_edit,
        ):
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
        self._btn_capture_expiry_menu_binary_p1.clicked.connect(
            lambda: self._capture_roi_corner_into(
                self._roi_expiry_menu_binary_x1,
                self._roi_expiry_menu_binary_y1,
                "IQ ROI menu expiração binaria P1",
            )
        )
        self._btn_capture_expiry_menu_binary_p2.clicked.connect(
            lambda: self._capture_roi_corner_into(
                self._roi_expiry_menu_binary_x2,
                self._roi_expiry_menu_binary_y2,
                "IQ ROI menu expiração binaria P2",
            )
        )
        self._btn_calc_expiry_menu_binary_roi.clicked.connect(
            lambda: self._calc_roi_edit_from_corners(
                self._roi_expiry_menu_binary_x1,
                self._roi_expiry_menu_binary_y1,
                self._roi_expiry_menu_binary_x2,
                self._roi_expiry_menu_binary_y2,
                self._expiry_menu_binary_roi_edit,
                "ROI menu expiração binaria IQ",
            )
        )
        self._btn_save_expiry_menu_binary_roi.clicked.connect(
            lambda: self._save_rect_from_edit(
                self._expiry_menu_binary_roi_edit,
                "expiry_menu_roi_binary",
                "ROI Menu Expiração Binaria",
            )
        )
        self._btn_test_expiry_menu_binary_roi.clicked.connect(self._test_expiry_menu_roi)
        self._btn_capture_expiry_menu_binary_small_p1.clicked.connect(
            lambda: self._capture_roi_corner_into(
                self._roi_expiry_menu_binary_small_x1,
                self._roi_expiry_menu_binary_small_y1,
                "IQ ROI menu expiração binaria menor P1",
            )
        )
        self._btn_capture_expiry_menu_binary_small_p2.clicked.connect(
            lambda: self._capture_roi_corner_into(
                self._roi_expiry_menu_binary_small_x2,
                self._roi_expiry_menu_binary_small_y2,
                "IQ ROI menu expiração binaria menor P2",
            )
        )
        self._btn_calc_expiry_menu_binary_small_roi.clicked.connect(
            lambda: self._calc_roi_edit_from_corners(
                self._roi_expiry_menu_binary_small_x1,
                self._roi_expiry_menu_binary_small_y1,
                self._roi_expiry_menu_binary_small_x2,
                self._roi_expiry_menu_binary_small_y2,
                self._expiry_menu_binary_small_roi_edit,
                "ROI menu expiração binaria menor IQ",
            )
        )
        self._btn_save_expiry_menu_binary_small_roi.clicked.connect(
            lambda: self._save_rect_from_edit(
                self._expiry_menu_binary_small_roi_edit,
                "expiry_menu_roi_binary_small",
                "ROI Menu Expiração Binaria Menor",
            )
        )
        self._btn_test_expiry_menu_binary_small_roi.clicked.connect(
            lambda: self._test_expiry_menu_roi(binary_mode="small_only")
        )
        self._btn_test_iq_expiry_selector.clicked.connect(self._test_expiry_menu_roi)
        self._iq_asset_mode.currentIndexChanged.connect(self._save_iq_asset_mode)
        self._asset_require_symbol_match.toggled.connect(self._save_asset_require_symbol_match)
        self._btn_test_result_balloon_cv.clicked.connect(self._test_result_balloon_cv)
        self._btn_test_result_balloon_ocr.clicked.connect(self._test_result_balloon_ocr)

        self._btn_capture_asset_p1.clicked.connect(self._capture_asset_roi_p1)
        self._btn_capture_asset_p2.clicked.connect(self._capture_asset_roi_p2)
        self._btn_calc_asset_roi.clicked.connect(self._calc_asset_roi)
        self._btn_save_asset_roi.clicked.connect(self._save_mt5_config)
        self._btn_test_asset_roi.clicked.connect(self._test_asset_name_roi)
        self._btn_capture_closed_header_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_closed_header_x1, self._roi_closed_header_y1, "IQ ROI fechado superior P1"))
        self._btn_capture_closed_header_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_closed_header_x2, self._roi_closed_header_y2, "IQ ROI fechado superior P2"))
        self._btn_calc_closed_header_roi.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._roi_closed_header_x1, self._roi_closed_header_y1, self._roi_closed_header_x2, self._roi_closed_header_y2, self._asset_closed_header_roi_edit, "ROI fechado superior IQ"))
        self._btn_save_closed_header_roi.clicked.connect(self._save_mt5_config)
        self._btn_test_closed_header_roi.clicked.connect(self._test_asset_closed_header_roi)
        self._btn_capture_first_result_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_first_result_x1, self._roi_first_result_y1, "IQ ROI primeiro resultado P1"))
        self._btn_capture_first_result_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_first_result_x2, self._roi_first_result_y2, "IQ ROI primeiro resultado P2"))
        self._btn_calc_first_result_roi.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._roi_first_result_x1, self._roi_first_result_y1, self._roi_first_result_x2, self._roi_first_result_y2, self._asset_first_result_roi_edit, "ROI primeiro resultado IQ"))
        self._btn_save_first_result_roi.clicked.connect(self._save_mt5_config)
        self._btn_test_first_result_roi.clicked.connect(self._test_asset_first_result_roi)
        self._btn_capture_second_result_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_second_result_x1, self._roi_second_result_y1, "IQ ROI segundo resultado P1"))
        self._btn_capture_second_result_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._roi_second_result_x2, self._roi_second_result_y2, "IQ ROI segundo resultado P2"))
        self._btn_calc_second_result_roi.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._roi_second_result_x1, self._roi_second_result_y1, self._roi_second_result_x2, self._roi_second_result_y2, self._asset_second_result_roi_edit, "ROI segundo resultado IQ"))
        self._btn_save_second_result_roi.clicked.connect(self._save_mt5_config)
        self._btn_test_second_result_roi.clicked.connect(self._test_asset_second_result_roi)
        
        self._btn_capture_sidebar_p1.clicked.connect(self._capture_sidebar_roi_p1)
        self._btn_capture_sidebar_p2.clicked.connect(self._capture_sidebar_roi_p2)
        self._btn_calc_sidebar_roi.clicked.connect(self._calc_sidebar_roi)
        self._btn_save_sidebar_roi.clicked.connect(self._save_sidebar_config)
        self._btn_test_sidebar_ocr.clicked.connect(self._test_sidebar_ocr)
        self._btn_asset_input_capture.clicked.connect(
            lambda: self._capture_point_into(self._asset_input_click_edit, "IQ foco busca do ativo", broker="iq_option")
        )
        self._btn_asset_input_test.clicked.connect(
            lambda: self._test_click_from_edit(self._asset_input_click_edit, "IQ foco busca do ativo", broker="iq_option")
        )
        self._btn_notification_close_capture.clicked.connect(
            lambda: self._capture_point_into(self._notification_close_click_edit, "IQ botao X notificacao", broker="iq_option")
        )
        self._btn_notification_close_test.clicked.connect(
            lambda: self._test_click_from_edit(self._notification_close_click_edit, "IQ botao X notificacao", broker="iq_option")
        )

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

        self._copy_trader_broker = QtWidgets.QComboBox()
        self._copy_trader_broker.addItem("IQ OPTION", "iq_option")
        self._copy_trader_broker.addItem("PUMA", "puma")
        self._copy_trader_broker.addItem("QUOTEX", "quotex")
        form.addRow("Corretora:", self._copy_trader_broker)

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
        self._signal_max_age.setValue(50)
        self._signal_max_age.setToolTip("Idade maxima do sinal recebida pelo mt5-monitor antes de ignorar o trade. Vale para IQ/Bullex e PUMA.")
        form.addRow("Atraso máx do sinal IQ/PUMA (s):", self._signal_max_age)

        self._mt5_history_result_read_mode = self._create_history_result_read_mode_combo()
        form.addRow("Leitura resultado histórico:", self._mt5_history_result_read_mode)

        self._asset_avoid_otc = QtWidgets.QCheckBox("Evitar OTC (Detectar via OCR)")
        self._asset_avoid_otc.setToolTip("Se o sinal não for OTC e o robô abrir um OTC por engano, ele tentará corrigir.")
        form.addRow("", self._asset_avoid_otc)

        self._btn_panel_result_first = QtWidgets.QPushButton()
        self._btn_panel_result_first.setCheckable(True)
        self._btn_panel_result_first.setToolTip(
            "Quando ligado, ao apurar o resultado o robô consulta primeiro o painel pelo signal_key/signal_id antes da leitura local."
        )
        self._update_panel_result_first_button(False)
        form.addRow("Resultado painel 1º:", self._btn_panel_result_first)
        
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
        self._copy_trader_broker.currentIndexChanged.connect(lambda _i: self._update_how_it_works_text())
        self._copy_trader_broker.currentIndexChanged.connect(lambda _i: self._save_copy_trader_broker())
        self._btn_panel_result_first.toggled.connect(self._save_panel_result_first_toggle)

    def _update_how_it_works_text(self) -> None:
        """Atualiza o texto explicativo baseado no modo selecionado (Local vs WebSocket)."""
        is_pusher = (self._signal_source.currentIndex() == 1)
        broker = str(self._copy_trader_broker.currentData() or "iq_option").strip().lower()
        broker_label = "IQ Option"
        if broker == "puma":
            broker_label = "PUMA"
        elif broker == "quotex":
            broker_label = "QUOTEX"
        if is_pusher:
            text = (
                f"Como funciona ({broker_label} / Modo Nuvem/WebSocket):\n"
                "1. O robô conecta-se ao servidor de sinais via WebSockets (Pusher).\n"
                f"2. Ao receber um sinal da nuvem, ele valida sua licença e executa na {broker_label}.\n"
                "3. Este modo ignora arquivos locais e garante execução em tempo real."
            )
        elif broker == "puma":
            text = (
                "Como funciona (PUMA / Modo Local-MetaTrader):\n"
                "1. O robô monitora sinais locais ou da nuvem e executa na plataforma PUMA.\n"
                "2. O fluxo usa o botão '+', OCR no menu de tempo, cronômetro total do trade e leitura de histórico.\n"
                "3. Configure a aba 'Config PUMA' antes de iniciar o copy trader."
            )
        elif broker == "quotex":
            text = (
                "Como funciona (QUOTEX / Modo Local-MetaTrader):\n"
                "1. O robô monitora sinais locais ou da nuvem e executa na plataforma Quotex.\n"
                "2. O fluxo usa a busca simples do ativo, valida nome e payout do 1o resultado e digita o tempo no input.\n"
                "3. Configure a aba 'Config Quotex' antes de iniciar o copy trader."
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

    def _update_panel_result_first_button(self, enabled: bool) -> None:
        self._btn_panel_result_first.setText(
            "PAINEL PRIMEIRO: ON" if enabled else "PAINEL PRIMEIRO: OFF"
        )
        self._btn_panel_result_first.setStyleSheet(
            (
                "background-color: #2E7D32; color: white; font-weight: bold; padding: 6px;"
                if enabled
                else "background-color: #616161; color: white; font-weight: bold; padding: 6px;"
            )
        )

    def _save_panel_result_first_toggle(self) -> None:
        try:
            enabled = bool(self._btn_panel_result_first.isChecked())
            self._editor.save_gui_kv({"prefer_panel_result_first": enabled})
            self._update_panel_result_first_button(enabled)
            self._append_ui_log(
                "[ui] prioridade de resultado via painel "
                + ("ativada" if enabled else "desativada")
            )
        except Exception as e:
            logger.error("Erro ao salvar prefer_panel_result_first via UI: %s", e)

    def _broker_window_hint(self, broker: str) -> str:
        broker_norm = str(broker or "").strip().lower()
        if broker_norm == "puma":
            try:
                value = str(self._puma_window_title_edit.text() or "").strip()
                if value:
                    return value
            except Exception:
                pass
            return "Puma Broker"
        if broker_norm == "quotex":
            try:
                value = str(self._quotex_window_title_edit.text() or "").strip()
                if value:
                    return value
            except Exception:
                pass
            return "Quotex"
        try:
            if find_window_rect("iq option") is not None:
                return "iq option"
        except Exception:
            pass
        try:
            if find_window_rect("bullex") is not None:
                return "bullex"
        except Exception:
            pass
        return "iq option"

    def _capture_point_into(self, target_edit: QtWidgets.QLineEdit, label: str, broker: str = "puma") -> None:
        try:
            from .win_input import find_window_rect

            x, y = get_cursor_pos()
            rect = find_window_rect(self._broker_window_hint(broker))
            if rect:
                x = int(x) - int(rect[0])
                y = int(y) - int(rect[1])
            target_edit.setText(f"{int(x)},{int(y)}")
            self._append_ui_log(f"[ui] {label}: {int(x)},{int(y)}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao capturar {label}: {e}")

    def _capture_roi_corner_into(
        self,
        x_edit: QtWidgets.QLineEdit,
        y_edit: QtWidgets.QLineEdit,
        label: str,
        broker: str = "puma",
    ) -> None:
        try:
            from .win_input import find_window_rect

            x, y = get_cursor_pos()
            rect = find_window_rect(self._broker_window_hint(broker))
            if rect:
                x = int(x) - int(rect[0])
                y = int(y) - int(rect[1])
            x_edit.setText(str(int(x)))
            y_edit.setText(str(int(y)))
            self._append_ui_log(f"[ui] {label}: {int(x)},{int(y)}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao capturar {label}: {e}")

    def _calc_roi_edit_from_corners(
        self,
        x1_edit: QtWidgets.QLineEdit,
        y1_edit: QtWidgets.QLineEdit,
        x2_edit: QtWidgets.QLineEdit,
        y2_edit: QtWidgets.QLineEdit,
        roi_edit: QtWidgets.QLineEdit,
        label: str,
    ) -> None:
        try:
            x1 = int(x1_edit.text().strip())
            y1 = int(y1_edit.text().strip())
            x2 = int(x2_edit.text().strip())
            y2 = int(y2_edit.text().strip())
            rx = min(x1, x2)
            ry = min(y1, y2)
            rw = abs(x2 - x1)
            rh = abs(y2 - y1)
            roi_edit.setText(f"{rx},{ry},{rw},{rh}")
            self._append_ui_log(f"[ui] {label}: {rx},{ry},{rw},{rh}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao calcular {label}: {e}")

    def _save_point_from_edit(self, target_edit: QtWidgets.QLineEdit, key: str, label: str) -> None:
        try:
            txt = str(target_edit.text() or "").strip()
            if not txt:
                return
            parts = [int(x.strip()) for x in txt.split(",")]
            if len(parts) != 2:
                raise ValueError("formato esperado: x,y")
            self._editor.save_gui_kv({key: parts})
            self._append_ui_log(f"[ui] {label} salvo: {parts[0]},{parts[1]}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao salvar {label}: {e}")

    def _save_rect_from_edit(self, target_edit: QtWidgets.QLineEdit, key: str, label: str) -> None:
        try:
            txt = str(target_edit.text() or "").strip()
            if not txt:
                return
            parts = [int(x.strip()) for x in txt.split(",")]
            if len(parts) != 4:
                raise ValueError("formato esperado: x,y,w,h")
            self._editor.save_gui_kv({key: parts})
            self._append_ui_log(f"[ui] {label} salvo: {txt}")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao salvar {label}: {e}")

    def _refresh_point_edit(self, edit: QtWidgets.QLineEdit, value: object) -> None:
        try:
            if hasattr(value, "x") and hasattr(value, "y"):
                edit.setText(f"{int(value.x)},{int(value.y)}")
            elif isinstance(value, (list, tuple)) and len(value) == 2:
                edit.setText(f"{int(value[0])},{int(value[1])}")
        except Exception:
            pass

    def _refresh_rect_edit(self, edit: QtWidgets.QLineEdit, value: object) -> None:
        try:
            if hasattr(value, "left") and hasattr(value, "top") and hasattr(value, "width") and hasattr(value, "height"):
                edit.setText(f"{int(value.left)},{int(value.top)},{int(value.width)},{int(value.height)}")
            elif isinstance(value, (list, tuple)) and len(value) == 4:
                edit.setText(",".join(str(int(v)) for v in value))
        except Exception:
            pass

    def _test_roi_preview_from_edit(self, target_edit: QtWidgets.QLineEdit, label: str, broker: str = "puma") -> None:
        try:
            import os
            import time
            from .config import Rect, load_config
            from .gui_bot import IqOptionGuiBot
            from .puma_bot import PumaGuiBot
            from .quotex_bot import QuotexGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências do teste ROI {label}: {e}")
            return
        try:
            txt = str(target_edit.text() or "").strip()
            if not txt:
                self._append_ui_log(f"[ui] Erro: ROI {label} vazio")
                return
            roi = [int(x.strip()) for x in txt.split(",")]
            if len(roi) != 4:
                self._append_ui_log(f"[ui] Erro: ROI {label} inválido")
                return
            cfg = load_config(self._config_path)
            broker_norm = str(broker).strip().lower()
            if broker_norm == "puma":
                bot = PumaGuiBot(cfg, dry_run=True)
            elif broker_norm == "quotex":
                bot = QuotexGuiBot(cfg, dry_run=True)
            else:
                bot = IqOptionGuiBot(cfg, dry_run=True)
            roi_rect = Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
            filename = f"test_{str(label).strip().lower().replace(' ', '_')}_{int(time.time())}.png"
            img_path = bot._save_roi_debug_image(bot._gui, roi, filename)
            if not img_path:
                self._append_ui_log(f"[ui] FALHA: não foi possível capturar ROI {label}")
                return
            self._append_ui_log(f"[ui] ROI {label}: debug salvo em {filename}")
            label_norm = str(label or "").strip().lower()
            if ("cron" in label_norm) or ("timer" in label_norm):
                try:
                    bot._gui = dataclasses.replace(bot._gui, timer_roi=roi_rect)
                except Exception:
                    pass
                if str(broker).strip().lower() == "puma" and hasattr(bot, "_debug_read_timer_text"):
                    dbg = bot._debug_read_timer_text()
                    best = str(dbg.get("best") or "").strip()
                    best_row = dbg.get("best_row") or {}
                    best_image_name = str(dbg.get("best_image_name") or "").strip()
                    if best:
                        self._append_ui_log(f"[ui] ROI {label}: OCR cronômetro = '{best}'")
                        try:
                            self._append_ui_log(
                                "[ui] OCR PUMA timer vencedor: "
                                f"variant={str(best_row.get('variant') or '').strip()} "
                                f"scale={str(best_row.get('scale') or '').strip()} "
                                f"psm={str(best_row.get('psm') or '').strip()} "
                                f"raw='{str(best_row.get('raw') or '').strip()}'"
                            )
                        except Exception:
                            pass
                        if best_image_name:
                            self._append_ui_log(f"[ui] OCR PUMA timer: debug salvo em {best_image_name}")
                    else:
                        attempts = len(list(dbg.get("variants") or []))
                        self._append_ui_log(
                            f"[ui] ROI {label}: OCR cronômetro não conseguiu ler o tempo ({attempts} tentativas)"
                        )
                else:
                    txt_ocr = bot._read_timer_text()
                    if txt_ocr:
                        self._append_ui_log(f"[ui] ROI {label}: OCR cronômetro = '{txt_ocr}'")
                    else:
                        self._append_ui_log(f"[ui] ROI {label}: OCR cronômetro não conseguiu ler o tempo")
            elif broker_norm == "quotex" and "payout" in label_norm:
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(bot._cfg.gui, quotex_asset_first_result_payout_roi=roi_rect),
                    )
                except Exception:
                    pass
                res = bot._read_first_result_payout()
                payout = res.get("payout")
                min_payout = float(res.get("min_payout") or 0.0)
                accepted = bool(res.get("accepted"))
                self._append_ui_log(
                    "[ui] ROI "
                    f"{label}: payout={'-' if payout is None else f'{float(payout):.2f}%'} "
                    f"minimo={float(min_payout):.2f}% "
                    f"valido={'SIM' if accepted else 'NAO'} "
                    f"text='{str(res.get('text') or '').strip()}' "
                    f"raw='{str(res.get('raw_text') or '').strip()}' "
                    f"reason={str(res.get('reason') or '-').strip()}"
                )
            elif broker_norm == "quotex" and "hist" in label_norm:
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(bot._cfg.gui, quotex_history_roi=roi_rect),
                    )
                    bot._gui = dataclasses.replace(bot._gui, trading_history_roi=roi_rect)
                except Exception:
                    pass
                crop = bot._grab_quotex_roi_bgr(roi_rect)
                if crop is None:
                    self._append_ui_log(f"[ui] ROI {label}: não foi possível capturar a imagem do histórico")
                else:
                    res = bot._analyze_history_value_crop(crop)
                    if not res:
                        self._append_ui_log(f"[ui] ROI {label}: não foi possível analisar win/loss")
                    else:
                        self._append_ui_log(
                            "[ui] ROI "
                            f"{label}: result={str(res.get('result') or '').strip() or 'desconhecido'} "
                            f"text='{str(res.get('text') or '').strip()}' "
                            f"raw='{str(res.get('raw_text') or '').strip()}' "
                            f"zero_like={'SIM' if bool(res.get('zero_like')) else 'NAO'} "
                            f"reason={str(res.get('detection_reason') or '').strip() or '-'} "
                            f"green={float(res.get('green_ratio') or 0.0):.4f} "
                            f"red={float(res.get('red_ratio') or 0.0):.4f}"
                        )
            elif broker_norm == "quotex" and ("nome" in label_norm or "resultado" in label_norm):
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(bot._cfg.gui, quotex_asset_first_result_name_roi=roi_rect),
                    )
                    bot._gui = dataclasses.replace(bot._gui, asset_first_result_roi=roi_rect)
                except Exception:
                    pass
                res = bot._read_search_first_result_status(symbol_hint=str(self._test_symbol.text() or "").strip())
                self._append_ui_log(
                    "[ui] ROI "
                    f"{label}: text='{str(res.get('text') or '').strip()}' "
                    f"raw='{str(res.get('raw_text') or '').strip()}' "
                    f"listed={'SIM' if bool(res.get('listed')) else 'NAO'} "
                    f"otc={'SIM' if bool(res.get('has_otc')) else 'NAO'} "
                    f"reason={str(res.get('reason') or '-').strip()}"
                )
            try:
                os.startfile(img_path)
            except Exception:
                pass
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste ROI {label}: {e}")

    def _test_click_from_edit(self, target_edit: QtWidgets.QLineEdit, label: str, broker: str = "puma") -> None:
        try:
            import time
            from .win_input import activate_window, find_window_rect, left_click, move_mouse
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências do teste clique {label}: {e}")
            return
        try:
            txt = str(target_edit.text() or "").strip()
            if not txt:
                self._append_ui_log(f"[ui] Erro: clique {label} vazio")
                return
            pt = [int(x.strip()) for x in txt.split(",")]
            if len(pt) != 2:
                self._append_ui_log(f"[ui] Erro: clique {label} inválido")
                return
            label_norm = str(label or "").strip().lower()
            broker_norm = str(broker or "").strip().lower()
            if broker_norm == "puma" and "seletor tempo" in label_norm:
                manual_m5_txt = ""
                if hasattr(self, "_puma_expiry_m5_click_edit"):
                    manual_m5_txt = str(self._puma_expiry_m5_click_edit.text() or "").strip()
                if manual_m5_txt:
                    x, y = int(pt[0]), int(pt[1])
                    win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
                    activate_window(win_title)
                    time.sleep(0.15)
                    rect = find_window_rect(win_title)
                    if rect:
                        x += int(rect[0])
                        y += int(rect[1])
                    try:
                        m5_parts = [int(v.strip()) for v in manual_m5_txt.split(",")]
                        if len(m5_parts) != 2:
                            raise ValueError("ponto manual do M5 invalido")
                    except Exception as e:
                        self._append_ui_log(f"[ui] Erro no ponto manual do M5: {e}")
                        return
                    mx, my = int(m5_parts[0]), int(m5_parts[1])
                    if rect:
                        mx += int(rect[0])
                        my += int(rect[1])
                    self._append_ui_log(f"[ui] Teste clique {label}: abrindo menu em {x},{y} e clicando no M5 manual em {mx},{my}")
                    move_mouse(int(x), int(y))
                    time.sleep(0.08)
                    left_click(int(x), int(y))
                    time.sleep(0.15)
                    left_click(int(mx), int(my))
                    return

                try:
                    from .config import Point, Rect, load_config
                    from .puma_bot import PumaGuiBot
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste OCR de tempo PUMA: {e}")
                    return

                roi_txt = str(self._puma_expiry_menu_roi_edit.text() or "").strip()
                if not roi_txt:
                    self._append_ui_log("[ui] Erro: ROI menu tempo PUMA vazio")
                    return
                roi = [int(x.strip()) for x in roi_txt.split(",")]
                if len(roi) != 4:
                    self._append_ui_log("[ui] Erro: ROI menu tempo PUMA inválido")
                    return

                cfg = load_config(self._config_path)
                bot = PumaGuiBot(cfg, dry_run=True)
                win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(bot._cfg.gui, puma_window_title=win_title),
                    )
                except Exception:
                    pass
                try:
                    bot._gui = dataclasses.replace(
                        bot._gui,
                        expiry_click=Point(int(pt[0]), int(pt[1])),
                        expiry_menu_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])),
                        expiry_seconds=300,
                        expiry_label="5 min",
                    )
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao preparar teste de tempo PUMA: {e}")
                    return

                x, y = int(pt[0]), int(pt[1])
                activate_window(win_title)
                time.sleep(0.2)
                rect = find_window_rect(win_title)
                if rect:
                    x += int(rect[0])
                    y += int(rect[1])
                self._append_ui_log(f"[ui] Teste clique {label}: abrindo menu em {x},{y} e procurando M5 por OCR")
                move_mouse(int(x), int(y))
                time.sleep(0.15)
                left_click(int(x), int(y))
                time.sleep(0.30)

                pt_ocr = bot._find_expiry_option_point(bot._gui)
                if pt_ocr is None:
                    self._append_ui_log("[ui] OCR tempo PUMA: nao encontrou M5 no menu")
                    return
                self._append_ui_log(f"[ui] OCR tempo PUMA: M5 encontrado em {int(pt_ocr.x)},{int(pt_ocr.y)}. Clicando...")
                left_click(int(pt_ocr.x), int(pt_ocr.y))
                return
            if broker_norm == "puma" and "campo valor" in label_norm:
                try:
                    from .win_input import send_backspace, send_ctrl_a, send_enter, type_text
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste do campo valor PUMA: {e}")
                    return

                x, y = int(pt[0]), int(pt[1])
                broker_hint = self._broker_window_hint(broker)
                activate_window(broker_hint)
                time.sleep(0.2)
                rect = find_window_rect(broker_hint)
                if rect:
                    x += int(rect[0])
                    y += int(rect[1])
                self._append_ui_log(f"[ui] Teste clique {label}: clicando em {x},{y}, limpando campo e digitando 50")
                move_mouse(int(x), int(y))
                time.sleep(0.15)
                left_click(int(x), int(y))
                time.sleep(0.20)
                try:
                    send_ctrl_a()
                    time.sleep(0.05)
                except Exception:
                    pass
                for _ in range(8):
                    try:
                        send_backspace()
                    except Exception:
                        pass
                    time.sleep(0.02)
                type_text("50")
                time.sleep(0.08)
                try:
                    send_enter()
                except Exception:
                    pass
                return
            if broker_norm == "puma" and "histórico" in label_norm:
                try:
                    import os
                    from .config import Point, Rect, load_config
                    from .puma_bot import PumaGuiBot
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste do histórico PUMA: {e}")
                    return

                roi_txt = str(self._puma_history_roi_edit.text() or "").strip()
                if not roi_txt:
                    self._append_ui_log("[ui] Erro: ROI histórico PUMA vazio")
                    return
                roi = [int(x.strip()) for x in roi_txt.split(",")]
                if len(roi) != 4:
                    self._append_ui_log("[ui] Erro: ROI histórico PUMA inválido")
                    return

                cfg = load_config(self._config_path)
                bot = PumaGuiBot(cfg, dry_run=True)
                win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(bot._cfg.gui, puma_window_title=win_title),
                    )
                except Exception:
                    pass
                try:
                    bot._gui = dataclasses.replace(
                        bot._gui,
                        trading_history_click=Point(int(pt[0]), int(pt[1])),
                        trading_history_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])),
                    )
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao preparar teste do histórico PUMA: {e}")
                    return

                tag = str(int(time.time()))
                self._append_ui_log("[ui] Teste clique PUMA histórico: abrindo histórico e lendo último item")
                res = bot._detect_last_trade_from_history_roi(bot._gui, debug_tag=tag)
                if not res:
                    self._append_ui_log("[ui] Histórico PUMA: não foi possível ler o último item")
                else:
                    result = str(res.get("result") or "").strip().lower() or "desconhecido"
                    method = str(res.get("method") or "ocr").strip().lower()
                    detection_reason = str(res.get("detection_reason") or "").strip()
                    profit = res.get("profit")
                    profit_text = str(res.get("profit_text") or "").strip()
                    profit_top_text = str(res.get("profit_top_text") or "").strip()
                    stake_text = str(res.get("stake_text") or "").strip()
                    text = str(res.get("text") or "").strip()
                    crop_source = str(res.get("crop_source") or "").strip()
                    self._append_ui_log(
                        f"[ui] Histórico PUMA ({method}): result={result} reason={detection_reason or '-'} profit={profit} profit_top_text={profit_top_text} profit_text={profit_text} stake_text={stake_text} source={crop_source} text={text}"
                    )
                    if result == "win":
                        self._append_ui_log("[ui] OCR histórico PUMA: último item identificado como WIN")
                    elif result == "loss":
                        self._append_ui_log("[ui] OCR histórico PUMA: último item identificado como LOSS")
                try:
                    dbg_dir = os.path.join(os.getcwd(), "debug_images")
                    for fn in (
                        f"history_roi_{tag}.png",
                        f"history_row_{tag}.png",
                        f"history_profit_{tag}.png",
                        f"puma_history_roi_{tag}.png",
                        f"puma_history_symbol_{tag}.png",
                        f"puma_history_profit_top_{tag}.png",
                        f"puma_history_profit_{tag}.png",
                        f"puma_history_stake_{tag}.png",
                        f"puma_history_meta_{tag}.png",
                        f"puma_history_red_{tag}.png",
                        f"puma_history_green_{tag}.png",
                    ):
                        p = os.path.join(dbg_dir, fn)
                        if os.path.exists(p):
                            self._append_ui_log(f"[ui] Debug histórico PUMA: {fn}")
                except Exception:
                    pass
                return

            if broker_norm == "quotex" and ("seletor tempo" in label_norm or "campo tempo" in label_norm):
                try:
                    from .win_input import send_delete, send_enter, send_home, type_text
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste do campo tempo QUOTEX: {e}")
                    return
                x, y = int(pt[0]), int(pt[1])
                broker_hint = self._broker_window_hint(broker)
                activate_window(broker_hint)
                time.sleep(0.2)
                rect = find_window_rect(broker_hint)
                if rect:
                    x += int(rect[0])
                    y += int(rect[1])
                self._append_ui_log(f"[ui] Teste clique {label}: clicando em {x},{y}, limpando campo e digitando 00:05:00 (teclas=0005)")
                move_mouse(int(x), int(y))
                time.sleep(0.15)
                left_click(int(x), int(y))
                time.sleep(0.08)
                left_click(int(x), int(y))
                time.sleep(0.20)
                try:
                    send_home()
                    time.sleep(0.05)
                except Exception:
                    pass
                for _ in range(12):
                    try:
                        send_delete()
                    except Exception:
                        pass
                    time.sleep(0.02)
                type_text("0005")
                time.sleep(0.08)
                try:
                    send_enter()
                except Exception:
                    pass
                return

            if broker_norm == "quotex" and ("seletor valor" in label_norm or "campo valor" in label_norm):
                try:
                    from .win_input import send_backspace, send_ctrl_a, send_delete, send_enter, type_text
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste do campo valor QUOTEX: {e}")
                    return
                x, y = int(pt[0]), int(pt[1])
                broker_hint = self._broker_window_hint(broker)
                activate_window(broker_hint)
                time.sleep(0.2)
                rect = find_window_rect(broker_hint)
                if rect:
                    x += int(rect[0])
                    y += int(rect[1])
                self._append_ui_log(f"[ui] Teste clique {label}: clicando em {x},{y}, limpando campo e digitando 50")
                move_mouse(int(x), int(y))
                time.sleep(0.15)
                left_click(int(x), int(y))
                time.sleep(0.20)
                try:
                    send_ctrl_a()
                    time.sleep(0.05)
                except Exception:
                    pass
                for _ in range(10):
                    try:
                        send_backspace()
                    except Exception:
                        pass
                    time.sleep(0.02)
                for _ in range(6):
                    try:
                        send_delete()
                    except Exception:
                        pass
                    time.sleep(0.02)
                type_text("50")
                time.sleep(0.08)
                try:
                    send_enter()
                except Exception:
                    pass
                return

            if broker_norm == "quotex" and "histórico" in label_norm:
                try:
                    from .config import Point, Rect, load_config
                    from .quotex_bot import QuotexGuiBot
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao carregar teste do histórico QUOTEX: {e}")
                    return

                roi_txt = str(self._quotex_history_roi_edit.text() or "").strip()
                if not roi_txt:
                    self._append_ui_log("[ui] Erro: ROI histórico QUOTEX vazio")
                    return
                roi = [int(x.strip()) for x in roi_txt.split(",")]
                if len(roi) != 4:
                    self._append_ui_log("[ui] Erro: ROI histórico QUOTEX inválido")
                    return

                cfg = load_config(self._config_path)
                bot = QuotexGuiBot(cfg, dry_run=True)
                win_title = str(self._quotex_window_title_edit.text() or "").strip() or "Quotex"
                try:
                    bot._cfg = dataclasses.replace(
                        bot._cfg,
                        gui=dataclasses.replace(
                            bot._cfg.gui,
                            quotex_window_title=win_title,
                            quotex_history_click=Point(int(pt[0]), int(pt[1])),
                            quotex_history_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])),
                        ),
                    )
                    bot._gui = dataclasses.replace(
                        bot._gui,
                        trading_history_click=Point(int(pt[0]), int(pt[1])),
                        trading_history_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])),
                    )
                except Exception as e:
                    self._append_ui_log(f"[ui] Erro ao preparar teste do histórico QUOTEX: {e}")
                    return

                self._append_ui_log("[ui] Teste clique QUOTEX histórico: abrindo histórico e lendo último item")
                res = bot._detect_last_trade_from_history_roi(bot._gui, debug_tag=str(int(time.time())))
                if not res:
                    self._append_ui_log("[ui] OCR histórico QUOTEX: não foi possível ler o último item")
                else:
                    self._append_ui_log(
                        "[ui] OCR histórico QUOTEX: "
                        f"result={str(res.get('result') or '').strip() or 'desconhecido'} "
                        f"text={str(res.get('text') or '').strip()} "
                        f"raw={str(res.get('raw_text') or '').strip()} "
                        f"zero_like={'SIM' if bool(res.get('zero_like')) else 'NAO'} "
                        f"reason={str(res.get('detection_reason') or '').strip() or '-'} "
                        f"green={float(res.get('green_ratio') or 0.0):.4f} "
                        f"red={float(res.get('red_ratio') or 0.0):.4f}"
                    )
                return

            x, y = int(pt[0]), int(pt[1])
            broker_hint = self._broker_window_hint(broker)
            activate_window(broker_hint)
            time.sleep(0.2)
            rect = find_window_rect(broker_hint)
            if rect:
                x += int(rect[0])
                y += int(rect[1])
            self._append_ui_log(f"[ui] Teste clique {label}: clicando em {x},{y}")
            move_mouse(int(x), int(y))
            time.sleep(0.15)
            left_click(int(x), int(y))
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste clique {label}: {e}")

    def _build_tab_puma_config(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        scroll.setWidget(content)
        lay.addWidget(scroll)
        content_lay = QtWidgets.QVBoxLayout(content)
        form = QtWidgets.QFormLayout()

        self._puma_window_title_edit = QtWidgets.QLineEdit()
        self._puma_window_title_edit.setPlaceholderText("Puma Broker")
        form.addRow("Título da Janela:", self._puma_window_title_edit)

        def _roi_row():
            roi_edit = QtWidgets.QLineEdit()
            btn_test = QtWidgets.QPushButton("Testar ROI")
            x1 = QtWidgets.QLineEdit()
            y1 = QtWidgets.QLineEdit()
            x2 = QtWidgets.QLineEdit()
            y2 = QtWidgets.QLineEdit()
            btn_p1 = QtWidgets.QPushButton("Ponto 1")
            btn_p2 = QtWidgets.QPushButton("Ponto 2")
            btn_calc = QtWidgets.QPushButton("Calcular ROI")
            row = QtWidgets.QHBoxLayout()
            row.addWidget(QtWidgets.QLabel("X1"))
            row.addWidget(x1)
            row.addWidget(QtWidgets.QLabel("Y1"))
            row.addWidget(y1)
            row.addWidget(btn_p1)
            row.addSpacing(8)
            row.addWidget(QtWidgets.QLabel("X2"))
            row.addWidget(x2)
            row.addWidget(QtWidgets.QLabel("Y2"))
            row.addWidget(y2)
            row.addWidget(btn_p2)
            row.addSpacing(8)
            row.addWidget(btn_calc)
            roi_top_row = QtWidgets.QHBoxLayout()
            roi_top_row.addWidget(roi_edit)
            roi_top_row.addWidget(btn_test)
            return roi_edit, btn_test, x1, y1, x2, y2, btn_p1, btn_p2, btn_calc, roi_top_row, row

        self._puma_chart_roi_edit, self._btn_puma_chart_test, self._puma_chart_x1, self._puma_chart_y1, self._puma_chart_x2, self._puma_chart_y2, self._btn_puma_chart_p1, self._btn_puma_chart_p2, self._btn_puma_chart_calc, puma_chart_top_row, puma_chart_row = _roi_row()
        form.addRow("ROI Gráfico:", puma_chart_top_row)
        form.addRow("Captura ROI Gráfico:", puma_chart_row)

        self._puma_asset_first_result_roi_edit, self._btn_puma_asset_first_result_roi_test, self._puma_asset_first_result_x1, self._puma_asset_first_result_y1, self._puma_asset_first_result_x2, self._puma_asset_first_result_y2, self._btn_puma_asset_first_result_p1, self._btn_puma_asset_first_result_p2, self._btn_puma_asset_first_result_calc, puma_asset_first_result_top_row, puma_asset_first_result_row = _roi_row()
        form.addRow("ROI Primeiro Resultado:", puma_asset_first_result_top_row)
        form.addRow("Captura ROI 1o Resultado:", puma_asset_first_result_row)

        self._puma_asset_closed_roi_edit, self._btn_puma_asset_closed_roi_test, self._puma_asset_closed_x1, self._puma_asset_closed_y1, self._puma_asset_closed_x2, self._puma_asset_closed_y2, self._btn_puma_asset_closed_p1, self._btn_puma_asset_closed_p2, self._btn_puma_asset_closed_calc, puma_asset_closed_top_row, puma_asset_closed_row = _roi_row()
        form.addRow("ROI Texto Fechado:", puma_asset_closed_top_row)
        form.addRow("Captura ROI Fechado:", puma_asset_closed_row)

        self._puma_expiry_menu_roi_edit, self._btn_puma_expiry_menu_test, self._puma_expiry_menu_x1, self._puma_expiry_menu_y1, self._puma_expiry_menu_x2, self._puma_expiry_menu_y2, self._btn_puma_expiry_menu_p1, self._btn_puma_expiry_menu_p2, self._btn_puma_expiry_menu_calc, puma_expiry_menu_top_row, puma_expiry_menu_row = _roi_row()
        form.addRow("ROI Menu Tempo:", puma_expiry_menu_top_row)
        form.addRow("Captura ROI Tempo:", puma_expiry_menu_row)

        self._puma_timer_roi_edit, self._btn_puma_timer_test, self._puma_timer_x1, self._puma_timer_y1, self._puma_timer_x2, self._puma_timer_y2, self._btn_puma_timer_p1, self._btn_puma_timer_p2, self._btn_puma_timer_calc, puma_timer_top_row, puma_timer_row = _roi_row()
        form.addRow("ROI Cronômetro:", puma_timer_top_row)
        form.addRow("Captura ROI Cronômetro:", puma_timer_row)

        self._puma_history_roi_edit, self._btn_puma_history_test, self._puma_history_x1, self._puma_history_y1, self._puma_history_x2, self._puma_history_y2, self._btn_puma_history_p1, self._btn_puma_history_p2, self._btn_puma_history_calc, puma_history_top_row, puma_history_row = _roi_row()
        form.addRow("ROI Histórico:", puma_history_top_row)
        form.addRow("Captura ROI Histórico:", puma_history_row)

        self._puma_operations_roi_edit, self._btn_puma_operations_test, self._puma_operations_x1, self._puma_operations_y1, self._puma_operations_x2, self._puma_operations_y2, self._btn_puma_operations_p1, self._btn_puma_operations_p2, self._btn_puma_operations_calc, puma_operations_top_row, puma_operations_row = _roi_row()
        form.addRow("ROI Operações (ROI ao vivo):", puma_operations_top_row)
        form.addRow("Captura ROI Operações:", puma_operations_row)

        self._puma_live_bias_enabled = QtWidgets.QCheckBox(
            "Monitorar a favor/contra na aba Operações (CV + card na tela)"
        )
        self._puma_live_bias_enabled.setChecked(True)
        self._puma_live_bias_enabled.setToolTip(
            "Assim que a operação abre, o robô clica em Operações e lê continuamente a cor do preço/ROI "
            "(verde=a favor, vermelho=contra), mostrando um card no topo da tela."
        )
        form.addRow("", self._puma_live_bias_enabled)

        self._puma_history_result_read_mode = self._create_history_result_read_mode_combo()
        form.addRow("Leitura do resultado:", self._puma_history_result_read_mode)

        self._puma_require_listed_ocr = QtWidgets.QCheckBox(
            "Exigir OCR 'listado' no primeiro resultado da busca (PUMA)"
        )
        self._puma_require_listed_ocr.setChecked(False)
        self._puma_require_listed_ocr.setToolTip(
            "Desligado (padrao): se fechado=NAO e vazio=NAO, seleciona o ativo mesmo sem OCR ler o nome.\n"
            "Ligado: cancela quando o OCR nao confirmar 'listado' (texto ilegivel conta como falha)."
        )
        form.addRow("", self._puma_require_listed_ocr)

        self._puma_asset_search_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_asset_search_click = QtWidgets.QPushButton("Capturar '+'")
        self._btn_puma_asset_search_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_asset_search_click_edit)
        row.addWidget(self._btn_puma_asset_search_click)
        row.addWidget(self._btn_puma_asset_search_test)
        form.addRow("Clique Botão '+':", row)

        self._puma_asset_result_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_asset_result_click = QtWidgets.QPushButton("Capturar Ativo")
        self._btn_puma_asset_result_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_asset_result_click_edit)
        row.addWidget(self._btn_puma_asset_result_click)
        row.addWidget(self._btn_puma_asset_result_test)
        form.addRow("Clique Opção do Ativo:", row)

        self._puma_invest_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_invest_click = QtWidgets.QPushButton("Capturar Valor")
        self._btn_puma_invest_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_invest_click_edit)
        row.addWidget(self._btn_puma_invest_click)
        row.addWidget(self._btn_puma_invest_test)
        form.addRow("Clique Campo Valor:", row)

        self._puma_expiry_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_expiry_click = QtWidgets.QPushButton("Capturar Tempo")
        self._btn_puma_expiry_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_expiry_click_edit)
        row.addWidget(self._btn_puma_expiry_click)
        row.addWidget(self._btn_puma_expiry_test)
        form.addRow("Clique Seletor Tempo:", row)

        def _puma_time_point_row(caption: str):
            edit = QtWidgets.QLineEdit()
            btn_cap = QtWidgets.QPushButton("Capturar")
            btn_test = QtWidgets.QPushButton("Testar")
            row_local = QtWidgets.QHBoxLayout()
            row_local.addWidget(edit)
            row_local.addWidget(btn_cap)
            row_local.addWidget(btn_test)
            form.addRow(caption, row_local)
            return edit, btn_cap, btn_test

        self._puma_expiry_m1_click_edit, self._btn_puma_expiry_m1_click, self._btn_puma_expiry_m1_test = _puma_time_point_row("Clique Tempo M1:")
        self._puma_expiry_m2_click_edit, self._btn_puma_expiry_m2_click, self._btn_puma_expiry_m2_test = _puma_time_point_row("Clique Tempo M2:")
        self._puma_expiry_m3_click_edit, self._btn_puma_expiry_m3_click, self._btn_puma_expiry_m3_test = _puma_time_point_row("Clique Tempo M3:")
        self._puma_expiry_m4_click_edit, self._btn_puma_expiry_m4_click, self._btn_puma_expiry_m4_test = _puma_time_point_row("Clique Tempo M4:")
        self._puma_expiry_m5_click_edit, self._btn_puma_expiry_m5_click, self._btn_puma_expiry_m5_test = _puma_time_point_row("Clique Tempo M5:")
        self._puma_expiry_m15_click_edit, self._btn_puma_expiry_m15_click, self._btn_puma_expiry_m15_test = _puma_time_point_row("Clique Tempo M15:")

        self._puma_call_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_call_click = QtWidgets.QPushButton("Capturar CALL")
        self._btn_puma_call_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_call_click_edit)
        row.addWidget(self._btn_puma_call_click)
        row.addWidget(self._btn_puma_call_test)
        form.addRow("Clique CALL:", row)

        self._puma_put_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_put_click = QtWidgets.QPushButton("Capturar PUT")
        self._btn_puma_put_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_put_click_edit)
        row.addWidget(self._btn_puma_put_click)
        row.addWidget(self._btn_puma_put_test)
        form.addRow("Clique PUT:", row)

        self._puma_history_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_history_click = QtWidgets.QPushButton("Capturar Histórico")
        self._btn_puma_history_click_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_history_click_edit)
        row.addWidget(self._btn_puma_history_click)
        row.addWidget(self._btn_puma_history_click_test)
        form.addRow("Clique Histórico:", row)

        self._puma_operations_click_edit = QtWidgets.QLineEdit()
        self._btn_puma_operations_click = QtWidgets.QPushButton("Capturar Operações")
        self._btn_puma_operations_click_test = QtWidgets.QPushButton("Testar Clique")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._puma_operations_click_edit)
        row.addWidget(self._btn_puma_operations_click)
        row.addWidget(self._btn_puma_operations_click_test)
        form.addRow("Clique Operações:", row)

        self._btn_puma_save = QtWidgets.QPushButton("Salvar Config PUMA")
        form.addRow("", self._btn_puma_save)

        content_lay.addLayout(form)
        content_lay.addStretch(1)
        self._tabs.addTab(w, "Config PUMA")

        self._btn_puma_chart_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_chart_x1, self._puma_chart_y1, "PUMA ROI gráfico P1"))
        self._btn_puma_chart_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_chart_x2, self._puma_chart_y2, "PUMA ROI gráfico P2"))
        self._btn_puma_chart_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_chart_x1, self._puma_chart_y1, self._puma_chart_x2, self._puma_chart_y2, self._puma_chart_roi_edit, "ROI gráfico PUMA"))
        self._btn_puma_chart_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._puma_chart_roi_edit, "PUMA gráfico", broker="puma"))
        self._btn_puma_asset_first_result_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_asset_first_result_x1, self._puma_asset_first_result_y1, "PUMA ROI primeiro resultado P1"))
        self._btn_puma_asset_first_result_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_asset_first_result_x2, self._puma_asset_first_result_y2, "PUMA ROI primeiro resultado P2"))
        self._btn_puma_asset_first_result_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_asset_first_result_x1, self._puma_asset_first_result_y1, self._puma_asset_first_result_x2, self._puma_asset_first_result_y2, self._puma_asset_first_result_roi_edit, "ROI primeiro resultado PUMA"))
        self._btn_puma_asset_first_result_roi_test.clicked.connect(self._test_puma_asset_first_result_roi)
        self._btn_puma_asset_closed_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_asset_closed_x1, self._puma_asset_closed_y1, "PUMA ROI texto fechado P1"))
        self._btn_puma_asset_closed_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_asset_closed_x2, self._puma_asset_closed_y2, "PUMA ROI texto fechado P2"))
        self._btn_puma_asset_closed_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_asset_closed_x1, self._puma_asset_closed_y1, self._puma_asset_closed_x2, self._puma_asset_closed_y2, self._puma_asset_closed_roi_edit, "ROI texto fechado PUMA"))
        self._btn_puma_asset_closed_roi_test.clicked.connect(self._test_puma_asset_closed_roi)
        self._btn_puma_expiry_menu_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_expiry_menu_x1, self._puma_expiry_menu_y1, "PUMA ROI menu tempo P1"))
        self._btn_puma_expiry_menu_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_expiry_menu_x2, self._puma_expiry_menu_y2, "PUMA ROI menu tempo P2"))
        self._btn_puma_expiry_menu_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_expiry_menu_x1, self._puma_expiry_menu_y1, self._puma_expiry_menu_x2, self._puma_expiry_menu_y2, self._puma_expiry_menu_roi_edit, "ROI menu tempo PUMA"))
        self._btn_puma_expiry_menu_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._puma_expiry_menu_roi_edit, "PUMA menu tempo", broker="puma"))
        self._btn_puma_timer_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_timer_x1, self._puma_timer_y1, "PUMA ROI cronômetro P1"))
        self._btn_puma_timer_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_timer_x2, self._puma_timer_y2, "PUMA ROI cronômetro P2"))
        self._btn_puma_timer_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_timer_x1, self._puma_timer_y1, self._puma_timer_x2, self._puma_timer_y2, self._puma_timer_roi_edit, "ROI cronômetro PUMA"))
        self._btn_puma_timer_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._puma_timer_roi_edit, "PUMA cronômetro", broker="puma"))
        self._btn_puma_history_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_history_x1, self._puma_history_y1, "PUMA ROI histórico P1"))
        self._btn_puma_history_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_history_x2, self._puma_history_y2, "PUMA ROI histórico P2"))
        self._btn_puma_history_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_history_x1, self._puma_history_y1, self._puma_history_x2, self._puma_history_y2, self._puma_history_roi_edit, "ROI histórico PUMA"))
        self._btn_puma_history_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._puma_history_roi_edit, "PUMA histórico", broker="puma"))
        self._btn_puma_operations_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_operations_x1, self._puma_operations_y1, "PUMA ROI operações P1"))
        self._btn_puma_operations_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._puma_operations_x2, self._puma_operations_y2, "PUMA ROI operações P2"))
        self._btn_puma_operations_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._puma_operations_x1, self._puma_operations_y1, self._puma_operations_x2, self._puma_operations_y2, self._puma_operations_roi_edit, "ROI operações PUMA"))
        self._btn_puma_operations_test.clicked.connect(self._test_puma_operations_live_bias)
        self._btn_puma_asset_search_click.clicked.connect(lambda: self._capture_point_into(self._puma_asset_search_click_edit, "PUMA botão '+'"))
        self._btn_puma_asset_search_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_asset_search_click_edit, "PUMA botão '+'", broker="puma"))
        self._btn_puma_asset_result_click.clicked.connect(lambda: self._capture_point_into(self._puma_asset_result_click_edit, "PUMA opção do ativo"))
        self._btn_puma_asset_result_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_asset_result_click_edit, "PUMA opção do ativo", broker="puma"))
        self._btn_puma_invest_click.clicked.connect(lambda: self._capture_point_into(self._puma_invest_click_edit, "PUMA campo valor"))
        self._btn_puma_invest_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_invest_click_edit, "PUMA campo valor", broker="puma"))
        self._btn_puma_expiry_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_click_edit, "PUMA seletor tempo"))
        self._btn_puma_expiry_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_click_edit, "PUMA seletor tempo", broker="puma"))
        self._btn_puma_expiry_m1_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m1_click_edit, "PUMA tempo M1"))
        self._btn_puma_expiry_m1_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m1_click_edit, "PUMA tempo M1", broker="puma"))
        self._btn_puma_expiry_m2_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m2_click_edit, "PUMA tempo M2"))
        self._btn_puma_expiry_m2_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m2_click_edit, "PUMA tempo M2", broker="puma"))
        self._btn_puma_expiry_m3_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m3_click_edit, "PUMA tempo M3"))
        self._btn_puma_expiry_m3_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m3_click_edit, "PUMA tempo M3", broker="puma"))
        self._btn_puma_expiry_m4_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m4_click_edit, "PUMA tempo M4"))
        self._btn_puma_expiry_m4_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m4_click_edit, "PUMA tempo M4", broker="puma"))
        self._btn_puma_expiry_m5_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m5_click_edit, "PUMA tempo M5"))
        self._btn_puma_expiry_m5_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m5_click_edit, "PUMA tempo M5", broker="puma"))
        self._btn_puma_expiry_m15_click.clicked.connect(lambda: self._capture_point_into(self._puma_expiry_m15_click_edit, "PUMA tempo M15"))
        self._btn_puma_expiry_m15_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_expiry_m15_click_edit, "PUMA tempo M15", broker="puma"))
        self._btn_puma_call_click.clicked.connect(lambda: self._capture_point_into(self._puma_call_click_edit, "PUMA botão CALL"))
        self._btn_puma_call_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_call_click_edit, "PUMA botão CALL", broker="puma"))
        self._btn_puma_put_click.clicked.connect(lambda: self._capture_point_into(self._puma_put_click_edit, "PUMA botão PUT"))
        self._btn_puma_put_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_put_click_edit, "PUMA botão PUT", broker="puma"))
        self._btn_puma_history_click.clicked.connect(lambda: self._capture_point_into(self._puma_history_click_edit, "PUMA botão histórico"))
        self._btn_puma_history_click_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_history_click_edit, "PUMA botão histórico", broker="puma"))
        self._btn_puma_operations_click.clicked.connect(lambda: self._capture_point_into(self._puma_operations_click_edit, "PUMA botão operações"))
        self._btn_puma_operations_click_test.clicked.connect(lambda: self._test_click_from_edit(self._puma_operations_click_edit, "PUMA botão operações", broker="puma"))
        self._btn_puma_save.clicked.connect(self._save_puma_config)
        self._puma_pt_fields = {
            "puma_asset_search_click": self._puma_asset_search_click_edit,
            "puma_asset_result_click": self._puma_asset_result_click_edit,
            "puma_invest_click": self._puma_invest_click_edit,
            "puma_expiry_click": self._puma_expiry_click_edit,
            "puma_expiry_m1_click": self._puma_expiry_m1_click_edit,
            "puma_expiry_m2_click": self._puma_expiry_m2_click_edit,
            "puma_expiry_m3_click": self._puma_expiry_m3_click_edit,
            "puma_expiry_m4_click": self._puma_expiry_m4_click_edit,
            "puma_expiry_m5_click": self._puma_expiry_m5_click_edit,
            "puma_expiry_m15_click": self._puma_expiry_m15_click_edit,
            "puma_call_click": self._puma_call_click_edit,
            "puma_put_click": self._puma_put_click_edit,
            "puma_history_click": self._puma_history_click_edit,
            "puma_operations_click": self._puma_operations_click_edit,
        }
        for ed in self._puma_pt_fields.values():
            ed.installEventFilter(self)
        for ed in (
            self._puma_chart_roi_edit,
            self._puma_chart_x1,
            self._puma_chart_y1,
            self._puma_chart_x2,
            self._puma_chart_y2,
            self._puma_asset_first_result_roi_edit,
            self._puma_asset_first_result_x1,
            self._puma_asset_first_result_y1,
            self._puma_asset_first_result_x2,
            self._puma_asset_first_result_y2,
            self._puma_asset_closed_roi_edit,
            self._puma_asset_closed_x1,
            self._puma_asset_closed_y1,
            self._puma_asset_closed_x2,
            self._puma_asset_closed_y2,
            self._puma_expiry_menu_roi_edit,
            self._puma_expiry_menu_x1,
            self._puma_expiry_menu_y1,
            self._puma_expiry_menu_x2,
            self._puma_expiry_menu_y2,
            self._puma_timer_roi_edit,
            self._puma_timer_x1,
            self._puma_timer_y1,
            self._puma_timer_x2,
            self._puma_timer_y2,
            self._puma_history_roi_edit,
            self._puma_history_x1,
            self._puma_history_y1,
            self._puma_history_x2,
            self._puma_history_y2,
            self._puma_operations_roi_edit,
            self._puma_operations_x1,
            self._puma_operations_y1,
            self._puma_operations_x2,
            self._puma_operations_y2,
        ):
            ed.installEventFilter(self)

    def _build_tab_quotex_config(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        scroll.setWidget(content)
        lay.addWidget(scroll)
        content_lay = QtWidgets.QVBoxLayout(content)
        form = QtWidgets.QFormLayout()

        self._quotex_window_title_edit = QtWidgets.QLineEdit()
        self._quotex_window_title_edit.setPlaceholderText("Quotex")
        form.addRow("Título da Janela:", self._quotex_window_title_edit)

        def _roi_row():
            roi_edit = QtWidgets.QLineEdit()
            btn_test = QtWidgets.QPushButton("Testar ROI")
            x1 = QtWidgets.QLineEdit()
            y1 = QtWidgets.QLineEdit()
            x2 = QtWidgets.QLineEdit()
            y2 = QtWidgets.QLineEdit()
            btn_p1 = QtWidgets.QPushButton("Ponto 1")
            btn_p2 = QtWidgets.QPushButton("Ponto 2")
            btn_calc = QtWidgets.QPushButton("Calcular ROI")
            row = QtWidgets.QHBoxLayout()
            row.addWidget(QtWidgets.QLabel("X1"))
            row.addWidget(x1)
            row.addWidget(QtWidgets.QLabel("Y1"))
            row.addWidget(y1)
            row.addWidget(btn_p1)
            row.addSpacing(8)
            row.addWidget(QtWidgets.QLabel("X2"))
            row.addWidget(x2)
            row.addWidget(QtWidgets.QLabel("Y2"))
            row.addWidget(y2)
            row.addWidget(btn_p2)
            row.addSpacing(8)
            row.addWidget(btn_calc)
            roi_top_row = QtWidgets.QHBoxLayout()
            roi_top_row.addWidget(roi_edit)
            roi_top_row.addWidget(btn_test)
            return roi_edit, btn_test, x1, y1, x2, y2, btn_p1, btn_p2, btn_calc, roi_top_row, row

        self._quotex_name_roi_edit, self._btn_quotex_name_roi_test, self._quotex_name_x1, self._quotex_name_y1, self._quotex_name_x2, self._quotex_name_y2, self._btn_quotex_name_p1, self._btn_quotex_name_p2, self._btn_quotex_name_calc, quotex_name_top_row, quotex_name_row = _roi_row()
        self._quotex_name_roi_edit.setPlaceholderText("x,y,w,h")
        form.addRow("ROI Nome 1o Resultado:", quotex_name_top_row)
        form.addRow("Captura ROI Nome:", quotex_name_row)

        self._quotex_payout_roi_edit, self._btn_quotex_payout_roi_test, self._quotex_payout_x1, self._quotex_payout_y1, self._quotex_payout_x2, self._quotex_payout_y2, self._btn_quotex_payout_p1, self._btn_quotex_payout_p2, self._btn_quotex_payout_calc, quotex_payout_top_row, quotex_payout_row = _roi_row()
        self._quotex_payout_roi_edit.setPlaceholderText("x,y,w,h")
        form.addRow("ROI Payout 1o Resultado:", quotex_payout_top_row)
        form.addRow("Captura ROI Payout:", quotex_payout_row)

        self._quotex_history_roi_edit, self._btn_quotex_history_roi_test, self._quotex_history_x1, self._quotex_history_y1, self._quotex_history_x2, self._quotex_history_y2, self._btn_quotex_history_p1, self._btn_quotex_history_p2, self._btn_quotex_history_calc, quotex_history_top_row, quotex_history_row = _roi_row()
        self._quotex_history_roi_edit.setPlaceholderText("x,y,w,h")
        form.addRow("ROI Histórico:", quotex_history_top_row)
        form.addRow("Captura ROI Histórico:", quotex_history_row)

        self._quotex_history_result_read_mode = self._create_history_result_read_mode_combo()
        form.addRow("Leitura do resultado:", self._quotex_history_result_read_mode)

        self._quotex_timer_roi_edit, self._btn_quotex_timer_roi_test, self._quotex_timer_x1, self._quotex_timer_y1, self._quotex_timer_x2, self._quotex_timer_y2, self._btn_quotex_timer_p1, self._btn_quotex_timer_p2, self._btn_quotex_timer_calc, quotex_timer_top_row, quotex_timer_row = _roi_row()
        self._quotex_timer_roi_edit.setPlaceholderText("x,y,w,h")
        form.addRow("ROI Cronômetro:", quotex_timer_top_row)
        form.addRow("Captura ROI Cronômetro:", quotex_timer_row)

        def _point_row(caption: str, cap_label: str, test_label: str = "Testar Clique"):
            edit = QtWidgets.QLineEdit()
            btn_cap = QtWidgets.QPushButton(cap_label)
            btn_test = QtWidgets.QPushButton(test_label)
            row_local = QtWidgets.QHBoxLayout()
            row_local.addWidget(edit)
            row_local.addWidget(btn_cap)
            row_local.addWidget(btn_test)
            form.addRow(caption, row_local)
            return edit, btn_cap, btn_test

        self._quotex_assets_button_click_edit, self._btn_quotex_assets_button_click, self._btn_quotex_assets_button_test = _point_row("Clique Botão + Ativos:", "Capturar +")
        self._quotex_asset_input_click_edit, self._btn_quotex_asset_input_click, self._btn_quotex_asset_input_test = _point_row("Clique Input Ativo:", "Capturar Input")
        self._quotex_invest_click_edit, self._btn_quotex_invest_click, self._btn_quotex_invest_test = _point_row("Clique Seletor Valor:", "Capturar Valor")
        self._quotex_expiry_click_edit, self._btn_quotex_expiry_click, self._btn_quotex_expiry_test = _point_row("Clique Seletor Tempo:", "Capturar Tempo")
        self._quotex_call_click_edit, self._btn_quotex_call_click, self._btn_quotex_call_test = _point_row("Clique CALL:", "Capturar CALL")
        self._quotex_put_click_edit, self._btn_quotex_put_click, self._btn_quotex_put_test = _point_row("Clique PUT:", "Capturar PUT")
        self._quotex_history_click_edit, self._btn_quotex_history_click, self._btn_quotex_history_click_test = _point_row("Clique Histórico:", "Capturar Histórico")

        self._quotex_min_payout_spin = QtWidgets.QDoubleSpinBox()
        self._quotex_min_payout_spin.setRange(0.0, 100.0)
        self._quotex_min_payout_spin.setDecimals(1)
        self._quotex_min_payout_spin.setSingleStep(1.0)
        self._quotex_min_payout_spin.setSuffix("%")
        self._quotex_min_payout_spin.setValue(85.0)
        form.addRow("Payout mínimo aceito:", self._quotex_min_payout_spin)

        self._btn_quotex_save = QtWidgets.QPushButton("Salvar Config Quotex")
        form.addRow("", self._btn_quotex_save)

        content_lay.addLayout(form)
        content_lay.addStretch(1)
        self._tabs.addTab(w, "Config Quotex")

        self._btn_quotex_name_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_name_x1, self._quotex_name_y1, "QUOTEX ROI nome P1", broker="quotex"))
        self._btn_quotex_name_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_name_x2, self._quotex_name_y2, "QUOTEX ROI nome P2", broker="quotex"))
        self._btn_quotex_name_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._quotex_name_x1, self._quotex_name_y1, self._quotex_name_x2, self._quotex_name_y2, self._quotex_name_roi_edit, "ROI nome QUOTEX"))
        self._btn_quotex_name_roi_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._quotex_name_roi_edit, "QUOTEX nome resultado", broker="quotex"))

        self._btn_quotex_payout_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_payout_x1, self._quotex_payout_y1, "QUOTEX ROI payout P1", broker="quotex"))
        self._btn_quotex_payout_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_payout_x2, self._quotex_payout_y2, "QUOTEX ROI payout P2", broker="quotex"))
        self._btn_quotex_payout_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._quotex_payout_x1, self._quotex_payout_y1, self._quotex_payout_x2, self._quotex_payout_y2, self._quotex_payout_roi_edit, "ROI payout QUOTEX"))
        self._btn_quotex_payout_roi_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._quotex_payout_roi_edit, "QUOTEX payout resultado", broker="quotex"))

        self._btn_quotex_history_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_history_x1, self._quotex_history_y1, "QUOTEX ROI histórico P1", broker="quotex"))
        self._btn_quotex_history_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_history_x2, self._quotex_history_y2, "QUOTEX ROI histórico P2", broker="quotex"))
        self._btn_quotex_history_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._quotex_history_x1, self._quotex_history_y1, self._quotex_history_x2, self._quotex_history_y2, self._quotex_history_roi_edit, "ROI histórico QUOTEX"))
        self._btn_quotex_history_roi_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._quotex_history_roi_edit, "QUOTEX histórico", broker="quotex"))

        self._btn_quotex_timer_p1.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_timer_x1, self._quotex_timer_y1, "QUOTEX ROI cronômetro P1", broker="quotex"))
        self._btn_quotex_timer_p2.clicked.connect(lambda: self._capture_roi_corner_into(self._quotex_timer_x2, self._quotex_timer_y2, "QUOTEX ROI cronômetro P2", broker="quotex"))
        self._btn_quotex_timer_calc.clicked.connect(lambda: self._calc_roi_edit_from_corners(self._quotex_timer_x1, self._quotex_timer_y1, self._quotex_timer_x2, self._quotex_timer_y2, self._quotex_timer_roi_edit, "ROI cronômetro QUOTEX"))
        self._btn_quotex_timer_roi_test.clicked.connect(lambda: self._test_roi_preview_from_edit(self._quotex_timer_roi_edit, "QUOTEX cronômetro", broker="quotex"))

        self._btn_quotex_assets_button_click.clicked.connect(lambda: self._capture_point_into(self._quotex_assets_button_click_edit, "QUOTEX botão + ativos", broker="quotex"))
        self._btn_quotex_assets_button_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_assets_button_click_edit, "QUOTEX botão + ativos", broker="quotex"))
        self._btn_quotex_asset_input_click.clicked.connect(lambda: self._capture_point_into(self._quotex_asset_input_click_edit, "QUOTEX input ativo", broker="quotex"))
        self._btn_quotex_asset_input_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_asset_input_click_edit, "QUOTEX input ativo", broker="quotex"))
        self._btn_quotex_invest_click.clicked.connect(lambda: self._capture_point_into(self._quotex_invest_click_edit, "QUOTEX campo valor", broker="quotex"))
        self._btn_quotex_invest_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_invest_click_edit, "QUOTEX campo valor", broker="quotex"))
        self._btn_quotex_expiry_click.clicked.connect(lambda: self._capture_point_into(self._quotex_expiry_click_edit, "QUOTEX seletor tempo", broker="quotex"))
        self._btn_quotex_expiry_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_expiry_click_edit, "QUOTEX seletor tempo", broker="quotex"))
        self._btn_quotex_call_click.clicked.connect(lambda: self._capture_point_into(self._quotex_call_click_edit, "QUOTEX botão CALL", broker="quotex"))
        self._btn_quotex_call_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_call_click_edit, "QUOTEX botão CALL", broker="quotex"))
        self._btn_quotex_put_click.clicked.connect(lambda: self._capture_point_into(self._quotex_put_click_edit, "QUOTEX botão PUT", broker="quotex"))
        self._btn_quotex_put_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_put_click_edit, "QUOTEX botão PUT", broker="quotex"))
        self._btn_quotex_history_click.clicked.connect(lambda: self._capture_point_into(self._quotex_history_click_edit, "QUOTEX botão histórico", broker="quotex"))
        self._btn_quotex_history_click_test.clicked.connect(lambda: self._test_click_from_edit(self._quotex_history_click_edit, "QUOTEX botão histórico", broker="quotex"))
        self._btn_quotex_save.clicked.connect(self._save_quotex_config)

        self._quotex_pt_fields = {
            "quotex_assets_button_click": self._quotex_assets_button_click_edit,
            "quotex_asset_input_click": self._quotex_asset_input_click_edit,
            "quotex_invest_click": self._quotex_invest_click_edit,
            "quotex_expiry_click": self._quotex_expiry_click_edit,
            "quotex_call_click": self._quotex_call_click_edit,
            "quotex_put_click": self._quotex_put_click_edit,
            "quotex_history_click": self._quotex_history_click_edit,
        }
        for ed in self._quotex_pt_fields.values():
            ed.installEventFilter(self)
        for ed in (
            self._quotex_name_roi_edit,
            self._quotex_name_x1,
            self._quotex_name_y1,
            self._quotex_name_x2,
            self._quotex_name_y2,
            self._quotex_payout_roi_edit,
            self._quotex_payout_x1,
            self._quotex_payout_y1,
            self._quotex_payout_x2,
            self._quotex_payout_y2,
            self._quotex_history_roi_edit,
            self._quotex_history_x1,
            self._quotex_history_y1,
            self._quotex_history_x2,
            self._quotex_history_y2,
            self._quotex_timer_roi_edit,
            self._quotex_timer_x1,
            self._quotex_timer_y1,
            self._quotex_timer_x2,
            self._quotex_timer_y2,
        ):
            ed.installEventFilter(self)

    def _save_quotex_config(self) -> None:
        try:
            gui_kv: dict[str, Any] = {
                "quotex_window_title": str(self._quotex_window_title_edit.text() or "").strip() or "Quotex",
                "quotex_min_payout_percent": float(self._quotex_min_payout_spin.value()),
                "history_result_read_mode": self._history_result_read_mode_from_ui(),
            }
            point_fields = {
                "quotex_assets_button_click": self._quotex_assets_button_click_edit,
                "quotex_asset_input_click": self._quotex_asset_input_click_edit,
                "quotex_invest_click": self._quotex_invest_click_edit,
                "quotex_expiry_click": self._quotex_expiry_click_edit,
                "quotex_call_click": self._quotex_call_click_edit,
                "quotex_put_click": self._quotex_put_click_edit,
                "quotex_history_click": self._quotex_history_click_edit,
            }
            rect_fields = {
                "quotex_asset_first_result_name_roi": self._quotex_name_roi_edit,
                "quotex_asset_first_result_payout_roi": self._quotex_payout_roi_edit,
                "quotex_history_roi": self._quotex_history_roi_edit,
                "quotex_timer_roi": self._quotex_timer_roi_edit,
            }
            for key, edit in point_fields.items():
                txt = str(edit.text() or "").strip()
                if txt:
                    parts = [int(x.strip()) for x in txt.split(",")]
                    if len(parts) != 2:
                        raise ValueError(f"{key}: formato esperado x,y")
                    gui_kv[key] = parts
            for key, edit in rect_fields.items():
                txt = str(edit.text() or "").strip()
                if txt:
                    parts = [int(x.strip()) for x in txt.split(",")]
                    if len(parts) != 4:
                        raise ValueError(f"{key}: formato esperado x,y,w,h")
                    gui_kv[key] = parts
            self._editor.save_gui_kv(gui_kv)
            self._append_ui_log("[ui] Config Quotex salva.")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao salvar Config Quotex: {e}")

    def _refresh_quotex_config(self) -> None:
        try:
            from .config import load_config

            cfg = load_config(self._config_path)
            gui = cfg.gui
            self._quotex_window_title_edit.setText(str(getattr(gui, "quotex_window_title", "") or "Quotex"))
            self._refresh_rect_edit(self._quotex_name_roi_edit, getattr(gui, "quotex_asset_first_result_name_roi", None))
            self._refresh_rect_edit(self._quotex_payout_roi_edit, getattr(gui, "quotex_asset_first_result_payout_roi", None))
            self._refresh_rect_edit(self._quotex_history_roi_edit, getattr(gui, "quotex_history_roi", None))
            self._refresh_rect_edit(self._quotex_timer_roi_edit, getattr(gui, "quotex_timer_roi", None))
            self._refresh_point_edit(self._quotex_assets_button_click_edit, getattr(gui, "quotex_assets_button_click", None))
            self._refresh_point_edit(self._quotex_asset_input_click_edit, getattr(gui, "quotex_asset_input_click", None))
            self._refresh_point_edit(self._quotex_invest_click_edit, getattr(gui, "quotex_invest_click", None))
            self._refresh_point_edit(self._quotex_expiry_click_edit, getattr(gui, "quotex_expiry_click", None))
            self._refresh_point_edit(self._quotex_call_click_edit, getattr(gui, "quotex_call_click", None))
            self._refresh_point_edit(self._quotex_put_click_edit, getattr(gui, "quotex_put_click", None))
            self._refresh_point_edit(self._quotex_history_click_edit, getattr(gui, "quotex_history_click", None))
            self._quotex_min_payout_spin.setValue(float(getattr(gui, "quotex_min_payout_percent", 85.0) or 85.0))
            self._set_history_result_read_mode_ui(
                str(getattr(gui, "history_result_read_mode", "cv_first") or "cv_first")
            )
        except Exception as e:
            logger.error("Erro ao atualizar Config Quotex na UI: %s", e)

    def _save_puma_config(self) -> None:
        try:
            gui_kv: dict[str, Any] = {
                "puma_window_title": str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker",
                "history_result_read_mode": self._history_result_read_mode_from_ui(),
                "puma_require_listed_ocr": bool(self._puma_require_listed_ocr.isChecked()),
            }
            point_fields = {
                "puma_asset_search_click": self._puma_asset_search_click_edit,
                "puma_asset_result_click": self._puma_asset_result_click_edit,
                "puma_invest_click": self._puma_invest_click_edit,
                "puma_expiry_click": self._puma_expiry_click_edit,
                "puma_expiry_m1_click": self._puma_expiry_m1_click_edit,
                "puma_expiry_m2_click": self._puma_expiry_m2_click_edit,
                "puma_expiry_m3_click": self._puma_expiry_m3_click_edit,
                "puma_expiry_m4_click": self._puma_expiry_m4_click_edit,
                "puma_expiry_m5_click": self._puma_expiry_m5_click_edit,
                "puma_expiry_m15_click": self._puma_expiry_m15_click_edit,
                "puma_call_click": self._puma_call_click_edit,
                "puma_put_click": self._puma_put_click_edit,
                "puma_history_click": self._puma_history_click_edit,
                "puma_operations_click": self._puma_operations_click_edit,
            }
            rect_fields = {
                "puma_chart_roi": self._puma_chart_roi_edit,
                "puma_asset_first_result_roi": self._puma_asset_first_result_roi_edit,
                "puma_asset_closed_roi": self._puma_asset_closed_roi_edit,
                "puma_expiry_menu_roi": self._puma_expiry_menu_roi_edit,
                "puma_timer_roi": self._puma_timer_roi_edit,
                "puma_history_roi": self._puma_history_roi_edit,
                "puma_operations_roi": self._puma_operations_roi_edit,
            }
            gui_kv["puma_live_bias_enabled"] = bool(self._puma_live_bias_enabled.isChecked())
            for key, edit in point_fields.items():
                txt = str(edit.text() or "").strip()
                if txt:
                    parts = [int(x.strip()) for x in txt.split(",")]
                    if len(parts) == 2:
                        gui_kv[key] = parts
            for key, edit in rect_fields.items():
                txt = str(edit.text() or "").strip()
                if txt:
                    parts = [int(x.strip()) for x in txt.split(",")]
                    if len(parts) == 4:
                        gui_kv[key] = parts
            self._editor.save_gui_kv(gui_kv)
            self._append_ui_log("[ui] Config PUMA salva.")
        except Exception as e:
            self._append_ui_log(f"[ui] erro ao salvar Config PUMA: {e}")

    def _refresh_puma_config(self) -> None:
        try:
            from .config import load_config

            cfg = load_config(self._config_path)
            gui = cfg.gui
            self._puma_window_title_edit.setText(str(getattr(gui, "puma_window_title", "") or "Puma Broker"))
            self._refresh_rect_edit(self._puma_chart_roi_edit, getattr(gui, "puma_chart_roi", None))
            self._refresh_rect_edit(self._puma_asset_first_result_roi_edit, getattr(gui, "puma_asset_first_result_roi", None))
            self._refresh_rect_edit(self._puma_asset_closed_roi_edit, getattr(gui, "puma_asset_closed_roi", None))
            self._refresh_rect_edit(self._puma_expiry_menu_roi_edit, getattr(gui, "puma_expiry_menu_roi", None))
            self._refresh_rect_edit(self._puma_timer_roi_edit, getattr(gui, "puma_timer_roi", None))
            self._refresh_rect_edit(self._puma_history_roi_edit, getattr(gui, "puma_history_roi", None))
            self._refresh_rect_edit(self._puma_operations_roi_edit, getattr(gui, "puma_operations_roi", None))
            self._refresh_point_edit(self._puma_asset_search_click_edit, getattr(gui, "puma_asset_search_click", None))
            self._refresh_point_edit(self._puma_asset_result_click_edit, getattr(gui, "puma_asset_result_click", None))
            self._refresh_point_edit(self._puma_invest_click_edit, getattr(gui, "puma_invest_click", None))
            self._refresh_point_edit(self._puma_expiry_click_edit, getattr(gui, "puma_expiry_click", None))
            self._refresh_point_edit(self._puma_expiry_m1_click_edit, getattr(gui, "puma_expiry_m1_click", None))
            self._refresh_point_edit(self._puma_expiry_m2_click_edit, getattr(gui, "puma_expiry_m2_click", None))
            self._refresh_point_edit(self._puma_expiry_m3_click_edit, getattr(gui, "puma_expiry_m3_click", None))
            self._refresh_point_edit(self._puma_expiry_m4_click_edit, getattr(gui, "puma_expiry_m4_click", None))
            self._refresh_point_edit(self._puma_expiry_m5_click_edit, getattr(gui, "puma_expiry_m5_click", None))
            self._refresh_point_edit(self._puma_expiry_m15_click_edit, getattr(gui, "puma_expiry_m15_click", None))
            self._refresh_point_edit(self._puma_call_click_edit, getattr(gui, "puma_call_click", None))
            self._refresh_point_edit(self._puma_put_click_edit, getattr(gui, "puma_put_click", None))
            self._refresh_point_edit(self._puma_history_click_edit, getattr(gui, "puma_history_click", None))
            self._refresh_point_edit(self._puma_operations_click_edit, getattr(gui, "puma_operations_click", None))
            self._set_history_result_read_mode_ui(
                str(getattr(gui, "history_result_read_mode", "cv_first") or "cv_first")
            )
            self._puma_require_listed_ocr.setChecked(bool(getattr(gui, "puma_require_listed_ocr", False)))
            self._puma_live_bias_enabled.setChecked(bool(getattr(gui, "puma_live_bias_enabled", True)))
        except Exception as e:
            logger.error("Erro ao atualizar Config PUMA na UI: %s", e)

    def _stop_puma_operations_live_bias_test(self, *, log: bool = True) -> None:
        timer = getattr(self, "_puma_ops_live_bias_timer", None)
        if timer is not None:
            try:
                timer.stop()
            except Exception:
                pass
        self._puma_ops_live_bias_timer = None
        self._puma_ops_live_bias_bot = None
        overlay = getattr(self, "_puma_ops_live_bias_overlay", None)
        self._puma_ops_live_bias_overlay = None
        self._puma_ops_live_bias_last = ""
        self._puma_ops_live_bias_last_timer = ""
        self._puma_ops_live_bias_state = None
        try:
            if overlay is not None:
                overlay.close()
        except Exception:
            pass
        try:
            if hasattr(self, "_btn_puma_operations_test") and self._btn_puma_operations_test is not None:
                self._btn_puma_operations_test.setText("Testar ROI")
        except Exception:
            pass
        if log:
            self._append_ui_log("[ui] Teste ROI Operações: leitura contínua encerrada.")

    def _test_puma_operations_live_bias(self) -> None:
        """Testar ROI Operações: leitura contínua por CV + card A FAVOR/CONTRA."""
        if getattr(self, "_puma_ops_live_bias_timer", None) is not None:
            self._stop_puma_operations_live_bias_test(log=True)
            return

        try:
            from .config import Point, Rect, load_config
            from .puma_bot import PumaGuiBot, PumaLiveBiasOverlay
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar teste ROI Operações: {e}")
            return

        try:
            roi_txt = str(self._puma_operations_roi_edit.text() or "").strip()
            if not roi_txt:
                self._append_ui_log("[ui] Erro: ROI Operações PUMA vazio")
                return
            roi = [int(x.strip()) for x in roi_txt.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI Operações PUMA inválido (use x,y,w,h)")
                return

            cfg = load_config(self._config_path)
            bot = PumaGuiBot(cfg, dry_run=True)
            win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
            ops_roi = Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
            ops_click = None
            click_txt = str(self._puma_operations_click_edit.text() or "").strip()
            if click_txt:
                parts = [int(x.strip()) for x in click_txt.split(",")]
                if len(parts) == 2:
                    ops_click = Point(int(parts[0]), int(parts[1]))

            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(
                        bot._cfg.gui,
                        puma_window_title=win_title,
                        puma_operations_roi=ops_roi,
                        puma_operations_click=ops_click,
                    ),
                )
                bot._gui = dataclasses.replace(
                    bot._gui,
                    puma_window_title=win_title,
                    puma_operations_roi=ops_roi,
                    puma_operations_click=ops_click,
                )
            except Exception as e:
                self._append_ui_log(f"[ui] Erro ao preparar teste ROI Operações: {e}")
                return

            if ops_click is not None:
                try:
                    bot.open_operations_tab()
                except Exception as e:
                    self._append_ui_log(f"[ui] Aviso: não foi possível clicar em Operações: {e}")
            else:
                self._append_ui_log(
                    "[ui] Clique Operações vazio: mantendo a aba atual. Configure o clique para abrir automaticamente."
                )

            overlay = PumaLiveBiasOverlay()
            overlay.ensure(symbol="TESTE", direction="ROI")
            overlay.update("", symbol="TESTE", direction="ROI")

            self._puma_ops_live_bias_bot = bot
            self._puma_ops_live_bias_overlay = overlay
            self._puma_ops_live_bias_last = ""
            self._puma_ops_live_bias_last_timer = ""
            self._puma_ops_live_bias_state = {
                "enabled": True,
                "overlay": overlay,
                "last_bias": "",
                "last_poll_at": 0.0,
                "last_bias_at": 0.0,
                "last_timer_ocr_at": 0.0,
                "last_display_at": 0.0,
                "timer_seconds": None,
                "timer_synced_at": 0.0,
                "last_timer": "",
                "timer_locked": False,
                "timer_lock_source": "",
                "timer_candidate_secs": None,
                "timer_candidate_hits": 0,
                "pending_locked": False,
                "pending_finished": False,
                "pending_seconds": None,
                "pending_synced_at": 0.0,
                "pending_last_timer": "",
                "pending_lock_source": "",
                "pending_candidate_secs": None,
                "pending_candidate_hits": 0,
                "pending_last_ocr_at": 0.0,
                "boot_started_at": float(time.monotonic()),
                "result_phase": False,
                "result_history_opened": False,
                "result_zero_at": 0.0,
                "result_last_poll_at": 0.0,
                "result_candidate": "",
                "result_candidate_hits": 0,
                "final_result": "",
                "result_sound_played": False,
                "opened": True,
                "symbol": "TESTE",
                "direction": "ROI",
            }

            poll_ms = 100
            timer = QtCore.QTimer(self)
            timer.setInterval(int(poll_ms))
            timer.timeout.connect(self._tick_puma_operations_live_bias_test)
            self._puma_ops_live_bias_timer = timer
            try:
                self._btn_puma_operations_test.setText("Parar teste")
            except Exception:
                pass
            self._append_ui_log(
                "[ui] Teste ROI Operações: ao vivo → ao zerar lê histórico (WIN/LOSS + som). "
                "Clique de novo em 'Parar teste' para encerrar."
            )
            timer.start()
            self._tick_puma_operations_live_bias_test()
        except Exception as e:
            self._stop_puma_operations_live_bias_test(log=False)
            self._append_ui_log(f"[ui] Erro no teste ROI Operações: {e}")

    def _tick_puma_operations_live_bias_test(self) -> None:
        bot = getattr(self, "_puma_ops_live_bias_bot", None)
        state = getattr(self, "_puma_ops_live_bias_state", None)
        if bot is None or not isinstance(state, dict):
            self._stop_puma_operations_live_bias_test(log=False)
            return
        try:
            from .cli import _tick_puma_live_bias_monitor

            prev_result = str(state.get("final_result") or "")
            prev_locked = bool(state.get("timer_locked"))
            prev_pending = bool(state.get("pending_locked"))
            _tick_puma_live_bias_monitor(bot, state)
            if (not prev_pending) and bool(state.get("pending_locked")):
                self._append_ui_log(
                    f"[ui] Ordem na próxima vela: Trade iniciará em {state.get('pending_last_timer')} "
                    f"(fonte={state.get('pending_lock_source') or '-'})."
                )
            if prev_pending and bool(state.get("pending_finished")) and not state.get("_ui_logged_pending_done"):
                state["_ui_logged_pending_done"] = True
                self._append_ui_log("[ui] Próxima vela abriu — capturando cronômetro do trade.")
            if (not prev_locked) and bool(state.get("timer_locked")):
                self._append_ui_log(
                    f"[ui] Cronômetro do trade travado em {state.get('last_timer')} "
                    f"(fonte={state.get('timer_lock_source') or '-'})."
                )
            if bool(state.get("result_phase")) and not prev_result and not state.get("_ui_logged_zero"):
                state["_ui_logged_zero"] = True
                self._append_ui_log("[ui] Tempo zerou: abrindo histórico e lendo WIN/LOSS por CV...")
            final_result = str(state.get("final_result") or "")
            if final_result in {"win", "loss"} and final_result != prev_result:
                self._append_ui_log(f"[ui] Resultado histórico CV: {final_result.upper()}")
            bias = str(state.get("last_bias") or "")
            if bias and bias != str(getattr(self, "_puma_ops_live_bias_last", "") or ""):
                self._puma_ops_live_bias_last = bias
                self._append_ui_log(
                    f"[ui] ROI Operações CV: {'A FAVOR' if bias == 'favor' else 'CONTRA'}"
                )
        except Exception as e:
            self._append_ui_log(f"[ui] Falha na leitura contínua ROI Operações: {e}")
            self._stop_puma_operations_live_bias_test(log=True)

    def _test_puma_asset_first_result_roi(self) -> None:
        try:
            from .config import Rect, load_config
            from .puma_bot import PumaGuiBot
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar teste do primeiro resultado PUMA: {e}")
            return

        try:
            roi_txt = str(self._puma_asset_first_result_roi_edit.text() or "").strip()
            if not roi_txt:
                self._append_ui_log("[ui] Erro: ROI primeiro resultado PUMA vazio")
                return
            roi = [int(x.strip()) for x in roi_txt.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI primeiro resultado PUMA inválido")
                return

            cfg = load_config(self._config_path)
            bot = PumaGuiBot(cfg, dry_run=True)
            win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
            closed_roi_obj = None
            closed_roi_txt = str(self._puma_asset_closed_roi_edit.text() or "").strip()
            if closed_roi_txt:
                closed_roi = [int(x.strip()) for x in closed_roi_txt.split(",")]
                if len(closed_roi) == 4:
                    closed_roi_obj = Rect(int(closed_roi[0]), int(closed_roi[1]), int(closed_roi[2]), int(closed_roi[3]))
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(
                        bot._cfg.gui,
                        puma_window_title=win_title,
                        puma_asset_first_result_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])),
                        puma_asset_closed_roi=closed_roi_obj,
                    ),
                )
            except Exception:
                pass

            status = bot._read_search_first_result_status(
                roi_override=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
            )
            text = str(status.get("text") or "").strip()
            closed = bool(status.get("closed"))
            empty = bool(status.get("empty"))
            listed = bool(status.get("listed"))
            variant = str(status.get("variant") or "").strip()
            reason = str(status.get("reason") or "").strip()
            closed_text = str(status.get("closed_text") or "").strip()
            closed_variant = str(status.get("closed_variant") or "").strip()
            self._append_ui_log(
                f"[ui] PUMA primeiro resultado OCR: fechado={'SIM' if closed else 'NAO'} vazio={'SIM' if empty else 'NAO'} listado={'SIM' if listed else 'NAO'} variante={variant or '-'} motivo={reason or '-'} texto='{text}'"
            )
            if closed_roi_obj is not None:
                self._append_ui_log(
                    f"[ui] PUMA ROI fechado OCR: variante={closed_variant or '-'} texto='{closed_text}'"
                )
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do primeiro resultado PUMA: {e}")

    def _test_puma_asset_closed_roi(self) -> None:
        try:
            from .config import Rect, load_config
            from .puma_bot import PumaGuiBot
            import dataclasses
            import os
            import time
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar teste do texto fechado PUMA: {e}")
            return

        try:
            roi_txt = str(self._puma_asset_closed_roi_edit.text() or "").strip()
            if not roi_txt:
                self._append_ui_log("[ui] Erro: ROI texto fechado PUMA vazio")
                return
            roi = [int(x.strip()) for x in roi_txt.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI texto fechado PUMA inválido")
                return

            cfg = load_config(self._config_path)
            bot = PumaGuiBot(cfg, dry_run=True)
            win_title = str(self._puma_window_title_edit.text() or "").strip() or "Puma Broker"
            roi_obj = Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(
                        bot._cfg.gui,
                        puma_window_title=win_title,
                        puma_asset_closed_roi=roi_obj,
                    ),
                )
            except Exception:
                pass

            try:
                filename = f"test_puma_texto_fechado_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(bot._gui, [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])], filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI texto fechado PUMA: debug salvo em {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass
            except Exception as e:
                self._append_ui_log(f"[ui] Aviso: falha ao salvar recorte do ROI texto fechado PUMA: {e}")

            status = bot._read_closed_badge_status(roi_override=roi_obj)
            closed = bool(status.get("closed"))
            text = str(status.get("text") or "").strip()
            variant = str(status.get("variant") or "").strip()
            reason = str(status.get("reason") or "").strip()
            self._append_ui_log(
                f"[ui] PUMA texto fechado OCR: fechado={'SIM' if closed else 'NAO'} variante={variant or '-'} motivo={reason or '-'} texto='{text}'"
            )
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do texto fechado PUMA: {e}")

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
            rect = find_window_rect(self._broker_window_hint("iq_option"))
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
            rect = find_window_rect(self._broker_window_hint("iq_option"))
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

    def _create_history_result_read_mode_combo(self) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        combo.addItem("CV primeiro (rápido)", "cv_first")
        combo.addItem("Somente visão computacional", "cv_only")
        combo.addItem("Somente OCR (lento)", "ocr")
        combo.setToolTip(
            "Define como o robô lê WIN/LOSS no ROI do histórico.\n"
            "CV primeiro: detecta cor verde/vermelha e só usa OCR se não tiver certeza.\n"
            "Vale para IQ, PUMA e QUOTEX."
        )
        return combo

    def _history_result_read_mode_combos(self) -> list[QtWidgets.QComboBox]:
        combos: list[QtWidgets.QComboBox] = []
        for attr in (
            "_history_result_read_mode",
            "_mt5_history_result_read_mode",
            "_puma_history_result_read_mode",
            "_quotex_history_result_read_mode",
        ):
            combo = getattr(self, attr, None)
            if combo is not None:
                combos.append(combo)
        return combos

    def _set_history_result_read_mode_ui(self, mode: str) -> None:
        mode_norm = str(mode or "cv_first").strip().lower()
        if mode_norm not in {"cv_first", "cv_only", "ocr"}:
            mode_norm = "cv_first"
        for combo in self._history_result_read_mode_combos():
            idx = combo.findData(mode_norm)
            if idx < 0:
                idx = 0
            combo.blockSignals(True)
            combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def _history_result_read_mode_from_ui(self) -> str:
        for combo in self._history_result_read_mode_combos():
            mode = str(combo.currentData() or "cv_first").strip().lower()
            if mode in {"cv_first", "cv_only", "ocr"}:
                return mode
        return "cv_first"

    def _wire_history_result_read_mode_combos(self) -> None:
        for combo in self._history_result_read_mode_combos():
            combo.currentIndexChanged.connect(
                lambda _idx, src=combo: self._sync_history_result_read_mode_combos(src)
            )

    def _sync_history_result_read_mode_combos(self, source: QtWidgets.QComboBox) -> None:
        mode = str(source.currentData() or "cv_first").strip().lower()
        if mode not in {"cv_first", "cv_only", "ocr"}:
            mode = "cv_first"
        for combo in self._history_result_read_mode_combos():
            if combo is source:
                continue
            idx = combo.findData(mode)
            if idx < 0:
                idx = 0
            combo.blockSignals(True)
            combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def _save_history_roi(self) -> None:
        try:
            kv: dict[str, object] = {
                "history_result_read_mode": self._history_result_read_mode_from_ui(),
            }
            roi_str = self._history_roi_edit.text().strip()
            if roi_str:
                roi = [int(x.strip()) for x in roi_str.split(",")]
                if len(roi) == 4:
                    kv["trading_history_roi"] = roi
                else:
                    self._append_ui_log("[ui] Formato de ROI inválido (x,y,w,h)")
                    return
            self._editor.save_gui_kv(kv)
            if roi_str:
                self._append_ui_log(f"[ui] ROI Histórico salvo: {roi_str}")
            else:
                self._append_ui_log("[ui] Modo de leitura do histórico salvo.")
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
            self._set_history_result_read_mode_ui(
                str(getattr(cfg.gui, "history_result_read_mode", "cv_first") or "cv_first")
            )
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
                result = str(res.get("result") or "").strip().lower()
                profit = res.get("profit")
                profit_text = str(res.get("profit_text") or "").strip()
                text = str(res.get("text") or "").strip()
                method = str(res.get("method") or "ocr").strip().lower()
                detection_reason = str(res.get("detection_reason") or "").strip()
                picked_row = res.get("picked_row")
                picked_score = res.get("picked_score")
                g_ratio = res.get("g_ratio")
                r_ratio = res.get("r_ratio")
                if result == "win":
                    self._append_ui_log(
                        f"[ui] Histórico (ROI/{method}): DETECTADO WIN reason={detection_reason or '-'} profit={profit} profit_text={profit_text} row={picked_row} score={picked_score} g_ratio={g_ratio} r_ratio={r_ratio}"
                    )
                elif result == "loss":
                    self._append_ui_log(
                        f"[ui] Histórico (ROI/{method}): DETECTADO LOSS reason={detection_reason or '-'} profit={profit} profit_text={profit_text} row={picked_row} score={picked_score} g_ratio={g_ratio} r_ratio={r_ratio}"
                    )
                else:
                    self._append_ui_log(
                        f"[ui] Histórico (ROI/{method}): NAO DETECTADO reason={detection_reason or '-'} profit={profit} profit_text={profit_text} row={picked_row} score={picked_score} g_ratio={g_ratio} r_ratio={r_ratio}"
                    )
                if text:
                    self._append_ui_log(f"[ui] Histórico (ROI) texto OCR: {text}")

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

    def _save_iq_asset_mode(self) -> None:
        try:
            mode = str(self._iq_asset_mode.currentData() or "digital").strip().lower()
            if mode not in {"digital", "binary"}:
                mode = "digital"
            self._editor.save_gui_kv({"iq_asset_mode": mode})
            self._append_ui_log(f"[ui] modo ativo IQ salvo: {mode}")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao salvar modo ativo IQ: {e}")

    def _refresh_expiry_menu_roi(self) -> None:
        try:
            from .config import load_config
            cfg = load_config(self._config_path)
            mode = str(getattr(cfg.gui, "iq_asset_mode", "digital") or "digital").strip().lower()
            idx = self._iq_asset_mode.findData(mode)
            if idx < 0:
                idx = self._iq_asset_mode.findData("digital")
            if idx >= 0:
                self._iq_asset_mode.blockSignals(True)
                self._iq_asset_mode.setCurrentIndex(idx)
                self._iq_asset_mode.blockSignals(False)
            self._refresh_rect_edit(self._expiry_menu_roi_edit, getattr(cfg.gui, "expiry_menu_roi", None))
            self._refresh_rect_edit(self._expiry_menu_binary_roi_edit, getattr(cfg.gui, "expiry_menu_roi_binary", None))
            self._refresh_rect_edit(self._expiry_menu_binary_small_roi_edit, getattr(cfg.gui, "expiry_menu_roi_binary_small", None))
        except Exception as e:
            logger.error("Erro ao atualizar Expiry Menu ROI na UI: %s", e)

    def _test_expiry_menu_roi(self, binary_mode: str = "auto") -> None:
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

            self._save_iq_asset_mode()
            self._save_expiry_menu_roi()
            self._save_rect_from_edit(self._expiry_menu_binary_roi_edit, "expiry_menu_roi_binary", "ROI Menu Expiração Binaria")
            self._save_rect_from_edit(
                self._expiry_menu_binary_small_roi_edit,
                "expiry_menu_roi_binary_small",
                "ROI Menu Expiração Binaria Menor",
            )
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)

            mode = str(getattr(cfg.gui, "iq_asset_mode", "digital") or "digital").strip().lower()
            is_binary = (mode == "binary")
            preview_rois: list[tuple[str, list[int]]] = []
            if is_binary:
                roi_str_large = self._expiry_menu_binary_roi_edit.text().strip()
                roi_str_small = self._expiry_menu_binary_small_roi_edit.text().strip()
                if binary_mode == "small_only":
                    roi_candidates = [("menor", roi_str_small)]
                else:
                    roi_candidates = [("maior", roi_str_large), ("menor", roi_str_small)]
                for label, raw in roi_candidates:
                    if not raw:
                        continue
                    try:
                        roi = [int(x.strip()) for x in raw.split(",")]
                    except Exception:
                        continue
                    if len(roi) == 4:
                        preview_rois.append((label, roi))
            else:
                roi_str = self._expiry_menu_roi_edit.text().strip()
                if roi_str:
                    roi = [int(x.strip()) for x in roi_str.split(",")]
                    if len(roi) == 4:
                        preview_rois.append(("digital", roi))

            if not preview_rois:
                self._append_ui_log(
                    "[ui] Erro: ROI do menu de expiração "
                    + ("Binaria Menor" if is_binary and binary_mode == "small_only" else ("Binaria" if is_binary else "Digital"))
                    + " vazio"
                )
                return

            if cfg.gui.expiry_click is None:
                self._append_ui_log("[ui] Erro: expiry_click não configurado")
                return

            if is_binary:
                target_finish = bot._expected_binary_expiry_time(int(getattr(cfg.gui, "expiry_seconds", 300) or 300))
                if binary_mode == "small_only":
                    self._append_ui_log(
                        f"[ui] Teste IQ Binaria Menor: abrindo menu e buscando o primeiro horário disponível a partir de '{target_finish or '-'}' "
                        f"para expiração de {int(getattr(cfg.gui, 'expiry_seconds', 300) or 300)}s..."
                    )
                else:
                    self._append_ui_log(
                        f"[ui] Teste IQ Binaria: abrindo menu e buscando o primeiro horário disponível a partir de '{target_finish or '-'}' "
                        f"para expiração de {int(getattr(cfg.gui, 'expiry_seconds', 300) or 300)}s..."
                    )
            else:
                self._append_ui_log(f"[ui] Teste IQ Digital: abrindo menu e buscando '{cfg.gui.expiry_label}' por OCR...")
            activate_window("iq option")
            time.sleep(0.2)
            left_click(int(cfg.gui.expiry_click.x), int(cfg.gui.expiry_click.y))
            time.sleep(0.85)

            ts = int(time.time())
            for idx, (label, roi) in enumerate(preview_rois):
                filename = f"test_expiry_menu_{label}_{ts}_{idx}.png"
                img_path = bot._save_roi_debug_image(cfg.gui, roi, filename)
                if img_path:
                    self._append_ui_log(f"[ui] Debug ROI expiração {label} salvo: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass

            pt = bot._find_expiry_option_point(cfg.gui, binary_mode=binary_mode)
            if pt is None:
                if is_binary:
                    if binary_mode == "small_only":
                        self._append_ui_log("[ui] OCR Expiração Binaria Menor: não encontrou o horário alvo no ROI.")
                    else:
                        self._append_ui_log("[ui] OCR Expiração Binaria: não encontrou o horário alvo nas ROIs maior/menor. Trade deve ser cancelado.")
                else:
                    self._append_ui_log("[ui] OCR Expiração Digital: não encontrou a opção alvo no ROI.")
                try:
                    send_escape()
                except Exception:
                    pass
                return

            if is_binary:
                if binary_mode == "small_only":
                    self._append_ui_log(f"[ui] OCR Expiração Binaria Menor: horário alvo encontrado em x={pt.x} y={pt.y}. Clicando...")
                else:
                    self._append_ui_log(f"[ui] OCR Expiração Binaria: horário alvo encontrado em x={pt.x} y={pt.y}. Clicando...")
            else:
                self._append_ui_log(f"[ui] OCR Expiração Digital: encontrado em x={pt.x} y={pt.y}. Clicando...")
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
            rect = find_window_rect(self._broker_window_hint("iq_option"))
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
            rect = find_window_rect(self._broker_window_hint("iq_option"))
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

    def _test_asset_name_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            import dataclasses
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências: {e}")
            return
        try:
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            roi_str = self._asset_name_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: asset_name_roi não configurado")
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI Nome Ativo inválido (x,y,w,h)")
                return
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(bot._cfg.gui, asset_name_roi=Rect(int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))),
                )
                bot._gui = bot._cfg.gui
            except Exception:
                pass
            active_name = str(bot._get_active_asset_name() or "").strip()
            if not active_name:
                self._append_ui_log("[ui] ROI Nome Ativo: OCR não conseguiu ler o ativo atual")
                return
            normalized_name = str(bot._clean_ocr_asset_name(active_name) or "").strip()
            has_otc = "OTC" in active_name.upper()
            self._append_ui_log(
                f"[ui] ROI Nome Ativo: bruto='{active_name}' normalizado='{normalized_name}' otc={'SIM' if has_otc else 'NAO'}"
            )
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do ROI Nome Ativo: {e}")

    def _test_asset_first_result_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            import dataclasses
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências do ROI primeiro resultado: {e}")
            return
        try:
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            roi_str = self._asset_first_result_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: asset_first_result_roi não configurado")
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI Primeiro Resultado inválido (x,y,w,h)")
                return
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(bot._cfg.gui, asset_first_result_roi=[int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])]),
                )
                bot._gui = bot._cfg.gui
            except Exception:
                pass
            try:
                filename = f"iq_first_result_roi_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(bot._gui, [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])], filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI primeiro resultado IQ salvo em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass
            except Exception as e:
                self._append_ui_log(f"[ui] Aviso: falha ao salvar recorte do ROI primeiro resultado: {e}")
            status = bot._read_search_first_result_status(
                [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])],
                save_debug_images=True,
            )
            text = str(status.get("text") or "").strip()
            raw_text = str(status.get("raw_text") or "").strip()
            closed = bool(status.get("closed"))
            empty = bool(status.get("empty"))
            listed = bool(status.get("listed"))
            ocr_has_otc = bool(status.get("ocr_has_otc"))
            variant = str(status.get("variant") or "").strip()
            reason = str(status.get("reason") or "").strip()
            error = str(status.get("error") or "").strip()
            ocr_samples = status.get("ocr_samples")
            debug_images = status.get("debug_images")
            self._append_ui_log(
                f"[ui] IQ primeiro resultado OCR: fechado={'SIM' if closed else 'NAO'} vazio={'SIM' if empty else 'NAO'} listado={'SIM' if listed else 'NAO'} OTC={'SIM' if ocr_has_otc else 'NAO'} variante={variant or '-'} motivo={reason or '-'} erro={error or '-'} bruto='{raw_text}' texto='{text}'"
            )
            if isinstance(ocr_samples, list):
                if not ocr_samples:
                    self._append_ui_log("[ui] IQ primeiro resultado OCR tentativa: nenhuma")
                for sample in ocr_samples[:12]:
                    sample_txt = str(sample or "").strip()
                    if sample_txt:
                        self._append_ui_log(f"[ui] IQ primeiro resultado OCR tentativa: {sample_txt}")
            else:
                self._append_ui_log("[ui] IQ primeiro resultado OCR tentativa: nenhuma")
            if isinstance(debug_images, list):
                for dbg_path in debug_images[:12]:
                    dbg_txt = str(dbg_path or "").strip()
                    if dbg_txt:
                        self._append_ui_log(f"[ui] IQ primeiro resultado OCR debug: {dbg_txt}")
                if not debug_images:
                    self._append_ui_log("[ui] IQ primeiro resultado OCR debug: nenhum arquivo gerado")
            else:
                self._append_ui_log("[ui] IQ primeiro resultado OCR debug: nenhum arquivo gerado")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do ROI Primeiro Resultado: {e}")

    def _test_asset_closed_header_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            import dataclasses
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências do ROI fechado superior: {e}")
            return
        try:
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            roi_str = self._asset_closed_header_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: asset_closed_header_roi não configurado")
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI Fechado Superior inválido (x,y,w,h)")
                return
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(bot._cfg.gui, asset_closed_header_roi=[int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])]),
                )
                bot._gui = bot._cfg.gui
            except Exception:
                pass
            try:
                filename = f"iq_closed_header_roi_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(bot._gui, [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])], filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI fechado superior IQ salvo em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass
            except Exception as e:
                self._append_ui_log(f"[ui] Aviso: falha ao salvar recorte do ROI fechado superior: {e}")
            status = bot._read_search_first_result_status(
                [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])],
                save_debug_images=True,
            )
            text = str(status.get("text") or "").strip()
            raw_text = str(status.get("raw_text") or "").strip()
            closed = bool(status.get("closed"))
            empty = bool(status.get("empty"))
            listed = bool(status.get("listed"))
            ocr_has_otc = bool(status.get("ocr_has_otc"))
            variant = str(status.get("variant") or "").strip()
            reason = str(status.get("reason") or "").strip()
            error = str(status.get("error") or "").strip()
            ocr_samples = status.get("ocr_samples")
            debug_images = status.get("debug_images")
            self._append_ui_log(
                f"[ui] IQ fechado superior OCR: fechado={'SIM' if closed else 'NAO'} vazio={'SIM' if empty else 'NAO'} listado={'SIM' if listed else 'NAO'} OTC={'SIM' if ocr_has_otc else 'NAO'} variante={variant or '-'} motivo={reason or '-'} erro={error or '-'} bruto='{raw_text}' texto='{text}'"
            )
            if isinstance(ocr_samples, list):
                if not ocr_samples:
                    self._append_ui_log("[ui] IQ fechado superior OCR tentativa: nenhuma")
                for sample in ocr_samples[:12]:
                    sample_txt = str(sample or "").strip()
                    if sample_txt:
                        self._append_ui_log(f"[ui] IQ fechado superior OCR tentativa: {sample_txt}")
            else:
                self._append_ui_log("[ui] IQ fechado superior OCR tentativa: nenhuma")
            if isinstance(debug_images, list):
                for dbg_path in debug_images[:12]:
                    dbg_txt = str(dbg_path or "").strip()
                    if dbg_txt:
                        self._append_ui_log(f"[ui] IQ fechado superior OCR debug: {dbg_txt}")
                if not debug_images:
                    self._append_ui_log("[ui] IQ fechado superior OCR debug: nenhum arquivo gerado")
            else:
                self._append_ui_log("[ui] IQ fechado superior OCR debug: nenhum arquivo gerado")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do ROI Fechado Superior: {e}")

    def _test_asset_second_result_roi(self) -> None:
        try:
            from .config import load_config
            from .gui_bot import IqOptionGuiBot
            import dataclasses
        except Exception as e:
            self._append_ui_log(f"[ui] Erro ao carregar dependências do ROI segundo resultado: {e}")
            return
        try:
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            roi_str = self._asset_second_result_roi_edit.text().strip()
            if not roi_str:
                self._append_ui_log("[ui] Erro: asset_second_result_roi não configurado")
                return
            roi = [int(x.strip()) for x in roi_str.split(",")]
            if len(roi) != 4:
                self._append_ui_log("[ui] Erro: ROI Segundo Resultado inválido (x,y,w,h)")
                return
            try:
                bot._cfg = dataclasses.replace(
                    bot._cfg,
                    gui=dataclasses.replace(bot._cfg.gui, asset_second_result_roi=[int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])]),
                )
                bot._gui = bot._cfg.gui
            except Exception:
                pass
            try:
                filename = f"iq_second_result_roi_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(bot._gui, [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])], filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI segundo resultado IQ salvo em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass
            except Exception as e:
                self._append_ui_log(f"[ui] Aviso: falha ao salvar recorte do ROI segundo resultado: {e}")
            status = bot._read_search_first_result_status(
                [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])],
                save_debug_images=True,
            )
            text = str(status.get("text") or "").strip()
            raw_text = str(status.get("raw_text") or "").strip()
            closed = bool(status.get("closed"))
            empty = bool(status.get("empty"))
            listed = bool(status.get("listed"))
            ocr_has_otc = bool(status.get("ocr_has_otc"))
            variant = str(status.get("variant") or "").strip()
            reason = str(status.get("reason") or "").strip()
            error = str(status.get("error") or "").strip()
            ocr_samples = status.get("ocr_samples")
            debug_images = status.get("debug_images")
            self._append_ui_log(
                f"[ui] IQ segundo resultado OCR: fechado={'SIM' if closed else 'NAO'} vazio={'SIM' if empty else 'NAO'} listado={'SIM' if listed else 'NAO'} OTC={'SIM' if ocr_has_otc else 'NAO'} variante={variant or '-'} motivo={reason or '-'} erro={error or '-'} bruto='{raw_text}' texto='{text}'"
            )
            if isinstance(ocr_samples, list):
                if not ocr_samples:
                    self._append_ui_log("[ui] IQ segundo resultado OCR tentativa: nenhuma")
                for sample in ocr_samples[:12]:
                    sample_txt = str(sample or "").strip()
                    if sample_txt:
                        self._append_ui_log(f"[ui] IQ segundo resultado OCR tentativa: {sample_txt}")
            else:
                self._append_ui_log("[ui] IQ segundo resultado OCR tentativa: nenhuma")
            if isinstance(debug_images, list):
                for dbg_path in debug_images[:12]:
                    dbg_txt = str(dbg_path or "").strip()
                    if dbg_txt:
                        self._append_ui_log(f"[ui] IQ segundo resultado OCR debug: {dbg_txt}")
                if not debug_images:
                    self._append_ui_log("[ui] IQ segundo resultado OCR debug: nenhum arquivo gerado")
            else:
                self._append_ui_log("[ui] IQ segundo resultado OCR debug: nenhum arquivo gerado")
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do ROI Segundo Resultado: {e}")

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
            from .win_input import left_click, send_backspace, send_ctrl_a, send_delete, type_text
            import time
            import os
            
            cfg = load_config(self._config_path)
            bot = IqOptionGuiBot(cfg)
            
            self._append_ui_log("[ui] Iniciando teste do fluxo Opções -> Digital/Binárias com busca por BTC...")
            
            search_pt = cfg.gui.asset_search_click
            if search_pt:
                self._append_ui_log(f"[ui] Abrindo lista de ativos (clique em {search_pt.x}, {search_pt.y})...")
                left_click(search_pt.x, search_pt.y)
                time.sleep(1.5)
            else:
                self._append_ui_log("[ui] Erro: asset_search_click não configurado")
                return

            options_pt = getattr(cfg.gui, "asset_options_click", None)
            digital_pt = getattr(cfg.gui, "asset_digital_click", None)
            binary_pt = getattr(cfg.gui, "asset_binary_click", None)
            input_pt = getattr(cfg.gui, "asset_input_click", None)
            first_roi = getattr(cfg.gui, "asset_first_result_roi", None)
            second_roi = getattr(cfg.gui, "asset_second_result_roi", None)

            if options_pt is None:
                self._append_ui_log("[ui] Erro: asset_options_click não configurado")
                return
            if digital_pt is None and binary_pt is None:
                self._append_ui_log("[ui] Erro: configure asset_digital_click e/ou asset_binary_click")
                return
            if not (isinstance(first_roi, (list, tuple)) and len(first_roi) == 4):
                self._append_ui_log("[ui] Erro: asset_first_result_roi não configurado")
                return

            def _focus_search_input() -> None:
                # No fluxo Opções > Digital/Binárias a busca já fica pronta para digitar,
                # então não devemos clicar novamente em um campo abaixo.
                return

            def _clear_search_input() -> None:
                _focus_search_input()
                for _ in range(3):
                    send_ctrl_a()
                    time.sleep(0.04)
                    send_backspace()
                    time.sleep(0.02)
                    send_delete()
                    time.sleep(0.02)
                for _ in range(12):
                    send_backspace()
                    time.sleep(0.01)
                for _ in range(6):
                    send_delete()
                    time.sleep(0.01)

            def _type_btc() -> None:
                _clear_search_input()
                type_text("btc")
                time.sleep(2.0)

            def _read_entry(roi_override: object, label: str) -> dict[str, object]:
                if not (isinstance(roi_override, (list, tuple)) and len(roi_override) == 4):
                    return {
                        "label": label,
                        "text": "",
                        "variant": "",
                        "reason": "roi_unavailable",
                        "listed": False,
                        "empty": True,
                        "closed": False,
                        "has_otc": False,
                        "is_open_normal": False,
                    }
                status = bot._read_search_first_result_status(
                    roi_override=[int(v) for v in roi_override],
                    symbol_hint="BTC/USD",
                    save_debug_images=True,
                )
                text = str(status.get("text") or "").strip()
                has_otc = "OTC" in text.upper()
                is_open_normal = bool(status.get("listed")) and not bool(status.get("empty")) and not bool(status.get("closed")) and not has_otc
                return {
                    "label": label,
                    "text": text,
                    "variant": str(status.get("variant") or "").strip(),
                    "reason": str(status.get("reason") or "").strip(),
                    "listed": bool(status.get("listed")),
                    "empty": bool(status.get("empty")),
                    "closed": bool(status.get("closed")),
                    "has_otc": has_otc,
                    "is_open_normal": is_open_normal,
                    "debug_images": list(status.get("debug_images") or []),
                }

            def _log_entry(mode_name: str, entry: dict[str, object]) -> None:
                role = "normal_aberto" if bool(entry.get("is_open_normal")) else ("OTC" if bool(entry.get("has_otc")) else "indefinido")
                self._append_ui_log(
                    f"[ui] {mode_name} {entry.get('label')}: OCR='{entry.get('text') or '-'}' | "
                    f"papel={role} | listed={'SIM' if entry.get('listed') else 'NAO'} | "
                    f"closed={'SIM' if entry.get('closed') else 'NAO'} | variant={entry.get('variant') or '-'} | "
                    f"reason={entry.get('reason') or '-'}"
                )
                for img in list(entry.get("debug_images") or []):
                    try:
                        self._append_ui_log(f"[ui] {mode_name} {entry.get('label')} debug: {img}")
                    except Exception:
                        pass

            def _run_mode(mode_name: str, click_pt: object) -> None:
                if click_pt is None:
                    return
                self._append_ui_log(f"[ui] Abrindo Opções > {mode_name}...")
                left_click(options_pt.x, options_pt.y)
                time.sleep(0.5)
                left_click(click_pt.x, click_pt.y)
                time.sleep(0.8)
                _type_btc()

                first_entry = _read_entry(first_roi, "resultado_1")
                second_entry = _read_entry(second_roi, "resultado_2")
                _log_entry(mode_name, first_entry)
                _log_entry(mode_name, second_entry)

                entries = [first_entry, second_entry]
                otc_positions = [str(idx) for idx, item in enumerate(entries, start=1) if bool(item.get("has_otc"))]
                normal_positions = [
                    str(idx)
                    for idx, item in enumerate(entries, start=1)
                    if bool(item.get("listed")) and not bool(item.get("empty")) and not bool(item.get("closed")) and not bool(item.get("has_otc"))
                ]
                self._append_ui_log(
                    f"[ui] Resumo {mode_name}: OTC em {', '.join(otc_positions) if otc_positions else 'nenhuma posicao'} | "
                    f"mercado aberto em {', '.join(normal_positions) if normal_positions else 'nenhuma posicao'}"
                )

            if digital_pt is not None:
                _run_mode("Digital", digital_pt)

            if binary_pt is not None:
                _run_mode("Binárias", binary_pt)

            roi = cfg.gui.asset_sidebar_roi
            if roi and len(roi) == 4:
                filename = f"test_sidebar_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(cfg.gui, roi, filename)
                if img_path:
                    self._append_ui_log(f"[ui] SUCESSO: Imagem de validação salva em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass
                else:
                    self._append_ui_log("[ui] SUCESSO: Mas falhou ao salvar imagem de debug")

            if getattr(cfg.gui, "asset_first_result_roi", None):
                filename = f"test_first_result_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(cfg.gui, cfg.gui.asset_first_result_roi, filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI 1o resultado salvo em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass

            second_roi = getattr(cfg.gui, "asset_second_result_roi", None)
            if (
                isinstance(second_roi, (list, tuple))
                and len(second_roi) == 4
                and int(second_roi[2]) > 0
                and int(second_roi[3]) > 0
            ):
                filename = f"test_second_result_{int(time.time())}.png"
                img_path = bot._save_roi_debug_image(cfg.gui, second_roi, filename)
                if img_path:
                    self._append_ui_log(f"[ui] ROI 2o resultado salvo em: {filename}")
                    try:
                        os.startfile(img_path)
                    except Exception:
                        pass

            self._append_ui_log("[ui] Fluxo Opções validado com OCR de BTC nos modos configurados.")
                
        except Exception as e:
            self._append_ui_log(f"[ui] Erro no teste do fluxo de Opções: {e}")
            logger.exception("Erro no _test_sidebar_ocr")

    def _save_mt5_config(self) -> None:
        try:
            mt5_path = self._mt5_bridge_path.text().strip()
            tess_path = self._tesseract_path.text().strip()
            ignore_pings = self._mt5_ignore_pings.isChecked()
            max_age = int(self._signal_max_age.value())
            avoid_otc = self._asset_avoid_otc.isChecked()
            prefer_panel_result_first = bool(self._btn_panel_result_first.isChecked())
            asset_use_options_flow = self._asset_use_options_flow.isChecked()
            asset_name_ocr_confirm_enabled = self._asset_name_ocr_confirm_enabled.isChecked()
            asset_require_symbol_match = self._asset_require_symbol_match.isChecked()
            broker = str(self._copy_trader_broker.currentData() or "iq_option").strip().lower()
            iq_asset_mode = str(self._iq_asset_mode.currentData() or "digital").strip().lower()
            roi_str = self._asset_name_roi_edit.text().strip()
            first_result_roi_str = self._asset_first_result_roi_edit.text().strip()
            closed_header_roi_str = self._asset_closed_header_roi_edit.text().strip()
            second_result_roi_str = self._asset_second_result_roi_edit.text().strip()
            expiry_menu_roi_str = self._expiry_menu_roi_edit.text().strip()
            expiry_menu_binary_roi_str = self._expiry_menu_binary_roi_edit.text().strip()
            input_pt_str = self._asset_input_click_edit.text().strip()
            trends_pt_str = self._pt_fields.get("asset_trends_click").text().strip() if self._pt_fields.get("asset_trends_click") else ""
            
            # Pusher Config
            pusher_enabled = (self._signal_source.currentIndex() == 1)

            gui_kv = {
                "mt5_bridge_path": mt5_path,
                "tesseract_cmd": tess_path,
                "ignore_pings": ignore_pings,
                "signal_max_age_seconds": int(max_age),
                "asset_avoid_otc": avoid_otc,
                "prefer_panel_result_first": prefer_panel_result_first,
                "asset_use_options_flow": asset_use_options_flow,
                "asset_name_ocr_confirm_enabled": asset_name_ocr_confirm_enabled,
                "asset_require_symbol_match": asset_require_symbol_match,
                "copy_trader_broker": broker,
                "iq_asset_mode": iq_asset_mode,
                "history_result_read_mode": self._history_result_read_mode_from_ui(),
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

            if closed_header_roi_str:
                try:
                    roi = [int(x.strip()) for x in closed_header_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["asset_closed_header_roi"] = roi
                except Exception:
                    pass

            if first_result_roi_str:
                try:
                    roi = [int(x.strip()) for x in first_result_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["asset_first_result_roi"] = roi
                except Exception:
                    pass

            if second_result_roi_str:
                try:
                    roi = [int(x.strip()) for x in second_result_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["asset_second_result_roi"] = roi
                except Exception:
                    pass

            if expiry_menu_roi_str:
                try:
                    roi = [int(x.strip()) for x in expiry_menu_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["expiry_menu_roi"] = roi
                except Exception:
                    pass

            if expiry_menu_binary_roi_str:
                try:
                    roi = [int(x.strip()) for x in expiry_menu_binary_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["expiry_menu_roi_binary"] = roi
                except Exception:
                    pass

            expiry_menu_binary_small_roi_str = self._expiry_menu_binary_small_roi_edit.text().strip()
            if expiry_menu_binary_small_roi_str:
                try:
                    roi = [int(x.strip()) for x in expiry_menu_binary_small_roi_str.split(",")]
                    if len(roi) == 4:
                        gui_kv["expiry_menu_roi_binary_small"] = roi
                except Exception:
                    pass

            if input_pt_str:
                try:
                    pt = [int(x.strip()) for x in input_pt_str.split(",")]
                    if len(pt) == 2:
                        gui_kv["asset_input_click"] = pt
                except Exception:
                    pass

            if trends_pt_str:
                try:
                    pt = [int(x.strip()) for x in trends_pt_str.split(",")]
                    if len(pt) == 2:
                        gui_kv["asset_trends_click"] = pt
                except Exception:
                    pass

            self._editor.save_gui_kv(gui_kv)
            self._editor.save_pusher_kv(pusher_kv)
            try:
                self._strat_asset_name_ocr_confirm.blockSignals(True)
                self._strat_asset_name_ocr_confirm.setChecked(bool(asset_name_ocr_confirm_enabled))
                self._strat_asset_name_ocr_confirm.blockSignals(False)
            except Exception:
                pass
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
            broker = str(getattr(cfg.gui, "copy_trader_broker", "iq_option") or "iq_option").strip().lower()
            idx = self._copy_trader_broker.findData(broker)
            if idx < 0:
                idx = self._copy_trader_broker.findData("iq_option")
            if idx >= 0:
                self._copy_trader_broker.blockSignals(True)
                self._copy_trader_broker.setCurrentIndex(idx)
                self._copy_trader_broker.blockSignals(False)
            iq_mode = str(getattr(cfg.gui, "iq_asset_mode", "digital") or "digital").strip().lower()
            idx_mode = self._iq_asset_mode.findData(iq_mode)
            if idx_mode < 0:
                idx_mode = self._iq_asset_mode.findData("digital")
            if idx_mode >= 0:
                self._iq_asset_mode.blockSignals(True)
                self._iq_asset_mode.setCurrentIndex(idx_mode)
                self._iq_asset_mode.blockSignals(False)
            try:
                self._signal_max_age.setValue(int(getattr(cfg.gui, "signal_max_age_seconds", 50.0) or 50.0))
            except Exception:
                self._signal_max_age.setValue(50)
            self._set_history_result_read_mode_ui(
                str(getattr(cfg.gui, "history_result_read_mode", "cv_first") or "cv_first")
            )
            self._asset_avoid_otc.setChecked(cfg.gui.asset_avoid_otc)
            self._btn_panel_result_first.blockSignals(True)
            self._btn_panel_result_first.setChecked(bool(getattr(cfg.gui, "prefer_panel_result_first", False)))
            self._btn_panel_result_first.blockSignals(False)
            self._update_panel_result_first_button(bool(getattr(cfg.gui, "prefer_panel_result_first", False)))
            self._asset_use_options_flow.blockSignals(True)
            self._asset_use_options_flow.setChecked(bool(getattr(cfg.gui, "asset_use_options_flow", False)))
            self._asset_use_options_flow.blockSignals(False)
            self._asset_name_ocr_confirm_enabled.setChecked(bool(getattr(cfg.gui, "asset_name_ocr_confirm_enabled", False)))
            self._asset_require_symbol_match.setChecked(bool(getattr(cfg.gui, "asset_require_symbol_match", False)))
            try:
                self._strat_asset_name_ocr_confirm.setChecked(bool(getattr(cfg.gui, "asset_name_ocr_confirm_enabled", False)))
            except Exception:
                pass
            
            if cfg.gui.asset_name_roi:
                self._asset_name_roi_edit.setText(",".join(map(str, cfg.gui.asset_name_roi)))
            if getattr(cfg.gui, "asset_closed_header_roi", None):
                self._asset_closed_header_roi_edit.setText(",".join(map(str, cfg.gui.asset_closed_header_roi)))
            if getattr(cfg.gui, "asset_first_result_roi", None):
                self._asset_first_result_roi_edit.setText(",".join(map(str, cfg.gui.asset_first_result_roi)))
            if getattr(cfg.gui, "asset_second_result_roi", None):
                self._asset_second_result_roi_edit.setText(",".join(map(str, cfg.gui.asset_second_result_roi)))
            self._refresh_rect_edit(self._expiry_menu_roi_edit, getattr(cfg.gui, "expiry_menu_roi", None))
            self._refresh_rect_edit(self._expiry_menu_binary_roi_edit, getattr(cfg.gui, "expiry_menu_roi_binary", None))
            self._refresh_rect_edit(self._expiry_menu_binary_small_roi_edit, getattr(cfg.gui, "expiry_menu_roi_binary_small", None))
            
            if cfg.gui.asset_input_click:
                self._asset_input_click_edit.setText(f"{cfg.gui.asset_input_click.x},{cfg.gui.asset_input_click.y}")
            if getattr(cfg.gui, "asset_trends_click", None):
                self._pt_fields["asset_trends_click"].setText(
                    f"{cfg.gui.asset_trends_click.x},{cfg.gui.asset_trends_click.y}"
                )
            
            # Recarrega a origem de sinais conforme o estado salvo.
            pusher_enabled = bool(getattr(getattr(cfg, "api", None), "pusher", None) and getattr(cfg.api.pusher, "enabled", False))
            self._signal_source.setCurrentIndex(1 if pusher_enabled else 0)
            self._on_signal_source_changed(self._signal_source.currentIndex())
            self._update_how_it_works_text()

        except Exception as e:
            logger.error("Erro ao atualizar MT5 config na UI: %s", e)

    def _build_tab_logs(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self._logs_tabs = QtWidgets.QTabWidget()
        self._logs_tabs.setUsesScrollButtons(True)
        self._logs_tabs.tabBar().setExpanding(False)
        self._logs_tabs.tabBar().setElideMode(QtCore.Qt.TextElideMode.ElideRight)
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
        test_btn_row = QtWidgets.QHBoxLayout()
        self._btn_test_run = QtWidgets.QPushButton("Executar teste (arm-vision)")
        self._btn_test_asset_select = QtWidgets.QPushButton("Testar Seleção Completa do Ativo")
        test_btn_row.addWidget(self._btn_test_run)
        test_btn_row.addWidget(self._btn_test_asset_select)
        test_btn_row.addStretch(1)
        lay.addLayout(test_btn_row)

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
        self._btn_test_asset_select.clicked.connect(self._run_full_asset_selection_test)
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

    def _run_full_asset_selection_test(self) -> None:
        if bool(getattr(self, "_asset_selection_test_running", False)):
            self._append_test_log("[teste] Ja existe um teste de selecao em andamento.")
            return
        sym = self._test_symbol.text().strip()
        if not sym:
            self._append_test_log("[teste] Informe um simbolo para testar a selecao completa do ativo.")
            return

        self._asset_selection_test_running = True
        try:
            self._test_log.clear()
        except Exception:
            pass
        self._append_test_log(f"[teste] Iniciando selecao completa do ativo para: {sym}")

        def _emit(line: str) -> None:
            try:
                QtCore.QMetaObject.invokeMethod(
                    self,
                    "_append_test_log",
                    QtCore.Qt.ConnectionType.QueuedConnection,
                    QtCore.Q_ARG(str, str(line)),
                )
            except Exception:
                pass

        def _worker() -> None:
            try:
                from .config import load_config
                from .gui_bot import IqOptionGuiBot

                cfg = load_config(self._config_path)
                bot = IqOptionGuiBot(cfg)
                ok = bot._open_asset(
                    sym,
                    step_delay_seconds=float(self._test_step_delay.value()),
                    stage_delay_seconds=float(self._test_stage_delay.value()),
                    debug=bool(self._test_debug.isChecked()),
                    save_debug_images=True,
                )
                status = bot.get_last_open_asset_status()
                _emit(f"[teste] Resultado final: {'OK' if ok else 'FALHOU'}")
                _emit(f"[teste] status.ok={status.get('ok')} result={status.get('result')} reason={status.get('reason')}")
                _emit(f"[teste] simbolo digitado={status.get('symbol_typed')}")
                _emit(f"[teste] ocr_text={status.get('ocr_text') or '-'}")
                _emit(f"[teste] ocr_variant={status.get('ocr_variant') or '-'}")
                _emit(f"[teste] ocr_listed={status.get('ocr_listed')} ocr_empty={status.get('ocr_empty')} ocr_closed={status.get('ocr_closed')}")
                _emit(f"[teste] active_name={status.get('active_name') or '-'}")
                debug_images = status.get("ocr_debug_images")
                if isinstance(debug_images, list):
                    for dbg_path in debug_images[:12]:
                        dbg_txt = str(dbg_path or "").strip()
                        if dbg_txt:
                            _emit(f"[teste] debug={dbg_txt}")
            except Exception as e:
                _emit(f"[teste] Erro ao executar selecao completa do ativo: {e}")
                logger.exception("Erro no _run_full_asset_selection_test")
            finally:
                self._asset_selection_test_running = False

        threading.Thread(target=_worker, daemon=True).start()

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
                        elif obj in (getattr(self, "_roi_history_x1", None), getattr(self, "_roi_history_y1", None)):
                            self._arm_capture_target("history_p1", None)
                        elif obj in (getattr(self, "_roi_history_x2", None), getattr(self, "_roi_history_y2", None)):
                            self._arm_capture_target("history_p2", None)
                        elif obj in (getattr(self, "_roi_asset_x1", None), getattr(self, "_roi_asset_y1", None)):
                            self._arm_capture_target("asset_p1", None)
                        elif obj in (getattr(self, "_roi_asset_x2", None), getattr(self, "_roi_asset_y2", None)):
                            self._arm_capture_target("asset_p2", None)
                        elif obj in (getattr(self, "_roi_closed_header_x1", None), getattr(self, "_roi_closed_header_y1", None)):
                            self._arm_capture_target("asset_closed_header_p1", None)
                        elif obj in (getattr(self, "_roi_closed_header_x2", None), getattr(self, "_roi_closed_header_y2", None)):
                            self._arm_capture_target("asset_closed_header_p2", None)
                        elif obj in (getattr(self, "_roi_first_result_x1", None), getattr(self, "_roi_first_result_y1", None)):
                            self._arm_capture_target("asset_first_result_p1", None)
                        elif obj in (getattr(self, "_roi_first_result_x2", None), getattr(self, "_roi_first_result_y2", None)):
                            self._arm_capture_target("asset_first_result_p2", None)
                        elif obj in (getattr(self, "_roi_second_result_x1", None), getattr(self, "_roi_second_result_y1", None)):
                            self._arm_capture_target("asset_second_result_p1", None)
                        elif obj in (getattr(self, "_roi_second_result_x2", None), getattr(self, "_roi_second_result_y2", None)):
                            self._arm_capture_target("asset_second_result_p2", None)
                        elif obj in (getattr(self, "_roi_sidebar_x1", None), getattr(self, "_roi_sidebar_y1", None)):
                            self._arm_capture_target("sidebar_p1", None)
                        elif obj in (getattr(self, "_roi_sidebar_x2", None), getattr(self, "_roi_sidebar_y2", None)):
                            self._arm_capture_target("sidebar_p2", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_x1", None), getattr(self, "_roi_expiry_menu_y1", None)):
                            self._arm_capture_target("expiry_menu_p1", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_x2", None), getattr(self, "_roi_expiry_menu_y2", None)):
                            self._arm_capture_target("expiry_menu_p2", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_binary_x1", None), getattr(self, "_roi_expiry_menu_binary_y1", None)):
                            self._arm_capture_target("expiry_menu_binary_p1", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_binary_x2", None), getattr(self, "_roi_expiry_menu_binary_y2", None)):
                            self._arm_capture_target("expiry_menu_binary_p2", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_binary_small_x1", None), getattr(self, "_roi_expiry_menu_binary_small_y1", None)):
                            self._arm_capture_target("expiry_menu_binary_small_p1", None)
                        elif obj in (getattr(self, "_roi_expiry_menu_binary_small_x2", None), getattr(self, "_roi_expiry_menu_binary_small_y2", None)):
                            self._arm_capture_target("expiry_menu_binary_small_p2", None)
                        elif obj in (getattr(self, "_puma_chart_x1", None), getattr(self, "_puma_chart_y1", None)):
                            self._arm_capture_target("puma_chart_p1", None)
                        elif obj in (getattr(self, "_puma_chart_x2", None), getattr(self, "_puma_chart_y2", None)):
                            self._arm_capture_target("puma_chart_p2", None)
                        elif obj in (getattr(self, "_puma_asset_first_result_x1", None), getattr(self, "_puma_asset_first_result_y1", None)):
                            self._arm_capture_target("puma_asset_first_result_p1", None)
                        elif obj in (getattr(self, "_puma_asset_first_result_x2", None), getattr(self, "_puma_asset_first_result_y2", None)):
                            self._arm_capture_target("puma_asset_first_result_p2", None)
                        elif obj in (getattr(self, "_puma_asset_closed_x1", None), getattr(self, "_puma_asset_closed_y1", None)):
                            self._arm_capture_target("puma_asset_closed_p1", None)
                        elif obj in (getattr(self, "_puma_asset_closed_x2", None), getattr(self, "_puma_asset_closed_y2", None)):
                            self._arm_capture_target("puma_asset_closed_p2", None)
                        elif obj in (getattr(self, "_puma_expiry_menu_x1", None), getattr(self, "_puma_expiry_menu_y1", None)):
                            self._arm_capture_target("puma_expiry_menu_p1", None)
                        elif obj in (getattr(self, "_puma_expiry_menu_x2", None), getattr(self, "_puma_expiry_menu_y2", None)):
                            self._arm_capture_target("puma_expiry_menu_p2", None)
                        elif obj in (getattr(self, "_puma_timer_x1", None), getattr(self, "_puma_timer_y1", None)):
                            self._arm_capture_target("puma_timer_p1", None)
                        elif obj in (getattr(self, "_puma_timer_x2", None), getattr(self, "_puma_timer_y2", None)):
                            self._arm_capture_target("puma_timer_p2", None)
                        elif obj in (getattr(self, "_puma_history_x1", None), getattr(self, "_puma_history_y1", None)):
                            self._arm_capture_target("puma_history_p1", None)
                        elif obj in (getattr(self, "_puma_history_x2", None), getattr(self, "_puma_history_y2", None)):
                            self._arm_capture_target("puma_history_p2", None)
                        elif obj in (getattr(self, "_puma_operations_x1", None), getattr(self, "_puma_operations_y1", None)):
                            self._arm_capture_target("puma_operations_p1", None)
                        elif obj in (getattr(self, "_puma_operations_x2", None), getattr(self, "_puma_operations_y2", None)):
                            self._arm_capture_target("puma_operations_p2", None)
                        elif obj in (getattr(self, "_mend_signal_x1", None), getattr(self, "_mend_signal_y1", None)):
                            self._arm_capture_target("mend_signal_p1", None)
                        elif obj in (getattr(self, "_mend_signal_x2", None), getattr(self, "_mend_signal_y2", None)):
                            self._arm_capture_target("mend_signal_p2", None)
                        elif obj in (getattr(self, "_mend_price_x1", None), getattr(self, "_mend_price_y1", None)):
                            self._arm_capture_target("mend_price_p1", None)
                        elif obj in (getattr(self, "_mend_price_x2", None), getattr(self, "_mend_price_y2", None)):
                            self._arm_capture_target("mend_price_p2", None)
                        elif obj in (getattr(self, "_quotex_name_x1", None), getattr(self, "_quotex_name_y1", None)):
                            self._arm_capture_target("quotex_name_p1", None)
                        elif obj in (getattr(self, "_quotex_name_x2", None), getattr(self, "_quotex_name_y2", None)):
                            self._arm_capture_target("quotex_name_p2", None)
                        elif obj in (getattr(self, "_quotex_payout_x1", None), getattr(self, "_quotex_payout_y1", None)):
                            self._arm_capture_target("quotex_payout_p1", None)
                        elif obj in (getattr(self, "_quotex_payout_x2", None), getattr(self, "_quotex_payout_y2", None)):
                            self._arm_capture_target("quotex_payout_p2", None)
                        elif obj in (getattr(self, "_quotex_history_x1", None), getattr(self, "_quotex_history_y1", None)):
                            self._arm_capture_target("quotex_history_p1", None)
                        elif obj in (getattr(self, "_quotex_history_x2", None), getattr(self, "_quotex_history_y2", None)):
                            self._arm_capture_target("quotex_history_p2", None)
                        elif obj in (getattr(self, "_quotex_timer_x1", None), getattr(self, "_quotex_timer_y1", None)):
                            self._arm_capture_target("quotex_timer_p1", None)
                        elif obj in (getattr(self, "_quotex_timer_x2", None), getattr(self, "_quotex_timer_y2", None)):
                            self._arm_capture_target("quotex_timer_p2", None)
                        elif obj is self._roi_edit:
                            self._arm_capture_target("roi", None)
                        elif obj is self._grid_roi_edit:
                            self._arm_capture_target("grid_roi", None)
                        elif obj is self._timer_roi_edit:
                            self._arm_capture_target("timer_roi", None)
                        elif obj is self._history_roi_edit:
                            self._arm_capture_target("history_roi", None)
                        elif hasattr(self, "_asset_closed_header_roi_edit") and obj is self._asset_closed_header_roi_edit:
                            self._arm_capture_target("asset_closed_header_roi", None)
                        elif hasattr(self, "_asset_first_result_roi_edit") and obj is self._asset_first_result_roi_edit:
                            self._arm_capture_target("asset_first_result_roi", None)
                        elif hasattr(self, "_asset_second_result_roi_edit") and obj is self._asset_second_result_roi_edit:
                            self._arm_capture_target("asset_second_result_roi", None)
                        elif hasattr(self, "_expiry_menu_roi_edit") and obj is self._expiry_menu_roi_edit:
                            self._arm_capture_target("expiry_menu_roi", None)
                        elif hasattr(self, "_expiry_menu_binary_roi_edit") and obj is self._expiry_menu_binary_roi_edit:
                            self._arm_capture_target("expiry_menu_binary_roi", None)
                        elif hasattr(self, "_expiry_menu_binary_small_roi_edit") and obj is self._expiry_menu_binary_small_roi_edit:
                            self._arm_capture_target("expiry_menu_binary_small_roi", None)
                        elif hasattr(self, "_puma_chart_roi_edit") and obj is self._puma_chart_roi_edit:
                            self._arm_capture_target("puma_chart_roi", None)
                        elif hasattr(self, "_puma_asset_first_result_roi_edit") and obj is self._puma_asset_first_result_roi_edit:
                            self._arm_capture_target("puma_asset_first_result_roi", None)
                        elif hasattr(self, "_puma_asset_closed_roi_edit") and obj is self._puma_asset_closed_roi_edit:
                            self._arm_capture_target("puma_asset_closed_roi", None)
                        elif hasattr(self, "_puma_expiry_menu_roi_edit") and obj is self._puma_expiry_menu_roi_edit:
                            self._arm_capture_target("puma_expiry_menu_roi", None)
                        elif hasattr(self, "_puma_timer_roi_edit") and obj is self._puma_timer_roi_edit:
                            self._arm_capture_target("puma_timer_roi", None)
                        elif hasattr(self, "_puma_history_roi_edit") and obj is self._puma_history_roi_edit:
                            self._arm_capture_target("puma_history_roi", None)
                        elif hasattr(self, "_puma_operations_roi_edit") and obj is self._puma_operations_roi_edit:
                            self._arm_capture_target("puma_operations_roi", None)
                        elif hasattr(self, "_quotex_name_roi_edit") and obj is self._quotex_name_roi_edit:
                            self._arm_capture_target("quotex_name_roi", None)
                        elif hasattr(self, "_quotex_payout_roi_edit") and obj is self._quotex_payout_roi_edit:
                            self._arm_capture_target("quotex_payout_roi", None)
                        elif hasattr(self, "_quotex_history_roi_edit") and obj is self._quotex_history_roi_edit:
                            self._arm_capture_target("quotex_history_roi", None)
                        elif hasattr(self, "_quotex_timer_roi_edit") and obj is self._quotex_timer_roi_edit:
                            self._arm_capture_target("quotex_timer_roi", None)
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
                            if hasattr(self, "_puma_pt_fields"):
                                for k, ed in self._puma_pt_fields.items():
                                    if obj is ed:
                                        self._arm_capture_target("puma_pt", k)
                                        break
                            if hasattr(self, "_quotex_pt_fields"):
                                for k, ed in self._quotex_pt_fields.items():
                                    if obj is ed:
                                        self._arm_capture_target("quotex_pt", k)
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
                elif obj is self._history_roi_edit:
                    self._arm_capture_target("history_roi", None)
                    self._history_roi_stage = 0
                elif hasattr(self, "_asset_closed_header_roi_edit") and obj is self._asset_closed_header_roi_edit:
                    self._arm_capture_target("asset_closed_header_roi", None)
                    self._asset_closed_header_roi_stage = 0
                elif hasattr(self, "_asset_first_result_roi_edit") and obj is self._asset_first_result_roi_edit:
                    self._arm_capture_target("asset_first_result_roi", None)
                    self._asset_first_result_roi_stage = 0
                elif hasattr(self, "_asset_second_result_roi_edit") and obj is self._asset_second_result_roi_edit:
                    self._arm_capture_target("asset_second_result_roi", None)
                    self._asset_second_result_roi_stage = 0
                elif hasattr(self, "_expiry_menu_roi_edit") and obj is self._expiry_menu_roi_edit:
                    self._arm_capture_target("expiry_menu_roi", None)
                elif hasattr(self, "_expiry_menu_binary_roi_edit") and obj is self._expiry_menu_binary_roi_edit:
                    self._arm_capture_target("expiry_menu_binary_roi", None)
                    self._expiry_menu_binary_roi_stage = 0
                elif hasattr(self, "_expiry_menu_binary_small_roi_edit") and obj is self._expiry_menu_binary_small_roi_edit:
                    self._arm_capture_target("expiry_menu_binary_small_roi", None)
                    self._expiry_menu_binary_small_roi_stage = 0
                elif hasattr(self, "_puma_chart_roi_edit") and obj is self._puma_chart_roi_edit:
                    self._arm_capture_target("puma_chart_roi", None)
                    self._puma_chart_roi_stage = 0
                elif hasattr(self, "_puma_asset_first_result_roi_edit") and obj is self._puma_asset_first_result_roi_edit:
                    self._arm_capture_target("puma_asset_first_result_roi", None)
                    self._puma_asset_first_result_roi_stage = 0
                elif hasattr(self, "_puma_asset_closed_roi_edit") and obj is self._puma_asset_closed_roi_edit:
                    self._arm_capture_target("puma_asset_closed_roi", None)
                    self._puma_asset_closed_roi_stage = 0
                elif hasattr(self, "_puma_expiry_menu_roi_edit") and obj is self._puma_expiry_menu_roi_edit:
                    self._arm_capture_target("puma_expiry_menu_roi", None)
                    self._puma_expiry_menu_roi_stage = 0
                elif hasattr(self, "_puma_timer_roi_edit") and obj is self._puma_timer_roi_edit:
                    self._arm_capture_target("puma_timer_roi", None)
                    self._puma_timer_roi_stage = 0
                elif hasattr(self, "_puma_history_roi_edit") and obj is self._puma_history_roi_edit:
                    self._arm_capture_target("puma_history_roi", None)
                    self._puma_history_roi_stage = 0
                elif hasattr(self, "_puma_operations_roi_edit") and obj is self._puma_operations_roi_edit:
                    self._arm_capture_target("puma_operations_roi", None)
                    self._puma_operations_roi_stage = 0
                elif hasattr(self, "_quotex_name_roi_edit") and obj is self._quotex_name_roi_edit:
                    self._arm_capture_target("quotex_name_roi", None)
                    self._quotex_name_roi_stage = 0
                elif hasattr(self, "_quotex_payout_roi_edit") and obj is self._quotex_payout_roi_edit:
                    self._arm_capture_target("quotex_payout_roi", None)
                    self._quotex_payout_roi_stage = 0
                elif hasattr(self, "_quotex_history_roi_edit") and obj is self._quotex_history_roi_edit:
                    self._arm_capture_target("quotex_history_roi", None)
                    self._quotex_history_roi_stage = 0
                elif hasattr(self, "_quotex_timer_roi_edit") and obj is self._quotex_timer_roi_edit:
                    self._arm_capture_target("quotex_timer_roi", None)
                    self._quotex_timer_roi_stage = 0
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
                    if hasattr(self, "_puma_pt_fields"):
                        for k, ed in self._puma_pt_fields.items():
                            if obj is ed:
                                self._arm_capture_target("puma_pt", k)
                                break
                    if hasattr(self, "_quotex_pt_fields"):
                        for k, ed in self._quotex_pt_fields.items():
                            if obj is ed:
                                self._arm_capture_target("quotex_pt", k)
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

    def _capture_broker_hint_for_kind(self, kind: str) -> str:
        kind_norm = str(kind or "").strip().lower()
        if kind_norm.startswith("puma_") or kind_norm.startswith("mend_"):
            return self._broker_window_hint("puma")
        if kind_norm.startswith("quotex_"):
            return self._broker_window_hint("quotex")
        return self._broker_window_hint("iq_option")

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
            rect = find_window_rect(self._capture_broker_hint_for_kind(self._capture_target_kind or ""))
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
        if kind == "history_p1":
            try:
                self._roi_history_x1.setText(str(int(x)))
                self._roi_history_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "history_p2":
            try:
                self._roi_history_x2.setText(str(int(x)))
                self._roi_history_y2.setText(str(int(y)))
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
        if kind == "asset_closed_header_p1":
            try:
                self._roi_closed_header_x1.setText(str(int(x)))
                self._roi_closed_header_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_closed_header_p2":
            try:
                self._roi_closed_header_x2.setText(str(int(x)))
                self._roi_closed_header_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_first_result_p1":
            try:
                self._roi_first_result_x1.setText(str(int(x)))
                self._roi_first_result_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_first_result_p2":
            try:
                self._roi_first_result_x2.setText(str(int(x)))
                self._roi_first_result_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_second_result_p1":
            try:
                self._roi_second_result_x1.setText(str(int(x)))
                self._roi_second_result_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "asset_second_result_p2":
            try:
                self._roi_second_result_x2.setText(str(int(x)))
                self._roi_second_result_y2.setText(str(int(y)))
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
        if kind == "expiry_menu_binary_p1":
            try:
                self._roi_expiry_menu_binary_x1.setText(str(int(x)))
                self._roi_expiry_menu_binary_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "expiry_menu_binary_p2":
            try:
                self._roi_expiry_menu_binary_x2.setText(str(int(x)))
                self._roi_expiry_menu_binary_y2.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "expiry_menu_binary_small_p1":
            try:
                self._roi_expiry_menu_binary_small_x1.setText(str(int(x)))
                self._roi_expiry_menu_binary_small_y1.setText(str(int(y)))
            except Exception:
                pass
            return
        if kind == "expiry_menu_binary_small_p2":
            try:
                self._roi_expiry_menu_binary_small_x2.setText(str(int(x)))
                self._roi_expiry_menu_binary_small_y2.setText(str(int(y)))
            except Exception:
                pass
            return

        if kind == "pt" and key in self._pt_fields:
            self._pt_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "grid_base" and key in self._grid_base_fields:
            self._grid_base_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "puma_pt" and hasattr(self, "_puma_pt_fields") and key in self._puma_pt_fields:
            self._puma_pt_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "quotex_pt" and hasattr(self, "_quotex_pt_fields") and key in self._quotex_pt_fields:
            self._quotex_pt_fields[str(key)].setText(f"{int(x)},{int(y)}")
            return
        if kind == "puma_chart_p1":
            self._puma_chart_x1.setText(str(int(x)))
            self._puma_chart_y1.setText(str(int(y)))
            return
        if kind == "puma_chart_p2":
            self._puma_chart_x2.setText(str(int(x)))
            self._puma_chart_y2.setText(str(int(y)))
            return
        if kind == "puma_asset_first_result_p1":
            self._puma_asset_first_result_x1.setText(str(int(x)))
            self._puma_asset_first_result_y1.setText(str(int(y)))
            return
        if kind == "puma_asset_first_result_p2":
            self._puma_asset_first_result_x2.setText(str(int(x)))
            self._puma_asset_first_result_y2.setText(str(int(y)))
            return
        if kind == "puma_asset_closed_p1":
            self._puma_asset_closed_x1.setText(str(int(x)))
            self._puma_asset_closed_y1.setText(str(int(y)))
            return
        if kind == "puma_asset_closed_p2":
            self._puma_asset_closed_x2.setText(str(int(x)))
            self._puma_asset_closed_y2.setText(str(int(y)))
            return
        if kind == "puma_asset_closed_roi":
            st = int(getattr(self, "_puma_asset_closed_roi_stage", 0) or 0)
            if st == 0:
                self._puma_asset_closed_x1.setText(str(int(x)))
                self._puma_asset_closed_y1.setText(str(int(y)))
                self._puma_asset_closed_roi_stage = 1
            else:
                self._puma_asset_closed_x2.setText(str(int(x)))
                self._puma_asset_closed_y2.setText(str(int(y)))
                self._puma_asset_closed_roi_stage = 0
                try:
                    self._calc_roi_edit_from_corners(
                        self._puma_asset_closed_x1,
                        self._puma_asset_closed_y1,
                        self._puma_asset_closed_x2,
                        self._puma_asset_closed_y2,
                        self._puma_asset_closed_roi_edit,
                        "ROI texto fechado PUMA",
                    )
                except Exception:
                    pass
            return
        if kind == "puma_expiry_menu_p1":
            self._puma_expiry_menu_x1.setText(str(int(x)))
            self._puma_expiry_menu_y1.setText(str(int(y)))
            return
        if kind == "puma_expiry_menu_p2":
            self._puma_expiry_menu_x2.setText(str(int(x)))
            self._puma_expiry_menu_y2.setText(str(int(y)))
            return
        if kind == "puma_timer_p1":
            self._puma_timer_x1.setText(str(int(x)))
            self._puma_timer_y1.setText(str(int(y)))
            return
        if kind == "puma_timer_p2":
            self._puma_timer_x2.setText(str(int(x)))
            self._puma_timer_y2.setText(str(int(y)))
            return
        if kind == "puma_history_p1":
            self._puma_history_x1.setText(str(int(x)))
            self._puma_history_y1.setText(str(int(y)))
            return
        if kind == "puma_history_p2":
            self._puma_history_x2.setText(str(int(x)))
            self._puma_history_y2.setText(str(int(y)))
            return
        if kind == "puma_operations_p1":
            self._puma_operations_x1.setText(str(int(x)))
            self._puma_operations_y1.setText(str(int(y)))
            return
        if kind == "puma_operations_p2":
            self._puma_operations_x2.setText(str(int(x)))
            self._puma_operations_y2.setText(str(int(y)))
            return
        if kind == "mend_signal_p1":
            self._mend_signal_x1.setText(str(int(x)))
            self._mend_signal_y1.setText(str(int(y)))
            return
        if kind == "mend_signal_p2":
            self._mend_signal_x2.setText(str(int(x)))
            self._mend_signal_y2.setText(str(int(y)))
            return
        if kind == "mend_price_p1":
            self._mend_price_x1.setText(str(int(x)))
            self._mend_price_y1.setText(str(int(y)))
            return
        if kind == "mend_price_p2":
            self._mend_price_x2.setText(str(int(x)))
            self._mend_price_y2.setText(str(int(y)))
            return
        if kind == "quotex_name_p1":
            self._quotex_name_x1.setText(str(int(x)))
            self._quotex_name_y1.setText(str(int(y)))
            return
        if kind == "quotex_name_p2":
            self._quotex_name_x2.setText(str(int(x)))
            self._quotex_name_y2.setText(str(int(y)))
            return
        if kind == "quotex_payout_p1":
            self._quotex_payout_x1.setText(str(int(x)))
            self._quotex_payout_y1.setText(str(int(y)))
            return
        if kind == "quotex_payout_p2":
            self._quotex_payout_x2.setText(str(int(x)))
            self._quotex_payout_y2.setText(str(int(y)))
            return
        if kind == "quotex_history_p1":
            self._quotex_history_x1.setText(str(int(x)))
            self._quotex_history_y1.setText(str(int(y)))
            return
        if kind == "quotex_history_p2":
            self._quotex_history_x2.setText(str(int(x)))
            self._quotex_history_y2.setText(str(int(y)))
            return
        if kind == "quotex_timer_p1":
            self._quotex_timer_x1.setText(str(int(x)))
            self._quotex_timer_y1.setText(str(int(y)))
            return
        if kind == "quotex_timer_p2":
            self._quotex_timer_x2.setText(str(int(x)))
            self._quotex_timer_y2.setText(str(int(y)))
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
        if kind == "history_roi":
            if int(getattr(self, "_history_roi_stage", 0) or 0) == 0:
                self._roi_history_x1.setText(str(int(x)))
                self._roi_history_y1.setText(str(int(y)))
                self._history_roi_stage = 1
                return
            self._roi_history_x2.setText(str(int(x)))
            self._roi_history_y2.setText(str(int(y)))
            self._history_roi_stage = 0
            self._calc_history_roi()
            return
        if kind == "asset_first_result_roi":
            if int(getattr(self, "_asset_first_result_roi_stage", 0) or 0) == 0:
                self._roi_first_result_x1.setText(str(int(x)))
                self._roi_first_result_y1.setText(str(int(y)))
                self._asset_first_result_roi_stage = 1
                return
            self._roi_first_result_x2.setText(str(int(x)))
            self._roi_first_result_y2.setText(str(int(y)))
            self._asset_first_result_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._roi_first_result_x1,
                self._roi_first_result_y1,
                self._roi_first_result_x2,
                self._roi_first_result_y2,
                self._asset_first_result_roi_edit,
                "ROI primeiro resultado IQ",
            )
            return
        if kind == "asset_closed_header_roi":
            if int(getattr(self, "_asset_closed_header_roi_stage", 0) or 0) == 0:
                self._roi_closed_header_x1.setText(str(int(x)))
                self._roi_closed_header_y1.setText(str(int(y)))
                self._asset_closed_header_roi_stage = 1
                return
            self._roi_closed_header_x2.setText(str(int(x)))
            self._roi_closed_header_y2.setText(str(int(y)))
            self._asset_closed_header_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._roi_closed_header_x1,
                self._roi_closed_header_y1,
                self._roi_closed_header_x2,
                self._roi_closed_header_y2,
                self._asset_closed_header_roi_edit,
                "ROI fechado superior IQ",
            )
            return
        if kind == "asset_second_result_roi":
            if int(getattr(self, "_asset_second_result_roi_stage", 0) or 0) == 0:
                self._roi_second_result_x1.setText(str(int(x)))
                self._roi_second_result_y1.setText(str(int(y)))
                self._asset_second_result_roi_stage = 1
                return
            self._roi_second_result_x2.setText(str(int(x)))
            self._roi_second_result_y2.setText(str(int(y)))
            self._asset_second_result_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._roi_second_result_x1,
                self._roi_second_result_y1,
                self._roi_second_result_x2,
                self._roi_second_result_y2,
                self._asset_second_result_roi_edit,
                "ROI segundo resultado IQ",
            )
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
        if kind == "expiry_menu_binary_roi":
            try:
                if not hasattr(self, "_expiry_menu_binary_roi_edit"):
                    return
                if int(getattr(self, "_expiry_menu_binary_roi_stage", 0) or 0) == 0:
                    self._expiry_menu_binary_roi_tl = (int(x), int(y))
                    self._append_ui_log(f"[ui] expiry menu binaria ROI sup esq = {self._expiry_menu_binary_roi_tl}")
                    self._expiry_menu_binary_roi_stage = 1
                    return
                self._expiry_menu_binary_roi_br = (int(x), int(y))
                self._append_ui_log(f"[ui] expiry menu binaria ROI inf dir = {self._expiry_menu_binary_roi_br}")
                try:
                    x1, y1 = self._expiry_menu_binary_roi_tl
                    x2, y2 = self._expiry_menu_binary_roi_br
                    rx = min(int(x1), int(x2))
                    ry = min(int(y1), int(y2))
                    w = abs(int(x2) - int(x1))
                    h = abs(int(y2) - int(y1))
                    self._expiry_menu_binary_roi_edit.setText(f"{rx},{ry},{w},{h}")
                except Exception:
                    pass
                self._expiry_menu_binary_roi_stage = 0
            except Exception:
                pass
            return
        if kind == "expiry_menu_binary_small_roi":
            try:
                if not hasattr(self, "_expiry_menu_binary_small_roi_edit"):
                    return
                if int(getattr(self, "_expiry_menu_binary_small_roi_stage", 0) or 0) == 0:
                    self._expiry_menu_binary_small_roi_tl = (int(x), int(y))
                    self._append_ui_log(f"[ui] expiry menu binaria menor ROI sup esq = {self._expiry_menu_binary_small_roi_tl}")
                    self._expiry_menu_binary_small_roi_stage = 1
                    return
                self._expiry_menu_binary_small_roi_br = (int(x), int(y))
                self._append_ui_log(f"[ui] expiry menu binaria menor ROI inf dir = {self._expiry_menu_binary_small_roi_br}")
                try:
                    x1, y1 = self._expiry_menu_binary_small_roi_tl
                    x2, y2 = self._expiry_menu_binary_small_roi_br
                    rx = min(int(x1), int(x2))
                    ry = min(int(y1), int(y2))
                    w = abs(int(x2) - int(x1))
                    h = abs(int(y2) - int(y1))
                    self._expiry_menu_binary_small_roi_edit.setText(f"{rx},{ry},{w},{h}")
                except Exception:
                    pass
                self._expiry_menu_binary_small_roi_stage = 0
            except Exception:
                pass
            return
        if kind == "puma_chart_roi":
            if int(getattr(self, "_puma_chart_roi_stage", 0) or 0) == 0:
                self._puma_chart_x1.setText(str(int(x)))
                self._puma_chart_y1.setText(str(int(y)))
                self._puma_chart_roi_stage = 1
                return
            self._puma_chart_x2.setText(str(int(x)))
            self._puma_chart_y2.setText(str(int(y)))
            self._puma_chart_roi_stage = 0
            self._calc_roi_edit_from_corners(self._puma_chart_x1, self._puma_chart_y1, self._puma_chart_x2, self._puma_chart_y2, self._puma_chart_roi_edit, "ROI gráfico PUMA")
            return
        if kind == "puma_asset_first_result_roi":
            if int(getattr(self, "_puma_asset_first_result_roi_stage", 0) or 0) == 0:
                self._puma_asset_first_result_x1.setText(str(int(x)))
                self._puma_asset_first_result_y1.setText(str(int(y)))
                self._puma_asset_first_result_roi_stage = 1
                return
            self._puma_asset_first_result_x2.setText(str(int(x)))
            self._puma_asset_first_result_y2.setText(str(int(y)))
            self._puma_asset_first_result_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._puma_asset_first_result_x1,
                self._puma_asset_first_result_y1,
                self._puma_asset_first_result_x2,
                self._puma_asset_first_result_y2,
                self._puma_asset_first_result_roi_edit,
                "ROI primeiro resultado PUMA",
            )
            return
        if kind == "puma_expiry_menu_roi":
            if int(getattr(self, "_puma_expiry_menu_roi_stage", 0) or 0) == 0:
                self._puma_expiry_menu_x1.setText(str(int(x)))
                self._puma_expiry_menu_y1.setText(str(int(y)))
                self._puma_expiry_menu_roi_stage = 1
                return
            self._puma_expiry_menu_x2.setText(str(int(x)))
            self._puma_expiry_menu_y2.setText(str(int(y)))
            self._puma_expiry_menu_roi_stage = 0
            self._calc_roi_edit_from_corners(self._puma_expiry_menu_x1, self._puma_expiry_menu_y1, self._puma_expiry_menu_x2, self._puma_expiry_menu_y2, self._puma_expiry_menu_roi_edit, "ROI menu tempo PUMA")
            return
        if kind == "puma_timer_roi":
            if int(getattr(self, "_puma_timer_roi_stage", 0) or 0) == 0:
                self._puma_timer_x1.setText(str(int(x)))
                self._puma_timer_y1.setText(str(int(y)))
                self._puma_timer_roi_stage = 1
                return
            self._puma_timer_x2.setText(str(int(x)))
            self._puma_timer_y2.setText(str(int(y)))
            self._puma_timer_roi_stage = 0
            self._calc_roi_edit_from_corners(self._puma_timer_x1, self._puma_timer_y1, self._puma_timer_x2, self._puma_timer_y2, self._puma_timer_roi_edit, "ROI cronômetro PUMA")
            return
        if kind == "puma_history_roi":
            if int(getattr(self, "_puma_history_roi_stage", 0) or 0) == 0:
                self._puma_history_x1.setText(str(int(x)))
                self._puma_history_y1.setText(str(int(y)))
                self._puma_history_roi_stage = 1
                return
            self._puma_history_x2.setText(str(int(x)))
            self._puma_history_y2.setText(str(int(y)))
            self._puma_history_roi_stage = 0
            self._calc_roi_edit_from_corners(self._puma_history_x1, self._puma_history_y1, self._puma_history_x2, self._puma_history_y2, self._puma_history_roi_edit, "ROI histórico PUMA")
            return
        if kind == "puma_operations_roi":
            if int(getattr(self, "_puma_operations_roi_stage", 0) or 0) == 0:
                self._puma_operations_x1.setText(str(int(x)))
                self._puma_operations_y1.setText(str(int(y)))
                self._puma_operations_roi_stage = 1
                return
            self._puma_operations_x2.setText(str(int(x)))
            self._puma_operations_y2.setText(str(int(y)))
            self._puma_operations_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._puma_operations_x1,
                self._puma_operations_y1,
                self._puma_operations_x2,
                self._puma_operations_y2,
                self._puma_operations_roi_edit,
                "ROI operações PUMA",
            )
            return
        if kind == "quotex_name_roi":
            if int(getattr(self, "_quotex_name_roi_stage", 0) or 0) == 0:
                self._quotex_name_x1.setText(str(int(x)))
                self._quotex_name_y1.setText(str(int(y)))
                self._quotex_name_roi_stage = 1
                return
            self._quotex_name_x2.setText(str(int(x)))
            self._quotex_name_y2.setText(str(int(y)))
            self._quotex_name_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._quotex_name_x1,
                self._quotex_name_y1,
                self._quotex_name_x2,
                self._quotex_name_y2,
                self._quotex_name_roi_edit,
                "ROI nome 1o resultado QUOTEX",
            )
            return
        if kind == "quotex_payout_roi":
            if int(getattr(self, "_quotex_payout_roi_stage", 0) or 0) == 0:
                self._quotex_payout_x1.setText(str(int(x)))
                self._quotex_payout_y1.setText(str(int(y)))
                self._quotex_payout_roi_stage = 1
                return
            self._quotex_payout_x2.setText(str(int(x)))
            self._quotex_payout_y2.setText(str(int(y)))
            self._quotex_payout_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._quotex_payout_x1,
                self._quotex_payout_y1,
                self._quotex_payout_x2,
                self._quotex_payout_y2,
                self._quotex_payout_roi_edit,
                "ROI payout 1o resultado QUOTEX",
            )
            return
        if kind == "quotex_history_roi":
            if int(getattr(self, "_quotex_history_roi_stage", 0) or 0) == 0:
                self._quotex_history_x1.setText(str(int(x)))
                self._quotex_history_y1.setText(str(int(y)))
                self._quotex_history_roi_stage = 1
                return
            self._quotex_history_x2.setText(str(int(x)))
            self._quotex_history_y2.setText(str(int(y)))
            self._quotex_history_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._quotex_history_x1,
                self._quotex_history_y1,
                self._quotex_history_x2,
                self._quotex_history_y2,
                self._quotex_history_roi_edit,
                "ROI histórico QUOTEX",
            )
            return
        if kind == "quotex_timer_roi":
            if int(getattr(self, "_quotex_timer_roi_stage", 0) or 0) == 0:
                self._quotex_timer_x1.setText(str(int(x)))
                self._quotex_timer_y1.setText(str(int(y)))
                self._quotex_timer_roi_stage = 1
                return
            self._quotex_timer_x2.setText(str(int(x)))
            self._quotex_timer_y2.setText(str(int(y)))
            self._quotex_timer_roi_stage = 0
            self._calc_roi_edit_from_corners(
                self._quotex_timer_x1,
                self._quotex_timer_y1,
                self._quotex_timer_x2,
                self._quotex_timer_y2,
                self._quotex_timer_roi_edit,
                "ROI cronômetro QUOTEX",
            )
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
        self._persist_last_robot_mode(str(self._last_mode), dry_run=bool(dry_run))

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
        self._persist_last_robot_mode(mode_norm, dry_run=bool(dry_run))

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
            self._asset_use_options_flow.blockSignals(True)
            self._asset_use_options_flow.setChecked(bool(getattr(gui_cfg, "asset_use_options_flow", False)))
            self._asset_use_options_flow.blockSignals(False)
            roi = gui_cfg.asset_name_roi
            if isinstance(roi, list) and len(roi) == 4:
                self._asset_name_roi_edit.setText(",".join(map(str, roi)))
            self._asset_name_ocr_confirm_enabled.setChecked(bool(getattr(gui_cfg, "asset_name_ocr_confirm_enabled", False)))
            self._asset_require_symbol_match.setChecked(bool(getattr(gui_cfg, "asset_require_symbol_match", False)))
            first_result_roi = getattr(gui_cfg, "asset_first_result_roi", None)
            if isinstance(first_result_roi, list) and len(first_result_roi) == 4:
                self._asset_first_result_roi_edit.setText(",".join(map(str, first_result_roi)))
            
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


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    config_path = str(args[0]).strip() if args else "config.toml"
    if not config_path:
        config_path = "config.toml"
    return run_ui(config_path)


if __name__ == "__main__":
    raise SystemExit(main())
