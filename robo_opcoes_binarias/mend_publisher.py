from __future__ import annotations

import argparse
import datetime
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.request
import unicodedata
from pathlib import Path
from typing import Callable

from .config import load_config
from .logging_conf import configure_logging
from .win_input import find_window_client_rect, find_window_rect, get_window_texts

logger = logging.getLogger("robo.mend_publisher")

_MEND_TF_RE = r"(?:M\d+|H\d+|D1|W1|MN1)"
_MEND_PREFIX_RE = r"(?:MEND\s*[-:]?\s*)?"
_MEND_POSSIBLE_RE = re.compile(
    rf"{_MEND_PREFIX_RE}(?P<symbol>[A-Z0-9_./-]+)\s*:?\s*POSSIVEL\s+REVERSAO\s+DE\s+(?P<side>COMPRA|VENDA)\s+(?P<tf>{_MEND_TF_RE})\b",
    re.IGNORECASE,
)
_MEND_CONFIRMED_RE = re.compile(
    rf"{_MEND_PREFIX_RE}(?P<symbol>[A-Z0-9_./-]+)\s*:?\s*REVERSAO\s+CONFIRMADA\s+(?P<tf>{_MEND_TF_RE})\b",
    re.IGNORECASE,
)
_LINE_DATETIME_RE = re.compile(
    r"(?P<y>\d{4})[./-](?P<m>\d{2})[./-](?P<d>\d{2})\s+(?P<h>\d{2}):(?P<min>\d{2}):(?P<s>\d{2})"
)
_LINE_TIME_RE = re.compile(r"(?<!\d)(?P<h>\d{2}):(?P<min>\d{2}):(?P<s>\d{2})(?!\d)")


def _normalize_symbol(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def _normalize_timeframe(value: str) -> str:
    return str(value or "").strip().upper().replace(" ", "")


def _normalize_roi_rect(value: object) -> tuple[int, int, int, int] | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)) and len(value) == 4:
        try:
            x = int(value[0])
            y = int(value[1])
            w = int(value[2])
            h = int(value[3])
        except Exception:
            return None
        if w <= 0 or h <= 0:
            return None
        return (x, y, w, h)
    for attrs in (("left", "top", "width", "height"), ("x", "y", "width", "height")):
        try:
            x = int(getattr(value, attrs[0]))
            y = int(getattr(value, attrs[1]))
            w = int(getattr(value, attrs[2]))
            h = int(getattr(value, attrs[3]))
        except Exception:
            continue
        if w <= 0 or h <= 0:
            return None
        return (x, y, w, h)
    return None


def _crop_image_to_relative_roi(img, roi: tuple[int, int, int, int] | None):
    if roi is None:
        return img
    try:
        img_height = int(getattr(img, "shape")[0])
        img_width = int(getattr(img, "shape")[1])
    except Exception:
        return img
    x, y, w, h = roi
    x1 = max(0, min(img_width, int(x)))
    y1 = max(0, min(img_height, int(y)))
    x2 = max(x1 + 1, min(img_width, int(x + w)))
    y2 = max(y1 + 1, min(img_height, int(y + h)))
    if x1 >= x2 or y1 >= y2:
        return img
    return img[y1:y2, x1:x2]


