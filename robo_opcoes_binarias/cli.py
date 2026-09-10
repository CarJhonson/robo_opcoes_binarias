from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import logging
import os
import re
import threading
import time
import uuid
from pathlib import Path

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

from .broker import CsvCandleSource, PaperBroker
from .config import load_config
from .engine import TradingEngine
from .gui_bot import IqOptionGuiBot
from .puma_bot import PumaGuiBot
from .quotex_bot import QuotexGuiBot
from .logging_conf import configure_logging
from .screen_capture import ScreenCapturer
from .strategy import create_strategy
from .vision import analyze_frame
from .coord_wizard import run_multi_assets_wizard
from .win_input import get_cursor_pos, send_f5

logger = logging.getLogger("robo.cli")


def _normalize_source_token(value: object) -> str:
    s = str(value or "").strip().casefold()
    if not s:
        return ""
    # Uniformiza separadores para aceitar pequenas variações como
    # "suporte resistencia", "suporte_resistencia" e "suporte-resistencia".
    return re.sub(r"[^a-z0-9]+", "", s)


def _collect_signal_source_candidates(*containers: object) -> list[str]:
    keys = (
        "source",
        "source_name",
        "strategy",
        "strategy_name",
        "provider",
        "provider_name",
        "channel",
        "group",
        "name",
        "origin",
        "tag",
        "fonte",
        "fonte_sinal",
        "signal_source",
        "signal_source_name",
    )
    seen: set[str] = set()
    candidates: list[str] = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        for key in keys:
            val = container.get(key)
            txt = str(val).strip() if val is not None else ""
            if not txt:
                continue
            dedupe_key = txt.casefold()
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            candidates.append(txt)
    return candidates


def _normalize_result_value(value: object) -> str:
    s = str(value or "").strip().lower()
    if not s:
        return ""
    aliases = {
        "win": "win",
        "loss": "loss",
        "draw": "draw",
        "unknown": "unknown",
        "tie": "draw",
    }
    return aliases.get(s, "")


def _compact_numeric_value(value: object) -> int | float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except Exception:
        return None
    if abs(num - round(num)) < 0.001:
        return int(round(num))
    return float(num)


def _beep_live_result(result: str) -> None:
    """Som distinto para WIN (ascendente) e LOSS (descendente)."""
    r = str(result or "").strip().lower()
    if r not in ("win", "loss"):
        return

    def _play() -> None:
        try:
            if winsound is None:
                for _ in range(3 if r == "win" else 2):
                    print("\a", end="", flush=True)
                    time.sleep(0.10)
                return
            if r == "win":
                # Ascendente, mais agudo
                for freq, dur in ((988, 140), (1319, 160), (1568, 220)):
                    winsound.Beep(int(freq), int(dur))  # type: ignore[attr-defined]
                    time.sleep(0.04)
            else:
                # Descendente, mais grave
                for freq, dur in ((740, 160), (554, 180), (392, 260)):
                    winsound.Beep(int(freq), int(dur))  # type: ignore[attr-defined]
                    time.sleep(0.05)
        except Exception:
            pass

    try:
        threading.Thread(target=_play, daemon=True).start()
    except Exception:
        _play()


def _beep_result(result: str) -> None:
    r = str(result or "").strip().lower()
    if r not in ("win", "loss"):
        return
    n = 2 if r == "win" else 3
    freq = 1300 if r == "win" else 900
    logger.info("Som: %s (%d bipes)", r.upper(), int(n))
    if winsound is None:
        try:
            for _ in range(int(n)):
                print("\a", end="", flush=True)
                time.sleep(0.12)
        except Exception:
            pass
        return
    try:
        for _ in range(int(n)):
            winsound.Beep(int(freq), 220)  # type: ignore[attr-defined]
            time.sleep(0.12)
    except Exception:
        pass


def _live_timer_remaining_seconds(state: dict, now: float) -> int | None:
    if not bool(state.get("timer_locked")):
        return None
    base = state.get("timer_seconds")
    synced_at = float(state.get("timer_synced_at") or 0.0)
    if base is None or synced_at <= 0.0:
        return None
    return max(0, int(round(float(base) - (now - synced_at))))


def _beep_n(count: int, freq: int = 1200, duration_ms: int = 220) -> None:
    n = max(0, int(count))
    if n <= 0:
        return
    if winsound is None:
        try:
            for _ in range(n):
                print("\a", end="", flush=True)
                time.sleep(0.12)
        except Exception:
            pass
        return
    try:
        for _ in range(n):
            winsound.Beep(int(freq), int(duration_ms))  # type: ignore[attr-defined]
            time.sleep(0.12)
    except Exception:
        pass


def _parse_timer_text_seconds(timer_text: str | None) -> int | None:
    txt = str(timer_text or "").strip().lower().replace(" ", "")
    if not txt:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", txt)
    if m:
        mm = int(m.group(1))
        ss = int(m.group(2))
        if 0 <= ss < 60:
            return int(mm * 60 + ss)
        return None
    m = re.fullmatch(r"(\d+)([ms])", txt)
    if m:
        val = int(m.group(1))
        unit = str(m.group(2))
        if unit == "m":
            return int(val * 60)
        if unit == "s":
            return int(val)
    return None


def _prompt_manual_result(trade_id: str, symbol: str, direction: str, timeout_seconds: float) -> str | None:
    try:
        import tkinter as tk
    except Exception:
        return None

    try:
        try:
            if winsound is not None:
                for _ in range(2):
                    winsound.Beep(1600, 260)  # type: ignore[attr-defined]
                    time.sleep(0.08)
                    winsound.Beep(900, 260)  # type: ignore[attr-defined]
                    time.sleep(0.08)
            else:
                for _ in range(4):
                    print("\a", end="", flush=True)
                    time.sleep(0.12)
        except Exception:
            pass

        root = tk.Tk()
        root.title("Confirmar resultado")
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass

        msg = tk.Label(root, text=f"Trade sem resultado detectado.\n{symbol} {direction.upper()}\nID: {trade_id}")
        msg.pack(padx=14, pady=(12, 8))

        remain_var = tk.StringVar(value="")
        remain_lbl = tk.Label(root, textvariable=remain_var)
        remain_lbl.pack(padx=14, pady=(0, 10))

        res: dict[str, str | None] = {"val": None}

        btns = tk.Frame(root)
        btns.pack(padx=14, pady=(0, 12))

        def _set(v: str) -> None:
            res["val"] = v
            try:
                root.destroy()
            except Exception:
                pass

        tk.Button(btns, text="WIN", width=12, command=lambda: _set("win")).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="LOSS", width=12, command=lambda: _set("loss")).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="Trade nao finalizou", width=18, command=lambda: _set("not_finished")).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="Ignorar", width=12, command=lambda: _set(None)).pack(side=tk.LEFT, padx=6)

        start = time.monotonic()

        def _tick() -> None:
            rem = float(timeout_seconds) - float(time.monotonic() - start)
            if rem <= 0:
                try:
                    root.destroy()
                except Exception:
                    pass
                return
            remain_var.set(f"Tempo para responder: {int(rem)}s")
            try:
                root.after(250, _tick)
            except Exception:
                pass

        try:
            root.after(0, _tick)
        except Exception:
            pass

        try:
            root.update_idletasks()
            w = root.winfo_width()
            h = root.winfo_height()
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            x = int((sw - w) / 2)
            y = int((sh - h) / 2)
            root.geometry(f"+{x}+{y}")
        except Exception:
            pass

        root.mainloop()
        v = res.get("val")
        return str(v) if v in ("win", "loss", "not_finished") else None
    except Exception:
        return None


def _puma_live_bias_enabled(bot) -> bool:
    try:
        return bool(getattr(bot._gui, "puma_live_bias_enabled", True))
    except Exception:
        return True


def _puma_live_bias_poll_seconds(bot) -> float:
    try:
        v = float(getattr(bot._gui, "puma_live_bias_poll_seconds", 0.25) or 0.25)
    except Exception:
        v = 0.25
    return max(0.12, min(2.0, v))


def _puma_live_timer_ocr_seconds(bot) -> float:
    try:
        v = float(getattr(bot._gui, "puma_live_timer_ocr_seconds", 0.70) or 0.70)
    except Exception:
        v = 0.70
    return max(0.35, min(3.0, v))


def _mmss_to_seconds(txt: str) -> int | None:
    raw = str(txt or "").strip()
    m = re.search(r"(\d{1,2}):(\d{2})$", raw)
    if not m:
        return None
    try:
        mm = int(m.group(1))
        ss = int(m.group(2))
    except Exception:
        return None
    if mm > 59 or ss > 59:
        return None
    return (mm * 60) + ss


def _seconds_to_mmss(total: int) -> str:
    sec = max(0, int(total))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _sync_live_timer_state(
    state: dict,
    timer_txt: str,
    now: float,
    *,
    source: str = "",
) -> bool:
    """Tenta travar o cronômetro interno com uma leitura segura.

    Retorna True quando o timer fica travado (a partir daí só countdown interno).
    """
    if bool(state.get("timer_locked")):
        return True

    secs = _mmss_to_seconds(timer_txt)
    if secs is None:
        return False
    if int(secs) > 15 * 60 or int(secs) <= 0:
        return False

    src = str(source or "").strip().lower()
    # Badge com minutos altos costuma ser OCR ruim (00:55 → 06:55).
    # Só Encerramento verificado pode travar acima de 5 min.
    if int(secs) >= 5 * 60 and "encerramento" not in src:
        return False

    def _lock(final_secs: int, reason: str) -> bool:
        state["timer_seconds"] = int(final_secs)
        state["timer_synced_at"] = float(now)
        state["last_timer"] = _seconds_to_mmss(int(final_secs))
        state["timer_locked"] = True
        state["timer_lock_source"] = str(reason or src or "ocr")
        state["timer_candidate_secs"] = None
        state["timer_candidate_hits"] = 0
        logger.info(
            "PUMA live timer travado em %s (fonte=%s). Daqui em diante só countdown interno.",
            state["last_timer"],
            state["timer_lock_source"],
        )
        return True

    # Fontes textuais fortes (palavra confirmada no OCR): trava na 1ª leitura.
    if "encerramento" in src or "proxima_vela" in src:
        return _lock(int(secs), src or "ocr")

    # Outras fontes: exige 2 leituras consecutivas coerentes (±1s).
    cand = state.get("timer_candidate_secs")
    hits = int(state.get("timer_candidate_hits") or 0)
    if cand is None:
        state["timer_candidate_secs"] = int(secs)
        state["timer_candidate_hits"] = 1
        state["last_timer"] = _seconds_to_mmss(int(secs))
        return False

    if abs(int(secs) - int(cand)) <= 1:
        hits += 1
        # Usa a menor das duas (OCR atrasado em 1s é comum).
        best = min(int(secs), int(cand))
        state["timer_candidate_secs"] = int(best)
        state["timer_candidate_hits"] = hits
        state["last_timer"] = _seconds_to_mmss(int(best))
        if hits >= 2:
            return _lock(int(best), src or "confirmed")
        return False

    # Divergiu: recomeça a confirmação.
    state["timer_candidate_secs"] = int(secs)
    state["timer_candidate_hits"] = 1
    state["last_timer"] = _seconds_to_mmss(int(secs))
    return False


def _sync_pending_timer_state(
    state: dict,
    timer_txt: str,
    now: float,
    *,
    source: str = "",
) -> bool:
    """Trava o countdown da próxima vela (ordem ainda não iniciou)."""
    if bool(state.get("pending_locked")):
        return True
    secs = _mmss_to_seconds(timer_txt)
    if secs is None or int(secs) <= 0 or int(secs) > 15 * 60:
        return False
    src = str(source or "").strip().lower()

    def _lock(final_secs: int, reason: str) -> bool:
        state["pending_seconds"] = int(final_secs)
        state["pending_synced_at"] = float(now)
        state["pending_last_timer"] = _seconds_to_mmss(int(final_secs))
        state["pending_locked"] = True
        state["pending_lock_source"] = str(reason or src or "ocr")
        state["pending_candidate_secs"] = None
        state["pending_candidate_hits"] = 0
        logger.info(
            "PUMA: ordem na próxima vela travada em %s (fonte=%s).",
            state["pending_last_timer"],
            state["pending_lock_source"],
        )
        return True

    # Texto "Próxima vela" é fonte forte: trava na 1ª leitura.
    if "proxima_vela" in src or "orange_pending" in src:
        # orange ainda confirma 2x por ser menos textual
        if "proxima_vela" in src:
            return _lock(int(secs), src)

    cand = state.get("pending_candidate_secs")
    hits = int(state.get("pending_candidate_hits") or 0)
    if cand is None:
        state["pending_candidate_secs"] = int(secs)
        state["pending_candidate_hits"] = 1
        state["pending_last_timer"] = _seconds_to_mmss(int(secs))
        return False
    if abs(int(secs) - int(cand)) <= 1:
        hits += 1
        best = min(int(secs), int(cand))
        state["pending_candidate_secs"] = int(best)
        state["pending_candidate_hits"] = hits
        state["pending_last_timer"] = _seconds_to_mmss(int(best))
        if hits >= 2:
            return _lock(int(best), src or "confirmed")
        return False
    state["pending_candidate_secs"] = int(secs)
    state["pending_candidate_hits"] = 1
    state["pending_last_timer"] = _seconds_to_mmss(int(secs))
    return False


def _display_pending_timer(state: dict, now: float) -> str:
    if not bool(state.get("pending_locked")):
        return str(state.get("pending_last_timer") or "")
    base = state.get("pending_seconds")
    synced_at = float(state.get("pending_synced_at") or 0.0)
    if base is None or synced_at <= 0.0:
        return str(state.get("pending_last_timer") or "")
    rem = max(0, int(round(float(base) - (now - synced_at))))
    txt = _seconds_to_mmss(rem)
    state["pending_last_timer"] = txt
    return txt


def _display_live_timer(state: dict, now: float) -> str:
    """Countdown interno do trade após lock (OCR só para travar)."""
    if not bool(state.get("timer_locked")):
        return str(state.get("last_timer") or "")
    base = state.get("timer_seconds")
    synced_at = float(state.get("timer_synced_at") or 0.0)
    if base is None or synced_at <= 0.0:
        return str(state.get("last_timer") or "")
    rem = max(0, int(round(float(base) - (now - synced_at))))
    txt = _seconds_to_mmss(rem)
    state["last_timer"] = txt
    return txt


def _pending_remaining_seconds(state: dict, now: float) -> int | None:
    if not bool(state.get("pending_locked")):
        return None
    base = state.get("pending_seconds")
    synced_at = float(state.get("pending_synced_at") or 0.0)
    if base is None or synced_at <= 0.0:
        return None
    return max(0, int(round(float(base) - (now - synced_at))))


def _start_puma_live_bias_monitor(bot, symbol: str, direction: str):
    """Abre aba Operações + card overlay; retorna estado para ticks contínuos."""
    from .puma_bot import PumaLiveBiasOverlay

    state = {
        "enabled": False,
        "overlay": None,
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
        "boot_started_at": 0.0,
        "result_phase": False,
        "result_history_opened": False,
        "result_zero_at": 0.0,
        "result_last_poll_at": 0.0,
        "result_candidate": "",
        "result_candidate_hits": 0,
        "final_result": "",
        "result_sound_played": False,
        "is_crypto_hybrid": False,
        "early_bias_result_done": False,
        "early_gale_clicked": False,
        "opened": False,
        "symbol": str(symbol or ""),
        "direction": str(direction or ""),
    }
    if not _puma_live_bias_enabled(bot):
        return state
    ops_click = getattr(bot._gui, "puma_operations_click", None)
    ops_roi = getattr(bot._gui, "puma_operations_roi", None)
    if ops_click is None or ops_roi is None:
        logger.warning(
            "PUMA live bias: configure puma_operations_click e puma_operations_roi para monitorar a favor/contra."
        )
        return state
    overlay = PumaLiveBiasOverlay()
    overlay.ensure(symbol=str(symbol or ""), direction=str(direction or ""))
    opened = False
    try:
        opened = bool(bot.open_operations_tab())
    except Exception as e:
        logger.warning("PUMA live bias: falha ao abrir Operações: %s", e)
    state.update(
        {
            "enabled": True,
            "overlay": overlay,
            "opened": bool(opened),
            "last_poll_at": 0.0,
            "boot_started_at": float(time.monotonic()),
        }
    )
    return state


def _tick_puma_live_bias_monitor(bot, state: dict | None, *, force: bool = False) -> str:
    if not isinstance(state, dict) or not state.get("enabled"):
        return ""
    overlay = state.get("overlay")
    now = float(time.monotonic())
    bias_poll = _puma_live_bias_poll_seconds(bot)
    timer_ocr_poll = 0.40 if not bool(state.get("timer_locked")) else 9999.0
    display_poll = 0.10
    history_poll = 0.25
    try:
        zero_delay = float(getattr(bot._gui, "puma_result_history_delay_seconds", 5.0) or 5.0)
    except Exception:
        zero_delay = 5.0
    zero_delay = max(0.4, min(3.0, float(zero_delay)))

    # Se estava aguardando próxima vela e zerou → inicia fase do trade real.
    pending_rem = _pending_remaining_seconds(state, now)
    if (
        bool(state.get("pending_locked"))
        and (not bool(state.get("pending_finished")))
        and pending_rem is not None
        and int(pending_rem) <= 0
    ):
        state["pending_finished"] = True
        state["pending_locked"] = False
        state["timer_locked"] = False
        state["timer_seconds"] = None
        state["timer_synced_at"] = 0.0
        state["last_timer"] = ""
        state["timer_candidate_secs"] = None
        state["timer_candidate_hits"] = 0
        state["last_timer_ocr_at"] = 0.0
        state["last_bias"] = ""
        logger.info("PUMA: próxima vela abriu. Iniciando captura do cronômetro do trade.")

    rem = _live_timer_remaining_seconds(state, now)
    display_timer = _display_live_timer(state, now)
    pending_timer = _display_pending_timer(state, now)
    final_result = str(state.get("final_result") or "").strip().lower()
    in_pending = bool(state.get("pending_locked")) and (not bool(state.get("pending_finished")))

    # Resultado só após timer do TRADE (não o da próxima vela).
    if (
        bool(state.get("timer_locked"))
        and (not bool(state.get("result_phase")))
        and rem is not None
        and int(rem) <= 0
        and final_result not in {"win", "loss"}
    ):
        state["result_phase"] = True
        state["result_zero_at"] = float(now)
        state["result_candidate"] = ""
        state["result_candidate_hits"] = 0
        logger.info("PUMA live: tempo do trade zerou. Preparando leitura CV do histórico.")

    if overlay is not None and (
        force or (now - float(state.get("last_display_at") or 0.0)) >= display_poll
    ):
        try:
            if final_result in {"win", "loss"}:
                overlay.update(
                    final_result,
                    symbol=str(state.get("symbol") or ""),
                    direction=str(state.get("direction") or ""),
                    timer_text="00:00",
                    result=final_result,
                    mode="result",
                )
            elif in_pending:
                overlay.update(
                    "pending",
                    symbol=str(state.get("symbol") or ""),
                    direction=str(state.get("direction") or ""),
                    timer_text=pending_timer or "00:00",
                    mode="pending",
                )
            elif bool(state.get("result_phase")):
                overlay.update(
                    str(state.get("last_bias") or ""),
                    symbol=str(state.get("symbol") or ""),
                    direction=str(state.get("direction") or ""),
                    timer_text="00:00",
                    mode="live",
                )
            else:
                overlay.update(
                    str(state.get("last_bias") or ""),
                    symbol=str(state.get("symbol") or ""),
                    direction=str(state.get("direction") or ""),
                    timer_text=display_timer,
                    mode="live",
                )
            state["last_display_at"] = now
        except Exception:
            pass

    if final_result in {"win", "loss"}:
        try:
            if overlay is not None:
                overlay.pump()
        except Exception:
            pass
        return str(state.get("last_bias") or "")

    if bool(state.get("result_phase")):
        if (now - float(state.get("result_zero_at") or 0.0)) < float(zero_delay):
            try:
                if overlay is not None:
                    overlay.pump()
            except Exception:
                pass
            return str(state.get("last_bias") or "")

        if not bool(state.get("result_history_opened")):
            try:
                opened = bool(bot.open_history_tab())
            except Exception as e:
                opened = False
                logger.warning("PUMA live: falha ao abrir histórico: %s", e)
            state["result_history_opened"] = bool(opened)
            state["result_last_poll_at"] = 0.0

        if (now - float(state.get("result_last_poll_at") or 0.0)) >= float(history_poll):
            state["result_last_poll_at"] = now
            hit_result = ""
            try:
                hit = bot.detect_history_result_cv_fast()
                hit_result = str((hit or {}).get("result") or "").strip().lower()
            except Exception:
                hit_result = ""
            if hit_result in {"win", "loss"}:
                cand = str(state.get("result_candidate") or "")
                hits = int(state.get("result_candidate_hits") or 0)
                if hit_result == cand:
                    hits += 1
                else:
                    cand = hit_result
                    hits = 1
                state["result_candidate"] = cand
                state["result_candidate_hits"] = hits
                if hits >= 2:
                    state["final_result"] = cand
                    logger.info("PUMA live histórico CV: %s", cand.upper())
                    try:
                        if overlay is not None:
                            overlay.update(
                                cand,
                                symbol=str(state.get("symbol") or ""),
                                direction=str(state.get("direction") or ""),
                                timer_text="00:00",
                                result=cand,
                                mode="result",
                            )
                    except Exception:
                        pass
                    if not bool(state.get("result_sound_played")):
                        state["result_sound_played"] = True
                        _beep_live_result(cand)
        try:
            if overlay is not None:
                overlay.pump()
        except Exception:
            pass
        return str(state.get("last_bias") or "")

    # ===== Fase aguardando próxima vela =====
    if in_pending:
        try:
            if overlay is not None:
                overlay.pump()
        except Exception:
            pass
        return "pending"

    # ===== Boot / live: detectar pending OU timer do trade =====
    boot_started = float(state.get("boot_started_at") or now)
    if state.get("boot_started_at") in (None, 0, 0.0):
        state["boot_started_at"] = now
        boot_started = now
    boot_elapsed = now - boot_started
    looking_for_pending = (not bool(state.get("pending_finished"))) and (not bool(state.get("timer_locked")))

    do_bias = bool(state.get("timer_locked")) and (
        force or (now - float(state.get("last_bias_at") or 0.0)) >= bias_poll
    )
    # Enquanto pode ser pendente, prioriza OCR de próxima vela.
    do_pending_ocr = looking_for_pending and (
        force or (now - float(state.get("pending_last_ocr_at") or 0.0)) >= 0.40
    )
    do_timer_ocr = (not bool(state.get("timer_locked"))) and (
        force or (now - float(state.get("last_timer_ocr_at") or 0.0)) >= float(timer_ocr_poll)
    )
    # Nos primeiros ~0.8s, só busca próxima vela (cripto/híbrida).
    if looking_for_pending and boot_elapsed < 0.8:
        do_timer_ocr = False

    if (not do_bias) and (not do_pending_ocr) and (not do_timer_ocr):
        try:
            if overlay is not None:
                overlay.pump()
        except Exception:
            pass
        return str(state.get("last_bias") or "")

    state["last_poll_at"] = now
    bias = ""

    if do_pending_ocr:
        state["pending_last_ocr_at"] = now
        try:
            pending_hit = bot.read_next_candle_timer_cv()
        except Exception:
            pending_hit = {}
        if bool((pending_hit or {}).get("pending")) and str((pending_hit or {}).get("timer") or "").strip():
            pending_txt = str(pending_hit.get("timer") or "").strip()
            pending_src = str(pending_hit.get("detection_reason") or "").strip()
            # Em cripto, "Próxima vela" também aparece COM trade aberto.
            # Se o ROI de Operações já mostra favor/contra, é timer do trade — não aguardando.
            live_bias = ""
            try:
                bias_probe = bot.detect_live_operation_bias()
                live_bias = str((bias_probe or {}).get("bias") or "").strip().lower()
            except Exception:
                live_bias = ""
            if live_bias in {"favor", "contra"}:
                state["pending_finished"] = True
                state["last_bias"] = live_bias
                _mark_puma_crypto_hybrid(state, reason="próxima vela com trade ao vivo")
                locked = _sync_live_timer_state(
                    state,
                    pending_txt,
                    now,
                    source="proxima_vela_live",
                )
                if locked:
                    try:
                        if overlay is not None:
                            overlay.update(
                                live_bias,
                                symbol=str(state.get("symbol") or ""),
                                direction=str(state.get("direction") or ""),
                                timer_text=_display_live_timer(state, now),
                                mode="live",
                            )
                            state["last_display_at"] = now
                    except Exception:
                        pass
                    return live_bias
            else:
                locked = _sync_pending_timer_state(
                    state,
                    pending_txt,
                    now,
                    source=pending_src,
                )
                if locked:
                    _mark_puma_crypto_hybrid(state, reason=pending_src or "próxima vela")
                    try:
                        if overlay is not None:
                            overlay.update(
                                "pending",
                                symbol=str(state.get("symbol") or ""),
                                direction=str(state.get("direction") or ""),
                                timer_text=_display_pending_timer(state, now),
                                mode="pending",
                            )
                            state["last_display_at"] = now
                    except Exception:
                        pass
                    return "pending"

    if do_bias and bool(state.get("timer_locked")):
        state["last_bias_at"] = now
        try:
            hit = bot.detect_live_operation_bias()
            bias = str((hit or {}).get("bias") or "").strip().lower()
        except Exception:
            bias = ""
        prev = str(state.get("last_bias") or "")
        if bias and bias != prev:
            state["last_bias"] = bias
            logger.info(
                "PUMA live bias: operação %s (CV verde=a favor / vermelho=contra).",
                "A FAVOR" if bias == "favor" else "CONTRA",
            )

    if do_timer_ocr:
        state["last_timer_ocr_at"] = now
        # Se pending não apareceu após a janela inicial, segue no fluxo normal do trade.
        if looking_for_pending and boot_elapsed >= 0.8 and not bool(state.get("pending_locked")):
            state["pending_finished"] = True
        timer_txt = ""
        timer_source = ""
        try:
            timer_hit = bot.read_live_entry_timer_cv(fast=True)
            timer_txt = str((timer_hit or {}).get("timer") or "").strip()
            timer_source = str((timer_hit or {}).get("detection_reason") or "").strip()
        except Exception:
            timer_txt = ""
            timer_source = ""
        if timer_txt:
            locked = _sync_live_timer_state(state, timer_txt, now, source=timer_source)
            if locked:
                state["pending_finished"] = True
                if "proxima_vela" in str(timer_source or "").lower():
                    _mark_puma_crypto_hybrid(state, reason=timer_source)
                logger.info(
                    "PUMA live timer: captura segura %s — cronômetro interno ativo.",
                    state.get("last_timer"),
                )

    try:
        if overlay is not None:
            overlay.update(
                str(state.get("last_bias") or bias or ""),
                symbol=str(state.get("symbol") or ""),
                direction=str(state.get("direction") or ""),
                timer_text=_display_live_timer(state, now),
                mode="live",
            )
            state["last_display_at"] = now
    except Exception:
        pass
    return str(state.get("last_bias") or "")


def _close_puma_live_bias_monitor(state: dict | None) -> None:
    if not isinstance(state, dict):
        return
    overlay = state.get("overlay")
    state["enabled"] = False
    try:
        if overlay is not None:
            overlay.close()
    except Exception:
        pass
    state["overlay"] = None


def _bias_to_win_loss(bias: str | None) -> str | None:
    b = str(bias or "").strip().lower()
    if b == "favor":
        return "win"
    if b == "contra":
        return "loss"
    return None


def _mark_puma_crypto_hybrid(state: dict | None, *, reason: str = "") -> None:
    if not isinstance(state, dict):
        return
    if bool(state.get("is_crypto_hybrid")):
        return
    state["is_crypto_hybrid"] = True
    if reason:
        logger.info("PUMA: ativo tratado como cripto/híbrida (%s).", reason)


def _puma_gale1_early_thresholds_from_cfg(cfg) -> tuple[int, int]:
    crypto_s = 4
    normal_s = 1
    try:
        st = getattr(cfg, "strategy_state", None)
        if st is not None:
            crypto_s = int(getattr(st, "gale1_puma_early_crypto_seconds", 4) or 4)
            normal_s = int(getattr(st, "gale1_puma_early_normal_seconds", 1) or 1)
    except Exception:
        pass
    return max(1, min(30, crypto_s)), max(1, min(15, normal_s))


def _signal_stake_from_data(data: dict) -> float | None:
    """Lote/valor enviado pelo sinal (ex.: MEND recovery no payload)."""
    if not isinstance(data, dict):
        return None
    for key in ("stake", "stake_value", "lot", "volume"):
        raw = data.get(key)
        if raw is None:
            continue
        try:
            val = float(raw)
            if val > 0:
                return val
        except Exception:
            continue
    return None


def _resolve_smart_entry_source(gui) -> str:
    raw = str(getattr(gui, "smart_entry_source", "") or "").strip().lower()
    if raw in {"off", "api", "ea"}:
        return raw
    if bool(getattr(gui, "smart_entry_enabled", False)):
        return "api"
    return "off"


def _normalize_iq_symbol_key(symbol: str) -> str:
    return "".join(ch for ch in str(symbol or "").upper() if ch.isalnum())


def _resolve_api_symbol_for_signal(symbol: str, cfg) -> str:
    sym_key = _normalize_iq_symbol_key(symbol)
    api_obj = getattr(cfg, "api", None)
    if api_obj is not None:
        for lv in getattr(api_obj, "levels", None) or []:
            iq_key = _normalize_iq_symbol_key(getattr(lv, "iq_symbol", "") or "")
            if iq_key and iq_key == sym_key:
                api_sym = str(getattr(lv, "api_symbol", "") or "").strip()
                if api_sym:
                    return api_sym
    raw = str(symbol or "").strip().upper()
    compact = _normalize_iq_symbol_key(raw)
    if len(compact) == 6 and compact.isalpha():
        return f"{compact[:3]}/{compact[3:]}"
    if "/" in raw:
        return raw.replace(" ", "")
    return raw.replace(" ", "")


def _pip_size_for_symbol(symbol: str) -> float:
    compact = _normalize_iq_symbol_key(symbol)
    if compact.endswith("JPY"):
        return 0.01
    return 0.0001


def _smart_entry_reference_price(data: dict, bot, api_symbol: str, logger) -> float | None:
    if isinstance(data, dict):
        for key in ("candle_open", "open_price", "entry_open", "bar_open"):
            raw = data.get(key)
            if raw is None:
                continue
            try:
                val = float(raw)
                if val > 0.0:
                    return val
            except Exception:
                continue
    try:
        px = bot._fetch_price_from_api(api_symbol)
        if px is not None and float(px) > 0.0:
            logger.info(
                "SmartEntry: candle_open ausente no sinal; usando preço API como referência (%.6f).",
                float(px),
            )
            return float(px)
    except Exception:
        pass
    return None


def _wait_smart_entry_before_click(
    bot,
    *,
    symbol: str,
    direction: str,
    signal_data: dict,
    cfg,
    expiry_seconds: int,
    logger,
) -> tuple[bool, str | None, float | None]:
    """Prepara aguardo de taxa melhor. Retorna (ok, cancel_msg, entry_price)."""
    gui = getattr(cfg, "gui", None)
    if _resolve_smart_entry_source(gui) != "api":
        return True, None, None

    api_obj = getattr(cfg, "api", None)
    price_cfg = getattr(api_obj, "price", None) if api_obj is not None else None
    if price_cfg is None or not bool(getattr(price_cfg, "enabled", False)):
        msg = (
            f"Trade cancelado: entrada inteligente ativa, mas api.price.enabled=false "
            f"({str(symbol or '').upper()})."
        )
        return False, msg, None

    api_symbol = _resolve_api_symbol_for_signal(symbol, cfg)
    ref = _smart_entry_reference_price(signal_data, bot, api_symbol, logger)
    if ref is None or ref <= 0.0:
        msg = (
            f"Trade cancelado: entrada inteligente sem preço de referência "
            f"(abertura da vela) para {str(symbol or '').upper()}."
        )
        return False, msg, None

    try:
        pips = float(getattr(gui, "smart_entry_offset_pips", 2.0) or 2.0)
    except Exception:
        pips = 2.0
    pips = max(0.0, abs(pips))
    offset = pips * _pip_size_for_symbol(symbol)
    direction_norm = str(direction or "").strip().lower()

    if direction_norm == "put":
        target = float(ref) + float(offset)
        cond_desc = f"subir até >= {target:.5f} (abertura {ref:.5f} + {pips:g} pips)"
    else:
        target = float(ref) - float(offset)
        cond_desc = f"cair até <= {target:.5f} (abertura {ref:.5f} - {pips:g} pips)"

    try:
        max_wait = float(getattr(gui, "smart_entry_max_wait_seconds", 0.0) or 0.0)
    except Exception:
        max_wait = 0.0
    if max_wait <= 0.0:
        max_wait = float(max(15, int(expiry_seconds or 60)))
    try:
        poll = float(getattr(gui, "smart_entry_poll_seconds", 0.25) or 0.25)
    except Exception:
        poll = 0.25
    poll = max(0.10, poll)

    sym_up = str(symbol or "").strip().upper()
    dir_up = direction_norm.upper()
    logger.info(
        "SmartEntry: preparado — aguardando taxa melhor %s %s — %s (timeout %.0fs, api=%s).",
        sym_up,
        dir_up,
        cond_desc,
        max_wait,
        api_symbol,
    )

    deadline = time.monotonic() + max_wait
    last_px: float | None = None
    last_log_at = 0.0
    while time.monotonic() < deadline:
        try:
            px_raw = bot._fetch_price_from_api(api_symbol)
        except Exception:
            px_raw = None
        if px_raw is not None:
            try:
                last_px = float(px_raw)
            except Exception:
                last_px = None
            if last_px is not None:
                if direction_norm == "put":
                    matched = last_px >= target
                else:
                    matched = last_px <= target
                if matched:
                    logger.info(
                        "SmartEntry: condição atingida px=%.6f target=%.6f ref=%.6f",
                        last_px,
                        target,
                        ref,
                    )
                    return True, None, last_px
        now = time.monotonic()
        if now - last_log_at >= 5.0:
            last_log_at = now
            last_txt = f"{last_px:.5f}" if last_px is not None else "indisponível"
            logger.info(
                "SmartEntry: aguardando… %s %s — alvo %s — último preço %s",
                sym_up,
                dir_up,
                f"{target:.5f}",
                last_txt,
            )
        time.sleep(poll)

    last_txt = f"{last_px:.5f}" if last_px is not None else "indisponível"
    msg = (
        f"Trade cancelado: {sym_up} {dir_up} — taxa melhor não apareceu "
        f"({cond_desc}; último preço {last_txt}) dentro de {int(max_wait)}s."
    )
    return False, msg, last_px


def _strategy_should_skip_new_entries(state) -> tuple[bool, str]:
    """Retorna (pausar, motivo) para novos sinais (metas de sessão / Meta em dias)."""
    try:
        mode = str(getattr(state, "strategy_mode", "") or "").strip().lower()
    except Exception:
        mode = ""
    try:
        if not bool(getattr(state, "enabled", False)):
            if mode == "meta_dias" and bool(getattr(state, "meta_plan_done", False)):
                return True, "meta total Meta em dias — estratégia desligada"
            if mode == "meta_dias" and bool(getattr(state, "meta_daily_done", False)):
                return True, "meta do dia Meta em dias — estratégia desligada"
            if mode == "soros_n2" and bool(getattr(state, "soros_n2_daily_done", False)):
                reason = str(getattr(state, "soros_n2_daily_done_reason", "") or "Stop Win/Loss do dia")
                return True, f"Soros N2: {reason} — aguarda 00:00 BRT"
            return True, "estratégia desligada"
    except Exception:
        pass
    if mode == "meta_dias":
        try:
            if bool(getattr(state, "meta_plan_done", False)):
                return True, "meta total Meta em dias atingida"
            if bool(getattr(state, "meta_daily_done", False)):
                return True, "meta do dia Meta em dias atingida"
        except Exception:
            pass
        return False, ""
    if mode == "soros_n2":
        try:
            if bool(getattr(state, "soros_n2_daily_done", False)):
                reason = str(getattr(state, "soros_n2_daily_done_reason", "") or "Stop Win/Loss do dia")
                return True, f"Soros N2: {reason} — aguarda 00:00 BRT"
        except Exception:
            pass
        return False, ""

    try:
        prof = float(getattr(state, "session_profit", 0.0) or 0.0)
        stop_win = getattr(state, "stop_win_target", None)
        stop_loss = getattr(state, "stop_loss_target", None)
        if stop_win is not None and prof >= float(stop_win):
            return True, f"meta stop win (session_profit={prof:.2f})"
        if stop_loss is not None and prof <= -abs(float(stop_loss)):
            return True, f"meta stop loss (session_profit={prof:.2f})"
    except Exception:
        pass
    return False, ""


