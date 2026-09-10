"""Status compartilhado da análise IQ Chart (JSON) para a janela do Manager."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

STATUS_FILENAME = "iq_chart_status.json"

_lock = threading.RLock()
_default_path: Path | None = None
_mem_state: dict[str, Any] | None = None
_last_scan_write_at: float = 0.0


def status_path(base_dir: str | Path | None = None) -> Path:
    global _default_path
    if base_dir is not None:
        return Path(base_dir) / STATUS_FILENAME
    if _default_path is None:
        _default_path = Path.cwd() / STATUS_FILENAME
    return _default_path


def set_status_base_dir(base_dir: str | Path) -> None:
    global _default_path, _mem_state, _last_scan_write_at
    _default_path = Path(base_dir) / STATUS_FILENAME
    _mem_state = None
    _last_scan_write_at = 0.0


def _empty_state() -> dict[str, Any]:
    return {
        "updated_at": 0.0,
        "running": False,
        "tf": "",
        "scope": "",
        "poll_seconds": 0.0,
        "cycle": 0,
        "assets_total": 0,
        "assets_index": 0,
        "current_asset": "",
        "phase": "idle",  # idle | scanning | smart_entry | stopped
        "cycle_started_at": 0.0,
        "last_signal": None,
        "last_error": "",
        "message": "",
        "assets": {},
        "pending_paper": {},
    }


def _asset_bucket(assets: dict[str, Any], symbol: str) -> dict[str, Any]:
    key = str(symbol or "").strip().upper()
    if not key:
        key = "?"
    bucket = assets.get(key)
    if not isinstance(bucket, dict):
        bucket = {
            "scans": 0,
            "last_scan_at": 0.0,
            "last_pattern": "",
            "last_direction": "",
            "signals": 0,
            "paper_wins": 0,
            "paper_losses": 0,
            "paper_pending": 0,
            "real_wins": 0,
            "real_losses": 0,
            "last_result": "",
            "last_result_kind": "",
            "last_result_at": 0.0,
        }
        assets[key] = bucket
    return bucket


def _read_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return _empty_state()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return _empty_state()
        base = _empty_state()
        base.update(raw)
        if not isinstance(base.get("assets"), dict):
            base["assets"] = {}
        if not isinstance(base.get("pending_paper"), dict):
            base["pending_paper"] = {}
        return base
    except Exception:
        return _empty_state()


def load_status(path: Path | None = None) -> dict[str, Any]:
    """Sempre lê o arquivo (Manager e robô são processos diferentes)."""
    p = path or status_path()
    with _lock:
        return _read_file(p)


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    global _mem_state
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(data)
    payload["updated_at"] = time.time()
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix="iq_chart_status_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
        if path.resolve() == status_path().resolve():
            _mem_state = dict(payload)
            _mem_state["assets"] = {
                k: dict(v) if isinstance(v, dict) else v
                for k, v in (payload.get("assets") or {}).items()
            }
            _mem_state["pending_paper"] = dict(payload.get("pending_paper") or {})
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _ensure_mem() -> dict[str, Any]:
    global _mem_state
    if _mem_state is None:
        state = _read_file(status_path())
        _mem_state = state
    if not isinstance(_mem_state.get("assets"), dict):
        _mem_state["assets"] = {}
    if not isinstance(_mem_state.get("pending_paper"), dict):
        _mem_state["pending_paper"] = {}
    return _mem_state


def update_status(**kwargs: Any) -> dict[str, Any]:
    p = status_path()
    with _lock:
        state = _ensure_mem()
        for k, v in kwargs.items():
            if k == "assets" and isinstance(v, dict):
                state["assets"] = v
            elif k == "pending_paper" and isinstance(v, dict):
                state["pending_paper"] = v
            else:
                state[k] = v
        _atomic_write(p, state)
        return dict(state)


def mark_running(*, tf: str, scope: str, poll_seconds: float, message: str = "") -> None:
    update_status(
        running=True,
        tf=str(tf or ""),
        scope=str(scope or ""),
        poll_seconds=float(poll_seconds or 0.0),
        phase="scanning",
        message=str(message or "Analisador iniciado"),
        last_error="",
    )


def mark_stopped(message: str = "Parado") -> None:
    update_status(
        running=False,
        phase="stopped",
        current_asset="",
        assets_index=0,
        message=str(message or "Parado"),
    )


def begin_cycle(*, cycle: int, assets_total: int) -> None:
    update_status(
        running=True,
        phase="scanning",
        cycle=int(cycle),
        assets_total=int(assets_total),
        assets_index=0,
        current_asset="",
        cycle_started_at=time.time(),
        message=f"Ciclo {int(cycle)} — {int(assets_total)} ativo(s)",
    )


def set_scanning(asset: str, *, index: int, total: int, cycle: int) -> None:
    """Atualiza ativo atual; faz throttle de escrita para não sobrecarregar disco."""
    global _last_scan_write_at
    now = time.time()
    with _lock:
        state = _ensure_mem()
        state["running"] = True
        state["phase"] = "scanning"
        state["current_asset"] = str(asset or "")
        state["assets_index"] = int(index)
        state["assets_total"] = int(total)
        state["cycle"] = int(cycle)
        state["message"] = f"Analisando {asset} ({int(index)}/{int(total)})"
        bucket = _asset_bucket(state["assets"], asset)
        bucket["scans"] = int(bucket.get("scans") or 0) + 1
        bucket["last_scan_at"] = now
        force = int(index) <= 1 or int(index) >= int(total)
        if force or (now - _last_scan_write_at) >= 0.35:
            _last_scan_write_at = now
            _atomic_write(status_path(), state)


def set_smart_entry(asset: str, *, direction: str, message: str = "") -> None:
    update_status(
        running=True,
        phase="smart_entry",
        current_asset=str(asset or ""),
        message=str(message or f"Smart entry {asset} {direction.upper()}"),
    )


def note_asset_scanned(asset: str) -> None:
    """No-op leve: contagem principal já ocorre em set_scanning."""
    _ = asset


def note_signal(
    asset: str,
    *,
    direction: str,
    pattern: str,
    signal_key: str = "",
    entry_bar_ts: float = 0.0,
) -> None:
    now = time.time()
    with _lock:
        state = _ensure_mem()
        bucket = _asset_bucket(state["assets"], asset)
        bucket["signals"] = int(bucket.get("signals") or 0) + 1
        bucket["last_pattern"] = str(pattern or "")
        bucket["last_direction"] = str(direction or "").lower()
        state["last_signal"] = {
            "symbol": str(asset),
            "direction": str(direction or "").lower(),
            "pattern": str(pattern or ""),
            "signal_key": str(signal_key or ""),
            "ts": now,
        }
        key = str(asset or "").strip().upper()
        pending = state.get("pending_paper")
        if not isinstance(pending, dict):
            pending = {}
            state["pending_paper"] = pending
        if entry_bar_ts > 0:
            pending[key] = {
                "direction": str(direction or "").lower(),
                "pattern": str(pattern or ""),
                "signal_key": str(signal_key or ""),
                "entry_bar_ts": float(entry_bar_ts),
                "created_at": now,
            }
            bucket["paper_pending"] = 1
        _atomic_write(status_path(), state)


def settle_paper_if_ready(
    asset: str,
    *,
    closed_bars: list[dict[str, Any]],
) -> str | None:
    """Fecha paper quando a vela de entrada já estiver fechada.

    Retorna 'win' | 'loss' | None.
    Regra: CALL win se close >= open; PUT win se close <= open.
    """
    p = status_path()
    key = str(asset or "").strip().upper()
    with _lock:
        state = _ensure_mem()
        pending = state.get("pending_paper")
        if not isinstance(pending, dict):
            return None
        item = pending.get(key)
        if not isinstance(item, dict):
            return None
        entry_ts = float(item.get("entry_bar_ts") or 0.0)
        direction = str(item.get("direction") or "").strip().lower()
        if entry_ts <= 0 or direction not in {"call", "put"}:
            pending.pop(key, None)
            bucket = _asset_bucket(state["assets"], asset)
            bucket["paper_pending"] = 0
            _atomic_write(p, state)
            return None

        bar = None
        for row in closed_bars:
            try:
                if abs(float(row.get("ts") or 0.0) - entry_ts) < 0.5:
                    bar = row
                    break
            except Exception:
                continue
        if bar is None:
            candidates = []
            for row in closed_bars:
                try:
                    ts = float(row.get("ts") or 0.0)
                except Exception:
                    continue
                if ts >= entry_ts - 0.5:
                    candidates.append(row)
            if not candidates:
                return None
            bar = candidates[0]
            try:
                # Ainda formando: a vela de entrada não fechou
                if float(bar.get("ts") or 0.0) > entry_ts + 1.0:
                    newest = float(closed_bars[-1].get("ts") or 0.0) if closed_bars else 0.0
                    if newest < entry_ts:
                        return None
            except Exception:
                return None

        try:
            o = float(bar["open"])
            c = float(bar["close"])
        except Exception:
            return None

        if direction == "call":
            result = "win" if c >= o else "loss"
        else:
            result = "win" if c <= o else "loss"

        pending.pop(key, None)
        bucket = _asset_bucket(state["assets"], asset)
        bucket["paper_pending"] = 0
        if result == "win":
            bucket["paper_wins"] = int(bucket.get("paper_wins") or 0) + 1
        else:
            bucket["paper_losses"] = int(bucket.get("paper_losses") or 0) + 1
        bucket["last_result"] = result
        bucket["last_result_kind"] = "paper"
        bucket["last_result_at"] = time.time()
        state["message"] = f"Paper {result.upper()} em {asset}"
        _atomic_write(p, state)
        return result


def record_real_result(asset: str, result: str, *, is_gale: bool = False) -> None:
    res = str(result or "").strip().lower()
    if res not in {"win", "loss"}:
        return
    p = status_path()
    with _lock:
        state = _ensure_mem()
        bucket = _asset_bucket(state["assets"], asset)
        if res == "win":
            bucket["real_wins"] = int(bucket.get("real_wins") or 0) + 1
        else:
            bucket["real_losses"] = int(bucket.get("real_losses") or 0) + 1
        bucket["last_result"] = res
        bucket["last_result_kind"] = "real_gale" if is_gale else "real"
        bucket["last_result_at"] = time.time()
        state["message"] = f"Real {res.upper()} em {asset}" + (" (gale)" if is_gale else "")
        _atomic_write(p, state)


def note_error(message: str) -> None:
    update_status(last_error=str(message or ""), message=str(message or ""))


def winrate(wins: int, losses: int) -> float | None:
    total = int(wins) + int(losses)
    if total <= 0:
        return None
    return 100.0 * float(wins) / float(total)