def _prepare_searchable_text(value: str) -> str:
    raw = str(value or "")
    if not raw:
        return ""
    text = unicodedata.normalize("NFKD", raw)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.upper()
    fixes = {
        "REVER5AO": "REVERSAO",
        "REVERSA0": "REVERSAO",
        "P0SSIVEL": "POSSIVEL",
        "P0SSIVEL": "POSSIVEL",
        "C0MPRA": "COMPRA",
        "VENOA": "VENDA",
        "CONF1RMADA": "CONFIRMADA",
        "MEND—": "MEND-",
        "MEND -": "MEND-",
        "MEND :": "MEND:",
    }
    for old, new in fixes.items():
        text = text.replace(old, new)
    collapsed_fixes = {
        "POSSIVELREVERSAODECOMPRA": "POSSIVEL REVERSAO DE COMPRA",
        "POSSIVELREVERSAODEVENDA": "POSSIVEL REVERSAO DE VENDA",
        "REVERSAOCONFIRMADA": "REVERSAO CONFIRMADA",
    }
    for old, new in collapsed_fixes.items():
        text = text.replace(old, new)
    # OCR costuma colar o simbolo com o inicio da frase do alerta.
    text = re.sub(r"^(MEND\s*[-:]?\s*[A-Z0-9_./-]+)(?=(POSSIVEL|REVERSAO))", r"\1 ", text)
    text = re.sub(r"^([A-Z0-9_./-]+)(?=(POSSIVEL|REVERSAO))", r"\1 ", text)
    # Corrige leituras comuns de timeframe feitas pelo OCR, ex.: M5 -> MS/M$,
    # inclusive quando o timeframe vem grudado em COMPRA/VENDA/CONFIRMADA.
    text = re.sub(r"(COMPRA|VENDA|CONFIRMADA)\s*M[S5$]\b", r"\1 M5", text)
    text = re.sub(r"(COMPRA|VENDA|CONFIRMADA)M[S5$]\b", r"\1 M5", text)
    text = re.sub(r"\bM[S5]\b", "M5", text)
    text = re.sub(r"\bM\$+\b", "M5", text)
    text = re.sub(rf"COMPRA(?P<tf>{_MEND_TF_RE})\b", r"COMPRA \g<tf>", text)
    text = re.sub(rf"VENDA(?P<tf>{_MEND_TF_RE})\b", r"VENDA \g<tf>", text)
    text = re.sub(rf"CONFIRMADA(?P<tf>{_MEND_TF_RE})\b", r"CONFIRMADA \g<tf>", text)
    text = re.sub(r"\bM[IL|!]\b", "M1", text)
    text = re.sub(r"\bP[1I]\b", "M1", text)
    text = re.sub(r"\bFIL\b", "M1", text)
    text = re.sub(r"\bCONFIRMACAO\b", "CONFIRMADA", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*[:]\s*", ": ", text)
    return text.strip()


def _parse_mend_line(line: str) -> dict[str, str] | None:
    raw = str(line or "").strip()
    if not raw:
        return None
    searchable = _prepare_searchable_text(raw)

    m_possible = _MEND_POSSIBLE_RE.search(searchable)
    if m_possible:
        side = str(m_possible.group("side") or "").strip().upper()
        return {
            "kind": "possible",
            "symbol": _normalize_symbol(m_possible.group("symbol")),
            "timeframe": _normalize_timeframe(m_possible.group("tf")),
            "direction": "call" if side == "COMPRA" else "put",
            "raw": searchable,
        }

    m_confirmed = _MEND_CONFIRMED_RE.search(searchable)
    if m_confirmed:
        return {
            "kind": "confirmed",
            "symbol": _normalize_symbol(m_confirmed.group("symbol")),
            "timeframe": _normalize_timeframe(m_confirmed.group("tf")),
            "raw": searchable,
        }

    return None


def _is_signal_file(path: Path) -> bool:
    name = str(path.name or "").strip().lower()
    if not name:
        return False
    return name.endswith(".signal") or "signal" in name


def _parse_bridge_signal_payload(payload_text: str, *, default_source_name: str) -> dict[str, str] | None:
    raw = str(payload_text or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None

    action = str(data.get("action") or "").strip().lower()
    if action == "ping":
        return None
    if action not in {"arm", "execute"}:
        action = "execute"

    symbol = _normalize_symbol(str(data.get("symbol") or ""))
    direction = str(data.get("direction") or "").strip().lower()
    if direction not in {"call", "put"}:
        return None

    return {
        "kind": "bridge_signal",
        "action": action,
        "symbol": symbol,
        "timeframe": _normalize_timeframe(str(data.get("timeframe") or "")),
        "direction": direction,
        "raw": raw,
        "source_name": str(data.get("fonte") or data.get("signal_source") or default_source_name or "").strip(),
    }


def _looks_like_mend_signal_line(line: str) -> bool:
    raw = _prepare_searchable_text(line)
    if not raw:
        return False
    if "MEND" in raw:
        return True
    if "POSSIVEL REVERSAO" in raw:
        return True
    if "REVERSAO CONFIRMADA" in raw:
        return True
    return False


def _extract_mend_lines_from_text(raw_text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    searchable_text = _prepare_searchable_text(str(raw_text or ""))
    for regex in (_MEND_POSSIBLE_RE, _MEND_CONFIRMED_RE):
        for match in regex.finditer(searchable_text):
            line = str(match.group(0) or "").strip()
            if not line:
                continue
            key = line.casefold()
            if key in seen:
                continue
            seen.add(key)
            found.append(line)
    for piece in re.split(r"[\r\n]+", searchable_text):
        line = str(piece or "").strip()
        if not _looks_like_mend_signal_line(line):
            continue
        key = line.casefold()
        if key in seen:
            continue
        seen.add(key)
        found.append(line)
    return found


def _canonical_mend_line(parsed: dict[str, str]) -> str:
    kind = str(parsed.get("kind") or "").strip().lower()
    symbol = str(parsed.get("symbol") or "").strip().upper()
    timeframe = str(parsed.get("timeframe") or "").strip().upper()
    if kind == "possible":
        direction = str(parsed.get("direction") or "").strip().lower()
        side = "COMPRA" if direction == "call" else "VENDA"
        return f"MEND- {symbol} POSSIVEL REVERSAO DE {side} {timeframe}".strip()
    return f"MEND- {symbol} REVERSAO CONFIRMADA {timeframe}".strip()


def _score_mend_candidate(raw_text: str, parsed: dict[str, str]) -> int:
    searchable = _prepare_searchable_text(raw_text)
    score = 0
    if "MEND" in searchable:
        score += 5
    kind = str(parsed.get("kind") or "").strip().lower()
    if kind == "possible" and "POSSIVEL REVERSAO DE" in searchable:
        score += 8
    if kind == "confirmed" and "REVERSAO CONFIRMADA" in searchable:
        score += 8
    symbol = str(parsed.get("symbol") or "").strip().upper()
    timeframe = str(parsed.get("timeframe") or "").strip().upper()
    if 5 <= len(symbol) <= 8:
        score += 3
    if symbol and symbol in searchable.replace(" ", ""):
        score += 2
    if timeframe and timeframe in searchable:
        score += 2
    if ":" in searchable:
        score += 1
    if re.search(r"\b(COMPRA|VENDA)\b", searchable):
        score += 1
    return score


def _extract_best_mend_lines_from_texts(raw_texts: list[str]) -> list[str]:
    by_key: dict[str, dict[str, object]] = {}
    for raw in raw_texts:
        prepared = _prepare_searchable_text(str(raw or ""))
        if not prepared:
            continue
        parsed = _parse_mend_line(prepared)
        if parsed is None:
            continue
        canonical = _canonical_mend_line(parsed)
        key = "|".join(
            [
                str(parsed.get("kind") or "").strip().lower(),
                str(parsed.get("symbol") or "").strip().upper(),
                str(parsed.get("direction") or "").strip().lower(),
                str(parsed.get("timeframe") or "").strip().upper(),
            ]
        )
        current = by_key.get(key) or {
            "line": canonical,
            "score": 0,
            "hits": 0,
        }
        current["hits"] = int(current.get("hits") or 0) + 1
        current["score"] = int(current.get("score") or 0) + _score_mend_candidate(prepared, parsed)
        by_key[key] = current
    ordered = sorted(
        by_key.values(),
        key=lambda item: (int(item.get("score") or 0), int(item.get("hits") or 0), len(str(item.get("line") or ""))),
        reverse=True,
    )
    return [str(item.get("line") or "").strip() for item in ordered[:1] if str(item.get("line") or "").strip()]


def _summarize_ocr_texts(raw_texts: list[str], limit: int = 400) -> str:
    parts: list[str] = []
    seen: set[str] = set()
    for raw in raw_texts:
        text = re.sub(r"\s+", " ", str(raw or "")).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        parts.append(text)
        if len(" | ".join(parts)) >= int(limit):
            break
    if not parts:
        return ""
    summary = " | ".join(parts)
    return summary[: int(limit)]


def _read_mt4_alert_lines() -> list[str]:
    raw_parts: list[str] = []
    for window_name in ("Alerta", "Alert"):
        try:
            texts = get_window_texts(window_name)
        except Exception:
            texts = []
        for txt in texts:
            value = str(txt or "").strip()
            if value:
                raw_parts.append(value)
        lines = _extract_mend_lines_from_text("\n".join(raw_parts))
        if lines:
            return lines
    return []


def _run_mt4_alert_ocr(
    tesseract_cmd: str = "",
    alert_popup_roi: tuple[int, int, int, int] | None = None,
    save_debug_image_to: Path | None = None,
) -> dict[str, object]:
    result: dict[str, object] = {
        "window_name": "",
        "window_rect": None,
        "crop_rect": None,
        "image_path": "",
        "raw_texts": [],
        "raw_preview": "",
        "lines": [],
        "error": "",
    }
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
        if rect is None:
            continue

        result["window_name"] = str(window_name)
        result["window_rect"] = tuple(int(v) for v in rect)

        left, top, right, bottom = rect
        width = max(1, int(right) - int(left))
        height = max(1, int(bottom) - int(top))
        if width <= 10 or height <= 10:
            result["error"] = "janela_alerta_invalida"
            continue

        try:
            import cv2  # type: ignore[import-not-found]
            import mss  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
            import pytesseract  # type: ignore[import-not-found]
        except Exception as e:
            result["error"] = f"dependencia_ocr: {e}"
            return result

        try:
            if str(tesseract_cmd or "").strip():
                pytesseract.pytesseract.tesseract_cmd = str(tesseract_cmd).strip()
        except Exception:
            pass

        tess_lang = "eng"
        try:
            tessdata_dir = Path(os.environ.get("TESSDATA_PREFIX", "") or "")
            if tessdata_dir.exists():
                if (tessdata_dir / "por.traineddata").exists() and (tessdata_dir / "eng.traineddata").exists():
                    tess_lang = "eng+por"
                elif (tessdata_dir / "por.traineddata").exists():
                    tess_lang = "por"
        except Exception:
            tess_lang = "eng"

        try:
            with mss.mss() as sct:
                raw = sct.grab({"left": left, "top": top, "width": width, "height": height})
            full_img = np.array(raw)[:, :, :3]
            img = _crop_image_to_relative_roi(full_img, alert_popup_roi)
        except Exception as e:
            result["error"] = f"captura_ocr: {e}"
            continue

        try:
            img_height = int(getattr(img, "shape")[0])
            img_width = int(getattr(img, "shape")[1])
        except Exception:
            img_height = 0
            img_width = 0
        result["crop_rect"] = (
            tuple(int(v) for v in alert_popup_roi)
            if alert_popup_roi is not None
            else (0, 0, int(img_width), int(img_height))
        )

        if img_width <= 2 or img_height <= 2:
            result["error"] = "roi_vazia"
            continue

        if save_debug_image_to is not None:
            try:
                save_debug_image_to.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(save_debug_image_to), img)
                result["image_path"] = str(save_debug_image_to)
            except Exception as e:
                result["error"] = f"salvar_debug: {e}"

        raw_texts: list[str] = []
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=2.2, fy=2.2, interpolation=cv2.INTER_CUBIC)
        blur = cv2.GaussianBlur(gray, (3, 3), 0)
        _, th = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        ocr_samples = [gray, th]
        psm_values = [7] if img_height <= 48 else [7, 6]
        whitelist = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:-/._ "
        for sample in ocr_samples:
            for psm in psm_values:
                cfg = f"--oem 1 --psm {int(psm)} -l {tess_lang} -c tessedit_char_whitelist={whitelist}"
                try:
                    txt = pytesseract.image_to_string(sample, config=cfg)
                except Exception:
                    txt = ""
                if txt:
                    raw_texts.append(str(txt))

        result["raw_texts"] = list(raw_texts)
        result["raw_preview"] = _summarize_ocr_texts(raw_texts)
        result["lines"] = _extract_best_mend_lines_from_texts(raw_texts)
        return result
    if not result.get("error"):
        result["error"] = "janela_alerta_nao_encontrada"
    return result


def _ocr_mt4_alert_lines(
    tesseract_cmd: str = "",
    alert_popup_roi: tuple[int, int, int, int] | None = None,
) -> list[str]:
    result = _run_mt4_alert_ocr(
        tesseract_cmd=tesseract_cmd,
        alert_popup_roi=alert_popup_roi,
        save_debug_image_to=None,
    )
    lines = result.get("lines")
    return list(lines) if isinstance(lines, list) else []


def _ocr_mt4_alert_preview(
    tesseract_cmd: str = "",
    alert_popup_roi: tuple[int, int, int, int] | None = None,
) -> str:
    result = _run_mt4_alert_ocr(
        tesseract_cmd=tesseract_cmd,
        alert_popup_roi=alert_popup_roi,
        save_debug_image_to=None,
    )
    lines = result.get("lines")
    if isinstance(lines, list) and lines:
        return " | ".join(str(x) for x in lines[:3])[:300]
    return str(result.get("raw_preview") or "").strip()


def test_mt4_alert_ocr(
    *,
    config_path: str,
    alert_popup_roi: tuple[int, int, int, int] | list[int] | None = None,
    output_dir: str | None = None,
) -> dict[str, object]:
    cfg = load_config(config_path)
    resolved_tesseract_cmd = _resolve_tesseract_cmd(str(getattr(cfg.gui, "tesseract_cmd", "") or "").strip())
    roi_value = _normalize_roi_rect(
        alert_popup_roi if alert_popup_roi is not None else getattr(cfg.gui, "alert_popup_ocr_roi", None)
    )
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base_output_dir = Path(output_dir).resolve() if output_dir else Path(config_path).resolve().parent / "ocr_debug"
    image_path = base_output_dir / f"mt4_alert_roi_{stamp}.png"
    result = _run_mt4_alert_ocr(
        tesseract_cmd=resolved_tesseract_cmd,
        alert_popup_roi=roi_value,
        save_debug_image_to=image_path,
    )
    result["tesseract_cmd"] = resolved_tesseract_cmd
    result["alert_popup_roi"] = roi_value
    result["output_dir"] = str(base_output_dir)
    return result


def _runtime_base_dir() -> Path:
    try:
        if bool(getattr(sys, "frozen", False)):
            return Path(sys.executable).resolve().parent
    except Exception:
        pass
    return Path(__file__).resolve().parents[1]


def _resolve_tesseract_cmd(configured_path: str) -> str:
    configured = str(configured_path or "").strip()
    candidates: list[Path] = []

    if configured:
        candidates.append(Path(configured))

    base_dir = _runtime_base_dir()
    candidates.extend(
        [
            base_dir / "Tesseract-OCR" / "tesseract.exe",
            base_dir / "tesseract" / "tesseract.exe",
            base_dir / "ocr" / "tesseract.exe",
            base_dir / "tesseract.exe",
        ]
    )

    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            resolved = Path(candidate)
        key = str(resolved).casefold()
        if key in seen:
            continue
        seen.add(key)
        if resolved.exists() and resolved.is_file():
            tessdata_dir = resolved.parent / "tessdata"
            if tessdata_dir.exists() and tessdata_dir.is_dir():
                os.environ["TESSDATA_PREFIX"] = str(tessdata_dir)
            return str(resolved)
    return configured


def _decode_log_bytes(raw: bytes) -> str:
    if not raw:
        return ""
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_all_lines(log_file: Path) -> list[str]:
    raw = log_file.read_bytes()
    text = _decode_log_bytes(raw)
    return text.splitlines()


def _read_text_file(file_path: Path) -> str:
    raw = file_path.read_bytes()
    return _decode_log_bytes(raw)


def _preferred_log_day_tokens(now: datetime.datetime | None = None) -> list[str]:
    base = now or datetime.datetime.now()
    return [
        base.strftime("%Y%m%d"),
        (base - datetime.timedelta(days=1)).strftime("%Y%m%d"),
    ]


def _extract_line_timestamp(raw_line: str, now_ts: float | None = None) -> float | None:
    raw = str(raw_line or "").strip()
    if not raw:
        return None
    m_dt = _LINE_DATETIME_RE.search(raw)
    if m_dt:
        try:
            dt = datetime.datetime(
                int(m_dt.group("y")),
                int(m_dt.group("m")),
                int(m_dt.group("d")),
                int(m_dt.group("h")),
                int(m_dt.group("min")),
                int(m_dt.group("s")),
            )
            return float(dt.timestamp())
        except Exception:
            return None

    m_tm = _LINE_TIME_RE.search(raw)
    if not m_tm:
        return None
    try:
        now = datetime.datetime.fromtimestamp(float(now_ts or time.time()))
        dt = now.replace(
            hour=int(m_tm.group("h")),
            minute=int(m_tm.group("min")),
            second=int(m_tm.group("s")),
            microsecond=0,
        )
        # Se a hora extraida cair muito no futuro por virada de dia, assume ontem.
        if dt.timestamp() > (float(now.timestamp()) + 3600.0):
            dt = dt - datetime.timedelta(days=1)
        return float(dt.timestamp())
    except Exception:
        return None


def _candidate_terminal_roots_from_bridge_path(path: Path) -> list[Path]:
    p = Path(path)
    roots: list[Path] = []

    def _push(candidate: Path) -> None:
        try:
            resolved = candidate.resolve()
        except Exception:
            resolved = Path(candidate)
        if resolved not in roots:
            roots.append(resolved)

    _push(p)
    if p.name.lower() == "files" and p.parent.name.upper() in {"MQL4", "MQL5"}:
        _push(p.parent.parent)
    if p.name.lower() == "logs" and p.parent.name.upper() in {"MQL4", "MQL5"}:
        _push(p.parent.parent)
    if p.name.lower() == "logs":
        _push(p.parent)
    if p.name.upper() in {"MQL4", "MQL5"}:
        _push(p.parent)
    return roots


def _discover_log_files(bridge_path: str, explicit_logs: list[str]) -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()

    def _add(path: Path) -> None:
        key = str(path).casefold()
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    for raw in explicit_logs:
        p = Path(raw)
        if p.exists() and p.is_file():
            _add(p)

    if bridge_path:
        bridge = Path(bridge_path)
        candidate_log_dirs: list[Path] = []
        candidate_signal_dirs: list[Path] = []

        def _add_log_dir(path: Path) -> None:
            try:
                resolved = path.resolve()
            except Exception:
                resolved = Path(path)
            if resolved.exists() and resolved.is_dir() and resolved not in candidate_log_dirs:
                candidate_log_dirs.append(resolved)

        def _add_signal_dir(path: Path) -> None:
            try:
                resolved = path.resolve()
            except Exception:
                resolved = Path(path)
            if resolved.exists() and resolved.is_dir() and resolved not in candidate_signal_dirs:
                candidate_signal_dirs.append(resolved)

        if bridge.exists():
            if bridge.is_file():
                _add(bridge)
            elif bridge.is_dir():
                if bridge.name.lower() == "logs":
                    _add_log_dir(bridge)
                    # Se o usuario apontar a pasta raiz "logs" do terminal,
                    # tenta tambem os logs de Experts do MQL4/MQL5.
                    _add_log_dir(bridge.parent / "MQL4" / "Logs")
                    _add_log_dir(bridge.parent / "MQL5" / "Logs")
                if bridge.name.upper() in {"MQL4", "MQL5"}:
                    _add_log_dir(bridge / "Logs")
                    _add_log_dir(bridge.parent / "logs")
                    _add_signal_dir(bridge / "Files")
                if bridge.name.lower() == "files" and bridge.parent.name.upper() in {"MQL4", "MQL5"}:
                    _add_log_dir(bridge.parent / "Logs")
                    _add_log_dir(bridge.parent.parent / "logs")
                    _add_signal_dir(bridge)
                if bridge.name.lower() == "logs" and bridge.parent.name.upper() in {"MQL4", "MQL5"}:
                    _add_log_dir(bridge.parent.parent / "logs")
                    _add_signal_dir(bridge.parent / "Files")

        for log_dir in candidate_log_dirs:
                try:
                    candidates = sorted(
                        (p for p in log_dir.iterdir() if p.is_file()),
                        key=lambda x: x.stat().st_mtime,
                        reverse=True,
                    )
                except Exception:
                    continue
                selected: dict[str, Path] = {}
                selected_score: dict[str, tuple[int, float]] = {}
                preferred_days = set(_preferred_log_day_tokens())
                for file_path in candidates:
                    name = str(file_path.name or "").strip()
                    suffix = str(file_path.suffix or "").strip().lower()
                    stem = str(file_path.stem or "").strip()
                    if not name:
                        continue
                    # MetaTrader costuma gerar logs como "20260421" sem extensão.
                    if suffix not in {"", ".log", ".txt"} and not stem.isdigit() and not name.isdigit():
                        continue
                    group_key = name.casefold()
                    if name.isdigit():
                        group_key = f"date:{name}"
                    elif stem.isdigit():
                        group_key = f"date:{stem}"
                    try:
                        mtime = float(file_path.stat().st_mtime)
                    except Exception:
                        mtime = 0.0
                    # Para o mesmo "dia", prefere arquivo sem extensão, depois .log, depois .txt.
                    suffix_rank = 2
                    if suffix == "":
                        suffix_rank = 0
                    elif suffix == ".log":
                        suffix_rank = 1
                    score = (int(suffix_rank), -float(mtime))
                    prev_score = selected_score.get(group_key)
                    if prev_score is None or score < prev_score:
                        selected[group_key] = file_path
                        selected_score[group_key] = score

                selected_values = list(selected.values())
                preferred_paths: list[Path] = []
                fallback_paths: list[Path] = []
                for file_path in selected_values:
                    name = str(file_path.name or "").strip()
                    stem = str(file_path.stem or "").strip()
                    is_preferred_day = name in preferred_days or stem in preferred_days
                    if is_preferred_day:
                        preferred_paths.append(file_path)
                    else:
                        fallback_paths.append(file_path)

                selected_paths = sorted(
                    preferred_paths or fallback_paths,
                    key=lambda x: x.stat().st_mtime,
                    reverse=True,
                )
                limit = 4 if preferred_paths else 2
                for file_path in selected_paths[:limit]:
                    _add(file_path)

        for signal_dir in candidate_signal_dirs:
            try:
                signal_files = sorted(
                    (p for p in signal_dir.iterdir() if p.is_file() and _is_signal_file(p)),
                    key=lambda x: x.stat().st_mtime,
                    reverse=True,
                )
            except Exception:
                continue
            for file_path in signal_files[:20]:
                _add(file_path)

    return found


def _panel_api_key(api_key_env: str, robot_id: str) -> str:
    key_env_raw = str(api_key_env or "ROBO_PANEL_API_KEY").strip() or "ROBO_PANEL_API_KEY"
    robot_sfx = "".join(ch for ch in str(robot_id).upper() if ch.isalnum() or ch == "_")
    candidates = [key_env_raw]
    if robot_sfx:
        candidates.insert(0, f"{key_env_raw}_{robot_sfx}")
    candidates.append("ROBO_PANEL_API_KEY")
    for env_name in candidates:
        value = str(os.environ.get(env_name, "") or "").strip()
        if value:
            return value
    return ""


def _build_signal(
    *,
    action: str,
    symbol: str,
    direction: str,
    timeframe: str,
    source_name: str,
    raw_alert: str,
    log_file: Path,
) -> dict:
    now_ts = float(time.time())
    return {
        "symbol": str(symbol or "").strip().upper(),
        "direction": str(direction or "").strip().lower(),
        "timeframe": str(timeframe or "").strip().upper(),
        "action": str(action or "").strip().lower(),
        "event": "signal",
        "timestamp": now_ts,
        "ts": now_ts,
        "source_name": source_name,
        "fonte": source_name,
        "signal_source": source_name,
        "source": source_name,
        "origin": f"mend-log-publisher ({log_file.parent.parent.name})",
        "mode": "mend",
        "raw_alert": str(raw_alert or "").strip(),
    }


def _post_signal(
    *,
    base_url: str,
    publish_path: str,
    robot_id: str,
    api_key: str,
    publish_event_type: str,
    signal: dict,
    dry_run: bool,
    timeout_seconds: float,
) -> tuple[int | None, str]:
    payload = dict(signal or {})
    publish_path_value = str(publish_path or "").strip()
    if publish_path_value.endswith("/events"):
        payload["event_type"] = str(publish_event_type or "signal.received").strip() or "signal.received"
    payload["robot_id"] = robot_id
    payload["source"] = str(payload.get("source") or "mend-publisher/http")
    payload["mode"] = "mend"
    payload["ts"] = float(payload.get("ts") or time.time())
    payload["dt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    if dry_run:
        logger.info("DRY RUN painel <- %s", json.dumps(payload, ensure_ascii=False))
        return (None, "dry-run")

    url = f"{str(base_url).rstrip('/')}{str(publish_path).strip()}"
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if robot_id:
        headers["X-Robot-ID"] = str(robot_id)
    headers["X-Client"] = "mend-signal-publisher"

    req = urllib.request.Request(url, method="POST", data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=float(timeout_seconds)) as resp:
        body = _decode_log_bytes(resp.read()).strip()
        return (int(getattr(resp, "status", 200) or 200), body)


def run_publisher(
    *,
    config_path: str = "config.toml",
    log_level: str = "INFO",
    bridge_path: str | None = None,
    log_files: list[str] | None = None,
    publish_path: str | None = None,
    publish_event_type: str = "signal.received",
    source_name: str = "samuel",
    poll_interval: float = 0.20,
    refresh_seconds: float = 5.0,
    possible_ttl: float = 900.0,
    startup_tail_kb: int = 256,
    from_start: bool = False,
    dry_run: bool = False,
    api_key_override: str | None = None,
    alert_popup_roi: tuple[int, int, int, int] | list[int] | None = None,
    alert_read_mode: str = "popup",
    on_signal: Callable[[dict, str], None] | None = None,
    stop_requested: Callable[[], bool] | None = None,
    log_handler: logging.Handler | None = None,
) -> int:
    configure_logging(str(log_level))
    if log_handler is not None:
        logger.addHandler(log_handler)
    use_alert_window_only = True

    cfg = load_config(config_path)
    panel = cfg.api.panel
    if not bool(getattr(panel, "enabled", False)):
        raise RuntimeError("api.panel.enabled=false no config.toml")

    base_url = str(getattr(panel, "base_url", "") or "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError("api.panel.base_url não configurado")

    robot_id = str(getattr(panel, "robot_id", "default") or "default").strip()
    api_key_env = str(getattr(panel, "api_key_env", "ROBO_PANEL_API_KEY") or "ROBO_PANEL_API_KEY").strip()
    api_key = str(api_key_override or "").strip() or _panel_api_key(api_key_env, robot_id)
    publish_path_value = str(
        publish_path
        or getattr(panel, "signals_path", "/api/robot/signals")
        or "/api/robot/signals"
    ).strip()
    bridge_path_value = str(bridge_path or getattr(cfg.gui, "mt5_bridge_path", "") or "").strip()
    tesseract_cmd = _resolve_tesseract_cmd(str(getattr(cfg.gui, "tesseract_cmd", "") or "").strip())
    alert_popup_roi_value = _normalize_roi_rect(
        alert_popup_roi if alert_popup_roi is not None else getattr(cfg.gui, "alert_popup_ocr_roi", None)
    )
    alert_read_mode_value = str(alert_read_mode or "popup").strip().lower()
    if alert_read_mode_value not in {"popup", "ocr"}:
        alert_read_mode_value = "popup"
    timeout_seconds = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)
    session_started_at = float(time.time())

    possible_state: dict[str, dict[str, object]] = {}
    last_possible_state: dict[str, dict[str, object]] = {}
    recent_emit: dict[str, float] = {}
    recent_processed_lines: dict[str, float] = {}
    last_visible_alert_keys: set[str] = set()
    alert_window_seeded = False
    last_alert_probe_at = 0.0
    last_alert_miss_log_at = 0.0
    use_ocr_popup = alert_read_mode_value == "ocr"
    if use_ocr_popup:
        if not tesseract_cmd:
            raise RuntimeError("Modo OCR selecionado, mas o Tesseract nao foi encontrado.")
        if alert_popup_roi_value is None:
            raise RuntimeError("Modo OCR selecionado, mas a ROI do alerta nao foi configurada.")

    def _line_recently_processed(log_file: Path, raw_line: str) -> bool:
        now = float(time.time())
        key = f"{str(log_file).casefold()}|{str(raw_line or '').strip()}"
        last_seen = float(recent_processed_lines.get(key, 0.0) or 0.0)
        if (now - last_seen) < 15.0:
            return True
        recent_processed_lines[key] = now
        if len(recent_processed_lines) > 5000:
            cutoff = now - 300.0
            for old_key in list(recent_processed_lines.keys()):
                if float(recent_processed_lines.get(old_key, 0.0) or 0.0) < cutoff:
                    recent_processed_lines.pop(old_key, None)
        return False

    def _emit_signal(signal: dict, stage: str) -> None:
        key = "|".join(
            [
                str(signal.get("symbol") or ""),
                str(signal.get("direction") or ""),
                str(signal.get("timeframe") or ""),
                str(signal.get("action") or ""),
                str(stage or ""),
            ]
        )
        now = float(time.time())
        if (now - float(recent_emit.get(key, 0.0) or 0.0)) < 2.0:
            return
        recent_emit[key] = now
        try:
            status_code, response_body = _post_signal(
                base_url=base_url,
                publish_path=publish_path_value,
                robot_id=robot_id,
                api_key=api_key,
                publish_event_type=str(publish_event_type),
                signal=signal,
                dry_run=bool(dry_run),
                timeout_seconds=timeout_seconds,
            )
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = _decode_log_bytes(e.read()).strip()
            except Exception:
                body = ""
            logger.error("Falha ao publicar no painel: HTTP %s %s", getattr(e, "code", "?"), body or str(e))
            return
        except Exception as e:
            logger.error("Falha ao publicar no painel: %s", e)
            return
        if status_code is None:
            logger.info("Painel em dry-run: sinal nao enviado de verdade.")
        else:
            logger.info("Painel aceitou evento: HTTP %s %s", int(status_code), response_body[:300] if response_body else "")
        logger.info(
            "MEND -> painel: %s %s %s %s",
            str(signal.get("action") or "").upper(),
            str(signal.get("symbol") or ""),
            str(signal.get("direction") or "").upper(),
            str(signal.get("timeframe") or ""),
        )
        if on_signal is not None:
            try:
                on_signal(dict(signal), str(stage or ""))
            except Exception:
                logger.exception("Falha no callback on_signal")

    logger.info("MEND Publisher iniciado: robot_id=%s base_url=%s", robot_id, base_url)
    logger.info("Publicacao painel: path=%s dry_run=%s api_key=%s", publish_path_value, str(bool(dry_run)).lower(), "ok" if api_key else "vazia")
    logger.info("Modo de leitura do alerta MT4: %s", "OCR" if use_ocr_popup else "popup")
    logger.info("Monitor de janela MT4: popup 'Alerta/Alert' ativo como fonte selecionada.")
    logger.info("Modo OCR rapido popup: %s", "ativo" if use_ocr_popup else "inativo")
    if tesseract_cmd:
        logger.info("Tesseract OCR: usando %s", tesseract_cmd)
    else:
        logger.info("Tesseract OCR: nao encontrado; OCR do popup ficara indisponivel.")
    if alert_popup_roi_value is not None:
        logger.info(
            "ROI OCR popup: x=%d y=%d w=%d h=%d",
            int(alert_popup_roi_value[0]),
            int(alert_popup_roi_value[1]),
            int(alert_popup_roi_value[2]),
            int(alert_popup_roi_value[3]),
        )
    else:
        logger.info("ROI OCR popup: automatica")

    while True:
        if stop_requested is not None and bool(stop_requested()):
            logger.info("MEND Publisher finalizado por solicitacao da UI.")
            return 0

        now_ts = float(time.time())
        for state_key in list(possible_state.keys()):
            state = possible_state.get(state_key) or {}
            if (now_ts - float(state.get("seen_at", 0.0) or 0.0)) > float(possible_ttl):
                possible_state.pop(state_key, None)
        for state_key in list(last_possible_state.keys()):
            state = last_possible_state.get(state_key) or {}
            if (now_ts - float(state.get("seen_at", 0.0) or 0.0)) > float(possible_ttl):
                last_possible_state.pop(state_key, None)

        had_activity = False
        if (now_ts - float(last_alert_probe_at)) >= (0.60 if use_ocr_popup else 0.35):
            last_alert_probe_at = now_ts
            alert_lines: list[str] = []
            if not use_ocr_popup:
                try:
                    alert_lines = _read_mt4_alert_lines()
                except Exception as e:
                    logger.debug("Falha ao ler popup de alerta do MT4: %s", e)
                    alert_lines = []
            elif tesseract_cmd:
                try:
                    alert_lines = _ocr_mt4_alert_lines(
                        tesseract_cmd,
                        alert_popup_roi=alert_popup_roi_value,
                    )
                except Exception as e:
                    logger.debug("Falha ao fazer OCR do popup de alerta do MT4: %s", e)
                    alert_lines = []

            if alert_lines and not alert_window_seeded:
                alert_window_seeded = True
            if alert_lines:
                current_alert_keys: set[str] = set()
                for raw_line_stripped in alert_lines:
                    alert_key = str(raw_line_stripped).casefold()
                    current_alert_keys.add(alert_key)
                    if alert_key in last_visible_alert_keys:
                        continue
                    had_activity = True
                    logger.info("Popup MT4 detectado: %s", raw_line_stripped)
                    parsed = _parse_mend_line(raw_line_stripped)
                    if parsed is None:
                        logger.warning("Popup MT4 nao reconhecido pelo parser: %s", raw_line_stripped)
                        continue

                    symbol = str(parsed.get("symbol") or "").strip().upper()
                    timeframe = str(parsed.get("timeframe") or "").strip().upper()
                    state_key = f"{symbol}|{timeframe}"

                    if parsed.get("kind") == "possible":
                        direction = str(parsed.get("direction") or "").strip().lower()
                        state_payload = {
                            "direction": direction,
                            "seen_at": float(time.time()),
                            "raw": str(parsed.get("raw") or "").strip(),
                        }
                        possible_state[state_key] = dict(state_payload)
                        last_possible_state[state_key] = dict(state_payload)
                        signal = _build_signal(
                            action="arm",
                            symbol=symbol,
                            direction=direction,
                            timeframe=timeframe,
                            source_name=str(source_name),
                            raw_alert=str(parsed.get("raw") or ""),
                            log_file=Path("MT4_ALERT_WINDOW.log"),
                        )
                        signal["mend_stage"] = "possible"
                        signal["origin"] = "mend-alert-window"
                        logger.info("MEND possivel detectado via popup: %s %s %s", symbol, direction.upper(), timeframe)
                        _emit_signal(signal, "possible")
                        continue

                    state = possible_state.get(state_key)
                    used_fallback_state = False
                    if not state:
                        fallback_state = last_possible_state.get(state_key)
                        if fallback_state:
                            state = dict(fallback_state)
                            used_fallback_state = True
                    if not state:
                        logger.warning("Confirmacao MEND via popup sem possivel anterior: %s %s", symbol, timeframe)
                        continue

                    direction = str(state.get("direction") or "").strip().lower()
                    if direction not in {"call", "put"}:
                        continue
                    possible_state.pop(state_key, None)
                    last_possible_state.pop(state_key, None)
                    signal = _build_signal(
                        action="execute",
                        symbol=symbol,
                        direction=direction,
                        timeframe=timeframe,
                        source_name=str(source_name),
                        raw_alert=str(parsed.get("raw") or ""),
                        log_file=Path("MT4_ALERT_WINDOW.log"),
                    )
                    signal["mend_stage"] = "confirmed"
                    signal["origin"] = "mend-alert-window"
                    if used_fallback_state:
                        logger.info(
                            "MEND confirmado reutilizando ultimo POSSIVEL valido: %s %s %s",
                            symbol,
                            direction.upper(),
                            timeframe,
                        )
                    logger.info("MEND confirmado detectado via popup: %s %s %s", symbol, direction.upper(), timeframe)
                    _emit_signal(signal, "confirmed")
                last_visible_alert_keys = current_alert_keys
            else:
                last_visible_alert_keys = set()
                rect = None
                for window_name in ("Alerta", "Alert"):
                    try:
                        rect = find_window_client_rect(window_name)
                    except Exception:
                        rect = None
                    if rect is not None:
                        break
                if rect is not None and (now_ts - float(last_alert_miss_log_at)) >= 1.0:
                    last_alert_miss_log_at = now_ts
                    preview = ""
                    try:
                        preview = _ocr_mt4_alert_preview(
                            tesseract_cmd,
                            alert_popup_roi=alert_popup_roi_value,
                        )
                    except Exception:
                        preview = ""
                    if preview:
                        logger.info("Janela de alerta visivel; OCR parcial: %s", preview)
                    else:
                        logger.info("Janela de alerta visivel, mas texto ainda nao foi reconhecido.")
        time.sleep(max(0.05, float(poll_interval if had_activity else max(poll_interval, 0.25))))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mend-signal-publisher")
    parser.add_argument("--config", type=str, default="config.toml")
    parser.add_argument("--log-level", type=str, default="INFO")
    parser.add_argument("--bridge-path", type=str, default=None, help="Pasta raiz do terminal ou MQL4/Files")
    parser.add_argument("--log-file", action="append", default=[], help="Arquivo .log explícito (pode repetir)")
    parser.add_argument("--publish-path", type=str, default=None, help="Endpoint HTTP do painel para publicar sinais")
    parser.add_argument("--publish-event-type", type=str, default="signal.received", help="event_type enviado ao painel")
    parser.add_argument("--source-name", type=str, default="samuel", help="Nome da fonte do sinal")
    parser.add_argument("--poll-interval", type=float, default=0.20)
    parser.add_argument("--refresh-seconds", type=float, default=5.0)
    parser.add_argument("--possible-ttl", type=float, default=900.0)
    parser.add_argument("--startup-tail-kb", type=int, default=256, help="Quantos KB do fim do log ler ao iniciar")
    parser.add_argument("--from-start", action="store_true", help="Lê arquivos desde o início em vez de começar no fim")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(
        run_publisher(
            config_path=str(args.config),
            log_level=str(args.log_level),
            bridge_path=args.bridge_path,
            log_files=list(args.log_file or []),
            publish_path=args.publish_path,
            publish_event_type=str(args.publish_event_type),
            source_name=str(args.source_name),
            poll_interval=float(args.poll_interval),
            refresh_seconds=float(args.refresh_seconds),
            possible_ttl=float(args.possible_ttl),
            startup_tail_kb=int(args.startup_tail_kb),
            from_start=bool(args.from_start),
            dry_run=bool(args.dry_run),
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