def _try_puma_early_bias_result(
    bot,
    state: dict | None,
    *,
    direction: str,
    gale1_enabled: bool,
    allow_reentry_click: bool,
    crypto_early_seconds: int = 4,
    normal_early_seconds: int = 1,
) -> dict | None:
    """Com Gale 1: decide win/loss pelo FAVOR/CONTRA perto do fim e reclica se LOSS.

    Cripto/híbrida: threshold configurável (default 4s).
    Demais: threshold normal (default 1s).
    Reentrada PUMA = 2 cliques CALL/PUT sem alterar valor/tempo.
    """
    if not gale1_enabled or not isinstance(state, dict) or not state.get("enabled"):
        return None
    if bool(state.get("early_bias_result_done")):
        return None
    if not bool(state.get("timer_locked")):
        return None
    if bool(state.get("pending_locked")) and not bool(state.get("pending_finished")):
        return None
    if bool(state.get("result_phase")):
        return None

    now = float(time.monotonic())
    rem = _live_timer_remaining_seconds(state, now)
    if rem is None:
        return None
    is_crypto = bool(state.get("is_crypto_hybrid"))
    threshold = int(crypto_early_seconds if is_crypto else normal_early_seconds)
    threshold = max(1, int(threshold))
    if int(rem) > threshold:
        return None

    bias = str(state.get("last_bias") or "").strip().lower()
    try:
        hit = bot.detect_live_operation_bias()
        fresh = str((hit or {}).get("bias") or "").strip().lower()
        if fresh in {"favor", "contra"}:
            bias = fresh
            state["last_bias"] = fresh
    except Exception:
        pass

    result = _bias_to_win_loss(bias)
    if result not in {"win", "loss"}:
        return None

    state["early_bias_result_done"] = True
    early_gale_clicked = False
    kind = "cripto/híbrida" if is_crypto else "normal"
    logger.info(
        "PUMA Gale1 antecipado (%s): FAVOR/CONTRA=%s => %s com %ss restantes (limite=%ss).",
        kind,
        "A FAVOR" if bias == "favor" else "CONTRA",
        result.upper(),
        int(rem),
        int(threshold),
    )

    if result == "loss" and allow_reentry_click:
        try:
            bot._click_trade_direction(direction, clicks=2)
            early_gale_clicked = True
            state["early_gale_clicked"] = True
            logger.info(
                "PUMA Gale1: 2 cliques em %s para reentrada (sem alterar valor/tempo).",
                str(direction or "").upper(),
            )
        except Exception as e:
            logger.warning("PUMA Gale1: falha ao clicar reentrada antecipada: %s", e)

    try:
        overlay = state.get("overlay")
        if overlay is not None:
            overlay.update(
                result,
                symbol=str(state.get("symbol") or ""),
                direction=str(state.get("direction") or ""),
                timer_text=_seconds_to_mmss(int(rem)),
                result=result,
                mode="result",
            )
    except Exception:
        pass

    return {
        "result": result,
        "result_source": "live_bias_early",
        "early_gale_clicked": bool(early_gale_clicked),
        "remaining_seconds": int(rem),
        "is_crypto_hybrid": bool(is_crypto),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="robo_opcoes_binarias")
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument("--log-level", type=str, default="INFO")

    sub = parser.add_subparsers(dest="cmd", required=True)

    paper = sub.add_parser("paper", help="Executa em modo paper/backtest com CSV")
    paper.add_argument("--csv", type=str, required=True)
    paper.add_argument("--steps", type=int, default=None)
    paper.add_argument("--time-col", type=str, default="time")
    paper.add_argument("--open-col", type=str, default="open")
    paper.add_argument("--high-col", type=str, default="high")
    paper.add_argument("--low-col", type=str, default="low")
    paper.add_argument("--close-col", type=str, default="close")
    paper.add_argument("--volume-col", type=str, default="volume")

    mousepos = sub.add_parser("mousepos", help="Mostra a posição atual do mouse (Windows)")
    mousepos.add_argument("--watch", action="store_true")
    mousepos.add_argument("--interval", type=float, default=0.2)

    ui = sub.add_parser("ui", help="Abre a interface gráfica (Windows)")

    gui = sub.add_parser("gui", help="Roda o robô via visão computacional + automação (IQ Option)")
    gui.add_argument("--dry-run", action="store_true")
    gui.add_argument("--no-alerts", action="store_true", help="Ignora detecção/abertura de alertas")

    api = sub.add_parser("api", help="Monitora preços via API e executa cliques no IQ Option")
    api.add_argument("--dry-run", action="store_true")
    api.add_argument("--ping", action="store_true", help="Imprime preços da API no console continuamente")
    api.add_argument("--ping-interval", type=float, default=1.0, help="Intervalo (s) do ping de preço")
    api.add_argument("--asset-step-delay", type=float, default=None, help="Atraso (s) antes/depois de cada clique ao abrir ativo (padrão: gui.click_delay_seconds)")
    api.add_argument("--asset-after-open-delay", type=float, default=0.0, help="Atraso (s) após selecionar o ativo (debug)")
    api.add_argument("--touch-timeout", type=float, default=300.0, help="Tempo máx (s) aguardando toque visual antes de desistir")

    grid = sub.add_parser("grid", help="Monitora 4 gráficos na tela (2x2) e executa trade por toque visual")
    grid.add_argument("--dry-run", action="store_true")
    grid.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    grid.add_argument("--timeout", type=float, default=0.0, help="Tempo máx (s) para rodar (0=até Ctrl+C)")
    grid.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs de status")

    multi = sub.add_parser("multi", help="Monitora múltiplas áreas (1 ativo por ROI) e executa trade por toque visual")
    multi.add_argument("--dry-run", action="store_true")
    multi.add_argument("--timeout", type=float, default=0.0, help="Tempo máx (s) para rodar (0=até Ctrl+C)")

    collect = sub.add_parser(
        "collect-multi",
        help="Assistente para coletar ROIs/botões e gerar gui.multi_assets (Windows)",
    )
    collect.add_argument("--out", type=str, default="multi_assets.generated.toml")
    collect.add_argument("--max-assets", type=int, default=16)

    api_notify = sub.add_parser(
        "api-notify",
        help="Monitora preços via API e só avisa quando bater (não clica)",
    )

    asset_cycle = sub.add_parser(
        "asset-cycle",
        help="Troca ativos na IQ Option em sequência (somente teste)",
    )
    asset_cycle.add_argument("--interval", type=float, default=2.0, help="Pausa (s) entre trocas")
    asset_cycle.add_argument("--loops", type=int, default=1, help="Quantas vezes repetir a lista")
    asset_cycle.add_argument("--step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique")
    asset_cycle.add_argument("--stage-delay", type=float, default=0.0, help="Atraso (s) entre etapas (debug)")
    asset_cycle.add_argument("--debug", action="store_true", help="Loga coordenadas e pausa por etapa (debug)")
    asset_cycle.add_argument("--panel", action="store_true", help="Inclui ativos vindos do painel (api.panel)")
    asset_cycle.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    asset_open = sub.add_parser(
        "asset-open",
        help="Abre um ativo na IQ Option e confirma por OCR (teste)",
    )
    asset_open.add_argument("--symbol", type=str, required=True, help="Símbolo IQ (ex: NZDCAD ou NZD/CAD)")
    asset_open.add_argument("--panel-price", type=float, default=None, help="Preço vindo do painel (simulação/diagnóstico)")
    asset_open.add_argument("--step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique")
    asset_open.add_argument("--stage-delay", type=float, default=0.0, help="Atraso (s) entre etapas (debug)")
    asset_open.add_argument("--after-delay", type=float, default=0.0, help="Atraso (s) após selecionar (debug)")
    asset_open.add_argument("--direction", type=str, choices=["call", "put"], default=None, help="Se definido, espera toque e executa trade")
    asset_open.add_argument("--touch-timeout", type=float, default=120.0, help="Tempo máx (s) aguardando toque (quando --direction for usado)")
    asset_open.add_argument("--touch-log-interval", type=float, default=1.0, help="Intervalo (s) entre logs durante espera do toque")
    asset_open.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis durante espera do toque (pode clicar/scroll)")
    asset_open.add_argument("--timeout", type=float, default=5.0, help="Tempo máx (s) aguardando confirmação OCR")
    asset_open.add_argument("--debug", action="store_true", help="Loga coordenadas e pausa por etapa (debug)")
    asset_open.add_argument("--ocr", action="store_true", help="Confirma ativo por OCR (pode falhar)")
    asset_open.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    arm_vision = sub.add_parser(
        "arm-vision",
        help="Arma por proximidade no preço da API e executa trade por toque visual (suporte/resistência)",
    )
    arm_vision.add_argument("--symbol", type=str, default=None, help="Símbolo IQ (ex: USD/CAD)")
    arm_vision.add_argument("--target-price", type=float, default=None, help="Preço alvo (simulando painel)")
    arm_vision.add_argument("--from-levels", action="store_true", help="Usa api.triggers (derivados de api.levels)")
    arm_vision.add_argument("--iq-symbol", type=str, default=None, help="Filtra por iq_symbol (quando --from-levels)")
    arm_vision.add_argument("--price-tolerance", type=float, default=None, help="Tolerância (abs) no preço para armar (padrão: api.price.touch_tolerance)")
    arm_vision.add_argument("--poll-interval", type=float, default=None, help="Intervalo (s) de consulta do preço (padrão: api.price.poll_interval_seconds)")
    arm_vision.add_argument("--price-timeout", type=float, default=300.0, help="Tempo máx (s) esperando proximidade")
    arm_vision.add_argument("--asset-step-delay", type=float, default=None, help="Atraso (s) antes/depois de cada clique ao abrir ativo")
    arm_vision.add_argument("--asset-stage-delay", type=float, default=None, help="Atraso (s) entre etapas ao abrir ativo")
    arm_vision.add_argument("--touch-timeout", type=float, default=180.0, help="Tempo máx (s) aguardando toque visual")
    arm_vision.add_argument("--touch-log-interval", type=float, default=1.0, help="Intervalo (s) entre logs durante espera do toque")
    arm_vision.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    arm_vision.add_argument("--continuous", action="store_true", help="Após operar, continua monitorando e buscando novo armamento")
    arm_vision.add_argument("--max-trades", type=int, default=0, help="Quantidade máxima de operações (0=infinito)")
    arm_vision.add_argument("--debug", action="store_true", help="Log detalhado")
    arm_vision.add_argument("--debug-top", type=int, default=0, help="Quantidade de candidatos (delta) para imprimir quando --debug (0=todos)")
    arm_vision.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    hsv = sub.add_parser("hsv", help="Lê HSV/BGR na posição do mouse (na ROI)")
    hsv.add_argument("--watch", action="store_true")
    hsv.add_argument("--interval", type=float, default=0.3)
    hsv.add_argument("--full", action="store_true")

    detect = sub.add_parser("detect", help="Mostra detecções (preço/suporte/venda) sem clicar")
    detect.add_argument("--watch", action="store_true")
    detect.add_argument("--interval", type=float, default=0.2)

    touch_debug = sub.add_parser("touch-debug", help="Depura o toque visual na linha (sem clicar)")
    touch_debug.add_argument("--direction", type=str, choices=["call", "put"], required=True)
    touch_debug.add_argument("--timeout", type=float, default=60.0, help="Tempo máx (s) aguardando o toque")
    touch_debug.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs")
    touch_debug.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    touch_debug.add_argument("--show", action="store_true", help="Abre uma janela com overlay das detecções")
    touch_debug.add_argument("--save-dir", type=str, default=None, help="Pasta para salvar imagens anotadas (PNG)")
    touch_debug.add_argument("--save-interval", type=float, default=0.0, help="Intervalo (s) para salvar imagens (0=desliga)")
    touch_debug.add_argument("--save-on-touch", action="store_true", help="Salva uma imagem quando detectar toque")

    touch_debug_multi = sub.add_parser(
        "touch-debug-multi",
        help="Depura detecção usando uma ROI do gui.multi_assets (sem clicar)",
    )
    touch_debug_multi.add_argument("--idx", type=int, required=True, help="Índice do multi_assets (0..N-1)")
    touch_debug_multi.add_argument("--direction", type=str, choices=["call", "put"], required=True)
    touch_debug_multi.add_argument("--timeout", type=float, default=60.0, help="Tempo máx (s) aguardando o toque")
    touch_debug_multi.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs")
    touch_debug_multi.add_argument("--show", action="store_true", help="Abre uma janela com overlay das detecções")

    show_multi_rois = sub.add_parser(
        "show-multi-rois",
        help="Mostra um preview das ROIs do gui.multi_assets (sem clicar)",
    )
    show_multi_rois.add_argument("--cols", type=int, default=3, help="Quantidade de colunas no mosaico")
    show_multi_rois.add_argument("--thumb-width", type=int, default=520, help="Largura do thumbnail no mosaico")
    show_multi_rois.add_argument("--interval", type=float, default=0.4, help="Intervalo (s) de atualização")
    show_multi_rois.add_argument("--once", action="store_true", help="Mostra 1 frame e sai (sem loop)")

    finnhub_ws_test = sub.add_parser(
        "finnhub-ws-test",
        help="Testa Finnhub WebSocket e imprime ticks (sem clicar)",
    )
    finnhub_ws_test.add_argument("--symbols", type=str, required=True, help="Lista: AAPL,AMZN,BINANCE:BTCUSDT")
    finnhub_ws_test.add_argument("--timeout", type=float, default=30.0, help="Tempo máx (s) para rodar")

    alerts = sub.add_parser("alerts", help="Detecta alerta e mostra o ponto de clique")
    alerts.add_argument("--watch", action="store_true")
    alerts.add_argument("--interval", type=float, default=0.2)

    mt5 = sub.add_parser("mt5-monitor", help="Monitora sinais vindos do MetaTrader 5 via HTTP")
    mt5.add_argument("--port", type=int, default=8080, help="Porta para o servidor local")
    mt5.add_argument("--bridge-path", type=str, default=None, help="Caminho para a pasta Files do MT4/MT5")
    mt5.add_argument("--asset-step-delay", type=float, default=None)
    mt5.add_argument("--asset-stage-delay", type=float, default=None)
    mt5.add_argument("--touch-timeout", type=float, default=180.0)
    mt5.add_argument("--auto-adjust", action="store_true")
    mt5.add_argument("--dry-run", action="store_true")

    mt5_log = sub.add_parser(
        "mt5-log-publisher",
        help="Lê MQL5\\Logs em tempo real e publica sinais ICEBERG sem usar EA",
    )
    mt5_log.add_argument("--logs-dir", type=str, default=None, help="Pasta Logs do terminal MT5 ou pasta do terminal")
    mt5_log.add_argument("--target-url", type=str, default=None, help="Endpoint override para publicar sinais")
    mt5_log.add_argument("--source-filter", type=str, default="CEREBRO_IA_V23_ONLINE", help="Filtro da coluna Fonte no log")
    mt5_log.add_argument("--min-confidence", type=float, default=98.0, help="Confiança mínima (%) para publicar")
    mt5_log.add_argument("--poll-seconds", type=float, default=0.5, help="Intervalo de polling do arquivo de log")
    mt5_log.add_argument("--heartbeat-seconds", type=float, default=3.0, help="Intervalo do log de heartbeat do monitoramento")
    mt5_log.add_argument("--raw-log-mode", type=str, default="all", choices=["all", "iceberg"], help="Controla se loga todas as linhas novas ou apenas as de ICEBERG")
    mt5_log.add_argument("--from-start", action="store_true", help="Lê o log desde o início em vez de começar no final")
    mt5_log.add_argument("--dry-run", action="store_true", help="Só imprime o payload sem publicar")

    mt5_log_ui = sub.add_parser(
        "mt5-log-publisher-ui",
        help="Abre a interface visual do publicador de sinais ICEBERG via MQL5 Logs",
    )

    mend_card = sub.add_parser(
        "mend-card-monitor",
        help="Raspagem DOM do card #big-alert do Mend Indicador e publicacao no painel",
    )
    mend_card.add_argument("--cdp-url", type=str, default=None, help="URL do Chrome DevTools Protocol")
    mend_card.add_argument("--poll-interval", type=float, default=0.5)
    mend_card.add_argument("--dry-run", action="store_true")
    mend_card.add_argument("--test-once", action="store_true", help="Faz uma leitura DOM de teste e imprime o resultado")

    mend_card_ui = sub.add_parser(
        "mend-card-monitor-ui",
        help="Abre a interface visual do monitor do card Mend Indicador",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.config:
        try:
            os.environ["ROBO_CONFIG_PATH"] = str(Path(args.config).resolve())
        except Exception:
            os.environ["ROBO_CONFIG_PATH"] = str(args.config)

    configure_logging(args.log_level)
    config = load_config(args.config)

    if args.cmd == "paper":
        source = CsvCandleSource(
            csv_path=Path(args.csv),
            time_column=args.time_col,
            open_column=args.open_col,
            high_column=args.high_col,
            low_column=args.low_col,
            close_column=args.close_col,
            volume_column=args.volume_col or None,
        )
        candles = source.load()
        broker = PaperBroker(candles)
        strategy = create_strategy(config.strategy)
        engine = TradingEngine(broker=broker, strategy=strategy, config=config)
        stats = engine.run_paper(max_steps=args.steps)
        logger.info(
            "Final: trades=%d wins=%d losses=%d profit=%.2f",
            stats.trades,
            stats.wins,
            stats.losses,
            stats.profit,
        )
        return 0

    if args.cmd == "mt5-log-publisher":
        from .mt5_log_publisher import run_mt5_log_publisher

        return int(
            run_mt5_log_publisher(
                config,
                logs_dir=getattr(args, "logs_dir", None),
                target_url=getattr(args, "target_url", None),
                source_filter=str(getattr(args, "source_filter", "CEREBRO_IA_V23_ONLINE") or "CEREBRO_IA_V23_ONLINE"),
                min_confidence_percent=float(getattr(args, "min_confidence", 98.0) or 98.0),
                poll_seconds=float(getattr(args, "poll_seconds", 0.5) or 0.5),
                heartbeat_seconds=float(getattr(args, "heartbeat_seconds", 3.0) or 3.0),
                raw_log_mode=str(getattr(args, "raw_log_mode", "all") or "all"),
                start_from_end=not bool(getattr(args, "from_start", False)),
                dry_run=bool(getattr(args, "dry_run", False)),
            )
        )

    if args.cmd == "mt5-log-publisher-ui":
        from .mt5_log_publisher_ui import run_mt5_log_publisher_ui

        return int(run_mt5_log_publisher_ui(getattr(args, "config", None)))

    if args.cmd == "mend-card-monitor":
        from .mend_card_monitor import main as mend_card_main

        argv = ["mend-card-monitor", "--config", str(args.config)]
        if getattr(args, "cdp_url", None):
            argv.extend(["--cdp-url", str(args.cdp_url)])
        if getattr(args, "poll_interval", None) is not None:
            argv.extend(["--poll-interval", str(float(args.poll_interval))])
        if bool(getattr(args, "dry_run", False)):
            argv.append("--dry-run")
        if bool(getattr(args, "test_once", False)):
            argv.append("--test-once")
        return int(mend_card_main(argv[1:]))

    if args.cmd == "mend-card-monitor-ui":
        from .mend_card_monitor_ui import run_mend_card_monitor_ui

        return int(run_mend_card_monitor_ui(str(args.config)))

    if args.cmd == "mt5-monitor":
        import time
        import json
        from .mt5_server import Mt5SignalServer
        
        copy_trader_broker = str(getattr(getattr(config, "gui", None), "copy_trader_broker", "iq_option") or "iq_option").strip().lower()
        copy_trader_execution = str(
            getattr(getattr(config, "gui", None), "copy_trader_execution", "vision") or "vision"
        ).strip().lower()
        use_puma_flow = copy_trader_broker == "puma"
        use_iq_api_flow = (copy_trader_broker == "iq_option" and copy_trader_execution == "api")
        signal_analysis_source = str(
            getattr(getattr(config, "gui", None), "signal_analysis_source", "ea") or "ea"
        ).strip().lower()
        use_iq_chart_analysis = signal_analysis_source in {
            "iq_api_chart",
            "iq_api",
            "iq_chart",
            "chart",
            "corretora",
        }
        if use_iq_chart_analysis and copy_trader_broker != "iq_option":
            logger.warning(
                "CopyTrader: signal_analysis_source=iq_api_chart exige corretora IQ OPTION; "
                "mantendo broker atual=%s (análise de gráfico desativada).",
                copy_trader_broker,
            )
            use_iq_chart_analysis = False
        if copy_trader_broker == "quotex":
            bot = QuotexGuiBot(config=config, dry_run=bool(args.dry_run))
            broker_label = "QUOTEX"
        elif use_puma_flow:
            bot = PumaGuiBot(config=config, dry_run=bool(args.dry_run))
            broker_label = "PUMA"
        else:
            bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
            broker_label = "IQ OPTION (API)" if use_iq_api_flow else "IQ OPTION"
        logger.info(
            "CopyTrader: corretora=%s | execução=%s | análise=%s",
            broker_label,
            ("api" if use_iq_api_flow else "vision/cliques"),
            ("iq_api_chart" if use_iq_chart_analysis else "ea/mt"),
        )

        iq_api = None
        if use_iq_api_flow or use_iq_chart_analysis:
            from .iq_api_broker import iq_api_broker_from_config

            iq_api = iq_api_broker_from_config(config)
            try:
                iq_api.connect()
                bal = iq_api.get_balance()
                logger.info(
                    "CopyTrader IQ API: conectado conta=%s saldo=%s modo=%s",
                    iq_api.account_type,
                    ("%.2f" % bal) if bal is not None else "?",
                    iq_api.instrument_mode,
                )
            except Exception as e:
                logger.error("CopyTrader IQ API: falha ao conectar: %s", e)
                return

        # --- PASSO 0: Verificação de Licença Antes de Iniciar ---
        logger.info("CopyTrader: Validando licença do robô...")
        if not bot._check_license():
            logger.error("CopyTrader: >>> ACESSO NEGADO <<< Licença inválida ou expirada.")
            logger.error("O monitoramento não será iniciado. Verifique o Robot ID no painel.")
            return

        # --- NOVO: Carrega configuração remota (WebSocket/Preços) ---
        # Agora o robô busca ws_config e price_config centralizadamente
        remote_cfg = bot._fetch_remote_config()

        # 1. Tenta iniciar o servidor HTTP (como backup)
        server = Mt5SignalServer(port=int(args.port))
        
        # 2. Configura monitoramento por arquivo (Busca Automática ou Manual)
        def find_mt_dirs():
            manual = getattr(args, "bridge_path", None)
            if manual:
                p = Path(manual)
                if (p / "MQL5" / "Files").exists():
                    return [p / "MQL5" / "Files"]
                if (p / "MQL4" / "Files").exists():
                    return [p / "MQL4" / "Files"]
                return [p]

            base = Path(os.path.expanduser("~")) / "AppData" / "Roaming" / "MetaQuotes" / "Terminal"
            if not base.exists():
                return []
            
            # Encontra todas as pastas MQL4/Files e MQL5/Files e ordena pela data de modificação
            folders_mql4 = list(base.glob("*/MQL4/Files"))
            folders_mql5 = list(base.glob("*/MQL5/Files"))
            all_folders = sorted(folders_mql4 + folders_mql5, key=lambda x: x.stat().st_mtime, reverse=True)
            return all_folders

        # Variáveis globais de monitoramento
        all_dirs = []
        pusher_client = None
        trade_lock = threading.Lock()
        pause_trading = False
        last_batch_signal_ts: float | None = None
        last_batch_set_at: float = 0.0
        last_live_cfg = config
        pending_arm: dict[str, object] | None = None
        pending_panel_trades: list[dict[str, object]] = []
        pending_iq_api_trades: list[dict[str, object]] = []
        pending_overlap_signals: list[dict] = []
        last_prepared_symbol: str = ""
        last_puma_page_refresh_at: float = time.monotonic()
        max_overlap_queue = 20
        max_pending_iq_orders = 12

        def _clear_pending_signals():
            """Remove todos os arquivos de sinal pendentes para evitar trades atrasados."""
            for d in all_dirs:
                if not d.exists(): continue
                for sig_file in d.iterdir():
                    if sig_file.is_dir(): continue
                    fname = sig_file.name.lower()
                    if ".signal" in fname or "signal" in fname:
                        try:
                            sig_file.unlink()
                            logger.info("Sinal descartado (Trade em andamento ou finalizado): %s", sig_file.name)
                        except Exception:
                            pass

        def _maybe_refresh_puma_page() -> None:
            nonlocal last_puma_page_refresh_at, pending_arm
            if not use_puma_flow or bool(args.dry_run):
                return
            now_mono = time.monotonic()
            if (now_mono - float(last_puma_page_refresh_at)) < 1800.0:
                return
            if trade_lock.locked():
                return
            if pending_arm is not None:
                return
            try:
                bot._activate_broker_window()
                time.sleep(0.08)
                send_f5()
                last_puma_page_refresh_at = now_mono
                logger.info("PUMA: Atualizacao automatica da pagina executada (F5 apos 30 min ocioso).")
            except Exception as e:
                logger.warning("PUMA: Falha ao atualizar a pagina com F5: %s", e)

        asset_step_delay = getattr(args, "asset_step_delay", None)
        asset_stage_delay = getattr(args, "asset_stage_delay", None)
        puma_result_history_delay_seconds = float(
            getattr(bot._gui, "puma_result_history_delay_seconds", 5.0) or 5.0
        )
        puma_result_history_delay_seconds = max(0.0, min(60.0, puma_result_history_delay_seconds))
        puma_timer_read_delay_seconds = float(
            getattr(bot._gui, "puma_timer_read_delay_seconds", 30.0) or 30.0
        )
        puma_timer_read_delay_seconds = max(0.0, min(120.0, puma_timer_read_delay_seconds))
        puma_history_poll_interval_seconds = float(
            getattr(bot._gui, "puma_history_poll_interval_seconds", 1.0) or 1.0
        )
        puma_history_poll_interval_seconds = max(0.3, min(10.0, puma_history_poll_interval_seconds))
        panel_result_first_retry_delay_seconds = 10.0
        manual_single_active_result_buffer_seconds = 30.0

        def _try_result_from_history(trade_id: str, symbol: str, prefix: str) -> str | None:
            try:
                g = bot._gui
                hist_roi = getattr(g, "trading_history_roi", None)
                if g.trading_history_click is None or hist_roi is None:
                    return None
                # Evita gravar debug a cada tentativa (atrasa a leitura).
                debug_tag = None
                if bool(getattr(g, "enable_log", False)) or bool(getattr(bot, "_dry_run", False)):
                    debug_tag = f"{trade_id}_{prefix}_hist_t{int(time.time())}"
                hist = bot._detect_last_trade_from_history_roi(g, debug_tag=debug_tag)
                if not isinstance(hist, dict):
                    return None
                rr = str(hist.get("result") or "").strip().lower()
                txt = str(hist.get("text") or "").upper()
                sym_norm = re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())
                sym_ok = (not sym_norm) or (sym_norm in txt)
                if rr in ("win", "loss") and (sym_ok or use_puma_flow):
                    if use_puma_flow:
                        logger.info(
                            "%s: Resultado via histórico PUMA (%s). method=%s sym_ok=%s",
                            prefix,
                            rr.upper(),
                            str(hist.get("method") or "-"),
                            bool(sym_ok),
                        )
                    else:
                        logger.info("%s: Resultado via histórico (%s).", prefix, rr.upper())
                    return rr
                logger.warning("%s: Histórico não confirmou resultado (result=%s sym_ok=%s).", prefix, rr, bool(sym_ok))
            except Exception:
                pass
            return None

        def _extract_signal_context(signal_data: dict, signal_envelope: dict) -> dict:
            signal_key = str(
                signal_data.get("signal_key")
                or signal_envelope.get("signal_key")
                or ""
            ).strip()
            signal_ts_raw = signal_data.get("timestamp")
            if signal_ts_raw is None:
                signal_ts_raw = signal_data.get("signal_ts")
            if signal_ts_raw is None:
                signal_ts_raw = signal_envelope.get("timestamp")
            if signal_ts_raw is None:
                signal_ts_raw = signal_envelope.get("signal_ts")
            signal_ts = _compact_numeric_value(signal_ts_raw)
            fonte = str(
                signal_data.get("fonte")
                or signal_envelope.get("fonte")
                or signal_data.get("source_name")
                or signal_envelope.get("source_name")
                or ""
            ).strip()
            source = str(
                signal_data.get("source")
                or signal_envelope.get("source")
                or ""
            ).strip()
            return {
                "signal_key": signal_key,
                "signal_ts": signal_ts,
                "fonte": fonte,
                "source": source,
            }

        def _record_iq_chart_real_result(
            signal_ctx: dict | None,
            symbol: str,
            result: str,
            *,
            is_gale: bool = False,
        ) -> None:
            """Atualiza placar real da janela IQ Chart quando o sinal veio do analisador."""
            try:
                ctx = signal_ctx or {}
                src = str(ctx.get("source") or "").strip().lower()
                fonte = str(ctx.get("fonte") or "").strip().lower()
                if src not in {"iq_api_chart", "iq_chart"} and fonte not in {"bollinger", "iq_api_chart"}:
                    return
                from .iq_chart_status import record_real_result

                record_real_result(str(symbol or ""), str(result or ""), is_gale=bool(is_gale))
            except Exception:
                pass

        def _panel_payload_with_signal(payload: dict, signal_ctx: dict) -> dict:
            obj = dict(payload or {})
            signal_key = str(signal_ctx.get("signal_key") or "").strip()
            signal_ts = _compact_numeric_value(signal_ctx.get("signal_ts"))
            fonte = str(signal_ctx.get("fonte") or "").strip()
            if signal_key:
                obj["signal_key"] = signal_key
            if signal_ts is not None:
                obj["signal_ts"] = signal_ts
            if fonte and "fonte" not in obj:
                obj["fonte"] = fonte
            return obj

        def _emit_panel_trade_event(event_type: str, payload: dict, signal_ctx: dict, prefix: str) -> None:
            obj = _panel_payload_with_signal(payload, signal_ctx)
            signal_key = str(obj.get("signal_key") or "").strip()
            if signal_key:
                logger.info(
                    "%s: signal_key enviado ao painel event=%s trade_id=%s signal_key=%s",
                    prefix,
                    str(event_type),
                    str(obj.get("trade_id") or "").strip() or "-",
                    signal_key,
                )
            bot._panel_emit(event_type, obj)

        def _emit_panel_status_event(
            stage: str,
            message: str,
            signal_ctx: dict | None,
            prefix: str,
            **payload: object,
        ) -> None:
            obj = dict(payload or {})
            obj["stage"] = str(stage or "").strip()
            obj["message"] = str(message or "").strip()
            _emit_panel_trade_event("robot_status", obj, (signal_ctx or {}), prefix)

        def _result_source_label(result_source: str) -> str:
            src = str(result_source or "").strip().lower()
            if not src:
                return "corretora"
            if src.startswith("broker_balloon"):
                return "balão da corretora"
            if src.startswith("broker_history"):
                return "histórico da corretora"
            if src.startswith("panel"):
                return "painel/MetaTrader"
            if src == "manual_prompt":
                return "confirmação manual"
            return src

        def _strategy_next_hand_message(next_desc: str, next_stake: float | None = None) -> str:
            desc = str(next_desc or "").strip()
            desc_norm = desc.lower()
            if "soros" in desc_norm:
                msg = "Estratégia atualizada. Próxima entrada em Soros."
            elif "valor base" in desc_norm or "mao base" in desc_norm or "mão base" in desc_norm or "original" in desc_norm:
                msg = "Estratégia atualizada. Próxima entrada em mão normal."
            elif "recupera" in desc_norm:
                msg = "Estratégia atualizada. Próxima entrada em recuperação."
            elif desc:
                msg = f"Estratégia atualizada. {desc}"
            else:
                msg = "Estratégia atualizada."
            try:
                if next_stake is not None and float(next_stake) > 0:
                    msg += f" Próximo valor: $ {float(next_stake):.2f}."
            except Exception:
                pass
            return msg

        def _open_asset_cancel_message(symbol: str) -> tuple[str, str]:
            status = dict(getattr(bot, "_last_open_asset_status", {}) or {})
            sym = str(status.get("symbol_typed") or symbol or "").strip().upper()
            result = str(status.get("result") or "").strip().lower()
            reason = str(status.get("reason") or "").strip().lower()
            if result == "closed":
                return ("asset_cancelled", f"Trade cancelado: {sym} está fechado na corretora.")
            if result == "not_listed":
                return ("asset_cancelled", f"Trade cancelado: {sym} não foi encontrado na lista de ativos da corretora.")
            if result == "blocked_otc":
                return ("asset_cancelled", f"Trade cancelado: {sym} é OTC e está bloqueado.")
            if result == "payout_unreadable":
                return ("asset_cancelled", f"Trade cancelado: não foi possível ler o payout do primeiro resultado para {sym}.")
            if result == "payout_below_min":
                payout = status.get("payout")
                payout_min = status.get("payout_min")
                try:
                    return (
                        "asset_cancelled",
                        f"Trade cancelado: payout {float(payout):.2f}% abaixo do mínimo {float(payout_min):.2f}% para {sym}.",
                    )
                except Exception:
                    return ("asset_cancelled", f"Trade cancelado: payout abaixo do mínimo configurado para {sym}.")
            if result == "confirm_failed":
                return ("asset_cancelled", f"Trade cancelado: {sym} não pôde ser confirmado na tela.")
            if reason.startswith("expiry_option_unavailable"):
                return ("asset_cancelled", f"Trade cancelado: expiração indisponível para {sym}.")
            return ("asset_cancelled", f"Trade cancelado: não foi possível abrir {sym}.")

        def _send_whatsapp_message_if_configured(message: str, *, tag: str = "aviso") -> None:
            try:
                from .config import load_config
                from .mt5_log_publisher import _parse_whatsapp_targets, _send_whatsapp_via_zapi
            except Exception:
                return

            try:
                text = str(message or "").strip()
                if not text:
                    return
                cfg_local = load_config(args.config)
                gui_local = getattr(cfg_local, "gui", None)
                if gui_local is None:
                    return
                targets = _parse_whatsapp_targets(str(getattr(gui_local, "soros_gale_whatsapp_numbers_csv", "") or ""))
                if not targets:
                    return
                _send_whatsapp_via_zapi(
                    base_url=str(getattr(gui_local, "soros_gale_zapi_base_url", "") or ""),
                    verify_ssl=bool(getattr(gui_local, "soros_gale_zapi_verify_ssl", False)),
                    instance_id=str(getattr(gui_local, "soros_gale_zapi_instance_id", "") or ""),
                    instance_token=str(getattr(gui_local, "soros_gale_zapi_instance_token", "") or ""),
                    client_token=str(getattr(gui_local, "soros_gale_zapi_client_token", "") or ""),
                    target_numbers=targets,
                    message=text,
                    timeout_seconds=8.0,
                )
                logger.info("WhatsApp (%s): enviado para %d destinatario(s).", tag, len(targets))
            except Exception as exc:
                logger.warning("WhatsApp (%s): falha ao enviar aviso: %s", tag, exc)

        def _send_whatsapp_cancel_message_if_configured(message: str) -> None:
            _send_whatsapp_message_if_configured(message, tag="cancelamento")

        def _expiry_cancel_message(symbol: str, reason: str) -> str:
            sym = str(symbol or "").strip().upper()
            raw = str(reason or "").strip()
            code = raw.split(":", 1)[1].strip().lower() if ":" in raw else raw.lower()
            if code == "m1":
                return f"Trade cancelado: o tempo M1 não foi encontrado nos ROIs configurados para {sym}."
            if code.isdigit():
                try:
                    seconds = int(code)
                    mins = max(1, int(round(float(seconds) / 60.0)))
                    return f"Trade cancelado: a expiração de {mins} minuto(s) não foi encontrada nos ROIs configurados para {sym}."
                except Exception:
                    pass
            return f"Trade cancelado: a expiração desejada não foi encontrada nos ROIs configurados para {sym}."

        def _dismiss_notification_cards(prefix: str) -> None:
            closer = getattr(bot, "dismiss_notification_cards", None)
            if not callable(closer):
                return
            try:
                closed = bool(closer(clicks=5))
            except Exception as e:
                logger.warning("%s: falha ao fechar cards de notificação: %s", prefix, e)
                return
            if closed:
                logger.info("%s: limpeza de cards de notificação concluída.", prefix)

        def _try_result_from_panel(
            trade_id: str,
            symbol: str,
            direction: str,
            signal_ctx: dict,
            prefix: str,
            fallback_not_before_monotonic: float = 0.0,
        ) -> tuple[str | None, dict | None]:
            panel_cfg = bot._panel_cfg()
            if panel_cfg is None:
                logger.warning("%s: fallback no painel indisponível (painel desativado).", prefix)
                return None, None

            trade_id_txt = str(trade_id or "").strip()
            signal_key = str(signal_ctx.get("signal_key") or "").strip()
            if not signal_key and not trade_id_txt:
                logger.warning("%s: fallback no painel ignorado: trade_id e signal_key ausentes.", prefix)
                return None, None
            if not signal_key:
                logger.warning(
                    "%s: signal_key ausente; consultando fallback no painel apenas com trade_id=%s.",
                    prefix,
                    trade_id_txt or "-",
                )

            delay_seconds = max(
                0.0,
                float(getattr(panel_cfg, "result_fallback_delay_seconds", 12.0) or 12.0),
            )
            poll_seconds = max(
                1.0,
                float(getattr(panel_cfg, "result_fallback_poll_interval_seconds", 5.0) or 5.0),
            )
            max_attempts = max(
                1,
                int(getattr(panel_cfg, "result_fallback_max_attempts", 4) or 4),
            )
            not_before = max(0.0, float(fallback_not_before_monotonic))
            now_mono = float(time.monotonic())
            if now_mono < not_before:
                wait_s = not_before - now_mono
                logger.info(
                    "%s: aguardando %.1fs antes da consulta de fallback ao painel trade_id=%s signal_key=%s",
                    prefix,
                    float(wait_s),
                    trade_id,
                    signal_key,
                )
                time.sleep(float(wait_s))
            elif delay_seconds > 0.0 and fallback_not_before_monotonic <= 0.0:
                logger.info(
                    "%s: aguardando %.1fs antes da consulta de fallback ao painel trade_id=%s signal_key=%s",
                    prefix,
                    float(delay_seconds),
                    trade_id,
                    signal_key,
                )
                time.sleep(float(delay_seconds))

            signal_ts = _compact_numeric_value(signal_ctx.get("signal_ts"))
            for attempt_idx in range(1, int(max_attempts) + 1):
                logger.warning(
                    "%s: falha na leitura da corretora. Consultando painel (%d/%d) trade_id=%s signal_key=%s symbol=%s direction=%s",
                    prefix,
                    int(attempt_idx),
                    int(max_attempts),
                    trade_id_txt or "-",
                    signal_key or "-",
                    str(symbol or "").strip().upper(),
                    str(direction or "").strip().lower(),
                )
                try:
                    obj = bot._panel_fetch_signal_result(trade_id_txt, signal_key, signal_ts=signal_ts)
                except Exception as e:
                    logger.warning("%s: erro ao consultar fallback no painel: %s", prefix, e)
                    obj = None
                if isinstance(obj, dict):
                    found = bool(obj.get("found"))
                    trade_found = bool(obj.get("trade_found"))
                    effective_result = _normalize_result_value(obj.get("effective_result"))
                    result_source = str(obj.get("effective_result_source") or "").strip().lower()
                    if found and effective_result:
                        logger.info(
                            "%s: resultado via painel=%s source=%s trade_found=%s signal_key=%s",
                            prefix,
                            effective_result.upper(),
                            result_source or "-",
                            bool(trade_found),
                            signal_key,
                        )
                        return effective_result, obj
                    logger.info(
                        "%s: painel ainda sem effective_result utilizável found=%s trade_found=%s signal_key=%s",
                        prefix,
                        bool(found),
                        bool(trade_found),
                        signal_key,
                    )
                else:
                    logger.warning("%s: painel não retornou resposta válida na tentativa %d/%d.", prefix, int(attempt_idx), int(max_attempts))
                if attempt_idx < int(max_attempts):
                    time.sleep(float(poll_seconds))
            return None, None

        def _fetch_result_from_panel_once(
            trade_id: str,
            symbol: str,
            direction: str,
            signal_ctx: dict,
            prefix: str,
        ) -> tuple[str | None, dict | None]:
            panel_cfg = bot._panel_cfg()
            if panel_cfg is None:
                return None, None
            trade_id_txt = str(trade_id or "").strip()
            signal_key = str(signal_ctx.get("signal_key") or "").strip()
            if not trade_id_txt and not signal_key:
                return None, None
            signal_ts = _compact_numeric_value(signal_ctx.get("signal_ts"))
            try:
                obj = bot._panel_fetch_signal_result(trade_id_txt, signal_key, signal_ts=signal_ts)
            except Exception as e:
                logger.warning("%s: erro ao consultar resultado pendente no painel: %s", prefix, e)
                return None, None
            if not isinstance(obj, dict):
                return None, None
            found = bool(obj.get("found"))
            trade_found = bool(obj.get("trade_found"))
            effective_result = _normalize_result_value(obj.get("effective_result"))
            result_source = str(obj.get("effective_result_source") or "").strip().lower()
            if found and effective_result:
                logger.info(
                    "%s: resultado pendente via painel=%s source=%s trade_found=%s signal_key=%s",
                    prefix,
                    effective_result.upper(),
                    result_source or "-",
                    bool(trade_found),
                    signal_key or "-",
                )
                return effective_result, obj
            logger.info(
                "%s: painel ainda sem resultado pendente trade_found=%s signal_key=%s",
                prefix,
                bool(trade_found),
                signal_key or "-",
            )
            return None, obj

        def _try_result_from_panel_first(
            trade_id: str,
            symbol: str,
            direction: str,
            signal_ctx: dict,
            prefix: str,
        ) -> tuple[str | None, dict | None]:
            if not bool(getattr(bot._gui, "prefer_panel_result_first", False)):
                return None, None
            signal_key = str(signal_ctx.get("signal_key") or "").strip()
            logger.info(
                "%s: prioridade de resultado via painel ON. Consultando primeiro pelo signal_key=%s trade_id=%s",
                prefix,
                signal_key or "-",
                str(trade_id or "").strip() or "-",
            )
            return _fetch_result_from_panel_once(trade_id, symbol, direction, signal_ctx, prefix)

        def _schedule_panel_first_retry(prefix: str, panel_obj: dict | None) -> tuple[float, bool]:
            if not bool(getattr(bot._gui, "prefer_panel_result_first", False)):
                return 0.0, True
            if not isinstance(panel_obj, dict):
                return 0.0, True
            trade_found = bool(panel_obj.get("trade_found"))
            logger.info(
                "%s: painel ainda pendente; aguardando %ss para tentar novamente antes da leitura local. trade_found=%s",
                prefix,
                int(panel_result_first_retry_delay_seconds),
                bool(trade_found),
            )
            return float(time.monotonic()) + float(panel_result_first_retry_delay_seconds), False

        def _finalize_pending_panel_trade(tr: dict[str, object], result: str, result_source: str, panel_result_obj: dict | None) -> None:
            symbol = str(tr.get("symbol") or "").strip()
            direction = str(tr.get("direction") or "").strip().lower()
            trade_id = str(tr.get("trade_id") or "").strip()
            signal_ctx = dict(tr.get("signal_ctx") or {})
            stake_used = tr.get("stake_used")
            payout_rate = tr.get("payout_rate")
            overlap_prefix = str(tr.get("prefix") or "MT5 Sobreposicao").strip() or "MT5 Sobreposicao"

            _beep_result(result)

            stake_used_num = None
            try:
                if stake_used is not None:
                    stake_used_num = float(stake_used)
            except Exception:
                stake_used_num = None

            if result in ("win", "loss"):
                try:
                    bot._update_strategy_after_result(
                        result,
                        stake_used=stake_used_num,
                        is_gale=bool(tr.get("is_gale")),
                    )
                except Exception:
                    logger.exception("%s: falha ao atualizar estrategia apos resultado pendente.", overlap_prefix)
            else:
                logger.info("%s: resultado %s nao altera a estrategia.", overlap_prefix, str(result).upper())

            from .config import load_config

            updated_cfg = load_config(args.config)
            st = updated_cfg.strategy_state

            used = float(stake_used_num) if stake_used_num is not None else float(getattr(st, "current_stake", 0.0) or 0.0)
            try:
                pr = float(payout_rate) if payout_rate is not None else float(updated_cfg.payout or 0.85)
            except Exception:
                pr = float(updated_cfg.payout or 0.85)
            if result == "win":
                profit_val = float(used) * float(pr)
            elif result == "loss":
                profit_val = -float(used)
            else:
                profit_val = 0.0

            result_msg = (
                f"Resultado confirmado na {_result_source_label(result_source)}: "
                f"{str(result).upper()} em {symbol.upper()}."
            )

            if not str(result_source or "").startswith("panel"):
                _emit_panel_status_event(
                    "trade_result",
                    result_msg,
                    signal_ctx,
                    overlap_prefix,
                    trade_id=trade_id,
                    iq_symbol=symbol,
                    direction=direction,
                    result=result,
                    result_source=result_source or "broker",
                    is_gale=False,
                )
                _emit_panel_trade_event(
                    "trade_result",
                    {
                        "trade_id": trade_id,
                        "iq_symbol": symbol,
                        "direction": direction,
                        "result": result,
                        "is_gale": False,
                        "status": "fechado / " + str(result).lower(),
                        "lucro": profit_val,
                        "profit_estimate": profit_val,
                        "session_profit": st.session_profit,
                        "stop_win": st.stop_win_target,
                        "stop_loss": st.stop_loss_target,
                        "stage": "trade_result",
                        "message": result_msg,
                        "result_source": result_source or "broker",
                    },
                    signal_ctx,
                    overlap_prefix,
                )
            else:
                logger.info("%s: resultado vindo do painel sera usado internamente; nao sera reenviado ao painel.", overlap_prefix)
                _emit_panel_status_event(
                    "trade_result_fallback",
                    f"Resultado confirmado via painel/MetaTrader: {str(result).upper()} em {symbol.upper()}.",
                    signal_ctx,
                    overlap_prefix,
                    trade_id=trade_id,
                    iq_symbol=symbol,
                    direction=direction,
                    result=result,
                    result_source=result_source or "panel",
                    is_gale=False,
                )

            _emit_panel_status_event(
                "strategy_updated",
                _strategy_next_hand_message(
                    str(getattr(st, "next_step_description", "") or ""),
                    float(getattr(st, "current_stake", 0.0) or 0.0),
                ),
                signal_ctx,
                overlap_prefix,
                trade_id=trade_id,
                iq_symbol=symbol,
                direction=direction,
                result=result,
                next_step_description=str(getattr(st, "next_step_description", "") or ""),
                next_stake=float(getattr(st, "current_stake", 0.0) or 0.0),
                is_gale=False,
            )
            _dismiss_notification_cards(overlap_prefix)

            try:
                gale1_ok = bool(getattr(st, "gale1_enabled", True))
            except Exception:
                gale1_ok = True
            if result == "loss" and gale1_ok:
                logger.warning(
                    "%s: LOSS confirmado com sobreposicao ativa. Gale 1 automatico nao sera executado neste modo.",
                    overlap_prefix,
                )

        def _finalize_pending_iq_api_trade(tr: dict[str, object], finished) -> None:
            """Fecha placar/estratégia de uma ordem IQ API assíncrona (modo sobreposição)."""
            symbol = str(tr.get("symbol") or "").strip()
            direction = str(tr.get("direction") or "").strip().lower()
            trade_id = str(tr.get("trade_id") or "").strip()
            signal_ctx = dict(tr.get("signal_ctx") or {})
            stake_used = tr.get("stake_used")
            payout_rate = tr.get("payout_rate")
            prefix = "IQ API Sobreposicao"

            if finished.win is True:
                result = "win"
            elif finished.win is False:
                result = "loss"
            else:
                result = "unknown"

            if result not in ("win", "loss"):
                logger.warning(
                    "%s: resultado indefinido order_id=%s err=%s",
                    prefix,
                    getattr(finished, "order_id", None),
                    getattr(finished, "error", ""),
                )
                try:
                    bot._reset_strategy_after_unknown()
                except Exception:
                    pass
                return

            _beep_result(result)
            used = float(stake_used) if stake_used is not None else float(getattr(finished, "amount", 0.0) or 0.0)
            try:
                bot._update_strategy_after_result(result, stake_used=used, is_gale=False)
            except Exception:
                logger.exception("%s: falha ao atualizar estrategia.", prefix)
            _record_iq_chart_real_result(signal_ctx, symbol, result, is_gale=False)

            from .config import load_config

            updated_cfg = load_config(args.config)
            st = updated_cfg.strategy_state
            if getattr(finished, "profit", None) is not None:
                profit_val = float(finished.profit)
            else:
                pr = float(payout_rate) if payout_rate is not None else float(updated_cfg.payout or 0.85)
                profit_val = (float(used) * float(pr)) if result == "win" else -float(used)

            result_msg = (
                f"Resultado IQ API (sobreposição): {result.upper()} em {symbol.upper()} "
                f"({getattr(finished, 'active', '')}/{getattr(finished, 'mode', '')})."
            )
            try:
                emoji = "✅" if result == "win" else "❌"
                _send_whatsapp_message_if_configured(
                    f"{emoji} RESULTADO IQ: {result.upper()}\n"
                    f"Ativo: {symbol.upper()} {direction.upper()}\n"
                    f"Lucro: {profit_val:+.2f}\n"
                    f"Modo: {getattr(finished, 'mode', '')} (sobreposição)",
                    tag="resultado",
                )
            except Exception:
                pass
            _emit_panel_status_event(
                "trade_result",
                result_msg,
                signal_ctx,
                prefix,
                trade_id=trade_id,
                iq_symbol=symbol,
                direction=direction,
                result=result,
                result_source="iq_api",
                is_gale=False,
            )
            _emit_panel_trade_event(
                "trade_result",
                {
                    "trade_id": trade_id,
                    "iq_symbol": symbol,
                    "direction": direction,
                    "result": result,
                    "is_gale": False,
                    "status": "fechado / " + result.lower(),
                    "lucro": profit_val,
                    "profit_estimate": profit_val,
                    "session_profit": st.session_profit,
                    "stop_win": st.stop_win_target,
                    "stop_loss": st.stop_loss_target,
                    "stage": "trade_result",
                    "message": result_msg,
                    "result_source": "iq_api",
                },
                signal_ctx,
                prefix,
            )
            logger.info(
                "%s: %s %s order_id=%s profit=%.2f",
                prefix,
                result.upper(),
                symbol.upper(),
                getattr(finished, "order_id", None),
                profit_val,
            )
            if result == "loss":
                logger.warning(
                    "%s: LOSS com sobreposição — Gale 1 automático não será executado neste modo.",
                    prefix,
                )

        def _process_pending_iq_api_trades() -> None:
            if not pending_iq_api_trades or iq_api is None:
                return
            now_mono = float(time.monotonic())
            done: list[int] = []
            for idx, tr in enumerate(list(pending_iq_api_trades)):
                ready_at = float(tr.get("ready_at_monotonic") or 0.0)
                next_poll = float(tr.get("next_poll_at_monotonic") or 0.0)
                deadline = float(tr.get("deadline_monotonic") or 0.0)
                if now_mono < ready_at or now_mono < next_poll:
                    continue
                tr["next_poll_at_monotonic"] = now_mono + 2.0
                order = tr.get("order")
                if order is None:
                    done.append(idx)
                    continue
                try:
                    finished = iq_api.poll_result_once(order)
                except Exception as e:
                    logger.debug("IQ API Sobreposicao: poll falhou: %s", e)
                    finished = None
                if finished is not None and finished.win is not None:
                    _finalize_pending_iq_api_trade(tr, finished)
                    done.append(idx)
                    continue
                if deadline > 0 and now_mono >= deadline:
                    if order is not None:
                        order.error = "result_timeout"
                        order.win = None
                    _finalize_pending_iq_api_trade(tr, order)
                    done.append(idx)
            if done:
                pending_iq_api_trades[:] = [
                    tr for i, tr in enumerate(pending_iq_api_trades) if i not in set(done)
                ]

        def _drain_overlap_signal_queue() -> None:
            """Processa sinais enfileirados com sobreposição (IQ API), um por vez."""
            while pending_overlap_signals and not trade_lock.locked():
                nxt = pending_overlap_signals.pop(0)
                try:
                    logger.info(
                        "IQ API Sobreposicao: processando sinal da fila (%d restantes)…",
                        len(pending_overlap_signals),
                    )
                    process_signal(nxt)
                except Exception as e:
                    logger.error("IQ API Sobreposicao: falha ao processar fila: %s", e)
                    break

        def _process_pending_panel_trades() -> None:
            if not pending_panel_trades:
                return
            panel_cfg = bot._panel_cfg()
            if panel_cfg is None:
                return
            poll_seconds = max(
                1.0,
                float(getattr(panel_cfg, "result_fallback_poll_interval_seconds", 5.0) or 5.0),
            )
            now_mono = float(time.monotonic())
            done_ids: list[str] = []
            for tr in pending_panel_trades:
                trade_id = str(tr.get("trade_id") or "").strip()
                symbol = str(tr.get("symbol") or "").strip().upper()
                if not trade_id:
                    done_ids.append(trade_id)
                    continue
                ready_at = float(tr.get("ready_at_monotonic") or 0.0)
                next_poll_at = float(tr.get("next_poll_at_monotonic") or 0.0)
                if now_mono < ready_at or now_mono < next_poll_at:
                    continue
                tr["next_poll_at_monotonic"] = now_mono + float(poll_seconds)
                result, obj = _fetch_result_from_panel_once(
                    trade_id,
                    str(tr.get("symbol") or ""),
                    str(tr.get("direction") or ""),
                    dict(tr.get("signal_ctx") or {}),
                    str(tr.get("prefix") or "MT5 Sobreposicao"),
                )
                if result in ("win", "loss", "draw"):
                    result_source = "panel"
                    if isinstance(obj, dict):
                        panel_source = str(obj.get("effective_result_source") or "").strip().lower()
                        if panel_source:
                            result_source = "panel_" + panel_source
                    _finalize_pending_panel_trade(tr, result, result_source, obj)
                    done_ids.append(trade_id)
                    logger.info("MT5 Sobreposicao: trade pendente finalizado trade_id=%s symbol=%s.", trade_id, symbol)
            if done_ids:
                pending_panel_trades[:] = [
                    tr for tr in pending_panel_trades if str(tr.get("trade_id") or "").strip() not in set(done_ids)
                ]

        def _process_background_trade_work() -> None:
            try:
                _process_pending_panel_trades()
            except Exception:
                pass
            try:
                _process_pending_iq_api_trades()
            except Exception:
                pass
            try:
                _drain_overlap_signal_queue()
            except Exception:
                pass

        def process_signal(data: dict):
            nonlocal pause_trading, last_live_cfg, pending_arm, last_prepared_symbol
            nonlocal last_batch_signal_ts, last_batch_set_at

            try:
                from .gui_bot import emergency_stop_requested

                if emergency_stop_requested():
                    logger.warning("MT5 sinal IGNORADO: robô em parada de emergência / meta do dia.")
                    _clear_pending_signals()
                    return
            except Exception:
                pass

            if pause_trading:
                logger.warning("MT5 sinal IGNORADO: robô pausado (trade sem resultado confirmado).")
                _clear_pending_signals()
                return

            lock_acquired = False
            try:
                live_cfg_for_lock = load_config(args.config)
                if live_cfg_for_lock is not None:
                    last_live_cfg = live_cfg_for_lock
            except Exception:
                live_cfg_for_lock = None
            cfg_for_lock = live_cfg_for_lock or last_live_cfg or config
            allow_overlap_trades = not bool(
                getattr(getattr(cfg_for_lock, "gui", None), "prevent_overlapping_trades", True)
            )
            if copy_trader_broker == "quotex":
                if allow_overlap_trades:
                    logger.info(
                        "QUOTEX: sobreposicao desativada a forca neste fluxo; sinais recebidos durante operacao serao descartados."
                    )
                allow_overlap_trades = False

            # Sem sobreposição: se já estiver em operação, descarta.
            # Com sobreposição + IQ API: enfileira para executar em seguida (várias ordens).
            if not trade_lock.acquire(blocking=False):
                if allow_overlap_trades and use_iq_api_flow:
                    if len(pending_overlap_signals) >= int(max_overlap_queue):
                        logger.warning(
                            "MT5 sinal IGNORADO: fila de sobreposição cheia (%d).",
                            int(max_overlap_queue),
                        )
                        return
                    try:
                        pending_overlap_signals.append(dict(data) if isinstance(data, dict) else {"raw": data})
                    except Exception:
                        pending_overlap_signals.append({"raw": data})
                    logger.info(
                        "IQ API Sobreposicao: sinal enfileirado (fila=%d). Será executado após a ordem atual.",
                        len(pending_overlap_signals),
                    )
                    return
                logger.warning(
                    "MT5 sinal IGNORADO: robô já em operação — sinal descartado (sem fila)."
                )
                _clear_pending_signals()
                return
            lock_acquired = True

            try:
                orig_gui = bot._gui
                gui_overridden = False
                signal_envelope = data if isinstance(data, dict) else {}
                # Se o sinal vier do WebSocket (Nuvem), os dados podem estar dentro de 'signal'
                if "signal" in data and isinstance(data["signal"], dict):
                    source_info = data.get("source", "cloud/websocket")
                    data = data["signal"]
                    data["source"] = source_info

                symbol = str(data.get("symbol", "")).strip()
                direction = str(data.get("direction", "")).strip().lower()
                action = str(data.get("action", "execute")).strip().lower()
                sig_ts_raw = data.get("timestamp")
                if sig_ts_raw is None:
                    sig_ts_raw = data.get("ts")
                sig_ts: float | None = None
                try:
                    if sig_ts_raw is not None and str(sig_ts_raw).strip():
                        sig_ts = float(str(sig_ts_raw).strip())
                except Exception:
                    sig_ts = None
                
                # Normalização de direção (call/put/buy/sell/up/down)
                if direction in ("buy", "up"): direction = "call"
                if direction in ("sell", "down"): direction = "put"
                signal_ctx = _extract_signal_context(data, signal_envelope)
                
                if action == "ping":
                    # Verifica se o robô deve ignorar pings
                    if getattr(config.gui, "ignore_pings", False):
                        return
                    logger.info("MT5 sinal: PING recebido (via %s) - %s", data.get("source", "rede"), symbol)
                    return

                if not symbol or direction not in ("call", "put"):
                    logger.warning("MT5 sinal: Dados inválidos ou direção não suportada: %s", data)
                    return

                if action in ("cancel", "arm_cancel"):
                    cancel_reason = str(data.get("cancel_reason") or "smart_entry_timeout").strip()
                    pending_symbol = ""
                    pending_trade_id = ""
                    pending_direction = direction
                    if pending_arm is not None:
                        pending_symbol = str(pending_arm.get("symbol") or symbol or "").strip().upper()
                        pending_trade_id = str(pending_arm.get("trade_id") or "").strip()
                        pending_direction = str(pending_arm.get("direction") or direction).strip().lower()
                    else:
                        pending_symbol = str(symbol or "").strip().upper()
                    try:
                        candle_open = float(data.get("candle_open") or 0.0)
                    except Exception:
                        candle_open = 0.0
                    try:
                        target_price = float(data.get("target_price") or 0.0)
                    except Exception:
                        target_price = 0.0
                    try:
                        last_price = float(data.get("trigger_price") or data.get("last_price") or 0.0)
                    except Exception:
                        last_price = 0.0
                    open_txt = f"{candle_open:.5f}" if candle_open > 0 else "-"
                    target_txt = f"{target_price:.5f}" if target_price > 0 else "-"
                    last_txt = f"{last_price:.5f}" if last_price > 0 else "indisponível"
                    cancel_msg = (
                        f"Trade cancelado: {pending_symbol} {pending_direction.upper()} — "
                        f"taxa melhor não apareceu (abertura {open_txt}, alvo {target_txt}, "
                        f"último {last_txt}). Motivo: {cancel_reason}."
                    )
                    cancel_trade_id = pending_trade_id or f"trd_{uuid.uuid4().hex[:8]}"
                    logger.warning("MT5 sinal CANCEL: %s", cancel_msg)
                    _send_whatsapp_cancel_message_if_configured(cancel_msg)
                    try:
                        _emit_panel_status_event(
                            "trade_cancelled",
                            cancel_msg,
                            signal_ctx,
                            "MT5",
                            trade_id=cancel_trade_id,
                            iq_symbol=pending_symbol or symbol,
                            direction=pending_direction,
                            result="cancelled",
                            cancel_reason=cancel_reason,
                            is_gale=False,
                        )
                        _emit_panel_trade_event(
                            "trade_result",
                            {
                                "trade_id": cancel_trade_id,
                                "iq_symbol": pending_symbol or symbol,
                                "direction": pending_direction,
                                "result": "cancelled",
                                "is_gale": False,
                                "status": f"cancelado / {cancel_reason}",
                                "lucro": 0.0,
                                "profit_estimate": 0.0,
                                "stage": "trade_cancelled",
                                "message": cancel_msg,
                                "cancel_reason": cancel_reason,
                            },
                            signal_ctx,
                            "MT5",
                        )
                    except Exception:
                        pass
                    pending_arm = None
                    _clear_pending_signals()
                    return

                if str(signal_ctx.get("signal_key") or "").strip():
                    logger.info(
                        "MT5 sinal: signal_key recebido=%s symbol=%s direction=%s action=%s",
                        str(signal_ctx.get("signal_key") or "").strip(),
                        symbol.upper(),
                        direction,
                        action,
                    )
                else:
                    logger.warning(
                        "MT5 sinal: signal_key ausente no sinal recebido symbol=%s direction=%s action=%s",
                        symbol.upper(),
                        direction,
                        action,
                    )

                def _tf_to_expiry(tf: str) -> tuple[int, str] | None:
                    s = str(tf or "").strip().lower()
                    if not s:
                        return None
                    s = s.replace(" ", "")
                    if s.startswith("m"):
                        s = s[1:]
                    if s.endswith("m"):
                        s = s[:-1]
                    try:
                        n = int(float(s))
                    except Exception:
                        return None
                    if n in (1, 5, 15):
                        return int(n * 60), f"{n}M"
                    return None

                def _resolve_signal_expiry_seconds() -> int:
                    pick = _tf_to_expiry(tf_raw)
                    if pick is not None:
                        return int(pick[0])
                    try:
                        val = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                        if val > 0:
                            return val
                    except Exception:
                        pass
                    try:
                        val = int(getattr(config, "order_duration_seconds", 0) or 0)
                        if val > 0:
                            return val
                    except Exception:
                        pass
                    return 60

                tf_raw = str(data.get("timeframe") or data.get("tf") or "").strip()
                skip_signal_age_check = False
                if pending_arm is not None and action == "execute":
                    try:
                        pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                        pending_timeframe = str(pending_arm.get("timeframe") or "").strip().upper()
                        incoming_symbol = str(symbol or "").strip().upper()
                        incoming_timeframe = str(tf_raw or "").strip().upper()
                        same_pending_symbol = incoming_symbol == pending_symbol
                        same_pending_timeframe = (
                            not incoming_timeframe
                            or not pending_timeframe
                            or incoming_timeframe == pending_timeframe
                        )
                        skip_signal_age_check = same_pending_symbol and same_pending_timeframe
                    except Exception:
                        skip_signal_age_check = False

                # Lote simultâneo: só o 1º sinal do mesmo segundo (ou janela curta) é aceito.
                batch_window_seconds = 3.0
                try:
                    now_epoch = float(time.time())
                    if sig_ts is not None:
                        try:
                            max_age = float(getattr(getattr(last_live_cfg, "gui", None), "signal_max_age_seconds", 50.0) or 50.0)
                        except Exception:
                            max_age = 50.0
                        signal_age = float(now_epoch - float(sig_ts))
                        if signal_age > float(max_age):
                            if skip_signal_age_check:
                                logger.info(
                                    "MT5 sinal EXECUTE: ignorando expire de %.1fs porque ha ARM pendente para %s %s.",
                                    float(max_age),
                                    str(symbol or "").strip().upper(),
                                    str(tf_raw or "").strip().upper() or "-",
                                )
                            else:
                                logger.warning(
                                    "MT5 sinal IGNORADO: sinal expirado (age=%.1fs > %.1fs): %s %s ts=%s",
                                    float(signal_age),
                                    float(max_age),
                                    symbol,
                                    direction,
                                    str(sig_ts_raw),
                                )
                                _clear_pending_signals()
                                return
                        same_batch_ts = (
                            last_batch_signal_ts is not None
                            and int(float(sig_ts)) == int(float(last_batch_signal_ts))
                        )
                        recent_batch = (
                            last_batch_set_at > 0.0
                            and (now_epoch - float(last_batch_set_at)) <= float(batch_window_seconds)
                        )
                        if (same_batch_ts or recent_batch) and not skip_signal_age_check:
                            if allow_overlap_trades and use_iq_api_flow:
                                logger.info(
                                    "IQ API Sobreposicao: aceitando sinal do mesmo lote (%s %s ts=%s).",
                                    symbol,
                                    direction,
                                    str(sig_ts_raw),
                                )
                            else:
                                logger.warning(
                                    "MT5 sinal IGNORADO: lote simultaneo — mantendo apenas o primeiro "
                                    "(descartado %s %s ts=%s).",
                                    symbol,
                                    direction,
                                    str(sig_ts_raw),
                                )
                                _clear_pending_signals()
                                return
                    else:
                        # Sem timestamp: se outro sinal acabou de ser aceito, descarta.
                        if (
                            last_batch_set_at > 0.0
                            and (now_epoch - float(last_batch_set_at)) <= float(batch_window_seconds)
                            and not skip_signal_age_check
                        ):
                            if allow_overlap_trades and use_iq_api_flow:
                                logger.info(
                                    "IQ API Sobreposicao: aceitando sinal sem ts no mesmo lote (%s %s).",
                                    symbol,
                                    direction,
                                )
                            else:
                                logger.warning(
                                    "MT5 sinal IGNORADO: lote simultaneo (sem ts) — mantendo apenas o primeiro (%s %s).",
                                    symbol,
                                    direction,
                                )
                                _clear_pending_signals()
                                return
                except Exception:
                    pass

                # Marca o lote cedo: demais sinais do mesmo segundo/janela serão descartados
                # (exceto no modo sobreposição IQ API).
                try:
                    if not (allow_overlap_trades and use_iq_api_flow):
                        now_mark = float(time.time())
                        if sig_ts is not None:
                            last_batch_signal_ts = float(sig_ts)
                        else:
                            last_batch_signal_ts = float(now_mark)
                        last_batch_set_at = float(now_mark)
                except Exception:
                    pass
                # Descarta arquivos/sinais irmãos que chegaram junto (modo 1-sinal).
                if not (allow_overlap_trades and use_iq_api_flow):
                    _clear_pending_signals()
                
                # Verificação de mercado aberto é feita no painel antes de enviar o sinal.

                live_cfg = None
                try:
                    live_cfg = load_config(args.config)
                    if live_cfg is not None:
                        last_live_cfg = live_cfg
                except Exception:
                    live_cfg = None

                cfg_use = live_cfg or last_live_cfg or config
                current_symbol_upper = str(symbol or "").strip().upper()
                single_active_mode_enabled = False
                single_active_skip_asset_selection = False
                single_active_skip_expiry_selection = False
                single_active_prepare_value_only = False
                single_active_ignore_timer_ocr = False
                single_active_use_internal_result_timer = False
                timeframe_preference_value = "auto"
                if cfg_use is not None:
                    try:
                        st_cfg = cfg_use.strategy_state
                        single_active_mode_enabled = bool(
                            getattr(st_cfg, "single_active_mode", False)
                        )
                        if single_active_mode_enabled:
                            single_active_skip_asset_selection = bool(
                                getattr(st_cfg, "single_active_skip_asset_selection", False)
                            )
                            single_active_skip_expiry_selection = bool(
                                getattr(st_cfg, "single_active_skip_expiry_selection", False)
                            )
                            single_active_prepare_value_only = bool(
                                getattr(st_cfg, "single_active_prepare_value_only", False)
                            )
                            single_active_ignore_timer_ocr = bool(
                                getattr(st_cfg, "single_active_ignore_timer_ocr", False)
                            )
                            single_active_use_internal_result_timer = bool(
                                getattr(st_cfg, "single_active_use_internal_result_timer", False)
                            )
                    except Exception:
                        single_active_mode_enabled = False
                        single_active_skip_asset_selection = False
                        single_active_skip_expiry_selection = False
                        single_active_prepare_value_only = False
                        single_active_ignore_timer_ocr = False
                        single_active_use_internal_result_timer = False
                single_active_prepare_value_mode = bool(
                    single_active_mode_enabled
                    and (single_active_prepare_value_only or single_active_skip_expiry_selection)
                )
                single_active_timer_ocr_disabled = bool(
                    single_active_mode_enabled
                    and (single_active_ignore_timer_ocr or single_active_use_internal_result_timer)
                )
                iq_single_active_mode = bool((not use_puma_flow) and single_active_mode_enabled)
                same_last_prepared_symbol = bool(
                    single_active_mode_enabled
                    and single_active_skip_asset_selection
                    and current_symbol_upper
                    and str(last_prepared_symbol or "").strip().upper() == current_symbol_upper
                )

                if cfg_use is not None:
                    try:
                        source_filter = str(
                            getattr(cfg_use.strategy_state, "signal_source_filter", "") or ""
                        ).strip()
                        if source_filter:
                            candidates = _collect_signal_source_candidates(signal_envelope, data)
                            wanted_raw = source_filter.casefold()
                            wanted_norm = _normalize_source_token(source_filter)
                            matched = any(
                                (wanted_raw and wanted_raw in cand.casefold())
                                or (wanted_norm and wanted_norm in _normalize_source_token(cand))
                                for cand in candidates
                            )
                            if not matched:
                                logger.warning(
                                    "MT5 sinal IGNORADO: filtro de fonte='%s' nao bateu com %s",
                                    source_filter,
                                    candidates or ["<sem fonte>"],
                                )
                                _clear_pending_signals()
                                return
                    except Exception:
                        pass
                    try:
                        pref = str(getattr(cfg_use.strategy_state, "timeframe_preference", "auto") or "auto").lower()
                        timeframe_preference_value = str(pref or "auto").lower()
                        pick = None
                        if pref == "auto":
                            pick = _tf_to_expiry(tf_raw)
                        elif pref in ("m1", "m5", "m15"):
                            pick = _tf_to_expiry(pref)
                        if pick is not None:
                            secs, label = pick
                            bot._gui = dataclasses.replace(
                                bot._gui,
                                expiry_seconds=int(secs),
                                expiry_label=str(label),
                                expiry_auto_select=True,
                            )
                            gui_overridden = True
                            logger.info(
                                "MT5: tempo da operação=%s -> expiração=%ss (%s)",
                                (pref if pref != "auto" else tf_raw or "-"),
                                int(secs),
                                str(label),
                            )
                        else:
                            logger.info(
                                "MT5: tempo da operação=%s (timeframe_sinal=%s) -> mantendo expiração atual (%ss)",
                                str(pref),
                                (tf_raw or "-"),
                                int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                            )
                    except Exception:
                        pass
                if cfg_use is not None:
                    try:
                        st_live2 = cfg_use.strategy_state
                        if bool(getattr(st_live2, "first_half_hour_only", False)):
                            now_min = int(datetime.datetime.now().minute)
                            if now_min >= 30:
                                logger.warning(
                                    "MT5 sinal IGNORADO: filtro 30min/h ativo (minuto=%d).", int(now_min)
                                )
                                _clear_pending_signals()
                                return
                    except Exception:
                        pass
                    try:
                        st_live = cfg_use.strategy_state
                        stop_hit, stop_reason = _strategy_should_skip_new_entries(st_live)
                        if stop_hit:
                            logger.warning("MT5 sinal IGNORADO: %s.", stop_reason or "meta atingida")
                            _clear_pending_signals()
                            return
                    except Exception:
                        pass

                now_mono = time.monotonic()
                if pending_arm is not None:
                    try:
                        pending_deadline = float(pending_arm.get("deadline_monotonic", 0.0) or 0.0)
                    except Exception:
                        pending_deadline = 0.0
                    if pending_deadline > 0.0 and now_mono >= pending_deadline:
                        pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                        pending_trade_id = str(pending_arm.get("trade_id") or "").strip()
                        pending_tf = str(pending_arm.get("timeframe") or "").strip().upper()
                        logger.warning(
                            "MT5 sinal ARM CANCELADO: timeout aguardando EXECUTE para %s %s.",
                            pending_symbol,
                            pending_tf or "-",
                        )
                        cancel_msg = (
                            f"Trade cancelado: {pending_symbol} "
                            f"{str(pending_arm.get('direction') or '').strip().upper() or '-'} — "
                            f"timeout aguardando EXECUTE ({pending_tf or '-'})."
                        )
                        _send_whatsapp_cancel_message_if_configured(cancel_msg)
                        try:
                            pending_signal_ctx = {
                                "signal_key": pending_arm.get("signal_key"),
                                "signal_ts": pending_arm.get("signal_ts"),
                                "fonte": pending_arm.get("fonte"),
                            }
                            _emit_panel_trade_event(
                                "trade_result",
                                {
                                    "trade_id": pending_trade_id,
                                    "iq_symbol": pending_symbol,
                                    "direction": str(pending_arm.get("direction") or "").strip().lower(),
                                    "result": "cancelled",
                                    "is_gale": False,
                                    "status": "cancelado / timeout_execute",
                                    "lucro": 0.0,
                                    "profit_estimate": 0.0,
                                },
                                pending_signal_ctx,
                                "MT5",
                            )
                        except Exception:
                            pass
                        pending_arm = None
                        _clear_pending_signals()

                if pending_arm is not None:
                    pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                    pending_direction = str(pending_arm.get("direction") or "").strip().lower()
                    pending_timeframe = str(pending_arm.get("timeframe") or "").strip().upper()
                    pending_trade_id = str(pending_arm.get("trade_id") or "").strip()
                    incoming_symbol = str(symbol or "").strip().upper()
                    incoming_timeframe = str(tf_raw or "").strip().upper()
                    same_pending_symbol = incoming_symbol == pending_symbol
                    same_pending_timeframe = (
                        not incoming_timeframe
                        or not pending_timeframe
                        or incoming_timeframe == pending_timeframe
                    )
                    if action == "arm" and same_pending_symbol and same_pending_timeframe:
                        if single_active_mode_enabled:
                            try:
                                renew_stake = _signal_stake_from_data(data)
                                if single_active_prepare_value_mode:
                                    prepared_stake = float(
                                        bot._prepare_trade_value_only(stake_override=renew_stake)
                                    )
                                    logger.info(
                                        "MT5 sinal ARM RENOVADO: modo ativo unico configurado; preparando somente valor."
                                    )
                                else:
                                    prepared_stake = float(
                                        bot._prepare_trade_current_asset_only(stake_override=renew_stake)
                                    )
                                if iq_single_active_mode and (not single_active_prepare_value_mode):
                                    logger.info(
                                        "IQ ativo unico: renovando preparacao no ativo atual (%s) com tempo + valor.",
                                        pending_symbol,
                                    )
                                pending_arm["stake"] = float(prepared_stake)
                                logger.info(
                                    "MT5 sinal ARM RENOVADO: %s em modo ativo unico; reaproveitando ativo %s e preparando %s.",
                                    ("PUMA" if use_puma_flow else "IQ"),
                                    pending_symbol,
                                    ("somente valor" if single_active_prepare_value_mode else "tempo + valor"),
                                )
                                if not use_puma_flow:
                                    logger.info("IQ ativo unico reaproveitado: %s", pending_symbol)
                            except Exception as e:
                                logger.warning(
                                    "MT5 sinal ARM RENOVADO: falha ao atualizar apenas o valor no modo ativo unico (%s).",
                                    e,
                                )
                        wait_expiry_seconds = int(max(60, _resolve_signal_expiry_seconds()))
                        wait_timeout_seconds = int(wait_expiry_seconds + 60)
                        pending_arm["deadline_monotonic"] = float(time.monotonic()) + float(wait_timeout_seconds)
                        pending_arm["expiry_seconds"] = int(wait_expiry_seconds)
                        if incoming_timeframe:
                            pending_arm["timeframe"] = incoming_timeframe
                        if direction in {"call", "put"}:
                            pending_arm["direction"] = direction
                        logger.info(
                            "MT5 sinal ARM RENOVADO: aguardando EXECUTE de %s %s por ate %ds (direcao=%s).",
                            pending_symbol,
                            incoming_timeframe or pending_timeframe or "-",
                            int(wait_timeout_seconds),
                            str(pending_arm.get("direction") or "").strip().lower() or "-",
                        )
                        try:
                            pending_signal_ctx = {
                                "signal_key": pending_arm.get("signal_key"),
                                "signal_ts": pending_arm.get("signal_ts"),
                                "fonte": pending_arm.get("fonte"),
                            }
                            _emit_panel_trade_event(
                                "trade_step",
                                {
                                    "step": "signal_rearmed",
                                    "trade_id": pending_trade_id,
                                    "iq_symbol": pending_symbol,
                                    "direction": str(pending_arm.get("direction") or "").strip().lower(),
                                    "execute_timeout_seconds": float(wait_timeout_seconds),
                                    "expiry_seconds": float(wait_expiry_seconds),
                                },
                                pending_signal_ctx,
                                "MT5",
                            )
                        except Exception:
                            pass
                        _clear_pending_signals()
                        return
                    if action != "execute":
                        logger.warning(
                            "MT5 sinal IGNORADO: aguardando EXECUTE pendente para %s %s.",
                            pending_symbol,
                            pending_timeframe or "-",
                        )
                        _clear_pending_signals()
                        return
                    if symbol.upper() != pending_symbol:
                        logger.warning(
                            "MT5 sinal EXECUTE IGNORADO: aguardando EXECUTE de %s, recebido %s.",
                            pending_symbol,
                            symbol.upper(),
                        )
                        _clear_pending_signals()
                        return
                    if pending_direction in {"call", "put"} and direction != pending_direction:
                        logger.warning(
                            "MT5 sinal EXECUTE IGNORADO: direcao divergente para %s (esperado=%s recebido=%s).",
                            pending_symbol,
                            pending_direction,
                            direction,
                        )
                        _clear_pending_signals()
                        return
                    trade_id = pending_trade_id or f"trd_{uuid.uuid4().hex[:8]}"
                else:
                    trade_id = f"trd_{uuid.uuid4().hex[:8]}"

                logger.info("MT5 sinal: %s %s %s", symbol, direction, action)

                # last_batch_* já marcado no aceite do sinal (dedupe de lote).
                
                if action == "arm":
                    # Limpa sinais que possam ter acumulado antes de começar a preparação.
                    _clear_pending_signals()
                    signal_stake_arm = _signal_stake_from_data(data)
                    if signal_stake_arm is not None:
                        logger.info(
                            "MT5 sinal ARM: lote do sinal (MEND recovery) = $ %.2f",
                            float(signal_stake_arm),
                        )

                    if use_iq_api_flow:
                        try:
                            if signal_stake_arm is not None:
                                prepared_stake = float(signal_stake_arm)
                            else:
                                prepared_stake = float(
                                    bot._resolve_trade_stake_value(stake_override=None)[0]
                                )
                        except Exception:
                            try:
                                prepared_stake = float(getattr(getattr(bot, "_gui", None), "stake_value", 2.0) or 2.0)
                            except Exception:
                                prepared_stake = 2.0
                        wait_expiry_seconds = int(max(60, _resolve_signal_expiry_seconds()))
                        wait_timeout_seconds = int(wait_expiry_seconds + 60)
                        pending_arm = {
                            "trade_id": trade_id,
                            "symbol": current_symbol_upper,
                            "direction": direction,
                            "timeframe": str(tf_raw or "").strip().upper(),
                            "expiry_seconds": int(wait_expiry_seconds),
                            "deadline_monotonic": float(time.monotonic()) + float(wait_timeout_seconds),
                            "stake": float(prepared_stake),
                            "signal_key": str(signal_ctx.get("signal_key") or "").strip(),
                            "signal_ts": signal_ctx.get("signal_ts"),
                            "fonte": str(signal_ctx.get("fonte") or "").strip(),
                        }
                        logger.info(
                            "MT5 sinal ARM (IQ API): preparado sem OCR — aguardando EXECUTE de %s por ate %ds (stake=$%.2f).",
                            symbol.upper(),
                            int(wait_timeout_seconds),
                            float(prepared_stake),
                        )
                        _emit_panel_trade_event(
                            "trade_step",
                            {
                                "step": "signal_armed",
                                "trade_id": trade_id,
                                "iq_symbol": symbol,
                                "direction": direction,
                                "stake": float(prepared_stake),
                                "expiry_seconds": float(wait_expiry_seconds),
                                "execute_timeout_seconds": float(wait_timeout_seconds),
                                "execution": "iq_api",
                            },
                            signal_ctx,
                            "MT5",
                        )
                        _clear_pending_signals()
                        return

                    try:
                        if single_active_mode_enabled and single_active_skip_asset_selection:
                            logger.info(
                                "MT5 sinal ARM: %s em modo ativo unico; mantendo o ativo atual %s e preparando %s.",
                                ("PUMA" if use_puma_flow else "IQ"),
                                current_symbol_upper or symbol.upper(),
                                ("somente valor" if single_active_prepare_value_mode else "tempo + valor"),
                            )
                            if not use_puma_flow and (not single_active_prepare_value_mode):
                                logger.info("IQ ativo unico reaproveitado: %s", current_symbol_upper or symbol.upper())
                            if single_active_prepare_value_mode:
                                prepared_stake = float(
                                    bot._prepare_trade_value_only(stake_override=signal_stake_arm)
                                )
                            else:
                                prepared_stake = float(
                                    bot._prepare_trade_current_asset_only(stake_override=signal_stake_arm)
                                )
                        else:
                            # ARM prepara somente o ativo atual, valor, tempo e botao +.
                            _emit_panel_status_event(
                                "asset_open_start",
                                f"Abrindo {symbol.upper()} na corretora para preparar a entrada.",
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                action=action,
                                is_gale=False,
                            )
                            ok_open = bot._open_asset(symbol, step_delay_seconds=asset_step_delay, stage_delay_seconds=asset_stage_delay)
                            if not ok_open:
                                cancel_stage, cancel_msg = _open_asset_cancel_message(symbol)
                                logger.warning("MT5 sinal IGNORADO: %s", cancel_msg)
                                _send_whatsapp_cancel_message_if_configured(cancel_msg)
                                _emit_panel_status_event(
                                    cancel_stage,
                                    cancel_msg,
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    action=action,
                                    is_gale=False,
                                )
                                last_prepared_symbol = ""
                                _clear_pending_signals()
                                return

                            if bool(getattr(getattr(bot, "_gui", None), "asset_name_ocr_confirm_enabled", False)):
                                time.sleep(1.0)
                                active_asset = bot._get_active_asset_name()
                                if active_asset:
                                    logger.info("Ativo detectado na tela: %s", active_asset)

                            if single_active_prepare_value_mode:
                                logger.info(
                                    "MT5 sinal ARM: ativo do sinal aberto; pulando selecao de tempo e preparando somente valor."
                                )
                                prepared_stake = float(
                                    bot._prepare_trade_value_only(stake_override=signal_stake_arm)
                                )
                            else:
                                prepared_stake = float(
                                    bot._prepare_trade_current_asset_only(stake_override=signal_stake_arm)
                                )
                        if current_symbol_upper:
                            last_prepared_symbol = current_symbol_upper
                        wait_expiry_seconds = int(max(60, _resolve_signal_expiry_seconds()))
                        wait_timeout_seconds = int(wait_expiry_seconds + 60)
                        pending_arm = {
                            "trade_id": trade_id,
                            "symbol": current_symbol_upper,
                            "direction": direction,
                            "timeframe": str(tf_raw or "").strip().upper(),
                            "expiry_seconds": int(wait_expiry_seconds),
                            "deadline_monotonic": float(time.monotonic()) + float(wait_timeout_seconds),
                            "stake": float(prepared_stake),
                            "signal_key": str(signal_ctx.get("signal_key") or "").strip(),
                            "signal_ts": signal_ctx.get("signal_ts"),
                            "fonte": str(signal_ctx.get("fonte") or "").strip(),
                        }
                        _emit_panel_trade_event(
                            "trade_step",
                            {
                                "step": "signal_armed",
                                "trade_id": trade_id,
                                "iq_symbol": symbol,
                                "direction": direction,
                                "stake": float(prepared_stake),
                                "expiry_seconds": float(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                                "execute_timeout_seconds": float(wait_timeout_seconds),
                            },
                            signal_ctx,
                            "MT5",
                        )
                    except RuntimeError as e:
                        if "expiry_option_unavailable:" in str(e):
                            reason = str(e).strip()
                            cancel_msg = _expiry_cancel_message(symbol, reason)
                            logger.warning(
                                "MT5 sinal ARM IGNORADO: não foi possível preparar a expiração (%s).",
                                reason,
                            )
                            _emit_panel_status_event(
                                "trade_cancelled",
                                cancel_msg,
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                action=action,
                                result="cancelled",
                                cancel_reason=reason,
                                is_gale=False,
                            )
                            _emit_panel_trade_event(
                                "trade_result",
                                {
                                    "trade_id": trade_id,
                                    "iq_symbol": symbol,
                                    "direction": direction,
                                    "result": "cancelled",
                                    "is_gale": False,
                                    "status": f"cancelado / {reason}",
                                    "lucro": 0.0,
                                    "profit_estimate": 0.0,
                                    "stage": "trade_cancelled",
                                    "message": cancel_msg,
                                    "cancel_reason": reason,
                                },
                                signal_ctx,
                                "MT5",
                            )
                            _clear_pending_signals()
                            return
                        raise
                    logger.info(
                        "MT5 sinal ARM: ativo preparado e aguardando EXECUTE de %s por ate %ds.",
                        symbol.upper(),
                        int(wait_timeout_seconds),
                    )
                    smart_src_arm = _resolve_smart_entry_source(
                        getattr(cfg_use, "gui", None) or getattr(bot, "_gui", None)
                    )
                    if smart_src_arm == "ea":
                        _clear_pending_signals()
                        return
                    logger.info(
                        "MT5 sinal ARM: entrada inteligente desligada no Copy Trader "
                        "(source=%s) — convertendo para EXECUTE imediato.",
                        smart_src_arm,
                    )
                    action = "execute"

                if action != "arm":
                    if pending_arm is None:
                        # Sem ARM pendente, qualquer sinal não-ARM executa o fluxo completo.
                        _clear_pending_signals()
                        if use_iq_api_flow:
                            logger.info(
                                "MT5 sinal EXECUTE (IQ API): sem ARM — enviando ordem via API para %s %s.",
                                symbol.upper(),
                                direction.upper(),
                            )
                            if current_symbol_upper:
                                last_prepared_symbol = current_symbol_upper
                        elif single_active_mode_enabled and single_active_skip_asset_selection:
                            logger.info(
                                "MT5 sinal EXECUTE: %s em modo ativo unico; mantendo o ativo atual %s e preparando tempo + valor antes do clique.",
                                ("PUMA" if use_puma_flow else "IQ"),
                                current_symbol_upper or symbol.upper(),
                            )
                            if not use_puma_flow:
                                logger.info("IQ ativo unico reaproveitado: %s", current_symbol_upper or symbol.upper())
                            if current_symbol_upper:
                                last_prepared_symbol = current_symbol_upper
                        else:
                            _emit_panel_status_event(
                                "asset_open_start",
                                f"Abrindo {symbol.upper()} na corretora para executar o trade.",
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                action=action,
                                is_gale=False,
                            )
                            ok_open = bot._open_asset(symbol, step_delay_seconds=asset_step_delay, stage_delay_seconds=asset_stage_delay)
                            if not ok_open:
                                cancel_stage, cancel_msg = _open_asset_cancel_message(symbol)
                                logger.warning("MT5 sinal IGNORADO: %s", cancel_msg)
                                _send_whatsapp_cancel_message_if_configured(cancel_msg)
                                _emit_panel_status_event(
                                    cancel_stage,
                                    cancel_msg,
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    action=action,
                                    is_gale=False,
                                )
                                last_prepared_symbol = ""
                                _clear_pending_signals()
                                return

                            if bool(getattr(getattr(bot, "_gui", None), "asset_name_ocr_confirm_enabled", False)):
                                time.sleep(1.0)
                                active_asset = bot._get_active_asset_name()
                                if active_asset:
                                    logger.info("Ativo detectado na tela: %s", active_asset)
                            _emit_panel_status_event(
                                "asset_opened",
                                f"Ativo {symbol.upper()} confirmado e aberto. Prosseguindo com o trade.",
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                action=action,
                                is_gale=False,
                            )
                            if current_symbol_upper:
                                last_prepared_symbol = current_symbol_upper
                    else:
                        logger.info(
                            "MT5 sinal EXECUTE: ativo ja preparado no modo ARM para %s; realizando somente CALL/PUT.",
                            str(pending_arm.get("symbol") or "").strip().upper(),
                        )

                    if pending_arm is not None:
                        if not str(signal_ctx.get("signal_key") or "").strip():
                            signal_ctx["signal_key"] = str(pending_arm.get("signal_key") or "").strip()
                        if signal_ctx.get("signal_ts") is None:
                            signal_ctx["signal_ts"] = pending_arm.get("signal_ts")
                        if not str(signal_ctx.get("fonte") or "").strip():
                            signal_ctx["fonte"] = str(pending_arm.get("fonte") or "").strip()

                    _emit_panel_trade_event(
                        "trade_started",
                        {
                            "trade_id": trade_id,
                            "iq_symbol": symbol,
                            "direction": direction,
                            "action": action,
                            "status": "iniciado",
                            "is_gale": False,
                            "stage": "trade_started",
                            "message": f"Trade iniciado para {symbol.upper()} {direction.upper()}.",
                        },
                        signal_ctx,
                        "MT5",
                    )

                    _emit_panel_trade_event(
                        "trade_opened",
                        {
                            "trade_id": trade_id,
                            "iq_symbol": symbol,
                            "direction": direction,
                            "status": "aberto",
                            "is_gale": False,
                        },
                        signal_ctx,
                        "MT5",
                    )

                    logger.info(
                        "MT5: trade_id=%s signal_key=%s pronto para execução.",
                        trade_id,
                        str(signal_ctx.get("signal_key") or "").strip() or "-",
                    )

                    if pending_arm is not None:
                        logger.info(
                            "MT5 sinal EXECUTE: reutilizando ARM pendente de %s %s.",
                            str(pending_arm.get("symbol") or "").strip().upper(),
                            str(pending_arm.get("timeframe") or "").strip().upper() or "-",
                        )
                    # 1. Tenta ler o horário de término no menu de expiração
                    finish_time = None
                    if not single_active_skip_expiry_selection:
                        finish_time = bot._find_expiry_finish_time(bot._gui)
                    
                    # Executa o Trade
                    stake_used = None
                    payout_rate = None
                    signal_stake_exec = _signal_stake_from_data(data)
                    if live_cfg is None:
                        try:
                            live_cfg = load_config(args.config)
                        except Exception:
                            live_cfg = None
                    if live_cfg is not None:
                        try:
                            payout_rate = float(live_cfg.payout or 0.85)
                        except Exception:
                            payout_rate = 0.85
                        try:
                            stake_used = float(live_cfg.gui.stake_value)
                        except Exception:
                            stake_used = None
                        try:
                            st_now = live_cfg.strategy_state
                            if st_now.enabled:
                                stake_used = float(st_now.current_stake)
                        except Exception:
                            pass

                    def _finalize_trade_click(stake_val: float | None) -> bool:
                        nonlocal pending_arm
                        cfg_click = live_cfg or last_live_cfg or config
                        gui_click = getattr(cfg_click, "gui", None)
                        if _resolve_smart_entry_source(gui_click) == "api":
                            try:
                                _emit_panel_trade_event(
                                    "trade_step",
                                    {
                                        "step": "smart_entry_waiting",
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "offset_pips": float(
                                            getattr(gui_click, "smart_entry_offset_pips", 2.0) or 2.0
                                        ),
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            except Exception:
                                pass
                        smart_ok, smart_cancel, entry_px = _wait_smart_entry_before_click(
                            bot,
                            symbol=symbol,
                            direction=direction,
                            signal_data=data,
                            cfg=cfg_click,
                            expiry_seconds=int(_resolve_signal_expiry_seconds()),
                            logger=logger,
                        )
                        if not smart_ok:
                            cancel_msg = str(smart_cancel or "").strip() or (
                                f"Trade cancelado: entrada inteligente expirou para {symbol.upper()}."
                            )
                            logger.warning("MT5 sinal CANCELADO (entrada inteligente): %s", cancel_msg)
                            _send_whatsapp_cancel_message_if_configured(cancel_msg)
                            try:
                                _emit_panel_status_event(
                                    "trade_cancelled",
                                    cancel_msg,
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    result="cancelled",
                                    cancel_reason="smart_entry_timeout",
                                    is_gale=False,
                                )
                                _emit_panel_trade_event(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": "cancelled",
                                        "is_gale": False,
                                        "status": "cancelado / smart_entry_timeout",
                                        "lucro": 0.0,
                                        "profit_estimate": 0.0,
                                        "stage": "trade_cancelled",
                                        "message": cancel_msg,
                                        "cancel_reason": "smart_entry_timeout",
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            except Exception:
                                pass
                            pending_arm = None
                            _clear_pending_signals()
                            return False
                        if entry_px is not None:
                            try:
                                _emit_panel_trade_event(
                                    "trade_step",
                                    {
                                        "step": "smart_entry_triggered",
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "entry_price": float(entry_px),
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            except Exception:
                                pass
                        if use_iq_api_flow and iq_api is not None:
                            stake_f = float(stake_val) if stake_val is not None else 0.0
                            if stake_f <= 0:
                                try:
                                    stake_f = float(bot._resolve_trade_stake_value(None)[0])
                                except Exception:
                                    stake_f = 2.0
                            # SEMPRE seguir o ativo do sinal:
                            # - com OTC no nome → só OTC
                            # - sem OTC → só mercado aberto (nunca converter para OTC)
                            prefer_otc = True if "OTC" in str(symbol or "").upper() else False
                            try:
                                order = iq_api.place_option(
                                    symbol=symbol,
                                    direction=direction,
                                    amount=stake_f,
                                    timeframe=str(tf_raw or ""),
                                    expiry_seconds=int(_resolve_signal_expiry_seconds()),
                                    prefer_otc=prefer_otc,
                                    dry_run=bool(args.dry_run),
                                )
                            except Exception as e:
                                cancel_msg = f"Trade cancelado: falha IQ API em {symbol.upper()}: {e}"
                                logger.error(cancel_msg)
                                _send_whatsapp_cancel_message_if_configured(cancel_msg)
                                pending_arm = None
                                _clear_pending_signals()
                                return False
                            if not order.ok:
                                cancel_msg = (
                                    f"Trade cancelado: IQ API recusou {symbol.upper()} {direction.upper()} "
                                    f"({order.error or 'erro'})."
                                )
                                logger.warning(cancel_msg)
                                _send_whatsapp_cancel_message_if_configured(cancel_msg)
                                pending_arm = None
                                _clear_pending_signals()
                                return False
                            process_signal._last_iq_api_order = order  # type: ignore[attr-defined]
                            logger.info(
                                "IQ API: ordem enviada id=%s modo=%s ativo=%s $%.2f %s %dm",
                                order.order_id,
                                order.mode,
                                order.active,
                                order.amount,
                                order.direction,
                                order.duration_minutes,
                            )
                            return True
                        bot._click_trade_direction(direction, stake_value=stake_val)
                        return True

                    process_signal._last_iq_api_order = None  # type: ignore[attr-defined]

                    try:
                        if use_iq_api_flow:
                            if pending_arm is not None:
                                armed_stake = pending_arm.get("stake")
                                stake_used = float(armed_stake) if armed_stake is not None else None
                                if signal_stake_exec is not None:
                                    stake_used = float(signal_stake_exec)
                            else:
                                if signal_stake_exec is not None:
                                    stake_used = float(signal_stake_exec)
                                else:
                                    try:
                                        stake_used = float(bot._resolve_trade_stake_value(None)[0])
                                    except Exception:
                                        stake_used = float(
                                            getattr(getattr(bot, "_gui", None), "stake_value", 2.0) or 2.0
                                        )
                            if not _finalize_trade_click(stake_used):
                                return
                        elif pending_arm is not None:
                            armed_stake = pending_arm.get("stake")
                            stake_used = float(armed_stake) if armed_stake is not None else None
                            if signal_stake_exec is not None:
                                stake_used = float(signal_stake_exec)
                                try:
                                    armed_num = float(armed_stake) if armed_stake is not None else None
                                except Exception:
                                    armed_num = None
                                if armed_num is None or abs(stake_used - armed_num) > 0.009:
                                    stake_used = float(
                                        bot._prepare_trade_value_only(stake_override=signal_stake_exec)
                                    )
                                    logger.info(
                                        "MT5 sinal EXECUTE: lote MEND recovery ajustado para $ %.2f",
                                        stake_used,
                                    )
                            if use_puma_flow:
                                logger.info(
                                    "MT5 sinal EXECUTE: PUMA com ARM pendente; mantendo expiracao ja preparada e clicando somente em %s.",
                                    direction.upper(),
                                )
                            elif single_active_mode_enabled and single_active_skip_asset_selection:
                                logger.info(
                                    "MT5 sinal EXECUTE: IQ em modo ativo unico com ARM pendente; mantendo o ativo atual e clicando somente em %s.",
                                    direction.upper(),
                                )
                            else:
                                bot._apply_trade_expiry()
                            if not _finalize_trade_click(stake_used):
                                return
                        else:
                            if single_active_mode_enabled and single_active_skip_asset_selection:
                                logger.info(
                                    "MT5 sinal EXECUTE: %s em modo ativo unico; mantendo o ativo atual, preparando %s e clicando em %s.",
                                    ("PUMA" if use_puma_flow else "IQ"),
                                    ("somente valor" if single_active_prepare_value_mode else "tempo + valor"),
                                    direction.upper(),
                                )
                                if not use_puma_flow and (not single_active_prepare_value_mode):
                                    logger.info("IQ ativo unico reaproveitado: %s", current_symbol_upper or symbol.upper())
                                if single_active_prepare_value_mode:
                                    stake_used = float(
                                        bot._prepare_trade_value_only(stake_override=signal_stake_exec)
                                    )
                                else:
                                    stake_used = float(
                                        bot._prepare_trade_current_asset_only(stake_override=signal_stake_exec)
                                    )
                                if not _finalize_trade_click(stake_used):
                                    return
                            elif single_active_mode_enabled and single_active_prepare_value_mode:
                                logger.info(
                                    "MT5 sinal EXECUTE: ativo do sinal aberto; pulando selecao de tempo e preparando somente valor antes do clique em %s.",
                                    direction.upper(),
                                )
                                stake_used = float(
                                    bot._prepare_trade_value_only(stake_override=signal_stake_exec)
                                )
                                if not _finalize_trade_click(stake_used):
                                    return
                            else:
                                smart_on = _resolve_smart_entry_source(getattr(cfg_use, "gui", None)) == "api"
                                if smart_on:
                                    stake_used = float(
                                        bot._prepare_trade(stake_override=signal_stake_exec)
                                    )
                                    if not _finalize_trade_click(stake_used):
                                        return
                                else:
                                    stake_used = float(bot._execute_trade(direction))
                    except RuntimeError as e:
                        if "expiry_option_unavailable:" in str(e):
                            reason = str(e).strip()
                            cancel_msg = _expiry_cancel_message(symbol, reason)
                            logger.warning(
                                "MT5 sinal IGNORADO: não foi possível selecionar a expiração (%s). Trade cancelado.",
                                reason,
                            )
                            try:
                                _emit_panel_status_event(
                                    "trade_cancelled",
                                    cancel_msg,
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    result="cancelled",
                                    cancel_reason=reason,
                                    is_gale=False,
                                )
                                _emit_panel_trade_event(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": "cancelled",
                                        "is_gale": False,
                                        "status": f"cancelado / {reason}",
                                        "lucro": 0.0,
                                        "profit_estimate": 0.0,
                                        "stage": "trade_cancelled",
                                        "message": cancel_msg,
                                        "cancel_reason": reason,
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            except Exception:
                                pass
                            _clear_pending_signals()
                            return
                        raise

                    _emit_panel_status_event(
                        "trade_executed",
                        f"Entrada enviada para {symbol.upper()} {direction.upper()}. Aguardando resultado.",
                        signal_ctx,
                        "MT5",
                        trade_id=trade_id,
                        iq_symbol=symbol,
                        direction=direction,
                        stake=(None if stake_used is None else float(stake_used)),
                        is_gale=False,
                    )
                    _emit_panel_trade_event(
                        "trade_executed",
                        {
                            "trade_id": trade_id,
                            "iq_symbol": symbol,
                            "direction": direction,
                            "entry_at": time.time(),
                            "stake": (None if stake_used is None else float(stake_used)),
                            "expiry_seconds": float(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                            "status": "executado",
                            "is_gale": False,
                            "stage": "trade_executed",
                            "message": f"Entrada executada em {symbol.upper()} {direction.upper()}.",
                        },
                        signal_ctx,
                        "MT5",
                    )
                    try:
                        stake_txt = f" ${float(stake_used):.2f}" if stake_used is not None else ""
                        src = str(signal_ctx.get("fonte") or data.get("source") or "copytrader")
                        _send_whatsapp_message_if_configured(
                            f"🚀 ENTRADA IQ\nAtivo: {symbol.upper()}\nDireção: {direction.upper()}"
                            f"{stake_txt}\nFonte: {src}",
                            tag="entrada",
                        )
                    except Exception:
                        pass

                    pending_arm = None
                    iq_api_order = getattr(process_signal, "_last_iq_api_order", None)
                    if use_iq_api_flow and iq_api is not None and iq_api_order is not None:
                        # Sobreposição: envia a ordem e libera o robô para a próxima; resultado async.
                        if allow_overlap_trades:
                            if len(pending_iq_api_trades) >= int(max_pending_iq_orders):
                                logger.warning(
                                    "IQ API Sobreposicao: limite de ordens pendentes (%d). Aguardando liberar.",
                                    int(max_pending_iq_orders),
                                )
                            dur_min = max(1, int(getattr(iq_api_order, "duration_minutes", 1) or 1))
                            expiry_s = float(dur_min * 60)
                            ready_at = float(time.monotonic()) + max(15.0, expiry_s - 8.0)
                            pending_iq_api_trades.append(
                                {
                                    "order": iq_api_order,
                                    "trade_id": str(trade_id),
                                    "symbol": str(symbol),
                                    "direction": str(direction),
                                    "signal_ctx": dict(signal_ctx),
                                    "stake_used": (
                                        None if stake_used is None else float(stake_used)
                                    ),
                                    "payout_rate": (
                                        None if payout_rate is None else float(payout_rate)
                                    ),
                                    "ready_at_monotonic": ready_at,
                                    "next_poll_at_monotonic": ready_at,
                                    "deadline_monotonic": float(time.monotonic()) + expiry_s + 90.0,
                                }
                            )
                            logger.info(
                                "IQ API Sobreposicao: ordem enviada order_id=%s %s %s — "
                                "resultado em segundo plano (pendentes=%d, fila=%d).",
                                getattr(iq_api_order, "order_id", None),
                                str(symbol).upper(),
                                str(direction).upper(),
                                len(pending_iq_api_trades),
                                len(pending_overlap_signals),
                            )
                            _emit_panel_status_event(
                                "trade_result_pending",
                                (
                                    f"Ordem IQ enviada em {symbol.upper()} {direction.upper()}. "
                                    "Sobreposição ativa: resultado consultado após o vencimento."
                                ),
                                signal_ctx,
                                "IQ API Sobreposicao",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                stake=(None if stake_used is None else float(stake_used)),
                                expiry_seconds=expiry_s,
                                is_gale=False,
                            )
                            return

                        logger.info(
                            "MT5: IQ API aguardando resultado order_id=%s modo=%s dur=%dm...",
                            iq_api_order.order_id,
                            iq_api_order.mode,
                            int(iq_api_order.duration_minutes or 1),
                        )
                        finished = iq_api.wait_result(iq_api_order)
                        if finished.win is True:
                            result = "win"
                        elif finished.win is False:
                            result = "loss"
                        else:
                            result = "unknown"
                        result_source = "iq_api"
                        if finished.profit is not None:
                            logger.info(
                                "IQ API: resultado=%s profit=%.2f order_id=%s",
                                result.upper(),
                                float(finished.profit),
                                finished.order_id,
                            )
                        if result in ("win", "loss"):
                            _beep_result(result)
                            bot._update_strategy_after_result(
                                result, stake_used=float(stake_used or iq_api_order.amount), is_gale=False
                            )
                            _record_iq_chart_real_result(signal_ctx, symbol, result, is_gale=False)
                            from .config import load_config

                            updated_cfg = load_config(args.config)
                            st = updated_cfg.strategy_state
                            used = float(stake_used) if stake_used is not None else float(iq_api_order.amount)
                            if finished.profit is not None:
                                profit_val = float(finished.profit)
                            else:
                                pr = payout_rate if payout_rate is not None else float(updated_cfg.payout or 0.85)
                                profit_val = (float(used) * float(pr)) if result == "win" else -float(used)
                            result_msg = (
                                f"Resultado IQ API: {result.upper()} em {symbol.upper()} "
                                f"({iq_api_order.active}/{iq_api_order.mode})."
                            )
                            try:
                                emoji = "✅" if result == "win" else "❌"
                                _send_whatsapp_message_if_configured(
                                    f"{emoji} RESULTADO IQ: {result.upper()}\n"
                                    f"Ativo: {symbol.upper()} {direction.upper()}\n"
                                    f"Lucro: {profit_val:+.2f}\n"
                                    f"Modo: {iq_api_order.mode}",
                                    tag="resultado",
                                )
                            except Exception:
                                pass
                            _emit_panel_status_event(
                                "trade_result",
                                result_msg,
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                result=result,
                                result_source=result_source,
                                is_gale=False,
                            )
                            _emit_panel_trade_event(
                                "trade_result",
                                {
                                    "trade_id": trade_id,
                                    "iq_symbol": symbol,
                                    "direction": direction,
                                    "result": result,
                                    "is_gale": False,
                                    "status": "fechado / " + result.lower(),
                                    "lucro": profit_val,
                                    "profit_estimate": profit_val,
                                    "session_profit": st.session_profit,
                                    "stop_win": st.stop_win_target,
                                    "stop_loss": st.stop_loss_target,
                                    "stage": "trade_result",
                                    "message": result_msg,
                                    "result_source": result_source,
                                },
                                signal_ctx,
                                "MT5",
                            )
                            _emit_panel_status_event(
                                "strategy_updated",
                                _strategy_next_hand_message(
                                    str(getattr(st, "next_step_description", "") or ""),
                                    float(getattr(st, "current_stake", 0.0) or 0.0),
                                ),
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                result=result,
                            )
                            try:
                                stop_hit, stop_reason = _strategy_should_skip_new_entries(st)
                                if stop_hit:
                                    logger.warning(
                                        "IQ API: Meta atingida (%s). Sem Gale / novas entradas.",
                                        stop_reason or "meta",
                                    )
                                    _clear_pending_signals()
                                    return
                            except Exception:
                                pass

                            if result == "loss":
                                try:
                                    live_cfg_after = load_config(args.config)
                                    st_after = live_cfg_after.strategy_state
                                    gale1_ok = bool(getattr(st_after, "gale1_enabled", True))
                                except Exception:
                                    st_after = st
                                    gale1_ok = True
                                if not gale1_ok:
                                    logger.info("IQ API: LOSS. Gale 1 desativado na aba Estratégias.")
                                else:
                                    try:
                                        from .gui_bot import _gale1_stake_bonus_percent, _gale1_stake_from_loss

                                        bonus_pct = float(_gale1_stake_bonus_percent(st_after))
                                        loss_hand = float(used) if float(used) > 0 else float(iq_api_order.amount)
                                        stake_gale = float(_gale1_stake_from_loss(loss_hand, bonus_pct))
                                    except Exception:
                                        stake_gale = float(used) * 1.2 if used else float(iq_api_order.amount) * 1.2
                                    logger.info(
                                        "IQ API: LOSS → Gale 1 $%.2f em %s %s",
                                        float(stake_gale),
                                        symbol.upper(),
                                        direction.upper(),
                                    )
                                    _send_whatsapp_message_if_configured(
                                        f"🔁 GALE 1 IQ\nAtivo: {symbol.upper()}\n"
                                        f"Direção: {direction.upper()}\nStake: ${float(stake_gale):.2f}",
                                        tag="gale",
                                    )
                                    # Seguir estritamente o ativo do sinal (OTC ou não).
                                    prefer_otc = True if "OTC" in str(symbol or "").upper() else False
                                    try:
                                        gale_order = iq_api.place_option(
                                            symbol=symbol,
                                            direction=direction,
                                            amount=float(stake_gale),
                                            timeframe=str(tf_raw or ""),
                                            expiry_seconds=int(_resolve_signal_expiry_seconds()),
                                            prefer_otc=prefer_otc,
                                            dry_run=bool(args.dry_run),
                                        )
                                    except Exception as e:
                                        logger.error("IQ API Gale 1: falha ao enviar ordem: %s", e)
                                        gale_order = None
                                    if gale_order is not None and gale_order.ok:
                                        _emit_panel_trade_event(
                                            "trade_started",
                                            {
                                                "trade_id": trade_id,
                                                "iq_symbol": symbol,
                                                "direction": direction,
                                                "status": "gale_1_iniciado",
                                                "is_gale": True,
                                                "gale_step": 1,
                                                "stake": float(stake_gale),
                                                "stage": "trade_started",
                                                "message": f"Gale 1 (API) em {symbol.upper()} {direction.upper()}.",
                                            },
                                            signal_ctx,
                                            "MT5 (Gale)",
                                        )
                                        finished_g = iq_api.wait_result(gale_order)
                                        if finished_g.win is True:
                                            result_g = "win"
                                        elif finished_g.win is False:
                                            result_g = "loss"
                                        else:
                                            result_g = "unknown"
                                        if result_g in ("win", "loss"):
                                            _beep_result(result_g)
                                            bot._update_strategy_after_result(
                                                result_g, stake_used=float(stake_gale), is_gale=True
                                            )
                                            _record_iq_chart_real_result(signal_ctx, symbol, result_g, is_gale=True)
                                            updated_g = load_config(args.config)
                                            st_g = updated_g.strategy_state
                                            if finished_g.profit is not None:
                                                profit_g = float(finished_g.profit)
                                            else:
                                                pr_g = (
                                                    payout_rate
                                                    if payout_rate is not None
                                                    else float(updated_g.payout or 0.85)
                                                )
                                                profit_g = (
                                                    float(stake_gale) * float(pr_g)
                                                    if result_g == "win"
                                                    else -float(stake_gale)
                                                )
                                            msg_g = (
                                                f"Resultado Gale 1 IQ API: {result_g.upper()} em "
                                                f"{symbol.upper()} ({gale_order.mode})."
                                            )
                                            emoji_g = "✅" if result_g == "win" else "❌"
                                            _send_whatsapp_message_if_configured(
                                                f"{emoji_g} GALE 1: {result_g.upper()}\n"
                                                f"Ativo: {symbol.upper()} {direction.upper()}\n"
                                                f"Lucro: {profit_g:+.2f}",
                                                tag="gale_resultado",
                                            )
                                            _emit_panel_trade_event(
                                                "trade_result",
                                                {
                                                    "trade_id": trade_id,
                                                    "iq_symbol": symbol,
                                                    "direction": direction,
                                                    "result": result_g,
                                                    "is_gale": True,
                                                    "gale_step": 1,
                                                    "status": "fechado / gale1 / " + result_g.lower(),
                                                    "lucro": profit_g,
                                                    "profit_estimate": profit_g,
                                                    "session_profit": st_g.session_profit,
                                                    "stop_win": st_g.stop_win_target,
                                                    "stop_loss": st_g.stop_loss_target,
                                                    "stage": "trade_result",
                                                    "message": msg_g,
                                                    "result_source": "iq_api",
                                                },
                                                signal_ctx,
                                                "MT5 (Gale)",
                                            )
                                            _emit_panel_status_event(
                                                "strategy_updated",
                                                _strategy_next_hand_message(
                                                    str(getattr(st_g, "next_step_description", "") or ""),
                                                    float(getattr(st_g, "current_stake", 0.0) or 0.0),
                                                ),
                                                signal_ctx,
                                                "MT5 (Gale)",
                                                trade_id=trade_id,
                                                iq_symbol=symbol,
                                                direction=direction,
                                                result=result_g,
                                                is_gale=True,
                                            )
                                        else:
                                            logger.warning(
                                                "IQ API Gale 1: resultado indefinido order_id=%s err=%s",
                                                getattr(finished_g, "order_id", None),
                                                getattr(finished_g, "error", ""),
                                            )
                                    else:
                                        err_g = getattr(gale_order, "error", "ordem_invalida") if gale_order else "falha"
                                        logger.warning("IQ API Gale 1: ordem recusada (%s).", err_g)
                        else:
                            logger.warning(
                                "IQ API: resultado indefinido order_id=%s err=%s",
                                getattr(finished, "order_id", None),
                                getattr(finished, "error", ""),
                            )
                            try:
                                bot._reset_strategy_after_unknown()
                            except Exception:
                                pass
                        _clear_pending_signals()
                        return

                    if allow_overlap_trades:
                        expiry_seconds_async = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                        if expiry_seconds_async <= 0:
                            expiry_seconds_async = int(getattr(config, "order_duration_seconds", 0) or 0)
                        if expiry_seconds_async <= 0:
                            expiry_seconds_async = 60
                        ready_at = float(time.monotonic()) + float(expiry_seconds_async)
                        pending_panel_trades.append(
                            {
                                "trade_id": str(trade_id),
                                "symbol": str(symbol),
                                "direction": str(direction),
                                "signal_ctx": dict(signal_ctx),
                                "stake_used": (None if stake_used is None else float(stake_used)),
                                "payout_rate": (None if payout_rate is None else float(payout_rate)),
                                "expiry_seconds": int(expiry_seconds_async),
                                "ready_at_monotonic": ready_at,
                                "next_poll_at_monotonic": ready_at,
                                "prefix": "MT5 Sobreposicao",
                            }
                        )
                        _emit_panel_status_event(
                            "trade_result_pending",
                            (
                                f"Trade executado em {symbol.upper()} {direction.upper()}. "
                                "Sobreposição ativa: o resultado sera consultado no painel após o vencimento."
                            ),
                            signal_ctx,
                            "MT5 Sobreposicao",
                            trade_id=trade_id,
                            iq_symbol=symbol,
                            direction=direction,
                            stake=(None if stake_used is None else float(stake_used)),
                            expiry_seconds=float(expiry_seconds_async),
                            is_gale=False,
                        )
                        logger.info(
                            "MT5 Sobreposicao: trade agendado para consulta no painel trade_id=%s symbol=%s direction=%s expiry=%ss.",
                            trade_id,
                            symbol.upper(),
                            direction,
                            int(expiry_seconds_async),
                        )
                        return
                    trade_open_dt = datetime.datetime.now()
                    if not use_puma_flow:
                        initial_monitor_delay = 3.0
                        logger.info(
                            "MT5: IQ/Bullex aguardando %.1fs apos CALL/PUT antes da primeira leitura do cronometro.",
                            float(initial_monitor_delay),
                        )
                        time.sleep(float(initial_monitor_delay))

                    logger.info("MT5: Iniciando monitoramento (Balão/Top Timer)...")
                    expected_dur = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                    if expected_dur <= 0:
                        expected_dur = int(getattr(config, "order_duration_seconds", 0) or 0)
                    if expected_dur <= 0:
                        expected_dur = 300
                    manual_recheck_delay_seconds = 2.0
                    monitor_retry_count = 0
                    result = None
                    result_source = ""
                    panel_result_obj = None
                    live_bias_state = None
                    early_gale_clicked = False
                    puma_entry_is_crypto_hybrid = False
                    gale1_early_enabled = False
                    gale1_crypto_early_s = 4
                    gale1_normal_early_s = 1
                    try:
                        gale1_early_enabled = bool(getattr(cfg_use.strategy_state, "gale1_enabled", True))
                        gale1_crypto_early_s, gale1_normal_early_s = _puma_gale1_early_thresholds_from_cfg(cfg_use)
                    except Exception:
                        gale1_early_enabled = True

                    while True:
                        if monitor_retry_count > 0:
                            logger.info(
                                "MT5: Recomeçando rotina de apuração do resultado após confirmação do usuário. Tentativa=%d trade_id=%s",
                                int(monitor_retry_count + 1),
                                trade_id,
                            )
                        _close_puma_live_bias_monitor(live_bias_state)
                        live_bias_state = None
                        early_gale_clicked = False
                        if use_puma_flow:
                            live_bias_state = _start_puma_live_bias_monitor(bot, symbol, direction)
                        start_wait = time.monotonic()
                        attempt = 0
                        timer_was_red = False
                        last_timer_txt = None
                        last_valid_timer_seconds = None
                        last_puma_timer_seconds = None
                        red_hits = 0
                        red_lost_hits = 0
                        red_started_at = 0.0
                        result_phase_started_at = 0.0
                        result_phase = False
                        panel_result_first_checked = False
                        panel_result_first_retry_at = 0.0
                        panel_result_first_retry_done = not bool(
                            getattr(bot._gui, "prefer_panel_result_first", False)
                        )
                        last_history_check_at = 0.0
                        last_status_log_at = 0.0
                        puma_zero_detected_at = 0.0
                        puma_history_not_before = 0.0
                        puma_history_attempts = 0
                        valid_timer_mode = False
                        result = None
                        result_source = ""
                        panel_result_obj = None
                        monitor_expected_dur = int(expected_dur)
                        initial_timer_txt = None
                        initial_timer_seconds = None
                        puma_timer_not_before = 0.0
                        if use_puma_flow and float(puma_timer_read_delay_seconds) > 0.0:
                            puma_timer_not_before = float(start_wait) + float(puma_timer_read_delay_seconds)
                            logger.info(
                                "MT5: PUMA aguardando %ss apos abertura antes de ler o cronometro (evita ler trade anterior).",
                                int(puma_timer_read_delay_seconds),
                            )
                            while float(time.monotonic()) < float(puma_timer_not_before):
                                _tick_puma_live_bias_monitor(bot, live_bias_state)
                                if gale1_early_enabled and use_puma_flow:
                                    early = _try_puma_early_bias_result(
                                        bot,
                                        live_bias_state,
                                        direction=direction,
                                        gale1_enabled=True,
                                        allow_reentry_click=True,
                                        crypto_early_seconds=gale1_crypto_early_s,
                                        normal_early_seconds=gale1_normal_early_s,
                                    )
                                    if early and early.get("result") in ("win", "loss"):
                                        result = str(early["result"])
                                        result_source = str(early.get("result_source") or "live_bias_early")
                                        early_gale_clicked = bool(early.get("early_gale_clicked"))
                                        if early.get("is_crypto_hybrid"):
                                            puma_entry_is_crypto_hybrid = True
                                        break
                                remain = max(0.0, float(puma_timer_not_before) - float(time.monotonic()))
                                if (float(time.monotonic()) - float(last_status_log_at)) >= 10.0:
                                    last_status_log_at = float(time.monotonic())
                                    logger.info(
                                        "MT5: PUMA aguardando liberacao da leitura do cronometro... faltam~%ds",
                                        int(round(remain)),
                                    )
                                bias_poll = (
                                    0.10
                                    if isinstance(live_bias_state, dict) and live_bias_state.get("enabled")
                                    else 1.0
                                )
                                time.sleep(min(float(bias_poll), max(0.15, remain)))
                            if result in ("win", "loss"):
                                if isinstance(live_bias_state, dict) and live_bias_state.get("is_crypto_hybrid"):
                                    puma_entry_is_crypto_hybrid = True
                                break
                        if not single_active_timer_ocr_disabled:
                            initial_timer_txt = bot._read_timer_text()
                            initial_timer_seconds = _parse_timer_text_seconds(initial_timer_txt)
                            if initial_timer_seconds is not None:
                                monitor_expected_dur = max(15, int(initial_timer_seconds))
                            if use_puma_flow and initial_timer_seconds is not None:
                                monitor_expected_dur = max(int(monitor_expected_dur), int(initial_timer_seconds))
                                last_puma_timer_seconds = int(initial_timer_seconds)
                                last_valid_timer_seconds = int(initial_timer_seconds)
                        grace_after_expiry = 120
                        manual_result_not_before = (
                            float(start_wait)
                            + float(monitor_expected_dur)
                            + float(manual_single_active_result_buffer_seconds)
                        )
                        max_wait = int(
                            max(
                                120,
                                min(
                                    1800,
                                    monitor_expected_dur
                                    + grace_after_expiry
                                    + (int(manual_single_active_result_buffer_seconds) if single_active_use_internal_result_timer else 0),
                                ),
                            )
                        )
                        end_deadline = float(start_wait) + float(max_wait)
                        panel_cfg_current = getattr(getattr(cfg_use, "api", None), "panel", None)
                        fallback_delay_seconds = max(
                            0.0,
                            float(getattr(panel_cfg_current, "result_fallback_delay_seconds", 12.0) or 12.0),
                        )
                        panel_fallback_not_before = (
                            manual_result_not_before + float(fallback_delay_seconds)
                            if single_active_use_internal_result_timer
                            else float(start_wait) + float(monitor_expected_dur) + float(fallback_delay_seconds)
                        )
                        if single_active_use_internal_result_timer:
                            logger.info(
                                "MT5: Modo ativo unico configurado com cronometro interno. Sem OCR de cronometro; verificacao do resultado inicia apos %ds + %ds.",
                                int(monitor_expected_dur),
                                int(manual_single_active_result_buffer_seconds),
                            )
                        elif initial_timer_seconds is None:
                            logger.warning(
                                "MT5: Cronometro inicial ausente/invalido (%s). Emitindo 5 bipes e mantendo fallback de monitoramento.",
                                str(initial_timer_txt or "<vazio>"),
                            )
                            logger.info(
                                "MT5: Modo monitoramento= %s",
                                "fallback_tempo_maximo_puma" if use_puma_flow else "fallback_vermelho",
                            )
                            if monitor_retry_count <= 0:
                                _beep_n(5, freq=1500, duration_ms=180)
                        else:
                            valid_timer_mode = True
                            if use_puma_flow:
                                logger.info("MT5: Modo monitoramento= cronometro_total_puma")
                                logger.info(
                                    "MT5: Cronometro total inicial valido: %s (%ds). Busca no histórico inicia quando o contador estiver proximo de zero.",
                                    str(initial_timer_txt),
                                    int(initial_timer_seconds),
                                )
                            else:
                                logger.info("MT5: Modo monitoramento= timer_valido")
                                logger.info(
                                    "MT5: Cronometro inicial valido: %s (%ds). Busca de resultado so inicia apos vermelho<=30s + 30s.",
                                    str(initial_timer_txt),
                                    int(initial_timer_seconds),
                                )

                        while time.monotonic() < end_deadline:
                            attempt += 1
                            prev_puma_timer_seconds = last_puma_timer_seconds
                            timer_txt = None
                            timer_seconds = None
                            is_red = False
                            red_ready = False

                            if single_active_timer_ocr_disabled:
                                pass
                            elif use_puma_flow and puma_history_not_before > 0.0:
                                timer_txt = None
                                timer_seconds = None
                            elif use_puma_flow and puma_timer_not_before > 0.0 and float(time.monotonic()) < float(puma_timer_not_before):
                                timer_txt = None
                                timer_seconds = None
                            else:
                                timer_txt = bot._read_timer_text()
                                timer_seconds = _parse_timer_text_seconds(timer_txt)
                                if timer_seconds is not None:
                                    last_valid_timer_seconds = int(timer_seconds)
                                    last_puma_timer_seconds = int(timer_seconds)
                                if timer_txt and timer_txt != last_timer_txt:
                                    last_timer_txt = timer_txt
                                    if timer_seconds is not None:
                                        logger.info("MT5: Cronômetro detectado: %s", timer_txt)
                                    else:
                                        logger.warning("MT5: Cronômetro lido em formato invalido: %s", timer_txt)
                            elapsed = time.monotonic() - start_wait
    
                            if single_active_use_internal_result_timer:
                                trade_over_grace = elapsed >= float(
                                    monitor_expected_dur + manual_single_active_result_buffer_seconds
                                )
                            elif single_active_timer_ocr_disabled:
                                trade_over_grace = elapsed >= float(monitor_expected_dur + 60)
                            elif use_puma_flow:
                                timer_gate_seconds = timer_seconds if timer_seconds is not None else last_valid_timer_seconds
                                if (
                                    valid_timer_mode
                                    and puma_zero_detected_at <= 0.0
                                    and timer_seconds is not None
                                    and prev_puma_timer_seconds is not None
                                    and int(prev_puma_timer_seconds) <= 90
                                    and int(timer_seconds) >= int(prev_puma_timer_seconds) + 45
                                ):
                                    timer_was_red = True
                                    puma_zero_detected_at = float(time.monotonic())
                                    puma_history_not_before = (
                                        float(puma_zero_detected_at) + float(puma_result_history_delay_seconds)
                                    )
                                    logger.info(
                                        "MT5: PUMA detectou reset do cronômetro (%ss -> %ss). Trade anterior considerado encerrado; aguardando %ss para consultar histórico.",
                                        int(prev_puma_timer_seconds),
                                        int(timer_seconds),
                                        int(puma_result_history_delay_seconds),
                                    )
                                if valid_timer_mode and timer_gate_seconds is not None and timer_gate_seconds < 3:
                                    timer_was_red = True
                                    if puma_zero_detected_at <= 0.0:
                                        puma_zero_detected_at = float(time.monotonic())
                                        puma_history_not_before = (
                                            float(puma_zero_detected_at) + float(puma_result_history_delay_seconds)
                                        )
                                        logger.info(
                                            "MT5: PUMA cronômetro na janela final (%s). Parando leitura do cronômetro e aguardando %ss antes de buscar resultado no histórico.",
                                            str(timer_txt or f"{int(timer_gate_seconds)}s"),
                                            int(puma_result_history_delay_seconds),
                                        )
                                if puma_history_not_before > 0.0 and float(time.monotonic()) >= float(puma_history_not_before):
                                    red_ready = True
                            else:
                                try:
                                    is_red = bool(bot._detect_top_timer_is_red())
                                except Exception:
                                    is_red = False
                                if is_red:
                                    red_hits += 1
                                    red_lost_hits = 0
                                    if (not timer_was_red) and red_hits >= 2:
                                        timer_was_red = True
                                        if (not valid_timer_mode) and red_started_at <= 0.0:
                                            red_started_at = float(time.monotonic())
                                        logger.info("MT5: Cronômetro superior está VERMELHO (contagem regressiva).")
                                else:
                                    red_hits = 0
                                    if timer_was_red:
                                        red_lost_hits += 1
                                if valid_timer_mode:
                                    timer_gate_seconds = timer_seconds if timer_seconds is not None else last_valid_timer_seconds
                                    if is_red and timer_gate_seconds is not None and timer_gate_seconds <= 30 and red_started_at <= 0.0:
                                        red_started_at = float(time.monotonic())
                                        logger.info(
                                            "MT5: Cronometro vermelho com <=30s detectado (%s). Aguardando 30s para iniciar busca de resultado.",
                                            str(timer_txt or f"{int(timer_gate_seconds)}s"),
                                        )
                                    red_ready = (red_started_at > 0.0) and ((time.monotonic() - float(red_started_at)) >= 30.0)
                                else:
                                    red_ready = bool(timer_was_red) and (red_started_at > 0.0) and ((time.monotonic() - float(red_started_at)) >= 30.0)
                            trade_over = elapsed >= float(monitor_expected_dur)
                            if single_active_use_internal_result_timer:
                                pass
                            elif use_puma_flow:
                                trade_over_grace = (not valid_timer_mode) and (elapsed >= float(monitor_expected_dur + 60))
                            else:
                                trade_over_grace = elapsed >= float(monitor_expected_dur + 60)
                            if (not result_phase) and (time.monotonic() - float(last_status_log_at)) >= 30.0:
                                last_status_log_at = float(time.monotonic())
                                rem = max(0, int(float(monitor_expected_dur) - float(elapsed)))
                                rem_display = int(timer_seconds) if timer_seconds is not None else int(rem)
                                if single_active_use_internal_result_timer:
                                    rem_manual = max(
                                        0,
                                        int(round(float(manual_result_not_before) - float(time.monotonic()))),
                                    )
                                    logger.info(
                                        "MT5: modo ativo unico com cronometro interno. Aguardando %ds para iniciar a verificacao do resultado.",
                                        int(rem_manual),
                                    )
                                elif use_puma_flow:
                                    if timer_seconds is not None:
                                        logger.info(
                                            "MT5: PUMA aguardando cronômetro total encerrar... faltam~%ds (OCR=%s).",
                                            int(rem_display),
                                            str(timer_txt),
                                        )
                                    else:
                                        logger.info(
                                            "MT5: PUMA aguardando cronômetro total encerrar... faltam~%ds.",
                                            int(rem_display),
                                        )
                                    if puma_history_not_before > 0.0 and (not red_ready):
                                        wait_hist = max(0, int(round(float(puma_history_not_before) - float(time.monotonic()))))
                                        logger.info(
                                            "MT5: PUMA cronômetro zerado. Aguardando %ds para consultar histórico.",
                                            int(wait_hist),
                                        )
                                elif red_started_at > 0.0 and (not red_ready):
                                    waited = max(0, int(time.monotonic() - float(red_started_at)))
                                    logger.info(
                                        "MT5: Gatilho do cronometro detectado. Aguardando janela minima (30s). waited=%ds faltam=%ds p/ habilitar verificacao.",
                                        int(waited),
                                        max(0, 30 - int(waited)),
                                    )
                                elif valid_timer_mode and timer_was_red:
                                    if timer_seconds is not None:
                                        logger.info(
                                            "MT5: Cronometro vermelho detectado, aguardando atingir <=30s. leitura=%s.",
                                            str(timer_txt),
                                        )
                                    else:
                                        logger.info("MT5: Cronometro vermelho detectado, mas OCR do tempo esta invalido.")
                                elif not timer_was_red:
                                    if timer_seconds is not None:
                                        logger.info(
                                            "MT5: Aguardando cronometro ficar vermelho... faltam~%ds p/ expiracao (OCR=%s).",
                                            int(rem_display),
                                            str(timer_txt),
                                        )
                                    else:
                                        logger.info("MT5: Aguardando cronometro ficar vermelho... faltam~%ds p/ expiracao.", int(rem_display))
                            should_start_result_phase = (
                                trade_over_grace
                                if single_active_timer_ocr_disabled
                                else (red_ready or trade_over_grace)
                            )
                            if (not result_phase) and should_start_result_phase:
                                result_phase = True
                                result_phase_started_at = float(time.monotonic())
                                _close_puma_live_bias_monitor(live_bias_state)
                                live_bias_state = None
                                if monitor_retry_count > 0:
                                    logger.info(
                                        "MT5: Trade finalmente encerrou. Recomeçando a rotina de apuração do resultado trade_id=%s",
                                        trade_id,
                                    )
                                if trade_over_grace and (not red_ready):
                                    logger.warning(
                                        "MT5: Tempo maximo do trade excedido em mais de %ss (expiracao=%ds). Iniciando verificacao de resultado por fallback.",
                                        "60",
                                        int(monitor_expected_dur),
                                    )
                                elif single_active_use_internal_result_timer:
                                    logger.info("MT5: Janela de verificacao habilitada. modo=cronometro_interno_manual")
                                elif single_active_timer_ocr_disabled:
                                    logger.info("MT5: Janela de verificacao habilitada. modo=temporizador_sem_ocr")
                                elif use_puma_flow:
                                    logger.info("MT5: Janela de verificacao habilitada. modo=historico_puma")
                                else:
                                    logger.info(
                                        "MT5: Janela de verificacao habilitada. modo=%s",
                                        "timer_valido" if valid_timer_mode else "fallback_vermelho",
                                    )
    
                            if result_phase:
                                if not panel_result_first_checked:
                                    panel_result_first_checked = True
                                    panel_res_first, panel_result_obj = _try_result_from_panel_first(
                                        trade_id,
                                        symbol,
                                        direction,
                                        signal_ctx,
                                        "MT5",
                                    )
                                    if panel_res_first in ("win", "loss", "draw"):
                                        result = panel_res_first
                                        panel_source = ""
                                        if isinstance(panel_result_obj, dict):
                                            panel_source = str(
                                                panel_result_obj.get("effective_result_source") or ""
                                            ).strip().lower()
                                        result_source = ("panel_" + panel_source) if panel_source else "panel"
                                        break
                                    panel_result_first_retry_at, panel_result_first_retry_done = _schedule_panel_first_retry(
                                        "MT5",
                                        panel_result_obj,
                                    )
                                elif (
                                    not panel_result_first_retry_done
                                    and float(time.monotonic()) >= float(panel_result_first_retry_at)
                                ):
                                    panel_result_first_retry_done = True
                                    panel_res_first, panel_result_obj = _try_result_from_panel_first(
                                        trade_id,
                                        symbol,
                                        direction,
                                        signal_ctx,
                                        "MT5",
                                    )
                                    if panel_res_first in ("win", "loss", "draw"):
                                        result = panel_res_first
                                        panel_source = ""
                                        if isinstance(panel_result_obj, dict):
                                            panel_source = str(
                                                panel_result_obj.get("effective_result_source") or ""
                                            ).strip().lower()
                                        result_source = ("panel_" + panel_source) if panel_source else "panel"
                                        break
                                if (
                                    panel_result_first_checked
                                    and (not panel_result_first_retry_done)
                                    and float(time.monotonic()) < float(panel_result_first_retry_at)
                                ):
                                    if attempt % 5 == 0:
                                        logger.info(
                                            "MT5: aguardando nova consulta ao painel antes da leitura local... faltam=%ds",
                                            max(
                                                0,
                                                int(round(float(panel_result_first_retry_at) - float(time.monotonic()))),
                                            ),
                                        )
                                    time.sleep(1.0)
                                    continue
                                if use_puma_flow:
                                    now_mono = float(time.monotonic())
                                    hist_poll = float(puma_history_poll_interval_seconds)
                                    if (now_mono - float(last_history_check_at)) >= hist_poll:
                                        last_history_check_at = now_mono
                                        puma_history_attempts += 1
                                        hist_res = _try_result_from_history(trade_id, symbol, "MT5")
                                        if hist_res in ("win", "loss"):
                                            result = hist_res
                                            result_source = "broker_history"
                                            break
                                    if puma_history_attempts >= 20 or (time.monotonic() - float(result_phase_started_at)) >= 40.0:
                                        break
                                else:
                                    visual_res = bot._detect_visual_result(bot._gui)
                                    if visual_res:
                                        logger.info("MT5: Balão detectado (%s) na tentativa %d.", visual_res.upper(), attempt)
                                        result = visual_res
                                        result_source = "broker_balloon"
                                        break
                                    if (time.monotonic() - float(result_phase_started_at)) >= 70.0:
                                        break
                            
                            if attempt % 5 == 0:
                                logger.info("MT5: Monitorando trade... (%ds decorridos)", int(time.monotonic() - start_wait))

                            if (not result_phase) and use_puma_flow:
                                _tick_puma_live_bias_monitor(bot, live_bias_state)
                                if gale1_early_enabled:
                                    early = _try_puma_early_bias_result(
                                        bot,
                                        live_bias_state,
                                        direction=direction,
                                        gale1_enabled=True,
                                        allow_reentry_click=True,
                                        crypto_early_seconds=gale1_crypto_early_s,
                                        normal_early_seconds=gale1_normal_early_s,
                                    )
                                    if early and early.get("result") in ("win", "loss"):
                                        result = str(early["result"])
                                        result_source = str(early.get("result_source") or "live_bias_early")
                                        early_gale_clicked = bool(early.get("early_gale_clicked"))
                                        if early.get("is_crypto_hybrid"):
                                            puma_entry_is_crypto_hybrid = True
                                        break

                            if result_phase:
                                sleep_s = 1.0
                            elif timer_was_red or is_red:
                                sleep_s = 1.0
                            elif use_puma_flow and isinstance(live_bias_state, dict) and live_bias_state.get("enabled"):
                                sleep_s = 0.10
                            else:
                                sleep_s = 2.0
                            time.sleep(float(sleep_s))

                        if isinstance(live_bias_state, dict) and live_bias_state.get("is_crypto_hybrid"):
                            puma_entry_is_crypto_hybrid = True
                        _close_puma_live_bias_monitor(live_bias_state)
                        live_bias_state = None

                        if not result:
                            if not use_puma_flow:
                                try:
                                    tag = f"{trade_id}_t{int(time.time())}"
                                    res_dbg = bot._detect_result_balloon_cv_only(bot._gui, debug_tag=tag)
                                    if res_dbg:
                                        result = res_dbg
                                        result_source = "broker_balloon_cv"
                                except Exception:
                                    pass
    
                        if not result:
                            hist_result = _try_result_from_history(trade_id, symbol, "MT5")
                            if hist_result in ("win", "loss"):
                                result = hist_result
                                result_source = "broker_history"
    
                        if not result:
                            logger.warning(
                                "MT5: Falha na leitura da corretora apos balão e histórico. Iniciando fallback no painel."
                            )
                            panel_res, panel_result_obj = _try_result_from_panel(
                                trade_id,
                                symbol,
                                direction,
                                signal_ctx,
                                "MT5",
                                fallback_not_before_monotonic=panel_fallback_not_before,
                            )
                            if panel_res in ("win", "loss", "draw"):
                                result = panel_res
                                panel_source = ""
                                if isinstance(panel_result_obj, dict):
                                    panel_source = str(panel_result_obj.get("effective_result_source") or "").strip().lower()
                                result_source = ("panel_" + panel_source) if panel_source else "panel"
                            elif panel_res == "unknown":
                                logger.warning("MT5: painel retornou UNKNOWN; solicitando confirmação manual ao usuário.")
    
                        if not result:
                            try:
                                g = bot._gui
                                if bool(getattr(g, "manual_result_prompt_enabled", True)):
                                    timeout_s = float(getattr(g, "manual_result_prompt_timeout_seconds", 120.0) or 120.0)
                                    logger.warning(
                                        "MT5: Resultado não confirmado. Exibindo confirmação manual (até %.0fs)...",
                                        float(timeout_s),
                                    )
                                    manual = _prompt_manual_result(trade_id, symbol, direction, timeout_s)
                                    if manual in ("win", "loss"):
                                        result = manual
                                        result_source = "manual_prompt"
                                    elif manual == "not_finished":
                                        logger.warning(
                                            "MT5: Usuário informou que o trade ainda não finalizou trade_id=%s signal_key=%s",
                                            trade_id,
                                            str(signal_ctx.get("signal_key") or "").strip() or "-",
                                        )
                                        logger.info(
                                            "MT5: Voltando ao modo de monitoramento do trade por %.1fs antes da nova checagem.",
                                            float(manual_recheck_delay_seconds),
                                        )
                                        time.sleep(float(manual_recheck_delay_seconds))
                                        monitor_retry_count += 1
                                        continue
                            except Exception:
                                pass
    
                        if result in ("win", "loss"):
                            logger.info(
                                "MT5: resultado final escolhido=%s source=%s trade_id=%s signal_key=%s",
                                result.upper(),
                                result_source or "broker",
                                trade_id,
                                str(signal_ctx.get("signal_key") or "").strip() or "-",
                            )
                            _beep_result(result)
                            bot._update_strategy_after_result(result, stake_used=float(stake_used), is_gale=False)
    
                            from .config import load_config
    
                            updated_cfg = load_config(args.config)
                            st = updated_cfg.strategy_state
    
                            used = float(stake_used) if stake_used is not None else float(st.current_stake)
                            pr = payout_rate if payout_rate is not None else float(updated_cfg.payout or 0.85)
                            profit_val = (float(used) * float(pr)) if result == "win" else -float(used)
                            result_msg = (
                                f"Resultado confirmado na {_result_source_label(result_source)}: "
                                f"{result.upper()} em {symbol.upper()}."
                            )
    
                            if not result_source.startswith("panel"):
                                _emit_panel_status_event(
                                    "trade_result",
                                    result_msg,
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    result=result,
                                    result_source=result_source or "broker",
                                    is_gale=False,
                                )
                                _emit_panel_trade_event(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": result,
                                        "is_gale": False,
                                        "status": "fechado / " + result.lower(),
                                        "lucro": profit_val,
                                        "profit_estimate": profit_val,
                                        "session_profit": st.session_profit,
                                        "stop_win": st.stop_win_target,
                                        "stop_loss": st.stop_loss_target,
                                        "stage": "trade_result",
                                        "message": result_msg,
                                        "result_source": result_source or "broker",
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            else:
                                logger.info("MT5: resultado vindo do painel será usado apenas internamente; não será reenviado ao painel.")
                                _emit_panel_status_event(
                                    "trade_result_fallback",
                                    f"Leitura local falhou. Resultado confirmado via painel/MetaTrader: {result.upper()} em {symbol.upper()}.",
                                    signal_ctx,
                                    "MT5",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    result=result,
                                    result_source=result_source or "panel",
                                    is_gale=False,
                                )
                            _emit_panel_status_event(
                                "strategy_updated",
                                _strategy_next_hand_message(
                                    str(getattr(st, "next_step_description", "") or ""),
                                    float(getattr(st, "current_stake", 0.0) or 0.0),
                                ),
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                result=result,
                                next_step_description=str(getattr(st, "next_step_description", "") or ""),
                                next_stake=float(getattr(st, "current_stake", 0.0) or 0.0),
                                is_gale=False,
                            )
                            _dismiss_notification_cards("MT5")
    
                            try:
                                stop_hit, stop_reason = _strategy_should_skip_new_entries(st)
                                if stop_hit:
                                    logger.warning(
                                        "MT5: Meta atingida (%s). Ignorando próximos sinais até religar/próximo dia.",
                                        stop_reason or "meta",
                                    )
                                    _clear_pending_signals()
                                    return
                            except Exception:
                                pass
    
                            if result == "loss":
                                try:
                                    live_cfg_after = load_config(args.config)
                                    st_after = live_cfg_after.strategy_state
                                    gale1_ok = bool(getattr(st_after, "gale1_enabled", True))
                                except Exception:
                                    live_cfg_after = None
                                    st_after = None
                                    gale1_ok = True

                                if not gale1_ok:
                                    logger.info("MT5: LOSS confirmado. Re-entrada (Gale 1) desativada nas estratégias.")
                                    return

                                logger.info("MT5: LOSS confirmado. Executando Re-entrada (Gale 1)...")
                                logger.info("MT5 (Gale): mantendo ativo atual (sem reabrir) para Re-entrada.")

                                finish_time_gale = None
                                if not single_active_skip_expiry_selection:
                                    finish_time_gale = bot._find_expiry_finish_time(bot._gui)

                                _emit_panel_trade_event(
                                    "trade_started",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "status": "gale_1_iniciado",
                                        "is_gale": True,
                                        "gale_step": 1,
                                        "stage": "trade_started",
                                        "message": f"Gale 1 iniciado para {symbol.upper()} {direction.upper()}.",
                                    },
                                    signal_ctx,
                                    "MT5 (Gale)",
                                )

                                _emit_panel_trade_event(
                                    "trade_opened",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "status": "gale 1",
                                        "is_gale": True,
                                        "gale_step": 1,
                                    },
                                    signal_ctx,
                                    "MT5 (Gale)",
                                )

                                stake_gale_used = float(stake_used) if stake_used is not None else None
                                # PUMA + Gale1: não altera valor/tempo — só cliques (já feitos no early ou agora).
                                # Demais brokers: reentrada = mão que deu LOSS + bônus %.
                                if not use_puma_flow:
                                    try:
                                        from .gui_bot import _gale1_stake_bonus_percent, _gale1_stake_from_loss

                                        bonus_pct = 20.0
                                        if st_after is not None:
                                            bonus_pct = float(_gale1_stake_bonus_percent(st_after))
                                        loss_hand_stake = None
                                        if stake_used is not None and float(stake_used) > 0:
                                            loss_hand_stake = float(stake_used)
                                        if loss_hand_stake is None and st_after is not None:
                                            try:
                                                cur = float(getattr(st_after, "current_stake", 0.0) or 0.0)
                                            except Exception:
                                                cur = 0.0
                                            level_up = str(
                                                getattr(st_after, "soros_gale_level_up_on", "every_loss") or "every_loss"
                                            ).strip().lower()
                                            if level_up in {"gale_loss_only", "gale_only", "only_gale", "somente_gale"} and cur > 0:
                                                stake_gale_used = float(cur)
                                                loss_hand_stake = None
                                            elif cur > 0 and bonus_pct > 0:
                                                loss_hand_stake = float(cur) / (1.0 + bonus_pct / 100.0)
                                            elif cur > 0:
                                                loss_hand_stake = float(cur)
                                        if loss_hand_stake is not None and float(loss_hand_stake) > 0:
                                            stake_gale_used = float(
                                                _gale1_stake_from_loss(float(loss_hand_stake), float(bonus_pct))
                                            )
                                            logger.info(
                                                "MT5 (Gale): stake da reentrada = mão $ %.2f + %.0f%% => $ %.2f",
                                                float(loss_hand_stake),
                                                float(bonus_pct),
                                                float(stake_gale_used),
                                            )
                                    except Exception:
                                        logger.exception("MT5 (Gale): falha ao calcular stake mão+bônus; usando fallback.")
                                else:
                                    logger.info(
                                        "PUMA (Gale): mantendo valor/tempo atuais (stake contábil=$ %.2f).",
                                        float(stake_gale_used or 0.0),
                                    )
                                payout_gale = None
                                try:
                                    live_cfg_g = live_cfg_after if live_cfg_after is not None else load_config(args.config)
                                except Exception:
                                    live_cfg_g = None
                                if live_cfg_g is not None:
                                    try:
                                        payout_gale = float(live_cfg_g.payout or 0.85)
                                    except Exception:
                                        payout_gale = 0.85
                                if stake_gale_used is None:
                                    try:
                                        stake_gale_used = float(live_cfg_g.gui.stake_value) if live_cfg_g is not None else None
                                    except Exception:
                                        stake_gale_used = None
                                try:
                                    if use_puma_flow:
                                        if early_gale_clicked:
                                            logger.info(
                                                "PUMA (Gale): reentrada já aplicada com 2 cliques antecipados em %s.",
                                                direction.upper(),
                                            )
                                        else:
                                            logger.info(
                                                "PUMA (Gale): 2 cliques em %s sem alterar valor/tempo.",
                                                direction.upper(),
                                            )
                                            bot._click_trade_direction(direction, clicks=2)
                                    elif single_active_mode_enabled and single_active_skip_asset_selection:
                                        logger.info(
                                            "MT5 (Gale): %s em modo ativo unico; mantendo o ativo atual, preparando %s e clicando em %s.",
                                            ("PUMA" if use_puma_flow else "IQ"),
                                            ("somente valor" if single_active_prepare_value_mode else "tempo + valor"),
                                            direction.upper(),
                                        )
                                        if single_active_prepare_value_mode:
                                            stake_gale_used = float(
                                                bot._prepare_trade_value_only(stake_override=stake_gale_used)
                                            )
                                        else:
                                            stake_gale_used = float(
                                                bot._prepare_trade_current_asset_only(stake_override=stake_gale_used)
                                            )
                                        bot._click_trade_direction(direction, stake_value=stake_gale_used)
                                    elif single_active_mode_enabled and single_active_prepare_value_mode:
                                        logger.info(
                                            "MT5 (Gale): ativo do sinal aberto; pulando selecao de tempo e preparando somente valor antes do clique em %s.",
                                            direction.upper(),
                                        )
                                        stake_gale_used = float(
                                            bot._prepare_trade_value_only(stake_override=stake_gale_used)
                                        )
                                        bot._click_trade_direction(direction, stake_value=stake_gale_used)
                                    else:
                                        stake_gale_used = float(bot._execute_trade(direction, stake_override=stake_gale_used))
                                except RuntimeError as e:
                                    if "expiry_option_unavailable:" in str(e):
                                        reason = str(e).strip()
                                        cancel_msg = _expiry_cancel_message(symbol, reason)
                                        logger.warning(
                                            "MT5 (Gale) CANCELADO: não foi possível selecionar a expiração (%s).",
                                            reason,
                                        )
                                        try:
                                            _emit_panel_status_event(
                                                "trade_cancelled",
                                                cancel_msg,
                                                signal_ctx,
                                                "MT5 (Gale)",
                                                trade_id=trade_id,
                                                iq_symbol=symbol,
                                                direction=direction,
                                                result="cancelled",
                                                cancel_reason=reason,
                                                is_gale=True,
                                                gale_step=1,
                                            )
                                            _emit_panel_trade_event(
                                                "trade_result",
                                                {
                                                    "trade_id": trade_id,
                                                    "iq_symbol": symbol,
                                                    "direction": direction,
                                                    "result": "cancelled",
                                                    "is_gale": True,
                                                    "gale_step": 1,
                                                    "status": f"cancelado / {reason}",
                                                    "lucro": 0.0,
                                                    "profit_estimate": 0.0,
                                                    "stage": "trade_cancelled",
                                                    "message": cancel_msg,
                                                    "cancel_reason": reason,
                                                },
                                                signal_ctx,
                                                "MT5 (Gale)",
                                            )
                                        except Exception:
                                            pass
                                        _clear_pending_signals()
                                        return
                                    raise
    
                                _emit_panel_status_event(
                                    "trade_executed",
                                    f"Gale 1 enviado para {symbol.upper()} {direction.upper()}. Aguardando resultado.",
                                    signal_ctx,
                                    "MT5 (Gale)",
                                    trade_id=trade_id,
                                    iq_symbol=symbol,
                                    direction=direction,
                                    stake=(None if stake_gale_used is None else float(stake_gale_used)),
                                    is_gale=True,
                                    gale_step=1,
                                )
                                _emit_panel_trade_event(
                                    "trade_executed",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "entry_at": time.time(),
                                        "stake": (None if stake_gale_used is None else float(stake_gale_used)),
                                        "expiry_seconds": float(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                                        "status": "gale_1_executado",
                                        "is_gale": True,
                                        "gale_step": 1,
                                        "stage": "trade_executed",
                                        "message": f"Gale 1 executado em {symbol.upper()} {direction.upper()}.",
                                    },
                                    signal_ctx,
                                    "MT5 (Gale)",
                                )
                                trade_open_dt_gale = datetime.datetime.now()
                                if not use_puma_flow:
                                    initial_monitor_delay_gale = 3.0
                                    logger.info(
                                        "MT5 (Gale): IQ/Bullex aguardando %.1fs apos CALL/PUT antes da primeira leitura do cronometro.",
                                        float(initial_monitor_delay_gale),
                                    )
                                    time.sleep(float(initial_monitor_delay_gale))
    
                                logger.info(
                                    "MT5 (Gale): Iniciando busca ativa de resultado (Balão/Top Timer)..."
                                )
                                final_res = None
                                final_res_source = ""
                                panel_result_obj_gale = None
                                expected_dur_gale = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                                if expected_dur_gale <= 0:
                                    expected_dur_gale = int(getattr(config, "order_duration_seconds", 0) or 0)
                                if expected_dur_gale <= 0:
                                    expected_dur_gale = 300
                                manual_recheck_delay_seconds_gale = 2.0
                                monitor_retry_count_gale = 0
                                live_bias_state_gale = None

                                while True:
                                    if monitor_retry_count_gale > 0:
                                        logger.info(
                                            "MT5 (Gale): Recomeçando rotina de apuração do resultado após confirmação do usuário. Tentativa=%d trade_id=%s",
                                            int(monitor_retry_count_gale + 1),
                                            trade_id,
                                        )
                                    _close_puma_live_bias_monitor(live_bias_state_gale)
                                    live_bias_state_gale = None
                                    if use_puma_flow:
                                        live_bias_state_gale = _start_puma_live_bias_monitor(bot, symbol, direction)
                                        if (
                                            isinstance(live_bias_state_gale, dict)
                                            and puma_entry_is_crypto_hybrid
                                        ):
                                            live_bias_state_gale["is_crypto_hybrid"] = True
                                    start_wait_gale = time.monotonic()
                                    final_res = None
                                    final_res_source = ""
                                    panel_result_obj_gale = None
                                    attempt_gale = 0
                                    timer_was_red_gale = False
                                    red_hits_gale = 0
                                    red_lost_hits_gale = 0
                                    red_started_at_gale = 0.0
                                    result_phase_started_at_gale = 0.0
                                    result_phase_gale = False
                                    panel_result_first_checked_gale = False
                                    panel_result_first_retry_at_gale = 0.0
                                    panel_result_first_retry_done_gale = not bool(
                                        getattr(bot._gui, "prefer_panel_result_first", False)
                                    )
                                    last_history_check_at_gale = 0.0
                                    last_status_log_at_gale = 0.0
                                    puma_zero_detected_at_gale = 0.0
                                    puma_history_not_before_gale = 0.0
                                    puma_history_attempts_gale = 0
                                    valid_timer_mode_gale = False
                                    last_timer_txt_gale = None
                                    last_valid_timer_seconds_gale = None
                                    last_puma_timer_seconds_gale = None
                                    monitor_expected_dur_gale = int(expected_dur_gale)
                                    initial_timer_txt_gale = None
                                    initial_timer_seconds_gale = None
                                    puma_timer_not_before_gale = 0.0
                                    if use_puma_flow and float(puma_timer_read_delay_seconds) > 0.0:
                                        puma_timer_not_before_gale = (
                                            float(start_wait_gale) + float(puma_timer_read_delay_seconds)
                                        )
                                        logger.info(
                                            "MT5 (Gale): PUMA aguardando %ss apos abertura antes de ler o cronometro.",
                                            int(puma_timer_read_delay_seconds),
                                        )
                                        while float(time.monotonic()) < float(puma_timer_not_before_gale):
                                            _tick_puma_live_bias_monitor(bot, live_bias_state_gale)
                                            remain = max(
                                                0.0,
                                                float(puma_timer_not_before_gale) - float(time.monotonic()),
                                            )
                                            if (float(time.monotonic()) - float(last_status_log_at_gale)) >= 10.0:
                                                last_status_log_at_gale = float(time.monotonic())
                                                logger.info(
                                                    "MT5 (Gale): PUMA aguardando liberacao da leitura do cronometro... faltam~%ds",
                                                    int(round(remain)),
                                                )
                                            bias_poll = (
                                                0.10
                                                if isinstance(live_bias_state_gale, dict)
                                                and live_bias_state_gale.get("enabled")
                                                else 1.0
                                            )
                                            time.sleep(min(float(bias_poll), max(0.15, remain)))
                                    if not single_active_timer_ocr_disabled:
                                        initial_timer_txt_gale = bot._read_timer_text()
                                        initial_timer_seconds_gale = _parse_timer_text_seconds(initial_timer_txt_gale)
                                        if initial_timer_seconds_gale is not None:
                                            monitor_expected_dur_gale = max(15, int(initial_timer_seconds_gale))
                                        if use_puma_flow and initial_timer_seconds_gale is not None:
                                            monitor_expected_dur_gale = max(
                                                int(monitor_expected_dur_gale),
                                                int(initial_timer_seconds_gale),
                                            )
                                            last_puma_timer_seconds_gale = int(initial_timer_seconds_gale)
                                            last_valid_timer_seconds_gale = int(initial_timer_seconds_gale)
                                    grace_after_expiry_gale = 120
                                    manual_result_not_before_gale = (
                                        float(start_wait_gale)
                                        + float(monitor_expected_dur_gale)
                                        + float(manual_single_active_result_buffer_seconds)
                                    )
                                    max_wait_gale = int(
                                        max(
                                            120,
                                            min(
                                                1800,
                                                monitor_expected_dur_gale
                                                + grace_after_expiry_gale
                                                + (
                                                    int(manual_single_active_result_buffer_seconds)
                                                    if single_active_use_internal_result_timer
                                                    else 0
                                                ),
                                            ),
                                        )
                                    )
                                    end_deadline_gale = float(start_wait_gale) + float(max_wait_gale)
                                    panel_fallback_not_before_gale = (
                                        manual_result_not_before_gale + float(fallback_delay_seconds)
                                        if single_active_use_internal_result_timer
                                        else float(start_wait_gale)
                                        + float(monitor_expected_dur_gale)
                                        + float(fallback_delay_seconds)
                                    )
                                    if single_active_use_internal_result_timer:
                                        logger.info(
                                            "MT5 (Gale): modo ativo unico configurado com cronometro interno. Sem OCR de cronometro; verificacao do resultado inicia apos %ds + %ds.",
                                            int(monitor_expected_dur_gale),
                                            int(manual_single_active_result_buffer_seconds),
                                        )
                                    elif initial_timer_seconds_gale is None:
                                        logger.warning(
                                            "MT5 (Gale): Cronometro inicial ausente/invalido (%s). Emitindo 5 bipes e mantendo fallback de monitoramento.",
                                            str(initial_timer_txt_gale or "<vazio>"),
                                        )
                                        logger.info(
                                            "MT5 (Gale): Modo monitoramento= %s",
                                            "fallback_tempo_maximo_puma" if use_puma_flow else "fallback_vermelho",
                                        )
                                        if monitor_retry_count_gale <= 0:
                                            _beep_n(5, freq=1500, duration_ms=180)
                                    else:
                                        valid_timer_mode_gale = True
                                        if use_puma_flow:
                                            logger.info("MT5 (Gale): Modo monitoramento= cronometro_total_puma")
                                            logger.info(
                                                "MT5 (Gale): Cronometro total inicial valido: %s (%ds). Busca no histórico inicia quando o contador estiver proximo de zero.",
                                                str(initial_timer_txt_gale),
                                                int(initial_timer_seconds_gale),
                                            )
                                        else:
                                            logger.info("MT5 (Gale): Modo monitoramento= timer_valido")
                                            logger.info(
                                                "MT5 (Gale): Cronometro inicial valido: %s (%ds). Busca de resultado so inicia apos vermelho<=30s + 30s.",
                                                str(initial_timer_txt_gale),
                                                int(initial_timer_seconds_gale),
                                            )
    
                                    while time.monotonic() < end_deadline_gale:
                                        attempt_gale += 1
                                        prev_puma_timer_seconds_gale = last_puma_timer_seconds_gale
                                        timer_txt = None
                                        timer_seconds_gale = None
                                        is_red_gale = False
                                        red_ready_gale = False

                                        if single_active_timer_ocr_disabled:
                                            pass
                                        elif use_puma_flow and puma_history_not_before_gale > 0.0:
                                            timer_txt = None
                                            timer_seconds_gale = None
                                        elif (
                                            use_puma_flow
                                            and puma_timer_not_before_gale > 0.0
                                            and float(time.monotonic()) < float(puma_timer_not_before_gale)
                                        ):
                                            timer_txt = None
                                            timer_seconds_gale = None
                                        else:
                                            timer_txt = bot._read_timer_text()
                                            timer_seconds_gale = _parse_timer_text_seconds(timer_txt)
                                            if timer_seconds_gale is not None:
                                                last_valid_timer_seconds_gale = int(timer_seconds_gale)
                                                last_puma_timer_seconds_gale = int(timer_seconds_gale)
                                            if timer_txt and timer_txt != last_timer_txt_gale:
                                                last_timer_txt_gale = timer_txt
                                                if timer_seconds_gale is not None:
                                                    logger.info("MT5 (Gale): Cronometro detectado: %s", timer_txt)
                                                else:
                                                    logger.warning("MT5 (Gale): Cronometro lido em formato invalido: %s", timer_txt)
                                        elapsed_gale = time.monotonic() - start_wait_gale
        
                                        if single_active_use_internal_result_timer:
                                            trade_over_grace_gale = elapsed_gale >= float(
                                                monitor_expected_dur_gale
                                                + manual_single_active_result_buffer_seconds
                                            )
                                        elif single_active_timer_ocr_disabled:
                                            trade_over_grace_gale = elapsed_gale >= float(
                                                monitor_expected_dur_gale + 60
                                            )
                                        elif use_puma_flow:
                                            timer_gate_seconds_gale = (
                                                timer_seconds_gale if timer_seconds_gale is not None else last_valid_timer_seconds_gale
                                            )
                                            if (
                                                valid_timer_mode_gale
                                                and puma_zero_detected_at_gale <= 0.0
                                                and timer_seconds_gale is not None
                                                and prev_puma_timer_seconds_gale is not None
                                                and int(prev_puma_timer_seconds_gale) <= 90
                                                and int(timer_seconds_gale) >= int(prev_puma_timer_seconds_gale) + 45
                                            ):
                                                timer_was_red_gale = True
                                                puma_zero_detected_at_gale = float(time.monotonic())
                                                puma_history_not_before_gale = (
                                                    float(puma_zero_detected_at_gale) + float(puma_result_history_delay_seconds)
                                                )
                                                logger.info(
                                                    "MT5 (Gale): PUMA detectou reset do cronômetro (%ss -> %ss). Trade anterior considerado encerrado; aguardando %ss para consultar histórico.",
                                                    int(prev_puma_timer_seconds_gale),
                                                    int(timer_seconds_gale),
                                                    int(puma_result_history_delay_seconds),
                                                )
                                            if valid_timer_mode_gale and timer_gate_seconds_gale is not None and timer_gate_seconds_gale < 3:
                                                timer_was_red_gale = True
                                                if puma_zero_detected_at_gale <= 0.0:
                                                    puma_zero_detected_at_gale = float(time.monotonic())
                                                    puma_history_not_before_gale = (
                                                        float(puma_zero_detected_at_gale) + float(puma_result_history_delay_seconds)
                                                    )
                                                    logger.info(
                                                        "MT5 (Gale): PUMA cronômetro na janela final (%s). Parando leitura do cronômetro e aguardando %ss antes de buscar resultado no histórico.",
                                                        str(timer_txt or f"{int(timer_gate_seconds_gale)}s"),
                                                        int(puma_result_history_delay_seconds),
                                                    )
                                            if puma_history_not_before_gale > 0.0 and float(time.monotonic()) >= float(puma_history_not_before_gale):
                                                red_ready_gale = True
                                        else:
                                            try:
                                                is_red_gale = bool(bot._detect_top_timer_is_red())
                                            except Exception:
                                                is_red_gale = False
                                            if is_red_gale:
                                                red_hits_gale += 1
                                                red_lost_hits_gale = 0
                                                if (not timer_was_red_gale) and red_hits_gale >= 2:
                                                    timer_was_red_gale = True
                                                    if (not valid_timer_mode_gale) and red_started_at_gale <= 0.0:
                                                        red_started_at_gale = float(time.monotonic())
                                                    logger.info("MT5 (Gale): Cronômetro superior está VERMELHO.")
                                            else:
                                                red_hits_gale = 0
                                                if timer_was_red_gale:
                                                    red_lost_hits_gale += 1
                                            if valid_timer_mode_gale:
                                                timer_gate_seconds_gale = (
                                                    timer_seconds_gale if timer_seconds_gale is not None else last_valid_timer_seconds_gale
                                                )
                                                if (
                                                    is_red_gale
                                                    and timer_gate_seconds_gale is not None
                                                    and timer_gate_seconds_gale <= 30
                                                    and red_started_at_gale <= 0.0
                                                ):
                                                    red_started_at_gale = float(time.monotonic())
                                                    logger.info(
                                                        "MT5 (Gale): Cronometro vermelho com <=30s detectado (%s). Aguardando 30s para iniciar busca de resultado.",
                                                        str(timer_txt or f"{int(timer_gate_seconds_gale)}s"),
                                                    )
                                                red_ready_gale = (red_started_at_gale > 0.0) and (
                                                    (time.monotonic() - float(red_started_at_gale)) >= 30.0
                                                )
                                            else:
                                                red_ready_gale = bool(timer_was_red_gale) and (red_started_at_gale > 0.0) and (
                                                    (time.monotonic() - float(red_started_at_gale)) >= 30.0
                                                )
                                        trade_over_gale = elapsed_gale >= float(monitor_expected_dur_gale)
                                        if single_active_use_internal_result_timer:
                                            pass
                                        elif single_active_timer_ocr_disabled:
                                            trade_over_grace_gale = elapsed_gale >= float(
                                                monitor_expected_dur_gale + 60
                                            )
                                        elif use_puma_flow:
                                            trade_over_grace_gale = (not valid_timer_mode_gale) and (
                                                elapsed_gale >= float(monitor_expected_dur_gale + 60)
                                            )
                                        else:
                                            trade_over_grace_gale = elapsed_gale >= float(monitor_expected_dur_gale + 60)
                                        if (not result_phase_gale) and (time.monotonic() - float(last_status_log_at_gale)) >= 30.0:
                                            last_status_log_at_gale = float(time.monotonic())
                                            rem = max(0, int(float(monitor_expected_dur_gale) - float(elapsed_gale)))
                                            rem_display = int(timer_seconds_gale) if timer_seconds_gale is not None else int(rem)
                                            if single_active_use_internal_result_timer:
                                                rem_manual_gale = max(
                                                    0,
                                                    int(
                                                        round(
                                                            float(manual_result_not_before_gale)
                                                            - float(time.monotonic())
                                                        )
                                                    ),
                                                )
                                                logger.info(
                                                    "MT5 (Gale): modo ativo unico com cronometro interno. Aguardando %ds para iniciar a verificacao do resultado.",
                                                    int(rem_manual_gale),
                                                )
                                            elif use_puma_flow:
                                                if timer_seconds_gale is not None:
                                                    logger.info(
                                                        "MT5 (Gale): PUMA aguardando cronômetro total encerrar... faltam~%ds (OCR=%s).",
                                                        int(rem_display),
                                                        str(timer_txt),
                                                    )
                                                else:
                                                    logger.info(
                                                        "MT5 (Gale): PUMA aguardando cronômetro total encerrar... faltam~%ds.",
                                                        int(rem_display),
                                                    )
                                                if puma_history_not_before_gale > 0.0 and (not red_ready_gale):
                                                    wait_hist = max(
                                                        0, int(round(float(puma_history_not_before_gale) - float(time.monotonic())))
                                                    )
                                                    logger.info(
                                                        "MT5 (Gale): PUMA cronômetro zerado. Aguardando %ds para consultar histórico.",
                                                        int(wait_hist),
                                                    )
                                            elif red_started_at_gale > 0.0 and (not red_ready_gale):
                                                waited = max(0, int(time.monotonic() - float(red_started_at_gale)))
                                                logger.info(
                                                    "MT5 (Gale): Gatilho do cronometro detectado. Aguardando janela minima (30s). waited=%ds faltam=%ds p/ habilitar verificacao.",
                                                    int(waited),
                                                    max(0, 30 - int(waited)),
                                                )
                                            elif valid_timer_mode_gale and timer_was_red_gale:
                                                if timer_seconds_gale is not None:
                                                    logger.info(
                                                        "MT5 (Gale): Cronometro vermelho detectado, aguardando atingir <=30s. leitura=%s.",
                                                        str(timer_txt),
                                                    )
                                                else:
                                                    logger.info("MT5 (Gale): Cronometro vermelho detectado, mas OCR do tempo esta invalido.")
                                            elif not timer_was_red_gale:
                                                if timer_seconds_gale is not None:
                                                    logger.info(
                                                        "MT5 (Gale): Aguardando cronometro ficar vermelho... faltam~%ds p/ expiracao (OCR=%s).",
                                                        int(rem_display),
                                                        str(timer_txt),
                                                    )
                                                else:
                                                    logger.info(
                                                        "MT5 (Gale): Aguardando cronometro ficar vermelho... faltam~%ds p/ expiracao.",
                                                        int(rem_display),
                                                    )
                                        should_start_result_phase_gale = (
                                            trade_over_grace_gale
                                            if single_active_timer_ocr_disabled
                                            else (red_ready_gale or trade_over_grace_gale)
                                        )
                                        if (not result_phase_gale) and should_start_result_phase_gale:
                                            result_phase_gale = True
                                            result_phase_started_at_gale = float(time.monotonic())
                                            _close_puma_live_bias_monitor(live_bias_state_gale)
                                            live_bias_state_gale = None
                                            if monitor_retry_count_gale > 0:
                                                logger.info(
                                                    "MT5 (Gale): Trade finalmente encerrou. Recomeçando a rotina de apuração do resultado trade_id=%s",
                                                    trade_id,
                                                )
                                            if trade_over_grace_gale and (not red_ready_gale):
                                                logger.warning(
                                                    "MT5 (Gale): Tempo maximo do trade excedido em mais de %ss (expiracao=%ds). Iniciando verificacao de resultado por fallback.",
                                                    "60",
                                                    int(monitor_expected_dur_gale),
                                                )
                                            elif single_active_use_internal_result_timer:
                                                logger.info(
                                                    "MT5 (Gale): Janela de verificacao habilitada. modo=cronometro_interno_manual"
                                                )
                                            elif single_active_timer_ocr_disabled:
                                                logger.info(
                                                    "MT5 (Gale): Janela de verificacao habilitada. modo=temporizador_sem_ocr"
                                                )
                                            elif use_puma_flow:
                                                logger.info("MT5 (Gale): Janela de verificacao habilitada. modo=historico_puma")
                                            else:
                                                logger.info(
                                                    "MT5 (Gale): Janela de verificacao habilitada. modo=%s",
                                                    "timer_valido" if valid_timer_mode_gale else "fallback_vermelho",
                                                )
        
                                        if result_phase_gale:
                                            if not panel_result_first_checked_gale:
                                                panel_result_first_checked_gale = True
                                                panel_res_first_gale, panel_result_obj_gale = _try_result_from_panel_first(
                                                    trade_id,
                                                    symbol,
                                                    direction,
                                                    signal_ctx,
                                                    "MT5 (Gale)",
                                                )
                                                if panel_res_first_gale in ("win", "loss", "draw"):
                                                    final_res = panel_res_first_gale
                                                    panel_source_gale = ""
                                                    if isinstance(panel_result_obj_gale, dict):
                                                        panel_source_gale = str(
                                                            panel_result_obj_gale.get("effective_result_source") or ""
                                                        ).strip().lower()
                                                    final_res_source = (
                                                        "panel_" + panel_source_gale
                                                    ) if panel_source_gale else "panel"
                                                    break
                                                (
                                                    panel_result_first_retry_at_gale,
                                                    panel_result_first_retry_done_gale,
                                                ) = _schedule_panel_first_retry(
                                                    "MT5 (Gale)",
                                                    panel_result_obj_gale,
                                                )
                                            elif (
                                                not panel_result_first_retry_done_gale
                                                and float(time.monotonic())
                                                >= float(panel_result_first_retry_at_gale)
                                            ):
                                                panel_result_first_retry_done_gale = True
                                                panel_res_first_gale, panel_result_obj_gale = _try_result_from_panel_first(
                                                    trade_id,
                                                    symbol,
                                                    direction,
                                                    signal_ctx,
                                                    "MT5 (Gale)",
                                                )
                                                if panel_res_first_gale in ("win", "loss", "draw"):
                                                    final_res = panel_res_first_gale
                                                    panel_source_gale = ""
                                                    if isinstance(panel_result_obj_gale, dict):
                                                        panel_source_gale = str(
                                                            panel_result_obj_gale.get("effective_result_source") or ""
                                                        ).strip().lower()
                                                    final_res_source = (
                                                        "panel_" + panel_source_gale
                                                    ) if panel_source_gale else "panel"
                                                    break
                                            if (
                                                panel_result_first_checked_gale
                                                and (not panel_result_first_retry_done_gale)
                                                and float(time.monotonic())
                                                < float(panel_result_first_retry_at_gale)
                                            ):
                                                if attempt_gale % 5 == 0:
                                                    logger.info(
                                                        "MT5 (Gale): aguardando nova consulta ao painel antes da leitura local... faltam=%ds",
                                                        max(
                                                            0,
                                                            int(
                                                                round(
                                                                    float(panel_result_first_retry_at_gale)
                                                                    - float(time.monotonic())
                                                                )
                                                            ),
                                                        ),
                                                    )
                                                time.sleep(1.0)
                                                continue
                                            if use_puma_flow:
                                                now_mono = float(time.monotonic())
                                                hist_poll = float(puma_history_poll_interval_seconds)
                                                if (now_mono - float(last_history_check_at_gale)) >= hist_poll:
                                                    last_history_check_at_gale = now_mono
                                                    puma_history_attempts_gale += 1
                                                    hist_res = _try_result_from_history(trade_id, symbol, "MT5 (Gale)")
                                                    if hist_res in ("win", "loss"):
                                                        final_res = hist_res
                                                        final_res_source = "broker_history"
                                                        break
                                                if puma_history_attempts_gale >= 20 or (
                                                    time.monotonic() - float(result_phase_started_at_gale)
                                                ) >= 40.0:
                                                    break
                                            else:
                                                visual_res_gale = bot._detect_visual_result(bot._gui)
                                                if visual_res_gale:
                                                    logger.info(
                                                        "MT5 (Gale): Balão detectado (%s) na tentativa %d.",
                                                        visual_res_gale.upper(),
                                                        attempt_gale,
                                                    )
                                                    final_res = visual_res_gale
                                                    final_res_source = "broker_balloon"
                                                    break
                                                if (time.monotonic() - float(result_phase_started_at_gale)) >= 70.0:
                                                    break
        
                                        if (not result_phase_gale) and use_puma_flow:
                                            _tick_puma_live_bias_monitor(bot, live_bias_state_gale)

                                        if result_phase_gale:
                                            sleep_s = 1.0
                                        elif timer_was_red_gale or is_red_gale:
                                            sleep_s = 1.0
                                        elif (
                                            use_puma_flow
                                            and isinstance(live_bias_state_gale, dict)
                                            and live_bias_state_gale.get("enabled")
                                        ):
                                            sleep_s = 0.10
                                        else:
                                            sleep_s = 2.0
                                        time.sleep(float(sleep_s))
    
                                    _close_puma_live_bias_monitor(live_bias_state_gale)
                                    live_bias_state_gale = None

                                    if not final_res:
                                        if not use_puma_flow:
                                            try:
                                                tag = f"{trade_id}_g1_t{int(time.time())}"
                                                res_dbg = bot._detect_result_balloon_cv_only(bot._gui, debug_tag=tag)
                                                if res_dbg:
                                                    final_res = res_dbg
                                                    final_res_source = "broker_balloon_cv"
                                            except Exception:
                                                pass
        
                                    if not final_res:
                                        hist_res = _try_result_from_history(trade_id, symbol, "MT5 (Gale)")
                                        if hist_res in ("win", "loss"):
                                            final_res = hist_res
                                            final_res_source = "broker_history"
        
                                    if not final_res:
                                        logger.warning(
                                            "MT5 (Gale): Falha na leitura da corretora apos balão e histórico. Iniciando fallback no painel."
                                        )
                                        panel_res_gale, panel_result_obj_gale = _try_result_from_panel(
                                            trade_id,
                                            symbol,
                                            direction,
                                            signal_ctx,
                                            "MT5 (Gale)",
                                            fallback_not_before_monotonic=panel_fallback_not_before_gale,
                                        )
                                        if panel_res_gale in ("win", "loss", "draw"):
                                            final_res = panel_res_gale
                                            panel_source_gale = ""
                                            if isinstance(panel_result_obj_gale, dict):
                                                panel_source_gale = str(panel_result_obj_gale.get("effective_result_source") or "").strip().lower()
                                            final_res_source = ("panel_" + panel_source_gale) if panel_source_gale else "panel"
                                        elif panel_res_gale == "unknown":
                                            logger.warning("MT5 (Gale): painel retornou UNKNOWN; solicitando confirmação manual ao usuário.")
        
                                    if not final_res:
                                        try:
                                            g = bot._gui
                                            if bool(getattr(g, "manual_result_prompt_enabled", True)):
                                                timeout_s = float(
                                                    getattr(g, "manual_result_prompt_timeout_seconds", 120.0) or 120.0
                                                )
                                                logger.warning(
                                                    "MT5 (Gale): Resultado não confirmado. Exibindo confirmação manual (até %.0fs)...",
                                                    float(timeout_s),
                                                )
                                                manual = _prompt_manual_result(trade_id, symbol, direction, timeout_s)
                                                if manual in ("win", "loss"):
                                                    final_res = manual
                                                    final_res_source = "manual_prompt"
                                                elif manual == "not_finished":
                                                    logger.warning(
                                                        "MT5 (Gale): Usuário informou que o trade ainda não finalizou trade_id=%s signal_key=%s",
                                                        trade_id,
                                                        str(signal_ctx.get("signal_key") or "").strip() or "-",
                                                    )
                                                    logger.info(
                                                        "MT5 (Gale): Voltando ao modo de monitoramento do trade por %.1fs antes da nova checagem.",
                                                        float(manual_recheck_delay_seconds_gale),
                                                    )
                                                    time.sleep(float(manual_recheck_delay_seconds_gale))
                                                    monitor_retry_count_gale += 1
                                                    continue
                                        except Exception:
                                            pass
        
                                    if final_res in ("win", "loss"):
                                        logger.info(
                                            "MT5 (Gale): resultado final escolhido=%s source=%s trade_id=%s signal_key=%s",
                                            final_res.upper(),
                                            final_res_source or "broker",
                                            trade_id,
                                            str(signal_ctx.get("signal_key") or "").strip() or "-",
                                        )
                                        _beep_result(final_res)
                                        bot._update_strategy_after_result(
                                            final_res,
                                            stake_used=float(stake_gale_used),
                                            is_gale=True,
                                        )
        
                                        updated_cfg = load_config(args.config)
                                        st = updated_cfg.strategy_state
        
                                        used_g = (
                                            float(stake_gale_used)
                                            if stake_gale_used is not None
                                            else float(st.current_stake)
                                        )
                                        pr_g = payout_gale if payout_gale is not None else float(updated_cfg.payout or 0.85)
                                        profit_gale = (float(used_g) * float(pr_g)) if final_res == "win" else -float(used_g)
                                        result_msg_gale = (
                                            f"Resultado confirmado na {_result_source_label(final_res_source)}: "
                                            f"{final_res.upper()} em {symbol.upper()} (Gale 1)."
                                        )
        
                                        if not final_res_source.startswith("panel"):
                                            _emit_panel_status_event(
                                                "trade_result",
                                                result_msg_gale,
                                                signal_ctx,
                                                "MT5 (Gale)",
                                                trade_id=trade_id,
                                                iq_symbol=symbol,
                                                direction=direction,
                                                result=final_res,
                                                result_source=final_res_source or "broker",
                                                is_gale=True,
                                                gale_step=1,
                                            )
                                            _emit_panel_trade_event(
                                                "trade_result",
                                                {
                                                    "trade_id": trade_id,
                                                    "iq_symbol": symbol,
                                                    "direction": direction,
                                                    "result": final_res,
                                                    "is_gale": True,
                                                    "gale_step": 1,
                                                    "status": "fechado / " + final_res.lower(),
                                                    "lucro": profit_gale,
                                                    "profit_estimate": profit_gale,
                                                    "session_profit": st.session_profit,
                                                    "stop_win": st.stop_win_target,
                                                    "stop_loss": st.stop_loss_target,
                                                    "stage": "trade_result",
                                                    "message": result_msg_gale,
                                                    "result_source": final_res_source or "broker",
                                                },
                                                signal_ctx,
                                                "MT5 (Gale)",
                                            )
                                        else:
                                            logger.info("MT5 (Gale): resultado vindo do painel será usado apenas internamente; não será reenviado ao painel.")
                                            _emit_panel_status_event(
                                                "trade_result_fallback",
                                                f"Leitura local falhou. Resultado confirmado via painel/MetaTrader: {final_res.upper()} em {symbol.upper()} (Gale 1).",
                                                signal_ctx,
                                                "MT5 (Gale)",
                                                trade_id=trade_id,
                                                iq_symbol=symbol,
                                                direction=direction,
                                                result=final_res,
                                                result_source=final_res_source or "panel",
                                                is_gale=True,
                                                gale_step=1,
                                            )
                                        _emit_panel_status_event(
                                            "strategy_updated",
                                            _strategy_next_hand_message(
                                                str(getattr(st, "next_step_description", "") or ""),
                                                float(getattr(st, "current_stake", 0.0) or 0.0),
                                            ),
                                            signal_ctx,
                                            "MT5 (Gale)",
                                            trade_id=trade_id,
                                            iq_symbol=symbol,
                                            direction=direction,
                                            result=final_res,
                                            next_step_description=str(getattr(st, "next_step_description", "") or ""),
                                            next_stake=float(getattr(st, "current_stake", 0.0) or 0.0),
                                            is_gale=True,
                                            gale_step=1,
                                        )
                                        _dismiss_notification_cards("MT5 (Gale)")
                                    elif final_res in ("draw", "unknown"):
                                        logger.warning(
                                            "MT5 (Gale): resultado final escolhido=%s source=%s trade_id=%s signal_key=%s",
                                            final_res.upper(),
                                            final_res_source or "panel",
                                            trade_id,
                                            str(signal_ctx.get("signal_key") or "").strip() or "-",
                                        )
                                        try:
                                            bot._reset_strategy_after_unknown()
                                        except Exception:
                                            pass
                                        _emit_panel_status_event(
                                            "strategy_updated",
                                            "Resultado não confirmado com segurança. Próxima entrada voltou para mão normal.",
                                            signal_ctx,
                                            "MT5 (Gale)",
                                            trade_id=trade_id,
                                            iq_symbol=symbol,
                                            direction=direction,
                                            result=final_res,
                                            result_source=final_res_source or "panel",
                                            is_gale=True,
                                            gale_step=1,
                                        )
                                        if not final_res_source.startswith("panel"):
                                            try:
                                                updated_cfg = load_config(args.config)
                                                st = updated_cfg.strategy_state
                                                _emit_panel_trade_event(
                                                    "trade_result",
                                                    {
                                                        "trade_id": trade_id,
                                                        "iq_symbol": symbol,
                                                        "direction": direction,
                                                        "result": final_res,
                                                        "is_gale": True,
                                                        "gale_step": 1,
                                                        "status": "fechado / " + final_res.lower(),
                                                        "lucro": 0.0,
                                                        "profit_estimate": 0.0,
                                                        "session_profit": st.session_profit,
                                                        "stop_win": st.stop_win_target,
                                                        "stop_loss": st.stop_loss_target,
                                                    },
                                                    signal_ctx,
                                                    "MT5 (Gale)",
                                                )
                                            except Exception:
                                                pass
                                        _dismiss_notification_cards("MT5 (Gale)")
                                    else:
                                        try:
                                            updated_cfg = load_config(args.config)
                                            st = updated_cfg.strategy_state
                                            _emit_panel_trade_event(
                                                "trade_result",
                                                {
                                                    "trade_id": trade_id,
                                                    "iq_symbol": symbol,
                                                    "direction": direction,
                                                    "result": "unknown",
                                                    "is_gale": True,
                                                    "gale_step": 1,
                                                    "status": "fechado / unknown",
                                                    "lucro": 0.0,
                                                    "profit_estimate": 0.0,
                                                    "session_profit": st.session_profit,
                                                    "stop_win": st.stop_win_target,
                                                    "stop_loss": st.stop_loss_target,
                                                },
                                                signal_ctx,
                                                "MT5 (Gale)",
                                            )
                                        except Exception:
                                            pass
                                        logger.warning(
                                            "MT5 (Gale): Resultado não confirmado. Gale ignorado e robô liberado para novos sinais."
                                        )
                                        try:
                                            bot._reset_strategy_after_unknown()
                                        except Exception:
                                            pass
                                        _emit_panel_status_event(
                                            "strategy_updated",
                                            "Resultado não confirmado. Estratégia redefinida para mão normal.",
                                            signal_ctx,
                                            "MT5 (Gale)",
                                            trade_id=trade_id,
                                            iq_symbol=symbol,
                                            direction=direction,
                                            result="unknown",
                                            is_gale=True,
                                            gale_step=1,
                                        )
                                        _dismiss_notification_cards("MT5 (Gale)")
                                    break
                        elif result in ("draw", "unknown"):
                            logger.warning(
                                "MT5: resultado final escolhido=%s source=%s trade_id=%s signal_key=%s",
                                result.upper(),
                                result_source or "panel",
                                trade_id,
                                str(signal_ctx.get("signal_key") or "").strip() or "-",
                            )
                            try:
                                bot._reset_strategy_after_unknown()
                            except Exception:
                                pass
                            _emit_panel_status_event(
                                "strategy_updated",
                                "Resultado não confirmado com segurança. Próxima entrada voltou para mão normal.",
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                result=result,
                                result_source=result_source or "panel",
                                is_gale=False,
                            )
                            if not result_source.startswith("panel"):
                                try:
                                    from .config import load_config
    
                                    updated_cfg = load_config(args.config)
                                    st = updated_cfg.strategy_state
                                    _emit_panel_trade_event(
                                        "trade_result",
                                        {
                                            "trade_id": trade_id,
                                            "iq_symbol": symbol,
                                            "direction": direction,
                                            "result": result,
                                            "is_gale": False,
                                            "status": "fechado / " + result.lower(),
                                            "lucro": 0.0,
                                            "profit_estimate": 0.0,
                                            "session_profit": st.session_profit,
                                            "stop_win": st.stop_win_target,
                                            "stop_loss": st.stop_loss_target,
                                        },
                                        signal_ctx,
                                        "MT5",
                                    )
                                except Exception:
                                    pass
                            _dismiss_notification_cards("MT5")
                        else:
                            try:
                                from .config import load_config
    
                                updated_cfg = load_config(args.config)
                                st = updated_cfg.strategy_state
                                _emit_panel_trade_event(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": "unknown",
                                        "is_gale": False,
                                        "status": "fechado / unknown",
                                        "lucro": 0.0,
                                        "profit_estimate": 0.0,
                                        "session_profit": st.session_profit,
                                        "stop_win": st.stop_win_target,
                                        "stop_loss": st.stop_loss_target,
                                    },
                                    signal_ctx,
                                    "MT5",
                                )
                            except Exception:
                                pass
                            logger.warning(
                                "MT5: Resultado não confirmado. Trade ignorado e robô liberado para novos sinais."
                            )
                            try:
                                bot._reset_strategy_after_unknown()
                            except Exception:
                                pass
                            _emit_panel_status_event(
                                "strategy_updated",
                                "Resultado não confirmado. Estratégia redefinida para mão normal.",
                                signal_ctx,
                                "MT5",
                                trade_id=trade_id,
                                iq_symbol=symbol,
                                direction=direction,
                                result="unknown",
                                is_gale=False,
                            )
                            _dismiss_notification_cards("MT5")
                        break
                
                # FIM DO CICLO: Limpa qualquer sinal que tenha chegado durante a operação
                _clear_pending_signals()
                
            except Exception as e:
                logger.error("Erro ao processar sinal: %s", e)
                # Em caso de erro, também limpa para não entrar em loop de erro com o mesmo sinal
                _clear_pending_signals()
            finally:
                try:
                    if gui_overridden:
                        bot._gui = orig_gui
                except Exception:
                    pass
                if lock_acquired:
                    trade_lock.release()
                try:
                    _process_pending_iq_api_trades()
                except Exception:
                    pass
                try:
                    _drain_overlap_signal_queue()
                except Exception:
                    pass

        # Inicia o servidor HTTP de backup
        server.start(process_signal)

        # --- NOVO: Inicialização do Pusher (Configuração Dinâmica via API) ---
        # No modo IQ Chart o websocket de sinais do MT/nuvem NÃO deve conectar.
        if use_iq_chart_analysis and config.api.pusher.enabled:
            logger.info(
                "CopyTrader: modo IQ Chart — ignorando WebSocket/Pusher de sinais "
                "(mesmo com api.pusher.enabled=true)."
            )
        if config.api.pusher.enabled and not use_iq_chart_analysis:
            if not remote_cfg:
                logger.error("CopyTrader: >>> ERRO DE AUTENTICAÇÃO <<<")
                logger.error("Não foi possível validar sua API Key. O robô não receberá sinais da nuvem.")
            
            ws_config = remote_cfg.get("ws_config") if remote_cfg else None
            
            if ws_config and isinstance(ws_config, dict):
                try:
                    import pysher
                    app_key = ws_config.get("app_key")
                    cluster = ws_config.get("cluster", "sa1")
                    channel_name = ws_config.get("channel", "trading-signals")
                    event_name = ws_config.get("event", "signal.received")
                    
                    if not app_key:
                        logger.error("CopyTrader: Configuração do painel incompleta (App Key ausente).")
                    else:
                        logger.info("CopyTrader: Credenciais obtidas. Conectando à nuvem (Cluster: %s)...", cluster)
                        
                        pusher_client = pysher.Pusher(
                            key=app_key,
                            cluster=cluster
                        )

                        def pusher_callback(data):
                            try:
                                if isinstance(data, str):
                                    data = json.loads(data)
                                
                                logger.info("CopyTrader: SINAL RECEBIDO via Nuvem: %s", data)
                                data["source"] = "cloud/websocket"
                                process_signal(data)
                            except Exception as e:
                                logger.error("CopyTrader: Erro ao processar sinal da nuvem: %s", e)

                        def connect_handler(data):
                            channel = pusher_client.subscribe(channel_name)
                            channel.bind(event_name, pusher_callback)
                            logger.info("CopyTrader: >>> CONEXÃO ESTABELECIDA <<< Recebendo sinais no canal '%s'", channel_name)

                        def error_handler(data):
                            logger.error("CopyTrader: Erro na conexão WebSocket. Verifique sua licença. Detalhes: %s", data)

                        pusher_client.connection.bind('pusher:connection_established', connect_handler)
                        pusher_client.connection.bind('pusher:error', error_handler)
                        pusher_client.connect()
                except ImportError:
                    logger.error("CopyTrader: Biblioteca 'pysher' não instalada. Execute: pip install pysher")
                except Exception as e:
                    logger.error("CopyTrader: Falha ao iniciar conexão: %s", e)
            else:
                if remote_cfg:
                    logger.warning("CopyTrader: Painel não autorizou o uso de WebSockets para este Robot ID.")
                else:
                    logger.warning("CopyTrader: WebSocket desativado devido à falha na API.")

        try:
            # Análise direta no gráfico IQ (sem MetaTrader/EA).
            if use_iq_chart_analysis:
                if iq_api is None:
                    logger.error("CopyTrader: análise iq_api_chart exige IQ API conectada.")
                    return
                from .iq_chart_analyzer import analyzer_from_config

                analyzer = analyzer_from_config(
                    config,
                    iq_api,
                    on_whatsapp=lambda msg: _send_whatsapp_message_if_configured(msg, tag="sinal"),
                )
                try:
                    from .iq_chart_status import set_status_base_dir
                    from pathlib import Path as _Path

                    set_status_base_dir(_Path.cwd())
                except Exception:
                    pass
                logger.info(
                    "CopyTrader: >>> MODO IQ CHART ATIVO <<< Bollinger nos candles da corretora (sem MT/EA)."
                )
                logger.info(
                    "CopyTrader: ignore o log de Pusher neste modo — a operação vem do analisador de candles IQ."
                )

                def _should_stop_chart() -> bool:
                    try:
                        from .gui_bot import emergency_stop_requested

                        if emergency_stop_requested():
                            return True
                    except Exception:
                        pass
                    return False

                analyzer.run_forever(process_signal, should_stop=_should_stop_chart)
                return

            # Se o usuário escolheu WebSockets (config.api.pusher.enabled), o modo Local NÃO deve ser iniciado.
            if config.api.pusher.enabled:
                if pusher_client is None:
                    logger.error("CopyTrader: >>> FALHA CRÍTICA NO MODO NUVEM <<<")
                    logger.error("O cliente WebSocket não pôde ser iniciado. Verifique se a biblioteca 'pysher' está instalada.")
                    logger.error("O robô ficará em espera e NÃO monitorará pastas locais por segurança.")
                    while True:
                        try:
                            from .gui_bot import emergency_stop_requested

                            if emergency_stop_requested():
                                logger.warning("CopyTrader: parada solicitada (meta do dia / emergência). Encerrando.")
                                break
                        except Exception:
                            pass
                        _process_background_trade_work()
                        _maybe_refresh_puma_page()
                        time.sleep(30)
                
                logger.info("CopyTrader: >>> MODO NUVEM ATIVO <<< Ignorando pastas locais.")
                logger.info("Ouvindo sinais apenas via WebSockets.")
                while True:
                    try:
                        from .gui_bot import emergency_stop_requested

                        if emergency_stop_requested():
                            logger.warning(
                                "CopyTrader: meta do dia/parada — desconectando WebSocket e encerrando o robô."
                            )
                            try:
                                if pusher_client is not None:
                                    disconnect = getattr(pusher_client, "disconnect", None)
                                    if callable(disconnect):
                                        disconnect()
                                    else:
                                        conn = getattr(pusher_client, "connection", None)
                                        if conn is not None and hasattr(conn, "disconnect"):
                                            conn.disconnect()
                            except Exception as exc:
                                logger.warning("CopyTrader: falha ao desconectar WebSocket: %s", exc)
                            break
                    except Exception:
                        pass
                    _process_background_trade_work()
                    _maybe_refresh_puma_page()
                    time.sleep(2)  # responde rápido à meta do dia / emergência
            else:
                # --- MODO LOCAL: Configura pastas locais APENAS se não for nuvem ---
                all_dirs = find_mt_dirs()
                if not all_dirs:
                    logger.warning("Nenhuma pasta MQL4/Files ou MQL5/Files encontrada no MetaQuotes/Terminal. Usando pasta local mt4_bridge.")
                    bridge_dir = Path.cwd() / "mt4_bridge"
                    bridge_dir.mkdir(exist_ok=True)
                    all_dirs = [bridge_dir]
                else:
                    bridge_dir = all_dirs[0] # Padrão: a mais recente
                    logger.info("Monitor de ARQUIVOS: %d pastas detectadas.", len(all_dirs))
                    for i, d in enumerate(all_dirs):
                        logger.info("  [%d] Pasta: %s", i, d)
                    logger.info(">>> MONITORANDO ATIVAMENTE: %s", bridge_dir)
                    logger.info("Se esta não for a pasta correta, cole o caminho da 'Pasta de Dados' na aba MetaTrader do Robô.")

                # Limpeza inicial: apaga arquivos de sinal residuais para evitar trades fantasmas
                logger.info("Limpando arquivos de sinal antigos antes de iniciar...")
                for d in all_dirs:
                    if not d.exists(): continue
                    for sig_file in d.iterdir():
                        if sig_file.is_dir(): continue
                        fname = sig_file.name.lower()
                        if ".signal" in fname or "signal" in fname:
                            try:
                                sig_file.unlink()
                                logger.info("Arquivo antigo removido: %s", sig_file.name)
                            except Exception:
                                pass

                logger.info("CopyTrader: >>> MODO LOCAL ATIVO <<< Monitorando pastas do MetaTrader.")
                logger.info("Ouvindo sinais (Rede + Arquivo Local)...")
                
                while True:
                    try:
                        from .gui_bot import emergency_stop_requested

                        if emergency_stop_requested():
                            logger.warning(
                                "CopyTrader LOCAL: meta do dia/parada — encerrando monitoramento de sinais."
                            )
                            break
                    except Exception:
                        pass
                    _process_background_trade_work()
                    _maybe_refresh_puma_page()
                    # Agora monitoramos TODAS as pastas detectadas (caso o usuário tenha vários MT4 abertos)
                    found_any = False
                    for d in all_dirs:
                        if not d.exists(): continue
                        
                        for sig_file in d.iterdir():
                            if sig_file.is_dir(): continue
                            
                            fname = sig_file.name.lower()
                            if ".signal" in fname or "signal" in fname:
                                found_any = True
                                try:
                                    # Tenta ler com um pequeno delay para garantir que o MT4 terminou de escrever
                                    time.sleep(0.04) 
                                    content = sig_file.read_text(encoding="utf-8", errors="replace").strip()
                                    
                                    if not content: continue
                                    
                                    logger.info("Arquivo detectado em %s: %s", d.parent.parent.name, sig_file.name)
                                    sig_file.unlink() # Deleta IMEDIATAMENTE
                                    
                                    try:
                                        data = json.loads(content)
                                    except Exception as json_err:
                                        logger.error("Erro ao ler JSON do arquivo %s: %s | Conteúdo: %s", sig_file.name, json_err, content)
                                        continue

                                    data["source"] = f"arquivo ({d.parent.parent.name})"
                                    process_signal(data)
                                except Exception as e:
                                    logger.error("Erro ao processar arquivo %s: %s", sig_file.name, e)
                                    pass
                    
                    time.sleep(0.05 if found_any else 0.15) 
        except KeyboardInterrupt:
            server.stop()
            return 0

        # Meta em dias / Soros N2: após stop do dia, processo fica vivo até o próximo dia e religa sozinho.
        try:
            from .gui_bot import wait_meta_dias_auto_resume, wait_soros_n2_auto_resume

            if wait_meta_dias_auto_resume(str(args.config), poll_seconds=60.0):
                logger.warning(
                    "META EM DIAS: religado automaticamente — reiniciando Copy Trader (mt5-monitor)..."
                )
                try:
                    server.stop()
                except Exception:
                    pass
                try:
                    if pusher_client is not None:
                        disconnect = getattr(pusher_client, "disconnect", None)
                        if callable(disconnect):
                            disconnect()
                except Exception:
                    pass
                # Substitui o processo atual pelo mesmo comando (mantém o pipe de logs da UI).
                try:
                    import sys as _sys

                    os.execv(_sys.executable, [_sys.executable] + list(_sys.argv))
                except Exception as reexec_exc:
                    logger.error(
                        "META EM DIAS: falha ao reiniciar processo após religamento: %s. "
                        "Inicie o Copy Trader de novo no Manager.",
                        reexec_exc,
                    )
                    return 1

            if wait_soros_n2_auto_resume(str(args.config), poll_seconds=60.0):
                logger.warning(
                    "SOROS N2: religado automaticamente após 00:00 BRT — reiniciando Copy Trader..."
                )
                try:
                    server.stop()
                except Exception:
                    pass
                try:
                    if pusher_client is not None:
                        disconnect = getattr(pusher_client, "disconnect", None)
                        if callable(disconnect):
                            disconnect()
                except Exception:
                    pass
                try:
                    import sys as _sys

                    os.execv(_sys.executable, [_sys.executable] + list(_sys.argv))
                except Exception as reexec_exc:
                    logger.error(
                        "SOROS N2: falha ao reiniciar processo após religamento: %s. "
                        "Inicie o Copy Trader de novo no Manager.",
                        reexec_exc,
                    )
                    return 1
        except KeyboardInterrupt:
            try:
                server.stop()
            except Exception:
                pass
            return 0
        except Exception as wait_exc:
            logger.warning("Espera de religamento diário encerrada: %s", wait_exc)

        return 0

    if args.cmd == "mousepos":
        if not args.watch:
            x, y = get_cursor_pos()
            logger.info("Mouse: x=%d y=%d", x, y)
            return 0
        try:
            while True:
                x, y = get_cursor_pos()
                logger.info("Mouse: x=%d y=%d", x, y)
                import time

                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "ui":
        cfg_path = str(getattr(args, "config", None) or "config.toml")
        if not Path(cfg_path).is_absolute():
            cfg_path = str((Path.cwd() / cfg_path).resolve())
        from .ui import run_ui

        return int(run_ui(cfg_path))

    if args.cmd == "gui":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run), disable_alerts=bool(getattr(args, "no_alerts", False)))
        try:
            bot.run()
        except KeyboardInterrupt:
            return 0

    if args.cmd == "api":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        
        # --- NOVO: Carrega configuração remota (Preços/WebSocket) ---
        # Isso injeta ROBO_PRICE_PROVIDER e ROBO_PRICE_API_KEY no environ
        logger.info("API: Solicitando credenciais de preços ao painel...")
        bot._fetch_remote_config()
        
        try:
            asset_step_delay = getattr(args, "asset_step_delay", None)
            if asset_step_delay is None:
                api_step = float(getattr(getattr(config, "api", None).price, "asset_step_delay_seconds", 0.0) or 0.0)
                if api_step > 0.0:
                    asset_step_delay = api_step
                else:
                    asset_step_delay = float(getattr(config.gui, "click_delay_seconds", 0.0) or 0.0)
            asset_after_delay = getattr(args, "asset_after_open_delay", None)
            if asset_after_delay is None:
                asset_after_delay = float(
                    getattr(getattr(config, "api", None).price, "asset_after_open_delay_seconds", 0.0) or 0.0
                )
            bot.run_api(
                ping_prices=bool(args.ping),
                ping_interval_seconds=float(args.ping_interval),
                asset_step_delay_seconds=float(asset_step_delay or 0.0),
                asset_after_open_delay_seconds=float(asset_after_delay or 0.0),
                touch_timeout_seconds=float(getattr(args, "touch_timeout", 300.0) or 300.0),
            )
        except KeyboardInterrupt:
            return 0

    if args.cmd == "grid":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run_grid4(
                auto_adjust=bool(getattr(args, "auto_adjust", False)),
                timeout_seconds=float(getattr(args, "timeout", 0.0) or 0.0),
                log_interval_seconds=float(getattr(args, "log_interval", 1.0) or 1.0),
            )
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "multi":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run_multi(timeout_seconds=float(getattr(args, "timeout", 0.0) or 0.0))
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "collect-multi":
        outp = run_multi_assets_wizard(out_path=str(getattr(args, "out", "multi_assets.generated.toml")), max_assets=int(getattr(args, "max_assets", 16) or 16))
        logger.info("Gerado: %s", str(outp))
        logger.info("Copie/cole o conteúdo em [gui] -> multi_assets no config.toml")
        return 0

    if args.cmd == "api-notify":
        bot = IqOptionGuiBot(config=config, dry_run=True)
        try:
            bot.run_api_notify()
        except KeyboardInterrupt:
            return 0

    if args.cmd == "asset-cycle":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        
        # Garante que as coordenadas dos pontos de clique estejam carregadas no bot
        # (Importante para o teste de histórico)
        bot._gui = config.gui
        
        symbols: list[str] = []
        seen: set[str] = set()
        api_cfg = getattr(config, "api", None)
        if api_cfg is not None:
            for lv in list(getattr(api_cfg, "levels", []) or []):
                try:
                    if hasattr(lv, "enabled") and (not bool(getattr(lv, "enabled"))):
                        continue
                except Exception:
                    pass
                sym = str(getattr(lv, "iq_symbol", "") or "").strip()
                if not sym:
                    continue
                if sym not in seen:
                    symbols.append(sym)
                    seen.add(sym)
            for t in list(getattr(api_cfg, "triggers", []) or []):
                sym = str(getattr(t, "iq_symbol", "") or "").strip()
                if not sym:
                    continue
                if sym not in seen:
                    symbols.append(sym)
                    seen.add(sym)
        if bool(getattr(args, "panel", False)):
            try:
                cfg = bot._panel_fetch_config()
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
                    lv = bot._panel_fetch_levels()
                except Exception:
                    lv = None
            if isinstance(lv, list):
                for it in lv:
                    if not isinstance(it, dict):
                        continue
                    sym = str(it.get("iq_symbol") or "").strip()
                    if not sym:
                        continue
                    if sym not in seen:
                        symbols.append(sym)
                        seen.add(sym)
            if isinstance(assets, list):
                for it in assets:
                    if not isinstance(it, dict):
                        continue
                    if ("enabled" in it) and (not bool(it.get("enabled"))):
                        continue
                    sym = str(it.get("iq_symbol") or "").strip()
                    if not sym:
                        continue
                    if sym not in seen:
                        symbols.append(sym)
                        seen.add(sym)
        if not symbols:
            raise RuntimeError("Nenhum ativo encontrado em api.levels/api.triggers no config.toml")
        interval = max(0.2, float(args.interval))
        loops = max(1, int(args.loops))
        try:
            import time

            for lap in range(1, loops + 1):
                for idx, sym in enumerate(symbols, start=1):
                    logger.info("Teste de Ciclo Completo: %s (%d/%d) loop=%d/%d", sym, idx, len(symbols), lap, loops)
                    
                    if not bool(args.dry_run):
                        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
                        stage_delay = float(getattr(args, "stage_delay", 0.0) or 0.0)
                        debug = bool(getattr(args, "debug", False))

                        try:
                            api_cfg0 = getattr(config, "api", None)
                            panel_cfg = getattr(api_cfg0, "panel", None) if api_cfg0 is not None else None
                            if panel_cfg is not None and bool(getattr(panel_cfg, "enabled", False)) and str(getattr(panel_cfg, "base_url", "") or "").strip():
                                logger.info("Teste IQ: consultando painel se o ativo está aberto: %s", sym)
                                is_open = bot._panel_asset_is_open(sym)
                                if is_open is True:
                                    logger.info("Teste IQ: painel informou ABERTO: %s", sym)
                                elif is_open is False:
                                    logger.warning("Teste IQ: painel informou FECHADO, ignorando: %s", sym)
                                    continue
                                else:
                                    logger.warning("Teste IQ: painel não retornou status. Ignorando para não selecionar/operar: %s", sym)
                                    continue
                        except Exception:
                            pass
                        
                        # 2. Abre o ativo
                        ok_open = bot._open_asset(sym, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay, debug=debug)
                        if not ok_open:
                            logger.warning("Ativo %s IGNORADO: não foi possível abrir (fechado/indisponível).", sym)
                            continue
                        
                        if bool(getattr(getattr(bot, "_gui", None), "asset_name_ocr_confirm_enabled", False)):
                            logger.info("Verificando ativo aberto...")
                            time.sleep(1.0)
                            active_asset = bot._get_active_asset_name()
                            if active_asset:
                                logger.info("Ativo na tela: %s", active_asset)
                        
                        # 3. Executa ciclo de trade completo (sem travas de OCR)
                        logger.info("Executando ciclo de trade completo (TESTE)...")
                        try:
                            # 3.1. Tenta ler o horário de término antes do clique (para simular fluxo real)
                            finish_time = bot._find_expiry_finish_time(config.gui)
                            
                            # 3.2. Simula clique (apenas se não for dry-run)
                            bot._execute_trade(direction="call")
                            trade_open_dt = datetime.datetime.now()
                            
                            # 3.3. AGUARDA EXPIRAÇÃO (Removido o sleep longo para monitorar imediatamente)
                            logger.info("Teste: Iniciando monitoramento IMEDIATO (Balão/Top Timer)...")
                            
                            hist_res = None
                            start_wait = time.time()
                            attempt = 0
                            timer_was_red = False
                            expected_dur = int(getattr(getattr(config, "gui", None), "expiry_seconds", 0) or 0)
                            if expected_dur <= 0:
                                expected_dur = int(getattr(config, "order_duration_seconds", 0) or 0)
                            if expected_dur <= 0:
                                expected_dur = 300
                            expected_end_dt = None
                            seconds_to_end = None
                            try:
                                if finish_time:
                                    h_f, m_f = map(int, str(finish_time).split(":")[:2])
                                    now_dt = datetime.datetime.now()
                                    end_dt = now_dt.replace(hour=h_f, minute=m_f, second=0, microsecond=0)
                                    if end_dt > now_dt + datetime.timedelta(minutes=1):
                                        end_dt -= datetime.timedelta(days=1)
                                    if end_dt < now_dt - datetime.timedelta(minutes=30):
                                        end_dt += datetime.timedelta(days=1)
                                    raw_secs = float((end_dt - now_dt).total_seconds())
                                    min_plausible = 2.0
                                    max_plausible = float(expected_dur) + 900.0
                                    if min_plausible <= raw_secs <= max_plausible:
                                        expected_end_dt = end_dt
                                        seconds_to_end = raw_secs
                            except Exception:
                                expected_end_dt = None
                                seconds_to_end = None

                            base_gate = float(expected_dur)
                            if seconds_to_end is not None:
                                base_gate = min(float(expected_dur), float(seconds_to_end))
                            min_end_gate = max(20, int(base_gate * 0.75))
                            grace_after_expiry = 15
                            max_wait = int(max(120, min(900, expected_dur + grace_after_expiry)))
                            if seconds_to_end is not None:
                                max_wait = int(max(120, min(900, seconds_to_end + grace_after_expiry)))
                            end_deadline = float(start_wait) + float(max_wait)
                            zero_hits = 0
                            last_zero_hit_at = 0.0
                            red_hits = 0
                            red_lost_hits = 0
                            red_started_at = 0.0
                            
                            while time.time() < end_deadline:
                                attempt += 1
                                
                                # NOVO: Ping do cronômetro no console
                                timer_txt = bot._read_timer_text()
                                if timer_txt:
                                    logger.info("Teste: Cronômetro detectado: %s", timer_txt)
                                if timer_txt == "00:00":
                                    now0 = time.monotonic()
                                    if (now0 - float(last_zero_hit_at)) <= 1.5:
                                        zero_hits += 1
                                    else:
                                        zero_hits = 1
                                    last_zero_hit_at = float(now0)
                                else:
                                    zero_hits = 0

                                now_dt = datetime.datetime.now()
                                secs_left = None
                                if expected_end_dt is not None:
                                    secs_left = float((expected_end_dt - now_dt).total_seconds())
                                    if zero_hits >= 2:
                                        try:
                                            is_red0 = bool(bot._detect_top_timer_is_red())
                                        except Exception:
                                            is_red0 = False
                                        if is_red0 and now_dt >= (expected_end_dt - datetime.timedelta(seconds=10)):
                                            timer_was_red = True
                                            logger.info("Teste: Cronômetro zerado (00:00) no vermelho. Iniciando verificação de resultado imediatamente.")
                                            break
                                    if now_dt < (expected_end_dt + datetime.timedelta(seconds=2)):
                                        if attempt % 5 == 0:
                                            logger.info("Teste: Aguardando expiração... (faltam ~%ds)", max(0, int(secs_left)))
                                        time.sleep(2.0)
                                        continue

                                trade_over = (expected_end_dt is not None and now_dt >= expected_end_dt) or (
                                    expected_end_dt is None and (time.time() - start_wait) >= float(expected_dur)
                                )
                                red_ready = bool(timer_was_red) and (red_started_at > 0.0) and ((time.monotonic() - float(red_started_at)) >= 30.0)
                                visual_res = None
                                if trade_over or red_ready:
                                    visual_res = bot._detect_visual_result(config.gui)
                                if visual_res:
                                    if trade_over or red_ready:
                                        logger.info("Teste: Balão detectado (%s) na tentativa %d.", visual_res.upper(), attempt)
                                        hist_res = visual_res
                                        break

                                elapsed = time.time() - start_wait
                                if expected_end_dt is None and zero_hits >= 2 and elapsed >= float(max(0, expected_dur - 15)):
                                    try:
                                        is_red0 = bool(bot._detect_top_timer_is_red())
                                    except Exception:
                                        is_red0 = False
                                    if is_red0:
                                        timer_was_red = True
                                        logger.info("Teste: Cronômetro zerado (00:00) no vermelho. Iniciando verificação de resultado imediatamente.")
                                        break
                                if expected_end_dt is not None and now_dt >= (expected_end_dt + datetime.timedelta(seconds=8)):
                                    res_try = bot._detect_visual_result(config.gui)
                                    if res_try:
                                        hist_res = res_try
                                        break
                                
                                if elapsed >= float(min_end_gate):
                                    is_red = bot._detect_top_timer_is_red()
                                    if is_red:
                                        red_hits += 1
                                        red_lost_hits = 0
                                        if (not timer_was_red) and red_hits >= 2:
                                            timer_was_red = True
                                            if red_started_at <= 0.0:
                                                red_started_at = float(time.monotonic())
                                            logger.info("Teste: Cronômetro superior está VERMELHO.")
                                    else:
                                        red_hits = 0
                                        if timer_was_red:
                                            red_lost_hits += 1
                                    if timer_was_red and (not is_red) and red_lost_hits >= 2:
                                        if red_started_at > 0.0 and (time.monotonic() - float(red_started_at)) < 30.0:
                                            timer_was_red = False
                                            red_started_at = 0.0
                                            red_hits = 0
                                            red_lost_hits = 0
                                        else:
                                            logger.info("Teste: Cronômetro vermelho sumiu. Buscando resultado...")
                                            time.sleep(2.0)
                                            visual_res2 = bot._detect_visual_result(config.gui)
                                            if visual_res2:
                                                hist_res = visual_res2
                                                break
                                
                                if expected_end_dt is None and elapsed >= float(expected_dur + 8) and (attempt % 5 == 0):
                                    res_try = bot._detect_visual_result(config.gui)
                                    if res_try:
                                        hist_res = res_try
                                        break
                                
                                if attempt % 5 == 0:
                                    logger.info("Teste: Monitorando trade... (%ds decorridos)", int(time.time() - start_wait))
                                    
                                time.sleep(2.0 if expected_end_dt is not None else 10.0)

                            if hist_res:
                                _beep_result(hist_res)
                                logger.info("Teste SUCESSO: Resultado encontrado: '%s' para %s", hist_res.upper(), sym)
                            else:
                                logger.error("Teste FALHA: Não foi possível detectar o resultado para %s. Interrompendo ciclo para não pular trade.", sym)
                                return 2
                                
                        except Exception as e:
                            logger.error("Erro ao executar trade no ciclo de teste: %s", e)
                    
                    time.sleep(interval)
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "asset-open":
        broker_name = str(getattr(getattr(config, "gui", None), "copy_trader_broker", "iq_option") or "iq_option").strip().lower()
        if broker_name == "quotex":
            bot = QuotexGuiBot(config=config, dry_run=bool(args.dry_run))
        elif broker_name == "puma":
            bot = PumaGuiBot(config=config, dry_run=bool(args.dry_run))
        else:
            bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        sym = str(getattr(args, "symbol", "") or "").strip()
        if not sym:
            raise RuntimeError("--symbol está vazio")
        panel_price = getattr(args, "panel_price", None)
        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
        stage_delay = float(getattr(args, "stage_delay", 0.0) or 0.0)
        after_delay = max(0.0, float(getattr(args, "after_delay", 0.0) or 0.0))
        direction_norm = getattr(args, "direction", None)
        if direction_norm is not None:
            direction_norm = str(direction_norm or "").strip().lower()
            if direction_norm not in {"call", "put"}:
                raise RuntimeError("--direction inválido, use call|put")
        touch_timeout_seconds = float(getattr(args, "touch_timeout", 120.0) or 120.0)
        touch_log_interval = float(getattr(args, "touch_log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
        timeout = max(0.5, float(getattr(args, "timeout", 5.0) or 5.0))
        debug = bool(getattr(args, "debug", False))
        use_ocr = bool(getattr(args, "ocr", False))
        logger.info(
            "Teste troca de ativo: symbol=%s step_delay=%.3fs stage_delay=%.3fs timeout=%.1fs debug=%s ocr=%s",
            sym,
            step_delay,
            stage_delay,
            timeout,
            str(debug).lower(),
            str(use_ocr).lower(),
        )
        if panel_price is not None:
            try:
                api_px = bot._fetch_price_from_api(sym)
            except Exception:
                api_px = None
            if api_px is not None:
                delta = float(api_px) - float(panel_price)
                logger.info(
                    "Comparação painel vs API: symbol=%s panel=%.6f api=%.6f delta=%.6f",
                    sym,
                    float(panel_price),
                    float(api_px),
                    float(delta),
                )
            else:
                logger.warning("Comparação painel vs API: não foi possível obter preço da API para %s", sym)
        if bool(args.dry_run):
            return 0
        ok_open = bot._open_asset(sym, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay, debug=debug)
        if not ok_open:
            raise RuntimeError(f"Falha ao abrir ativo (fechado/indisponível): {sym}")
        if after_delay > 0.0:
            import time

            time.sleep(after_delay)
        if use_ocr:
            raw, norm = bot._read_window_asset_text()
            if raw or norm:
                logger.info("Ativo após seleção (OCR): raw=%s norm=%s", str(raw).replace("\n", " ").strip(), str(norm))
            ok = bot._wait_asset_selected(sym, timeout_seconds=timeout)
            if not ok:
                raise RuntimeError(f"Falha ao confirmar ativo por OCR: {sym}")
            logger.info("OK: ativo confirmado por OCR: %s", sym)
        if direction_norm is not None:
            import time

            tolerance_px = int(config.gui.cross_tolerance_px)
            require_entry = bool(config.gui.touch_requires_entry)
            min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
            dt = 1.0 / max(24.0, float(config.gui.fps) * 4.0)

            deadline = time.monotonic() + float(touch_timeout_seconds)
            last_support_y: int | None = None
            last_resistance_y: int | None = None
            was_inside: bool | None = None
            last_adjust_at = 0.0
            last_log_at = 0.0
            stable_line_count = 0
            stable_line_y: int | None = None

            logger.info("Aguardando toque: direction=%s timeout=%ss", direction_norm, float(touch_timeout_seconds))
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)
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
                    if auto_adjust and (now - float(last_adjust_at) >= 0.8):
                        last_adjust_at = now
                        bot._try_make_lines_visible()
                    stable_line_count = 0
                    stable_line_y = None
                else:
                    if stable_line_y is None:
                        stable_line_y = int(line_y)
                        stable_line_count = 1
                    else:
                        if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                            stable_line_count += 1
                        else:
                            stable_line_y = int(line_y)
                            stable_line_count = 1

                touched = False
                inside = None
                if line_y is not None and stable_line_count >= 2:
                    inside = abs(int(price_y) - int(line_y)) <= tolerance_px
                    if require_entry:
                        if was_inside is None:
                            was_inside = inside
                        elif bool(inside) and (not bool(was_inside)):
                            touched = True
                        was_inside = inside
                    else:
                        if bool(inside):
                            touched = True

                if now - float(last_log_at) >= max(0.2, float(touch_log_interval)):
                    last_log_at = now
                    logger.info(
                        "TouchWait: price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if touched:
                    logger.info("TOQUE DETECTADO: direction=%s line_y=%s price_y=%s", direction_norm, line_y, price_y)
                    bot._execute_trade(direction_norm)
                    
                    # 2. Após o trade, aguarda o resultado (Win/Loss) para atualizar a estratégia
                    # Nota: O tempo de expiração real pode variar, aqui usamos um valor base do config
                    expiry_wait = int(config.order_duration_seconds or 60) + 5
                    logger.info("Aguardando %ds para processar resultado da estratégia...", expiry_wait)
                    time.sleep(expiry_wait)
                    
                    # Busca resultado (Simulado ou Real se implementado)
                    # Para este MVP, vamos assumir que o usuário/bot detectará o resultado via OCR ou API
                    # Por enquanto, como o bot já tem lógica de Win/Loss via API em outros pontos,
                    # vamos disparar a atualização (o bot precisaria de uma forma real de ler o win/loss aqui)
                    # bot._update_strategy_after_result("win") # Exemplo
                    
                    return 0

                time.sleep(dt)

            logger.info("Sem toque (timeout): direction=%s timeout=%ss", direction_norm, float(touch_timeout_seconds))
            return 2
        return 0

    if args.cmd == "arm-vision":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        price_cfg = getattr(config, "api", None).price if getattr(config, "api", None) is not None else None
        poll_interval = float(getattr(args, "poll_interval", None) or 0.0)
        if poll_interval <= 0.0:
            poll_interval = float(getattr(price_cfg, "poll_interval_seconds", 0.25) or 0.25) if price_cfg is not None else 0.25
        poll_interval = max(0.1, float(poll_interval))

        tol = getattr(args, "price_tolerance", None)
        if tol is None:
            tol = float(getattr(price_cfg, "touch_tolerance", 0.0) or 0.0) if price_cfg is not None else 0.0
        tol = max(0.0, float(tol))

        from_levels = bool(getattr(args, "from_levels", False))
        sym = str(getattr(args, "symbol", "") or "").strip()
        target_price = getattr(args, "target_price", None)
        iq_filter = str(getattr(args, "iq_symbol", "") or "").strip()
        if not from_levels:
            if not sym:
                raise RuntimeError("--symbol é obrigatório (ou use --from-levels)")
            if target_price is None:
                raise RuntimeError("--target-price é obrigatório (ou use --from-levels)")
        else:
            if iq_filter:
                sym = iq_filter

        step_delay = getattr(args, "asset_step_delay", None)
        stage_delay = getattr(args, "asset_stage_delay", None)
        touch_timeout_seconds = float(getattr(args, "touch_timeout", 180.0) or 180.0)
        touch_log_interval = float(getattr(args, "touch_log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
        continuous = bool(getattr(args, "continuous", False))
        max_trades = int(getattr(args, "max_trades", 0) or 0)
        debug = bool(getattr(args, "debug", False))
        debug_top = int(getattr(args, "debug_top", 12) or 12)
        price_timeout = float(getattr(args, "price_timeout", 300.0) or 300.0)

        def _iter_candidates() -> list[tuple[str, str, float, str, bool, float]]:
            out: list[tuple[str, str, float, str, bool, float]] = []
            if not from_levels:
                out.append((sym, sym, float(target_price), f"manual:{sym}:{float(target_price)}", False, 0.0))  # iq_symbol, api_symbol, target, id, once, cooldown
                return out
            for tr in getattr(config.api, "triggers", []):
                if iq_filter and str(tr.iq_symbol).strip().upper() != iq_filter.strip().upper():
                    continue
                api_sym = str(tr.api_symbol or tr.iq_symbol).strip()
                if not api_sym:
                    continue
                out.append(
                    (
                        str(tr.iq_symbol).strip(),
                        api_sym,
                        float(tr.target_price),
                        str(getattr(tr, "id", "") or f"trigger:{api_sym}:{float(tr.target_price)}"),
                        bool(getattr(tr, "once", False)),
                        float(getattr(tr, "cooldown_seconds", 0.0) or 0.0),
                    )
                )
            if not out:
                raise RuntimeError("Nenhum trigger encontrado em api.triggers/api.levels para armar")
            return out

        cooldown_until: dict[str, float] = {}
        fired_once: set[str] = set()
        trades_done = 0
        trade_lock_until = 0.0
        last_panel_ping_at = 0.0
        latest_prices: dict[str, float] = {}

        def _maybe_panel_ping(now: float, phase: str, extra: dict | None = None) -> None:
            nonlocal last_panel_ping_at
            if now - float(last_panel_ping_at) < 30.0:
                return
            
            # Ping de preço no console a cada 30 segundos
            if latest_prices:
                prices_str = ", ".join([f"{s}: {p:.6f}" for s, p in latest_prices.items()])
                logger.info("Ping Preços (API): %s", prices_str)

            try:
                panel = bot._panel_cfg()
            except Exception:
                panel = None
            if panel is None:
                return
            last_panel_ping_at = now
            payload = {
                "step": "ping", 
                "mode": "arm-vision", 
                "phase": str(phase or "").strip(),
                "prices": latest_prices, # Envia a lista de preços para o painel
                "continuous": bool(continuous),
                "trades_done": int(trades_done)
            }
            if isinstance(extra, dict) and extra:
                payload.update({str(k): v for k, v in extra.items()})
            try:
                bot._panel_emit("trade_step", payload)
            except Exception:
                pass

        def _eligible(now: float, trigger_id: str, once: bool) -> bool:
            if once and trigger_id in fired_once:
                return False
            until = cooldown_until.get(trigger_id)
            if until is not None and now < float(until):
                return False
            return True

        while True:
            now = time.monotonic()
            _maybe_panel_ping(now, "loop", {"continuous": bool(continuous), "trades_done": int(trades_done)})
            if float(trade_lock_until) > 0.0 and now < float(trade_lock_until):
                _maybe_panel_ping(now, "trade_lock", {"until": float(trade_lock_until)})
                time.sleep(0.10)
                continue

            candidates = _iter_candidates()
            eligible = [c for c in candidates if _eligible(now, c[3], bool(c[4]))]
            logger.info(
                "ArmVision: candidates=%d eligible=%d tol=%.8f poll=%.3fs price_timeout=%.1fs touch_timeout=%.1fs continuous=%s",
                int(len(candidates)),
                int(len(eligible)),
                float(tol),
                float(poll_interval),
                float(price_timeout),
                float(touch_timeout_seconds),
                str(continuous).lower(),
            )
            if not eligible:
                logger.info("ArmVision: nenhum candidato elegível (once/cooldown). Encerrando.")
                return 0

            by_api_symbol: dict[str, list[tuple[str, float, str, bool, float]]] = {}
            for iq_sym, api_sym, tgt, tid, once, cd in eligible:
                by_api_symbol.setdefault(str(api_sym), []).append((str(iq_sym), float(tgt), str(tid), bool(once), float(cd)))

            deadline = None if float(price_timeout) <= 0.0 else (time.monotonic() + max(1.0, float(price_timeout)))
            armed_iq: str | None = None
            armed_api: str | None = None
            armed_target: float | None = None
            armed_id: str | None = None
            armed_once: bool = False
            armed_cooldown: float = 0.0
            last_log_at = 0.0
            last_debug_dump_at = 0.0
            while True:
                if deadline is not None and time.monotonic() >= float(deadline):
                    break
                _maybe_panel_ping(time.monotonic(), "proximity", {"eligible": int(len(eligible))})
                best_delta = None
                best_iq = None
                best_api = None
                best_target = None
                best_px = None
                best_id = None
                best_once = False
                best_cd = 0.0
                all_deltas: list[tuple[float, str, str, float, float, str]] = []
                for api_sym, lst in by_api_symbol.items():
                    try:
                        px = bot._fetch_price_from_api(api_sym)
                    except Exception:
                        px = None
                    if px is not None:
                        latest_prices[api_sym] = float(px)
                    
                    if px is None:
                        continue
                    for iq_sym, tgt, tid, once, cd in lst:
                        d = abs(float(px) - float(tgt))
                        all_deltas.append((float(d), str(iq_sym), str(api_sym), float(px), float(tgt), str(tid)))
                        if (best_delta is None) or (float(d) < float(best_delta)):
                            best_delta = float(d)
                            best_iq = str(iq_sym)
                            best_api = str(api_sym)
                            best_target = float(tgt)
                            best_px = float(px)
                            best_id = str(tid)
                            best_once = bool(once)
                            best_cd = float(cd)
                now2 = time.monotonic()
                if (now2 - float(last_log_at)) >= max(0.2, float(poll_interval)):
                    last_log_at = now2
                    if best_delta is not None:
                        within = bool(float(best_delta) <= float(tol))
                        logger.info(
                            "ArmVision: best iq=%s api=%s px=%.6f target=%.6f delta=%.6f tol=%.6f within=%s",
                            str(best_iq),
                            str(best_api),
                            float(best_px),
                            float(best_target),
                            float(best_delta),
                            float(tol),
                            str(within).lower(),
                        )
                        if bool(debug) and all_deltas:
                            all_deltas.sort(key=lambda x: float(x[0]))
                            n = len(all_deltas) if int(debug_top) <= 0 else min(int(debug_top), len(all_deltas))
                            top = all_deltas[:n]
                            dump_now = within or (now2 - float(last_debug_dump_at) >= 5.0)
                            if dump_now:
                                last_debug_dump_at = now2
                                for d, iq_sym, api_sym, px, tgt, tid in top:
                                    logger.info(
                                        "ArmVision: cand iq=%s api=%s px=%.6f target=%.6f delta=%.6f within=%s id=%s",
                                        str(iq_sym),
                                        str(api_sym),
                                        float(px),
                                        float(tgt),
                                        float(d),
                                        str(float(d) <= float(tol)).lower(),
                                        str(tid),
                                    )
                    else:
                        logger.info("ArmVision: sem preço da API disponível (aguardando)")
                if best_delta is not None and float(best_delta) <= float(tol):
                    armed_iq = str(best_iq)
                    armed_api = str(best_api)
                    armed_target = float(best_target)
                    armed_id = str(best_id)
                    armed_once = bool(best_once)
                    armed_cooldown = float(best_cd)
                    break
                time.sleep(float(poll_interval))

            if armed_iq is None:
                logger.info("ArmVision: sem proximidade (timeout): price_timeout=%.1fs", float(price_timeout))
                if not bool(continuous):
                    return 2
                continue

            logger.info(
                "ArmVision: ARMADO: iq=%s api=%s target=%.6f tol=%.6f id=%s",
                str(armed_iq),
                str(armed_api),
                float(armed_target),
                float(tol),
                str(armed_id),
            )
            if bool(args.dry_run):
                if not bool(continuous):
                    return 0
                continue

            ok_open = bot._open_asset(
                armed_iq,
                step_delay_seconds=(None if step_delay is None else float(step_delay)),
                stage_delay_seconds=(None if stage_delay is None else float(stage_delay)),
                debug=bool(debug),
            )
            if not ok_open:
                logger.warning("ArmVision: ativo fechado/indisponível na lista: %s", str(armed_iq))
                if not bool(continuous):
                    return 2
                continue

            tolerance_px = int(config.gui.cross_tolerance_px)
            require_entry = bool(config.gui.touch_requires_entry)
            dt = 1.0 / max(60.0, float(config.gui.fps) * 6.0)

            touch_deadline = time.monotonic() + max(1.0, float(touch_timeout_seconds))
            last_support_y: int | None = None
            last_resistance_y: int | None = None
            was_in_support: bool | None = None
            was_in_resistance: bool | None = None
            stable_support = 0
            stable_resistance = 0
            stable_support_y: int | None = None
            stable_resistance_y: int | None = None
            last_adjust_at = 0.0
            last_touch_log_at = 0.0

            logger.info("ArmVision: aguardando toque (auto direção) timeout=%.1fs", float(touch_timeout_seconds))
            touched = False
            while time.monotonic() < touch_deadline:
                now3 = time.monotonic()
                _maybe_panel_ping(now3, "touch", {"iq_symbol": str(armed_iq)})
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)
                if vr.price_y is None:
                    time.sleep(dt)
                    continue
                price_y = int(vr.price_y)

                if vr.support_y is not None:
                    last_support_y = int(vr.support_y)
                if vr.resistance_y is not None:
                    last_resistance_y = int(vr.resistance_y)

                if last_support_y is None:
                    stable_support = 0
                    stable_support_y = None
                else:
                    if stable_support_y is None:
                        stable_support_y = int(last_support_y)
                        stable_support = 1
                    else:
                        if abs(int(last_support_y) - int(stable_support_y)) <= max(1, tolerance_px):
                            stable_support += 1
                        else:
                            stable_support_y = int(last_support_y)
                            stable_support = 1

                if last_resistance_y is None:
                    stable_resistance = 0
                    stable_resistance_y = None
                else:
                    if stable_resistance_y is None:
                        stable_resistance_y = int(last_resistance_y)
                        stable_resistance = 1
                    else:
                        if abs(int(last_resistance_y) - int(stable_resistance_y)) <= max(1, tolerance_px):
                            stable_resistance += 1
                        else:
                            stable_resistance_y = int(last_resistance_y)
                            stable_resistance = 1

                if (stable_support_y is None and stable_resistance_y is None) and auto_adjust and (now3 - float(last_adjust_at) >= 0.8):
                    last_adjust_at = now3
                    bot._try_make_lines_visible()

                inside_support = None
                inside_resistance = None
                touched_support = False
                touched_resistance = False
                if stable_support_y is not None and stable_support >= 1:
                    inside_support = abs(int(price_y) - int(stable_support_y)) <= tolerance_px
                    if require_entry:
                        if was_in_support is None:
                            was_in_support = inside_support
                        elif bool(inside_support) and (not bool(was_in_support)):
                            touched_support = True
                        was_in_support = inside_support
                    else:
                        if bool(inside_support):
                            touched_support = True
                if stable_resistance_y is not None and stable_resistance >= 1:
                    inside_resistance = abs(int(price_y) - int(stable_resistance_y)) <= tolerance_px
                    if require_entry:
                        if was_in_resistance is None:
                            was_in_resistance = inside_resistance
                        elif bool(inside_resistance) and (not bool(was_in_resistance)):
                            touched_resistance = True
                        was_in_resistance = inside_resistance
                    else:
                        if bool(inside_resistance):
                            touched_resistance = True

                if now3 - float(last_touch_log_at) >= max(0.2, float(touch_log_interval)):
                    last_touch_log_at = now3
                    logger.info(
                        "ArmVisionTouch: price_y=%s support_y=%s resistance_y=%s inside_support=%s inside_resistance=%s tol=%s",
                        int(price_y),
                        (None if stable_support_y is None else int(stable_support_y)),
                        (None if stable_resistance_y is None else int(stable_resistance_y)),
                        inside_support,
                        inside_resistance,
                        int(tolerance_px),
                    )

                if touched_support or touched_resistance:
                    if touched_support and touched_resistance:
                        ds = abs(int(price_y) - int(stable_support_y)) if stable_support_y is not None else 10**9
                        dr = abs(int(price_y) - int(stable_resistance_y)) if stable_resistance_y is not None else 10**9
                        direction = "call" if ds <= dr else "put"
                    elif touched_resistance:
                        direction = "put"
                    else:
                        direction = "call"
                    logger.info("ArmVision: TOQUE DETECTADO: direction=%s price_y=%s", direction, int(price_y))
                    
                    # Captura o preço da API no momento do trade
                    trade_px = None
                    if armed_api:
                        try:
                            trade_px = bot._fetch_price_from_api(armed_api)
                        except Exception:
                            trade_px = None
                    
                    bot._execute_trade(direction)
                    
                    # Envia evento de trade iniciado para o painel
                    if armed_iq:
                        try:
                            bot._panel_emit("trade_step", {
                                "step": "trade_opened",
                                "iq_symbol": str(armed_iq),
                                "api_symbol": str(armed_api or ""),
                                "direction": str(direction),
                                "target_price": float(armed_target or 0.0),
                                "entry_price": float(trade_px) if trade_px is not None else None,
                                "trigger_id": str(armed_id or "")
                            })
                        except Exception:
                            pass

                    touched = True
                    break

                time.sleep(dt)

            if not touched:
                logger.info("ArmVision: Sem toque (timeout): timeout=%.1fs", float(touch_timeout_seconds))
                if not bool(continuous):
                    return 2
            else:
                trades_done += 1
                if armed_id is not None:
                    if bool(armed_once):
                        fired_once.add(str(armed_id))
                    cd = max(0.0, float(armed_cooldown))
                    if cd > 0.0:
                        cooldown_until[str(armed_id)] = time.monotonic() + cd
                trade_lock_until = time.monotonic() + max(1.0, float(config.gui.expiry_seconds))
                if int(max_trades) > 0 and int(trades_done) >= int(max_trades):
                    logger.info("ArmVision: max_trades atingido: %d", int(trades_done))
                    return 0
                
                # Aguarda o tempo de expiração para verificar o resultado
                expiry_sec = float(config.gui.expiry_seconds)
                logger.info("ArmVision: aguardando %ds de expiração para checar resultado...", int(expiry_sec))
                
                # Espera 5 segundos a menos para não perder o timing da próxima operação, 
                # mas o suficiente para o preço ter se movido
                time.sleep(max(1.0, expiry_sec - 5.0))
                
                result_px = None
                if armed_api:
                    try:
                        result_px = bot._fetch_price_from_api(armed_api)
                    except Exception:
                        result_px = None
                
                if trade_px is not None and result_px is not None:
                    win = False
                    if direction == "call":
                        win = float(result_px) > float(trade_px)
                    else:
                        win = float(result_px) < float(trade_px)
                    
                    status = "WIN" if win else "LOSS"
                    logger.info("ArmVision: RESULTADO: %s (Entry: %.6f, Exit: %.6f)", status, float(trade_px), float(result_px))
                    
                    # Envia resultado para o painel
                    try:
                        bot._panel_emit("trade_result", {
                            "iq_symbol": str(armed_iq),
                            "api_symbol": str(armed_api or ""),
                            "direction": str(direction),
                            "entry_price": float(trade_px),
                            "exit_price": float(result_px),
                            "win": bool(win),
                            "status": status,
                            "trigger_id": str(armed_id or "")
                        })
                    except Exception:
                        pass
                else:
                    logger.info("ArmVision: não foi possível determinar resultado (preço API indisponível)")

            if not bool(continuous):
                return 0

    if args.cmd == "hsv":
        capturer = ScreenCapturer(None if bool(args.full) else config.gui.roi)
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Instale 'opencv-python' e 'numpy' para usar hsv") from e

        def one() -> None:
            x, y = get_cursor_pos()
            bgr, left, top = capturer.grab_bgr_with_origin()
            ix = int(x - left)
            iy = int(y - top)
            h, w = bgr.shape[:2]
            if ix < 0 or iy < 0 or ix >= w or iy >= h:
                logger.info("Fora da captura: mouse=(%d,%d) area=(%d,%d)+(%d,%d)", x, y, left, top, w, h)
                return
            px_bgr = bgr[iy, ix].astype(np.uint8)
            px_hsv = cv2.cvtColor(px_bgr.reshape((1, 1, 3)), cv2.COLOR_BGR2HSV)[0, 0]
            logger.info(
                "mouse=(%d,%d) roi_xy=(%d,%d) BGR=(%d,%d,%d) HSV=(%d,%d,%d)",
                x,
                y,
                ix,
                iy,
                int(px_bgr[0]),
                int(px_bgr[1]),
                int(px_bgr[2]),
                int(px_hsv[0]),
                int(px_hsv[1]),
                int(px_hsv[2]),
            )

        if not args.watch:
            one()
            return 0
        try:
            import time

            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "alerts":
        bot = IqOptionGuiBot(config=config, dry_run=True)

        def one() -> None:
            anchor = bot._find_alert_anchor_point()
            if anchor is None:
                logger.info("Alerta: nenhum")
                return
            open_pt = None
            close_pt = None
            try:
                open_pt = (
                    int(anchor.x) + int(config.gui.alerts_open_offset_x),
                    int(anchor.y) + int(config.gui.alerts_open_offset_y),
                )
                close_pt = (
                    int(anchor.x) + int(config.gui.alerts_close_offset_x),
                    int(anchor.y) + int(config.gui.alerts_close_offset_y),
                )
            except Exception:
                open_pt = None
                close_pt = None
            logger.info("Alerta: anchor=%s open=%s close=%s", anchor, open_pt, close_pt)

        one()
        if not args.watch:
            return 0
        try:
            import time

            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "detect":
        capturer = ScreenCapturer(config.gui.roi)
        try:
            import time

            def one() -> None:
                bgr = capturer.grab_bgr()
                vr = analyze_frame(bgr, config.gui)
                logger.info("Detect: price_y=%s buy_y=%s sell_y=%s", vr.price_y, vr.support_y, vr.resistance_y)

            one()
            if not args.watch:
                return 0
            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "touch-debug":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        direction_norm = str(getattr(args, "direction", "") or "").strip().lower()
        timeout_seconds = float(getattr(args, "timeout", 60.0) or 60.0)
        log_interval = float(getattr(args, "log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
        show = bool(getattr(args, "show", False))
        save_dir_raw = getattr(args, "save_dir", None)
        save_interval = float(getattr(args, "save_interval", 0.0) or 0.0)
        save_on_touch = bool(getattr(args, "save_on_touch", False))

        if direction_norm not in {"call", "put"}:
            raise RuntimeError("direction inválida, use --direction call|put")

        cv2 = None
        save_dir: Path | None = None
        if save_dir_raw:
            save_dir = Path(str(save_dir_raw))
        if show or save_dir is not None:
            try:
                import cv2  # type: ignore[import-not-found]
            except Exception as e:
                raise RuntimeError("Instale 'opencv-python' para usar --show/--save-dir") from e

        if save_dir is not None:
            save_dir.mkdir(parents=True, exist_ok=True)

        tolerance_px = int(config.gui.cross_tolerance_px)
        require_entry = bool(config.gui.touch_requires_entry)
        min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
        dt = 1.0 / max(24.0, float(config.gui.fps) * 4.0)

        deadline = time.monotonic() + float(timeout_seconds)
        last_support_y: int | None = None
        last_resistance_y: int | None = None
        was_inside: bool | None = None
        last_adjust_at = 0.0
        last_log_at = 0.0
        last_save_at = 0.0
        stable_line_count = 0
        stable_line_y: int | None = None

        def _annotate(img):
            if cv2 is None:
                return img
            view = img.copy()
            try:
                _, w = view.shape[:2]
                cv2.line(view, (0, int(price_y)), (int(w - 1), int(price_y)), (255, 255, 255), 1)
                if last_support_y is not None:
                    cv2.line(view, (0, int(last_support_y)), (int(w - 1), int(last_support_y)), (0, 255, 0), 2)
                if last_resistance_y is not None:
                    cv2.line(view, (0, int(last_resistance_y)), (int(w - 1), int(last_resistance_y)), (255, 0, 255), 2)
            except Exception:
                pass
            return view

        try:
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)

                if vr.price_y is None:
                    if show and cv2 is not None:
                        cv2.imshow("touch-debug", frame)
                        if int(cv2.waitKey(1)) == 27:
                            break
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
                    if auto_adjust and (now - float(last_adjust_at) >= 0.8):
                        last_adjust_at = now
                        bot._try_make_lines_visible()
                    stable_line_count = 0
                    stable_line_y = None
                else:
                    if stable_line_y is None:
                        stable_line_y = int(line_y)
                        stable_line_count = 1
                    else:
                        if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                            stable_line_count += 1
                        else:
                            stable_line_y = int(line_y)
                            stable_line_count = 1

                inside = None
                touched = False
                if line_y is not None and stable_line_count >= 2:
                    inside = abs(int(price_y) - int(line_y)) <= tolerance_px
                    if require_entry:
                        if was_inside is None:
                            was_inside = inside
                        elif bool(inside) and (not bool(was_inside)):
                            touched = True
                        was_inside = inside
                    else:
                        if bool(inside):
                            touched = True

                if now - float(last_log_at) >= max(0.2, log_interval):
                    last_log_at = now
                    logger.info(
                        "TouchDebug: price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if save_dir is not None and save_interval > 0.0 and (now - float(last_save_at) >= float(save_interval)):
                    last_save_at = now
                    if cv2 is not None:
                        annotated = _annotate(frame)
                        out = save_dir / f"touch_debug_{int(time.time() * 1000)}.png"
                        try:
                            cv2.imwrite(str(out), annotated)
                            logger.info("TouchDebug: snapshot salvo: %s", str(out))
                        except Exception:
                            logger.exception("TouchDebug: falha ao salvar snapshot em %s", str(out))

                if show and cv2 is not None:
                    cv2.imshow("touch-debug", _annotate(frame))
                    if int(cv2.waitKey(1)) == 27:
                        break

                if touched:
                    logger.info("TouchDebug: TOQUE DETECTADO direction=%s line_y=%s price_y=%s", direction_norm, line_y, price_y)
                    if save_dir is not None and save_on_touch and cv2 is not None:
                        annotated = _annotate(frame)
                        out = save_dir / f"touch_debug_touch_{int(time.time() * 1000)}.png"
                        try:
                            cv2.imwrite(str(out), annotated)
                            logger.info("TouchDebug: snapshot do toque salvo: %s", str(out))
                        except Exception:
                            logger.exception("TouchDebug: falha ao salvar snapshot do toque em %s", str(out))
                    return 0

                time.sleep(dt)
        except KeyboardInterrupt:
            return 0
        finally:
            if show and cv2 is not None:
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

        logger.info("TouchDebug: timeout sem detectar toque direction=%s timeout=%ss", direction_norm, timeout_seconds)
        return 2

    if args.cmd == "touch-debug-multi":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        idx = int(getattr(args, "idx", -1))
        direction_norm = str(getattr(args, "direction", "") or "").strip().lower()
        timeout_seconds = float(getattr(args, "timeout", 60.0) or 60.0)
        log_interval = float(getattr(args, "log_interval", 1.0) or 1.0)
        show = bool(getattr(args, "show", False))

        assets = list(getattr(config.gui, "multi_assets", []) or [])
        if idx < 0 or idx >= len(assets):
            raise RuntimeError(f"idx inválido: {idx}. multi_assets tem {len(assets)} itens.")

        roi = assets[idx].roi

        if direction_norm not in {"call", "put"}:
            raise RuntimeError("direction inválida, use --direction call|put")

        cv2 = None
        if show:
            try:
                import cv2  # type: ignore[import-not-found]
            except Exception as e:
                raise RuntimeError("Instale 'opencv-python' para usar --show") from e

        tolerance_px = int(config.gui.cross_tolerance_px)
        require_entry = bool(config.gui.touch_requires_entry)
        min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
        dt = 1.0 / max(24.0, float(config.gui.fps))

        _, ui_capturer = bot._ensure_capturers()
        deadline = time.monotonic() + float(timeout_seconds)
        last_support_y: int | None = None
        last_resistance_y: int | None = None
        was_inside: bool | None = None
        last_log_at = 0.0
        stable_line_count = 0
        stable_line_y: int | None = None

        def _annotate(img, price_y2: int | None):
            if cv2 is None:
                return img
            view = img.copy()
            try:
                _, w = view.shape[:2]
                if price_y2 is not None:
                    cv2.line(view, (0, int(price_y2)), (int(w - 1), int(price_y2)), (255, 255, 255), 1)
                if last_support_y is not None:
                    cv2.line(view, (0, int(last_support_y)), (int(w - 1), int(last_support_y)), (0, 255, 0), 2)
                if last_resistance_y is not None:
                    cv2.line(view, (0, int(last_resistance_y)), (int(w - 1), int(last_resistance_y)), (255, 0, 255), 2)
            except Exception:
                pass
            return view

        try:
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
                vr = analyze_frame(frame, config.gui)

                if vr.price_y is None:
                    if show and cv2 is not None:
                        cv2.imshow(f"touch-debug-multi idx={idx}", frame)
                        if int(cv2.waitKey(1)) == 27:
                            break
                    if now - float(last_log_at) >= max(0.2, log_interval):
                        last_log_at = now
                        logger.info("TouchDebugMulti: idx=%d price_y=None (ajuste gui.price_hsv_* ou gui.price_from_resistance_mask)", int(idx))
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
                    stable_line_count = 0
                    stable_line_y = None
                else:
                    if stable_line_y is None:
                        stable_line_y = int(line_y)
                        stable_line_count = 1
                    else:
                        if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                            stable_line_count += 1
                        else:
                            stable_line_y = int(line_y)
                            stable_line_count = 1

                inside = None
                touched = False
                if line_y is not None and stable_line_count >= 2:
                    inside = abs(int(price_y) - int(line_y)) <= tolerance_px
                    if require_entry:
                        if was_inside is None:
                            was_inside = inside
                        elif bool(inside) and (not bool(was_inside)):
                            touched = True
                        was_inside = inside
                    else:
                        if bool(inside):
                            touched = True

                if now - float(last_log_at) >= max(0.2, log_interval):
                    last_log_at = now
                    logger.info(
                        "TouchDebugMulti: idx=%d price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(idx),
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if show and cv2 is not None:
                    cv2.imshow(f"touch-debug-multi idx={idx}", _annotate(frame, price_y))
                    if int(cv2.waitKey(1)) == 27:
                        break

                if touched:
                    logger.info(
                        "TouchDebugMulti: TOQUE DETECTADO idx=%d direction=%s line_y=%s price_y=%s",
                        int(idx),
                        direction_norm,
                        (None if line_y is None else int(line_y)),
                        int(price_y),
                    )
                    return 0

                time.sleep(dt)
        except KeyboardInterrupt:
            return 0
        finally:
            if show and cv2 is not None:
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

        logger.info("TouchDebugMulti: timeout sem detectar toque idx=%d direction=%s timeout=%ss", int(idx), direction_norm, timeout_seconds)
        return 2

    if args.cmd == "finnhub-ws-test":
        import json
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        bot._try_load_dotenv(".env")

        key_env = str(getattr(config.api.price, "finnhub_api_key_env", "FINNHUB_API_KEY") or "FINNHUB_API_KEY").strip()
        api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key:
            raise RuntimeError(f"Defina a variável de ambiente {key_env}")

        raw_symbols = str(getattr(args, "symbols", "") or "").strip()
        syms_raw = [s.strip() for s in raw_symbols.replace(";", ",").split(",") if s.strip()]
        syms: list[str] = []
        for s in syms_raw:
            try:
                s2 = str(getattr(bot, "_normalize_finnhub_symbol")(s))  # type: ignore[misc]
            except Exception:
                s2 = str(s)
            s2 = str(s2 or "").strip()
            if s2:
                syms.append(s2)
        if not syms:
            raise RuntimeError("--symbols está vazio")

        timeout_seconds = max(1.0, float(getattr(args, "timeout", 30.0) or 30.0))

        try:
            import websocket  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError(
                "Dependência ausente: instale 'websocket-client' (python -m pip install websocket-client)"
            ) from e

        open_ev = threading.Event()
        closed_ev = threading.Event()
        last_tick_at: dict[str, float] = {}

        def _on_open(ws) -> None:  # type: ignore[no-untyped-def]
            for s in syms:
                ws.send(json.dumps({"type": "subscribe", "symbol": s}))
            open_ev.set()

        def _on_close(ws, close_status_code, close_msg) -> None:  # type: ignore[no-untyped-def]
            closed_ev.set()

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
            if not isinstance(data, list):
                return
            now = time.monotonic()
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
                last_tick_at[s] = now
                logger.info("Finnhub WS tick: symbol=%s price=%s", s, p)

        ws_url = f"wss://ws.finnhub.io?token={api_key}"
        ws = websocket.WebSocketApp(
            ws_url,
            on_open=_on_open,
            on_message=_on_message,
            on_error=_on_error,
            on_close=_on_close,
        )

        def _run() -> None:
            try:
                ws.run_forever(ping_interval=20, ping_timeout=10)
            finally:
                closed_ev.set()

        th = threading.Thread(target=_run, daemon=True, name="finnhub-ws-test")
        th.start()

        open_ev.wait(timeout=5.0)
        deadline = time.monotonic() + timeout_seconds
        try:
            while time.monotonic() < deadline and not closed_ev.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            try:
                ws.close()
            except Exception:
                pass

        any_tick = any((time.monotonic() - float(last_tick_at.get(s, 0.0))) < timeout_seconds for s in syms)
        return 0 if any_tick else 2

    if args.cmd == "show-multi-rois":
        import time

        assets = list(getattr(config.gui, "multi_assets", []) or [])
        if not assets:
            raise RuntimeError("gui.multi_assets está vazio")

        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Instale 'opencv-python' e 'numpy' para usar show-multi-rois") from e

        cols = max(1, int(getattr(args, "cols", 3) or 3))
        thumb_w = max(160, int(getattr(args, "thumb_width", 520) or 520))
        interval = max(0.05, float(getattr(args, "interval", 0.4) or 0.4))
        once = bool(getattr(args, "once", False))

        bot = IqOptionGuiBot(config=config, dry_run=True)
        _, ui_capturer = bot._ensure_capturers()

        def _make_mosaic() -> object:
            thumbs: list[object] = []
            max_h = 0
            for idx, a in enumerate(assets):
                frame, _, _ = ui_capturer.grab_bgr_with_origin(a.roi)
                h, w = frame.shape[:2]
                if w <= 0 or h <= 0:
                    continue
                scale = float(thumb_w) / float(w)
                th = max(1, int(round(float(h) * float(scale))))
                thumb = cv2.resize(frame, (int(thumb_w), int(th)), interpolation=cv2.INTER_AREA)
                label = f"idx={idx}"
                nm = str(getattr(a, "name", "") or "").strip()
                if nm:
                    label += f" {nm}"
                cv2.rectangle(thumb, (0, 0), (int(thumb_w - 1), int(th - 1)), (0, 255, 255), 2)
                cv2.putText(
                    thumb,
                    label,
                    (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
                thumbs.append(thumb)
                max_h = max(int(max_h), int(th))

            if not thumbs:
                return np.zeros((200, 600, 3), dtype=np.uint8)

            rows = int((len(thumbs) + cols - 1) // cols)
            pad = 10
            cell_w = int(thumb_w)
            cell_h = int(max_h)
            canvas_h = int(rows * cell_h + (rows + 1) * pad)
            canvas_w = int(cols * cell_w + (cols + 1) * pad)
            canvas = np.zeros((canvas_h, canvas_w, 3), dtype=np.uint8)

            for i, thumb in enumerate(thumbs):
                r = int(i // cols)
                c = int(i % cols)
                y0 = int(pad + r * (cell_h + pad))
                x0 = int(pad + c * (cell_w + pad))
                th, tw = thumb.shape[:2]
                canvas[y0 : y0 + th, x0 : x0 + tw] = thumb
            return canvas

        try:
            while True:
                mosaic = _make_mosaic()
                cv2.imshow("show-multi-rois", mosaic)
                key = int(cv2.waitKey(1)) if not once else int(cv2.waitKey(250))
                if key == 27:
                    break
                if once:
                    break
                time.sleep(interval)
        finally:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        return 0

    raise RuntimeError("comando não suportado")


if __name__ == "__main__":
    raise SystemExit(main())

