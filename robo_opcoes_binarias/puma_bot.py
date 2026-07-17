from __future__ import annotations

import dataclasses
import os
import re
import time

from .config import GuiConfig, Point, Rect
from .gui_bot import IqOptionGuiBot, _click, logger
from .win_input import (
    activate_window,
    find_window_rect,
    move_mouse,
    send_backspace,
    send_ctrl_a,
    send_end,
    send_enter,
    send_escape,
    type_text,
)


class PumaGuiBot(IqOptionGuiBot):
    def __init__(self, config, dry_run: bool = False, disable_alerts: bool = False):
        super().__init__(config=config, dry_run=dry_run, disable_alerts=disable_alerts)
        self._gui = self._build_puma_gui(config.gui)
        self._window_rel_ready = False
        self._rel_window_size = None

    def _build_puma_gui(self, gui: GuiConfig) -> GuiConfig:
        return dataclasses.replace(
            gui,
            roi=gui.puma_chart_roi or gui.roi,
            invest_click=gui.puma_invest_click,
            expiry_click=gui.puma_expiry_click,
            call_click=gui.puma_call_click,
            put_click=gui.puma_put_click,
            options_plus_click=None,
            asset_search_click=gui.puma_asset_search_click,
            asset_input_click=None,
            asset_watchlist_click=None,
            asset_first_result_click=gui.puma_asset_result_click,
            trading_history_click=gui.puma_history_click,
            trading_history_roi=gui.puma_history_roi,
            timer_roi=gui.puma_timer_roi,
            expiry_menu_roi=gui.puma_expiry_menu_roi,
            asset_use_watchlist=False,
            asset_select_by_keyboard=False,
        )

    def _window_name(self) -> str:
        return str(getattr(self._cfg.gui, "puma_window_title", "") or "Puma Broker").strip() or "Puma Broker"

    def _activate_broker_window(self) -> None:
        activate_window(self._window_name())

    def _iq_window_rect(self) -> Rect | None:
        r = find_window_rect(self._window_name())
        if r is None:
            return None
        left, top, right, bottom = r
        w = int(right) - int(left)
        h = int(bottom) - int(top)
        if w <= 0 or h <= 0:
            return None
        return Rect(left=int(left), top=int(top), width=int(w), height=int(h))

    def _resolve_relative_point(self, point: Point | None, rel_pt: tuple[int, int] | None) -> Point | None:
        win = self._iq_window_rect()
        if point is None:
            return None
        if win is not None and rel_pt is not None:
            dx, dy = rel_pt
            return Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))
        return point

    def _do_click(self, pt: Point) -> None:
        move_mouse(int(pt.x), int(pt.y))
        time.sleep(0.05)
        _click(pt)
        time.sleep(0.04)

    def _grab_puma_roi_bgr(self, roi: Rect | None):
        if roi is None:
            return None
        win = self._iq_window_rect()
        if win is None:
            return None
        self._ensure_capturers()
        frame, _, _ = self._ui_capturer.grab_bgr_with_origin(win)
        if frame is None or getattr(frame, "size", 0) == 0:
            return None
        left = max(0, int(roi.left))
        top = max(0, int(roi.top))
        right = min(frame.shape[1], left + max(0, int(roi.width)))
        bottom = min(frame.shape[0], top + max(0, int(roi.height)))
        if right <= left or bottom <= top:
            return None
        return frame[top:bottom, left:right].copy()

    def _read_closed_badge_status(self, roi_override: Rect | None = None) -> dict[str, object]:
        roi = roi_override or getattr(self._cfg.gui, "puma_asset_closed_roi", None)
        if roi is None:
            return {"closed": False, "text": "", "variant": "", "reason": "closed_roi_disabled"}
        crop = self._grab_puma_roi_bgr(roi)
        if crop is None:
            return {"closed": False, "text": "", "variant": "", "reason": "closed_roi_unavailable"}
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception:
            return {"closed": False, "text": "", "variant": "", "reason": "ocr_unavailable"}

        try:
            pytesseract.pytesseract.tesseract_cmd = str(self._cfg.gui.tesseract_cmd)
        except Exception:
            pass

        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        red_mask_1 = cv2.inRange(hsv, np.array([0, 60, 60]), np.array([12, 255, 255]))
        red_mask_2 = cv2.inRange(hsv, np.array([168, 60, 60]), np.array([180, 255, 255]))
        red_mask = cv2.bitwise_or(red_mask_1, red_mask_2)
        best_text = ""
        best_variant = ""
        best_score = -1

        def _normalize_text(txt: str) -> str:
            txt = str(txt or "").upper()
            txt = txt.replace("0", "O")
            txt = re.sub(r"[^A-Z]+", "", txt)
            return txt.strip()

        for scale in (4.0, 5.0, 6.0):
            try:
                resized = cv2.resize(red_mask, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            except Exception:
                continue
            for psm in (7, 8, 13):
                try:
                    raw_txt = pytesseract.image_to_string(
                        resized,
                        config=f"--psm {int(psm)} -c tessedit_char_whitelist=FECHADO",
                    )
                except Exception:
                    continue
                norm_txt = _normalize_text(raw_txt)
                if not norm_txt:
                    continue
                score = len(norm_txt)
                if "FECHADO" in norm_txt or "ECHADO" in norm_txt:
                    score += 1000
                if score > best_score:
                    best_score = score
                    best_text = norm_txt
                    best_variant = f"closed_red@{scale:.1f}x_psm{psm}"
                if "FECHADO" in norm_txt or "ECHADO" in norm_txt:
                    return {"closed": True, "text": norm_txt, "variant": best_variant, "reason": "closed_badge_detected"}
        return {
            "closed": False,
            "text": best_text,
            "variant": best_variant,
            "reason": ("closed_badge_partial" if best_text else "closed_badge_empty"),
        }

    def _read_search_first_result_status(self, roi_override: Rect | None = None) -> dict[str, object]:
        roi = roi_override or getattr(self._cfg.gui, "puma_asset_first_result_roi", None)
        crop = self._grab_puma_roi_bgr(roi)
        if crop is None:
            return {
                "text": "",
                "raw_text": "",
                "closed": False,
                "empty": True,
                "listed": False,
                "variant": "",
                "reason": "roi_unavailable",
                "error": "roi_unavailable",
            }
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception as e:
            err = str(e)
            return {
                "text": "",
                "raw_text": "",
                "closed": False,
                "empty": True,
                "listed": False,
                "variant": "",
                "reason": "ocr_unavailable",
                "error": err,
            }

        try:
            pytesseract.pytesseract.tesseract_cmd = str(self._cfg.gui.tesseract_cmd)
        except Exception:
            pass

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        variants: list[tuple[str, object]] = [("gray", gray)]
        try:
            _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("otsu_inv", 255 - otsu))
        except Exception:
            pass
        try:
            red_mask_1 = cv2.inRange(hsv, np.array([0, 70, 70]), np.array([12, 255, 255]))
            red_mask_2 = cv2.inRange(hsv, np.array([168, 70, 70]), np.array([180, 255, 255]))
            red_mask = cv2.bitwise_or(red_mask_1, red_mask_2)
            variants.append(("red_mask", red_mask))
        except Exception:
            pass

        best_text = ""
        best_raw_text = ""
        best_variant = ""
        best_score = -1
        closed_detected = False

        def _normalize_text(txt: str) -> str:
            txt = str(txt or "").upper()
            txt = txt.replace("0", "O")
            txt = re.sub(r"[^A-Z0-9/% ]+", " ", txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            return txt

        def _compact_text(txt: str) -> str:
            return re.sub(r"[^A-Z0-9]+", "", str(txt or "").upper())

        def _is_not_found_text(txt: str) -> bool:
            compact = _compact_text(txt)
            if not compact:
                return False
            if "NENHUMATIVOENCONTRADO" in compact:
                return True
            if "NENHUMATIVO" in compact and "ENCONTRADO" in compact:
                return True
            if "NAOENCONTRADO" in compact or "NAOLOCALIZADO" in compact:
                return True
            if "SEMRESULTADO" in compact or "SEMATIVO" in compact:
                return True
            return False

        def _looks_like_empty_result(img_bgr: object) -> bool:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return True
                gray_local = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                h_local, w_local = gray_local.shape[:2]
                if h_local < 18 or w_local < 80:
                    return True
                mean_val, std_val = cv2.meanStdDev(gray_local)
                gray_mean = float(mean_val[0][0]) if mean_val is not None else 0.0
                gray_std = float(std_val[0][0]) if std_val is not None else 0.0
                bright_mask = cv2.inRange(gray_local, 135, 255)
                kernel = np.ones((3, 3), np.uint8)
                bright_mask = cv2.morphologyEx(bright_mask, cv2.MORPH_OPEN, kernel, iterations=1)
                bright_ratio = float(np.count_nonzero(bright_mask)) / float(max(1, bright_mask.size))
                n_labels, _, stats, _ = cv2.connectedComponentsWithStats(bright_mask, connectivity=8)
                component_count = 0
                for idx in range(1, int(n_labels)):
                    area = int(stats[idx, cv2.CC_STAT_AREA])
                    if area >= 12:
                        component_count += 1
                return (
                    gray_mean <= 75.0
                    and gray_std <= 16.0
                    and bright_ratio <= 0.12
                    and component_count <= 16
                )
            except Exception:
                return False

        def _looks_like_listed_result(txt: str) -> bool:
            compact = _compact_text(txt)
            if not compact:
                return False
            if "FECHADO" in compact or "ECHADO" in compact:
                return True
            if "%" in str(txt or ""):
                return True
            if "/" in str(txt or ""):
                return True
            if any(ch.isdigit() for ch in compact) and len(compact) >= 6:
                return True
            return False

        for variant_name, img in variants:
            for scale in (3.0, 4.0):
                try:
                    resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                except Exception:
                    continue
                for psm in (6, 11, 7):
                    try:
                        raw_txt = pytesseract.image_to_string(
                            resized,
                            config=(
                                f"--psm {int(psm)} "
                                "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/% "
                            ),
                        )
                    except Exception:
                        continue
                    norm_txt = _normalize_text(raw_txt)
                    if not norm_txt:
                        continue
                    score = len(norm_txt)
                    if "FECHADO" in norm_txt or "ECHADO" in norm_txt:
                        score += 1000
                    if score > best_score:
                        best_score = score
                        best_text = norm_txt
                        best_raw_text = re.sub(r"\s+", " ", str(raw_txt or "").strip())
                        best_variant = f"{variant_name}@{scale:.1f}x_psm{psm}"
                    if "FECHADO" in norm_txt or "ECHADO" in norm_txt:
                        closed_detected = True
                        return {
                            "text": norm_txt,
                            "raw_text": re.sub(r"\s+", " ", str(raw_txt or "").strip()),
                            "closed": True,
                            "empty": False,
                            "listed": True,
                            "variant": f"{variant_name}@{scale:.1f}x_psm{psm}",
                            "reason": "closed_detected",
                        }
                    if _is_not_found_text(norm_txt):
                        return {
                            "text": norm_txt,
                            "raw_text": re.sub(r"\s+", " ", str(raw_txt or "").strip()),
                            "closed": False,
                            "empty": True,
                            "listed": False,
                            "variant": f"{variant_name}@{scale:.1f}x_psm{psm}",
                            "reason": "not_found_text",
                        }

        closed_badge = self._read_closed_badge_status()
        if bool(closed_badge.get("closed")):
            return {
                "text": best_text,
                "raw_text": best_raw_text,
                "closed": True,
                "empty": False,
                "listed": True,
                "variant": best_variant,
                "reason": "closed_badge_roi",
                "closed_text": str(closed_badge.get("text") or "").strip(),
                "closed_variant": str(closed_badge.get("variant") or "").strip(),
            }

        empty_visual = _looks_like_empty_result(crop)
        listed_detected = _looks_like_listed_result(best_text)
        if _is_not_found_text(best_text):
            return {
                "text": best_text,
                "raw_text": best_raw_text,
                "closed": False,
                "empty": True,
                "listed": False,
                "variant": best_variant,
                "reason": "not_found_text",
                "closed_text": str(closed_badge.get("text") or "").strip(),
                "closed_variant": str(closed_badge.get("variant") or "").strip(),
            }
        if not best_text and empty_visual:
            return {
                "text": "",
                "raw_text": "",
                "closed": False,
                "empty": True,
                "listed": False,
                "variant": best_variant,
                "reason": "empty_roi",
                "closed_text": str(closed_badge.get("text") or "").strip(),
                "closed_variant": str(closed_badge.get("variant") or "").strip(),
            }
        # ROI com conteudo visual (nao vazio) conta como listado mesmo se o OCR vier ilegivel.
        listed = bool(
            listed_detected
            or (best_text and not _is_not_found_text(best_text))
            or (not empty_visual and not closed_detected)
        )
        return {
            "text": best_text,
            "raw_text": best_raw_text,
            "closed": closed_detected,
            "empty": False,
            "listed": listed,
            "variant": best_variant,
            "reason": (
                "listed_detected"
                if listed_detected
                else ("ocr_text" if best_text else ("listed_visual" if listed else "ocr_empty"))
            ),
            "closed_text": str(closed_badge.get("text") or "").strip(),
            "closed_variant": str(closed_badge.get("variant") or "").strip(),
        }

    def _open_asset(
        self,
        iq_symbol: str,
        *,
        debug: bool = False,
        step_delay_seconds: float | None = None,
        stage_delay_seconds: float | None = None,
    ) -> bool:
        gui = self._gui
        sym_raw = str(iq_symbol or "").strip().upper().replace(" ", "")
        if len(sym_raw) < 3:
            raise ValueError(f"symbol invalido: {sym_raw!r}")

        self._activate_broker_window()
        time.sleep(0.12)
        self._ensure_window_relative_geometry()

        search_click = self._resolve_relative_point(gui.asset_search_click, self._rel_asset_search_click)
        result_click = self._resolve_relative_point(gui.asset_first_result_click, self._rel_asset_first_result_click)
        if search_click is None or result_click is None:
            raise RuntimeError("config_puma_incompleta: puma_asset_search_click/puma_asset_result_click")

        stage_delay = 0.18
        try:
            if stage_delay_seconds is not None:
                stage_delay = max(0.10, float(stage_delay_seconds))
        except Exception:
            pass

        logger.info("PUMA: Abrindo seletor de ativo")
        self._do_click(search_click)
        time.sleep(max(0.18, stage_delay))

        sym_to_type = sym_raw if not (len(sym_raw) == 6 and sym_raw.isalpha()) else f"{sym_raw[:3]}/{sym_raw[3:]}"
        try:
            send_ctrl_a()
            time.sleep(0.03)
        except Exception:
            pass
        for _ in range(18):
            send_backspace()
            time.sleep(0.01)
        type_text(sym_to_type)
        search_settle_delay = max(1.2, stage_delay)
        logger.info(
            "PUMA: Aguardando %.2fs para a lista estabilizar apos digitar o ativo %s",
            float(search_settle_delay),
            sym_to_type,
        )
        time.sleep(search_settle_delay)

        first_result_status = self._read_search_first_result_status()
        first_result_text = str(first_result_status.get("text") or "").strip()
        first_result_variant = str(first_result_status.get("variant") or "").strip()
        first_result_error = str(first_result_status.get("error") or "").strip()
        first_result_reason = str(first_result_status.get("reason") or "").strip()
        first_result_roi = getattr(gui, "puma_asset_first_result_roi", None)
        require_listed_ocr = bool(getattr(gui, "puma_require_listed_ocr", False))
        is_closed = bool(first_result_status.get("closed"))
        is_empty = bool(first_result_status.get("empty"))
        is_listed = bool(first_result_status.get("listed"))

        def _fail_open(result: str, reason: str) -> bool:
            try:
                self._set_last_open_asset_status(
                    ok=False,
                    result=result,
                    reason=reason,
                    ocr_text=first_result_text,
                    ocr_variant=first_result_variant,
                    ocr_listed=is_listed,
                    ocr_empty=is_empty,
                    ocr_closed=is_closed,
                    symbol_typed=str(sym_to_type),
                )
            except Exception:
                pass
            self._do_click(search_click)
            time.sleep(0.08)
            return False

        if first_result_text or is_closed or is_empty or is_listed:
            logger.info(
                "PUMA: Primeiro resultado da busca OCR='%s' variante=%s empty=%s listed=%s closed=%s reason=%s require_listed=%s",
                first_result_text or "-",
                first_result_variant or "-",
                "SIM" if is_empty else "NAO",
                "SIM" if is_listed else "NAO",
                "SIM" if is_closed else "NAO",
                first_result_reason or "-",
                "SIM" if require_listed_ocr else "NAO",
            )
        if is_closed:
            logger.warning(
                "PUMA: Ativo %s aparece como FECHADO na pesquisa. Cancelando trade (texto='%s', variante=%s).",
                sym_to_type,
                first_result_text or "-",
                first_result_variant or "-",
            )
            return _fail_open("closed", first_result_reason or "closed_detected")
        if is_empty:
            logger.warning(
                "PUMA: Ativo %s nao foi encontrado/listado na pesquisa. Cancelando trade (texto='%s', variante=%s, reason=%s).",
                sym_to_type,
                first_result_text or "-",
                first_result_variant or "-",
                first_result_reason or first_result_error or "-",
            )
            return _fail_open("not_listed", first_result_reason or first_result_error or "empty_roi")
        if require_listed_ocr and not is_listed:
            logger.warning(
                "PUMA: Ativo %s sem confirmacao OCR de listado (puma_require_listed_ocr=ligado). "
                "Cancelando trade (texto='%s', variante=%s, reason=%s).",
                sym_to_type,
                first_result_text or "-",
                first_result_variant or "-",
                first_result_reason or first_result_error or "-",
            )
            return _fail_open("not_listed", first_result_reason or "result_not_matching_signal")
        if not require_listed_ocr and not is_listed:
            logger.info(
                "PUMA: OCR sem 'listado' claro para %s (texto='%s'); "
                "seguindo mesmo assim porque fechado=NAO vazio=NAO e puma_require_listed_ocr=desligado.",
                sym_to_type,
                first_result_text or "-",
            )
        if first_result_roi is not None and not first_result_text and require_listed_ocr:
            logger.warning(
                "PUMA: ROI do primeiro resultado não confirmou o ativo %s (erro=%s). Cancelando trade para evitar operar o ativo anterior.",
                sym_to_type,
                first_result_error or "ocr_vazio",
            )
            return _fail_open("not_listed", first_result_error or "ocr_vazio")

        logger.info("PUMA: Selecionando ativo %s", sym_to_type)
        self._do_click(result_click)
        time.sleep(0.08)
        try:
            self._set_last_open_asset_status(
                ok=True,
                result="opened",
                reason="selected",
                ocr_text=first_result_text,
                ocr_variant=first_result_variant,
                ocr_listed=is_listed,
                ocr_empty=is_empty,
                ocr_closed=is_closed,
                symbol_typed=str(sym_to_type),
            )
        except Exception:
            pass
        return True

    def _prepare_trade(self, stake_override: float | None = None) -> float:
        stake_value = self._prepare_trade_value_only(stake_override=stake_override)
        self._apply_trade_expiry()
        return float(stake_value)

    def _prepare_trade_value_only(self, stake_override: float | None = None) -> float:
        gui = self._gui
        stake_value = float(gui.stake_value)
        try:
            from .config import load_config

            current_cfg = load_config()
            strat_state = current_cfg.strategy_state
            if strat_state.enabled:
                stake_value = float(strat_state.current_stake)
                logger.info("PUMA: Estrategia ativa; valor atualizado para %.2f", stake_value)
        except Exception:
            pass

        if stake_override is not None:
            try:
                stake_value = float(stake_override)
            except Exception:
                pass

        self._activate_broker_window()
        time.sleep(0.10)
        self._ensure_window_relative_geometry()

        invest_click = self._resolve_relative_point(gui.invest_click, self._rel_invest_click)
        if invest_click is not None:
            invest_focus = Point(int(invest_click.x), max(0, int(invest_click.y) - 8))
            if abs(stake_value - round(stake_value)) < 0.001:
                stake_text = str(int(round(stake_value)))
            else:
                stake_text = f"{stake_value:.2f}".rstrip("0").rstrip(".")
            logger.info("PUMA: Definindo valor %.2f", stake_value)
            logger.info(
                "PUMA: Focando campo valor em %d,%d (ajuste aplicado a partir de %d,%d)",
                int(invest_focus.x),
                int(invest_focus.y),
                int(invest_click.x),
                int(invest_click.y),
            )
            self._do_click(invest_focus)
            time.sleep(0.08)
            self._do_click(invest_focus)
            time.sleep(0.08)
            logger.info("PUMA: Limpando campo valor sem Ctrl+A para evitar selecao global da pagina")
            send_end()
            time.sleep(0.02)
            for _ in range(18):
                send_backspace()
                time.sleep(0.01)
            logger.info("PUMA: Digitando valor no campo como '%s'", stake_text)
            type_text(stake_text)
            time.sleep(0.05)
            try:
                send_enter()
            except Exception:
                pass
            time.sleep(0.08)
        else:
            logger.warning("PUMA: Campo de valor nao configurado (puma_invest_click)")
        return float(stake_value)

    def _manual_expiry_option_point(self, seconds: int) -> Point | None:
        minutes = max(1, int(round(float(seconds) / 60.0)))
        attr_map = {
            1: "puma_expiry_m1_click",
            2: "puma_expiry_m2_click",
            3: "puma_expiry_m3_click",
            4: "puma_expiry_m4_click",
            5: "puma_expiry_m5_click",
            15: "puma_expiry_m15_click",
        }
        attr_name = attr_map.get(minutes)
        if not attr_name:
            return None
        base_pt = getattr(self._cfg.gui, attr_name, None)
        if base_pt is None:
            return None
        try:
            win = self._iq_window_rect()
            if win is not None:
                return Point(x=int(win.left) + int(base_pt.x), y=int(win.top) + int(base_pt.y))
        except Exception:
            pass
        return Point(x=int(base_pt.x), y=int(base_pt.y))

    def _apply_trade_expiry(self) -> None:
        gui = self._gui
        self._activate_broker_window()
        time.sleep(0.05)
        self._ensure_window_relative_geometry()

        expiry_click = self._resolve_relative_point(gui.expiry_click, self._rel_expiry_click)
        if expiry_click is None:
            raise RuntimeError("config_puma_incompleta: puma_expiry_click")

        logger.info("PUMA: Abrindo seletor de tempo")
        _click(expiry_click)
        time.sleep(0.22)

        manual_pt = self._manual_expiry_option_point(int(gui.expiry_seconds))
        if manual_pt is not None:
            logger.info("PUMA: Selecionando expiração por ponto manual: %s", str(gui.expiry_label))
            _click(manual_pt)
            time.sleep(0.12)
            try:
                send_escape()
                time.sleep(0.04)
            except Exception:
                pass
            return

        pt_ocr = self._find_expiry_option_point(gui)
        if pt_ocr is None:
            try:
                send_escape()
            except Exception:
                pass
            raise RuntimeError(f"expiry_option_unavailable:{int(gui.expiry_seconds)}")

        logger.info("PUMA: Selecionando expiração por OCR: %s", str(gui.expiry_label))
        _click(pt_ocr)
        time.sleep(0.15)
        try:
            send_escape()
            time.sleep(0.04)
        except Exception:
            pass

    def _find_expiry_option_point(self, gui: GuiConfig) -> Point | None:
        """Busca mais estrita para a PUMA: melhor não clicar do que escolher o tempo errado."""
        if gui.expiry_click is None:
            return None
        try:
            import cv2
        except Exception:
            return None
        try:
            import pytesseract
        except Exception:
            return None
        try:
            pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        _, ui_capturer = self._ensure_capturers()
        self._ensure_window_relative_geometry()
        win = self._iq_window_rect()
        if win is not None:
            bgr, left, top = ui_capturer.grab_bgr_with_origin(win)
        else:
            bgr, left, top = ui_capturer.grab_bgr_with_origin()

        if getattr(gui, "expiry_menu_roi", None) is not None and win is not None:
            r = gui.expiry_menu_roi
            x0 = max(0, int(r.left))
            y0 = max(0, int(r.top))
            x1 = min(int(bgr.shape[1]), x0 + int(r.width))
            y1 = min(int(bgr.shape[0]), y0 + int(r.height))
        else:
            expiry_click = gui.expiry_click
            if win is not None and self._rel_expiry_click is not None:
                dx, dy = self._rel_expiry_click
                expiry_click = Point(x=int(win.left) + int(dx), y=int(win.top) + int(dy))
            if expiry_click is None:
                return None
            ex = int(expiry_click.x) - int(left)
            ey = int(expiry_click.y) - int(top)
            x0 = max(0, ex - int(gui.expiry_ocr_left_offset))
            y0 = max(0, ey - int(gui.expiry_ocr_top_offset))
            x1 = min(int(bgr.shape[1]), x0 + int(gui.expiry_ocr_width))
            y1 = min(int(bgr.shape[0]), y0 + int(gui.expiry_ocr_height))

        if x1 <= x0 or y1 <= y0:
            return None

        crop = bgr[int(y0) : int(y1), int(x0) : int(x1)]
        if crop is None or getattr(crop, "size", 0) == 0:
            return None

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        proc_images = []
        try:
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            proc_images.append(("otsu_inv", 255 - th))
        except Exception:
            pass
        proc_images.append(("gray", gray))
        try:
            _, th2 = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
            proc_images.append(("thr180_inv", 255 - th2))
        except Exception:
            pass

        target_label = str(gui.expiry_label or "").strip().lower()
        num_match = re.search(r"(\d+)", target_label)
        target_num = num_match.group(1) if num_match else ""

        def _norm_token(s: str) -> str:
            s = re.sub(r"[^0-9a-z]", "", str(s or "").lower())
            s = s.replace("$", "5")
            return s

        def _token_score(tok: str) -> int:
            t = _norm_token(tok)
            if not t:
                return -1
            if target_num == "5":
                if t in {"5m", "5min"}:
                    return 100
                if t in {"sm", "smin"}:
                    return 80
                return -1
            if target_num == "1":
                if t in {"1m", "1min"}:
                    return 100
                if t in {"im", "imin", "lm", "lmin"}:
                    return 80
                return -1
            if target_num == "15":
                if t in {"15m", "15min"}:
                    return 100
                if t in {"i5m", "i5min", "l5m", "l5min"}:
                    return 75
                return -1
            if t in {f"{target_num}m", f"{target_num}min"}:
                return 100
            return -1

        def _safe_click_point(xs: list[int], ys: list[int], xe: list[int], ye: list[int], scale: float) -> Point | None:
            try:
                bx0 = float(min(xs)) / float(scale)
                by0 = float(min(ys)) / float(scale)
                bx1 = float(max(xe)) / float(scale)
                by1 = float(max(ye)) / float(scale)
                bw = max(1.0, bx1 - bx0)
                bh = max(1.0, by1 - by0)

                # Clica um pouco abaixo do centro do texto para fugir da linha acima.
                cx = bx0 + (bw * 0.58)
                cy = by0 + (bh * 0.68)

                # Mantém o clique dentro do ROI do menu.
                cx = max(1.0, min(float((x1 - x0) - 2), cx))
                cy = max(1.0, min(float((y1 - y0) - 2), cy))
                return Point(x=int(left) + int(x0) + int(round(cx)), y=int(top) + int(y0) + int(round(cy)))
            except Exception:
                return None

        best_score = -1
        best_point: Point | None = None
        best_text = ""

        for _variant_name, process_img in proc_images:
            for scale in (4.0, 3.0):
                try:
                    resized = cv2.resize(process_img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                except Exception:
                    continue
                for psm in (7, 6, 11):
                    try:
                        data = pytesseract.image_to_data(
                            resized,
                            output_type=pytesseract.Output.DICT,
                            config=(
                                f"--psm {int(psm)} "
                                "-c tessedit_char_whitelist=0123456789MmIiNnSs:/ "
                                "-c preserve_interword_spaces=1"
                            ),
                        )
                    except Exception:
                        continue
                    if not any(str(t).strip() for t in data.get("text", [])):
                        continue

                    by_line: dict[tuple[int, int], list[int]] = {}
                    n = len(data.get("text", []))
                    for i in range(n):
                        txt = str(data["text"][i]).strip()
                        if not txt:
                            continue
                        try:
                            block = int(data.get("block_num", [0])[i])
                            line = int(data.get("line_num", [0])[i])
                        except Exception:
                            block = 0
                            line = 0
                        by_line.setdefault((block, line), []).append(i)

                    for _, idxs in by_line.items():
                        toks = [str(data["text"][i]).strip() for i in idxs if str(data["text"][i]).strip()]
                        if not toks:
                            continue
                        line_best = max((_token_score(t) for t in toks), default=-1)
                        if line_best < 0:
                            continue

                        xs = []
                        ys = []
                        xe = []
                        ye = []
                        for i in idxs:
                            x = int(data["left"][i])
                            y = int(data["top"][i])
                            w = int(data["width"][i])
                            h = int(data["height"][i])
                            xs.append(x)
                            ys.append(y)
                            xe.append(x + w)
                            ye.append(y + h)
                        if not xs:
                            continue

                        candidate_pt = _safe_click_point(xs, ys, xe, ye, float(scale))
                        if candidate_pt is None:
                            continue
                        if line_best > best_score:
                            best_score = line_best
                            best_point = candidate_pt
                            best_text = " ".join(toks)
                        if line_best >= 100:
                            logger.info("PUMA: OCR tempo encontrou correspondencia exata '%s'", " ".join(toks))
                            return best_point

        if best_point is not None and best_score >= 80:
            logger.info("PUMA: OCR tempo usando correspondencia tolerante '%s'", best_text)
            return best_point
        if best_text:
            logger.info("PUMA: OCR tempo ignorou candidatos insuficientes: %s", best_text)

        try:
            # Fallback específico do menu da PUMA: lista vertical fixa visível.
            known_rows = {"1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "15": 5}
            if target_num in known_rows and (x1 - x0) > 10 and (y1 - y0) > 10:
                idx = int(known_rows[target_num])
                total_rows = 6.0
                menu_w = float(x1 - x0)
                menu_h = float(y1 - y0)
                cx = float(x0) + (menu_w * 0.42)
                cy = float(y0) + (menu_h * ((float(idx) + 0.5) / total_rows))
                pt = Point(x=int(left) + int(round(cx)), y=int(top) + int(round(cy)))
                logger.info(
                    "PUMA: OCR tempo fallback por linha fixa target=%s idx=%d pt=%d,%d roi=%s",
                    str(target_label),
                    idx,
                    int(pt.x),
                    int(pt.y),
                    f"{int(x0)},{int(y0)},{int(x1 - x0)},{int(y1 - y0)}",
                )
                return pt
        except Exception:
            pass
        return None

    def _click_trade_direction(self, direction: str, stake_value: float | None = None, *, clicks: int = 1) -> None:
        direction_norm = str(direction or "").strip().lower()
        self._activate_broker_window()
        time.sleep(0.10)
        self._ensure_window_relative_geometry()

        call_click = self._resolve_relative_point(self._gui.call_click, self._rel_call_click)
        put_click = self._resolve_relative_point(self._gui.put_click, self._rel_put_click)
        n = max(1, min(3, int(clicks or 1)))

        if direction_norm == "call":
            if call_click is None:
                raise RuntimeError("config_puma_incompleta: puma_call_click")
            logger.info("PUMA: Clicando CALL/COMPRA (%dx)", n)
            for i in range(n):
                _click(call_click)
                if i + 1 < n:
                    time.sleep(0.07)
            return

        if put_click is None:
            raise RuntimeError("config_puma_incompleta: puma_put_click")
        logger.info("PUMA: Clicando PUT/VENDA (%dx)", n)
        for i in range(n):
            _click(put_click)
            if i + 1 < n:
                time.sleep(0.07)

    def _detect_visual_result(self, gui: GuiConfig) -> str | None:
        return None

    def _detect_last_trade_from_history_roi(
        self,
        gui: GuiConfig,
        debug_tag: str | None = None,
    ) -> dict | None:
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception:
            return super()._detect_last_trade_from_history_roi(gui, debug_tag=debug_tag)

        history_click = self._resolve_history_click_point(gui)
        hist_roi = getattr(gui, "trading_history_roi", None)
        if history_click is None or hist_roi is None:
            return super()._detect_last_trade_from_history_roi(gui, debug_tag=debug_tag)

        try:
            if gui.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        def _normalize_ocr_text(txt: str) -> str:
            txt = str(txt or "").strip()
            txt = re.sub(r"\s+", " ", txt)
            return txt

        def _ocr_best_text(
            img_bgr,
            *,
            whitelist: str,
            psm_modes: tuple[int, ...],
            scales: tuple[float, ...],
            lean: bool = False,
        ) -> str:
            try:
                gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
            except Exception:
                return ""

            variants: list[object] = [gray]
            try:
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                gray_clahe = clahe.apply(gray)
                variants.append(gray_clahe)
            except Exception:
                gray_clahe = gray

            try:
                _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                variants.append(otsu)
                if not lean:
                    variants.append(255 - otsu)
            except Exception:
                pass
            if not lean:
                try:
                    _, otsu2 = cv2.threshold(gray_clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    variants.append(otsu2)
                    variants.append(255 - otsu2)
                except Exception:
                    pass
                try:
                    white_mask = cv2.inRange(hsv, np.array([0, 0, 120]), np.array([180, 85, 255]))
                    variants.append(white_mask)
                    variants.append(255 - white_mask)
                except Exception:
                    pass
                try:
                    cyan_mask = cv2.inRange(hsv, np.array([80, 15, 100]), np.array([135, 255, 255]))
                    variants.append(cyan_mask)
                    variants.append(255 - cyan_mask)
                except Exception:
                    pass
                try:
                    bright_mask = cv2.inRange(gray, 115, 255)
                    variants.append(bright_mask)
                    variants.append(255 - bright_mask)
                except Exception:
                    pass

            best_txt = ""
            best_score = -1
            for base_img in variants:
                for scale in scales:
                    try:
                        resized = cv2.resize(base_img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                    except Exception:
                        continue
                    for psm in psm_modes:
                        try:
                            raw = str(
                                pytesseract.image_to_string(
                                    resized,
                                    config=(
                                        f"--psm {int(psm)} "
                                        f"-c tessedit_char_whitelist={whitelist} "
                                        "-c preserve_interword_spaces=1"
                                    ),
                                )
                                or ""
                            )
                        except Exception:
                            raw = ""
                        txt = _normalize_ocr_text(raw)
                        if not txt:
                            continue
                        score = len(txt)
                        if any(ch.isdigit() for ch in txt):
                            score += 6
                        if "+" in txt or "-" in txt:
                            score += 8
                        if "$" in txt:
                            score += 6
                        if "/" in txt:
                            score += 4
                        if score > best_score:
                            best_score = score
                            best_txt = txt
                            if lean and ("+" in txt or "-" in txt) and any(ch.isdigit() for ch in txt):
                                return best_txt
            return best_txt

        def _extract_money_value(txt: str) -> float | None:
            raw = str(txt or "").upper()
            if not raw:
                return None
            raw = (
                raw.replace("O", "0")
                .replace(" ", "")
                .replace("—", "-")
                .replace("–", "-")
                .replace("−", "-")
            )
            raw = raw.replace("USDT", "").replace("USD", "")
            m = re.search(r"([+-])?\$?([+-])?(\d+(?:[.,]\d+)?)", raw)
            if not m:
                return None
            try:
                sign_txt = (str(m.group(1) or "") + str(m.group(2) or "")).strip()
                sign = -1.0 if "-" in sign_txt else 1.0
                value = float(str(m.group(3)).replace(",", "."))
                return float(sign * value)
            except Exception:
                return None

        def _crop_quality_score(img_bgr) -> float:
            try:
                if img_bgr is None or getattr(img_bgr, "size", 0) == 0:
                    return -1.0
                gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                mean_val, std_val = cv2.meanStdDev(gray)
                avg = float(mean_val[0][0]) if mean_val is not None else 0.0
                std = float(std_val[0][0]) if std_val is not None else 0.0
                bright = cv2.inRange(gray, 105, 255)
                bright_ratio = float(cv2.countNonZero(bright)) / float(max(1, bright.size))
                return std + (bright_ratio * 120.0) + (avg * 0.05)
            except Exception:
                return -1.0

        def _capture_history_crop_candidates() -> tuple[object | None, str]:
            best_crop = None
            best_source = ""
            best_score = -1.0

            direct_crop = self._grab_puma_roi_bgr(hist_roi)
            score_direct = _crop_quality_score(direct_crop)
            if score_direct > best_score:
                best_crop = direct_crop
                best_source = "relative_roi"
                best_score = score_direct

            try:
                _, ui_capturer = self._ensure_capturers()
                win = self._iq_window_rect()
                if win is not None:
                    frame, _, _ = ui_capturer.grab_bgr_with_origin(win)
                    if frame is not None and getattr(frame, "size", 0) > 0:
                        left_abs = int(hist_roi.left) - int(win.left)
                        top_abs = int(hist_roi.top) - int(win.top)
                        right_abs = left_abs + int(hist_roi.width)
                        bottom_abs = top_abs + int(hist_roi.height)
                        if (
                            left_abs >= 0
                            and top_abs >= 0
                            and right_abs <= int(frame.shape[1])
                            and bottom_abs <= int(frame.shape[0])
                            and right_abs > left_abs
                            and bottom_abs > top_abs
                        ):
                            alt_crop = frame[top_abs:bottom_abs, left_abs:right_abs].copy()
                            score_alt = _crop_quality_score(alt_crop)
                            if score_alt > best_score:
                                best_crop = alt_crop
                                best_source = "absolute_adjusted_roi"
                                best_score = score_alt
            except Exception:
                pass

            return best_crop, best_source

        self._activate_broker_window()
        time.sleep(0.10)
        try:
            self._ensure_window_relative_geometry()
        except Exception:
            pass

        self._do_click(history_click)
        settle_s = float(getattr(gui, "puma_history_open_settle_seconds", 0.30) or 0.30)
        settle_s = max(0.05, min(2.0, settle_s))
        time.sleep(settle_s)

        try:
            crop, crop_source = _capture_history_crop_candidates()
            if crop is None or getattr(crop, "size", 0) == 0:
                return super()._detect_last_trade_from_history_roi(gui, debug_tag=debug_tag)

            h, w = crop.shape[:2]
            if h < 20 or w < 40:
                return super()._detect_last_trade_from_history_roi(gui, debug_tag=debug_tag)

            symbol_area = crop[0 : max(1, int(h * 0.45)), 0 : max(1, int(w * 0.68))]
            profit_top_area = crop[0 : max(1, int(h * 0.38)), max(0, int(w * 0.68)) : w]
            profit_area = crop[0 : max(1, int(h * 0.60)), max(0, int(w * 0.60)) : w]
            stake_area = crop[max(0, int(h * 0.38)) : h, max(0, int(w * 0.68)) : w]
            meta_area = crop[max(0, int(h * 0.40)) : h, 0 : w]

            read_mode = self._history_result_read_mode(gui)
            fast_cv = bool(getattr(gui, "puma_history_fast_cv_only", True))
            if fast_cv and read_mode != "ocr":
                # Modo rápido PUMA: CV decide; OCR só como fallback mínimo se CV falhar.
                read_mode = "cv_first"
            cv_hit = self._detect_history_value_cv(profit_top_area)
            cv_result = str(cv_hit.get("result") or "").strip().lower()
            if read_mode == "cv_only" or (read_mode == "cv_first" and cv_result in {"win", "loss"}):
                out = {
                    "result": cv_result,
                    "profit": None,
                    "text": "",
                    "profit_text": "",
                    "profit_top_text": "",
                    "profit_text_full": "",
                    "stake_text": "",
                    "symbol_text": "",
                    "meta_text": "",
                    "red_count": int(cv_hit.get("red_count") or 0),
                    "green_count": int(cv_hit.get("green_count") or 0),
                    "green_ratio": float(cv_hit.get("green_ratio") or 0.0),
                    "red_ratio": float(cv_hit.get("red_ratio") or 0.0),
                    "detection_reason": str(cv_hit.get("detection_reason") or ""),
                    "method": "cv",
                    "crop_source": crop_source,
                }
                if cv_result in {"win", "loss"}:
                    logger.info(
                        "PUMA histórico CV: result=%s reason=%s green=%d red=%d src=%s mode=%s",
                        cv_result.upper(),
                        str(cv_hit.get("detection_reason") or "-"),
                        int(cv_hit.get("green_count") or 0),
                        int(cv_hit.get("red_count") or 0),
                        crop_source or "-",
                        read_mode,
                    )
                    if debug_tag:
                        try:
                            dbg_dir = os.path.join(os.getcwd(), "debug_images")
                            os.makedirs(dbg_dir, exist_ok=True)
                            cv2.imwrite(os.path.join(dbg_dir, f"puma_history_roi_{debug_tag}.png"), crop)
                            cv2.imwrite(os.path.join(dbg_dir, f"puma_history_profit_top_{debug_tag}.png"), profit_top_area)
                            cv2.imwrite(
                                os.path.join(dbg_dir, f"puma_history_green_{debug_tag}.png"),
                                cv_hit.get("green_mask"),
                            )
                            cv2.imwrite(
                                os.path.join(dbg_dir, f"puma_history_red_{debug_tag}.png"),
                                cv_hit.get("red_mask"),
                            )
                        except Exception:
                            pass
                    return out
                if read_mode == "cv_only":
                    return out

            if fast_cv:
                # Fallback OCR enxuto: só profit_top com poucas variantes.
                profit_top_text = _ocr_best_text(
                    profit_top_area,
                    whitelist="0123456789+-$., ",
                    psm_modes=(7, 6),
                    scales=(3.5, 4.5),
                    lean=True,
                )
                symbol_text = ""
                profit_text_full = ""
                stake_text = ""
                meta_text = ""
                profit_text = profit_top_text
            else:
                symbol_text = _ocr_best_text(
                    symbol_area,
                    whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/% .",
                    psm_modes=(7, 6, 11),
                    scales=(2.5, 3.5, 4.5),
                )
                profit_top_text = _ocr_best_text(
                    profit_top_area,
                    whitelist="0123456789+-$., ",
                    psm_modes=(7, 6, 11, 13),
                    scales=(3.5, 4.5, 5.5, 6.5),
                )
                profit_text_full = _ocr_best_text(
                    profit_area,
                    whitelist="0123456789+-$., ",
                    psm_modes=(7, 6, 11, 13),
                    scales=(3.0, 4.0, 5.0, 6.0),
                )
                stake_text = _ocr_best_text(
                    stake_area,
                    whitelist="0123456789+-$., ",
                    psm_modes=(7, 6, 11, 13),
                    scales=(3.0, 4.0, 5.0),
                )
                meta_text = _ocr_best_text(
                    meta_area,
                    whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:/- .$",
                    psm_modes=(6, 11, 7),
                    scales=(2.5, 3.5, 4.5),
                )
                profit_text = profit_top_text or profit_text_full

            hsv_profit = cv2.cvtColor(profit_top_area, cv2.COLOR_BGR2HSV)
            red_mask = cv2.bitwise_or(
                cv2.inRange(hsv_profit, np.array([0, 60, 60]), np.array([15, 255, 255])),
                cv2.inRange(hsv_profit, np.array([165, 60, 60]), np.array([180, 255, 255])),
            )
            green_mask = cv2.inRange(hsv_profit, np.array([35, 50, 50]), np.array([95, 255, 255]))
            red_count = int(cv2.countNonZero(red_mask))
            green_count = int(cv2.countNonZero(green_mask))

            profit_value = _extract_money_value(profit_text)
            result = None
            if profit_value is not None:
                if float(profit_value) < 0.0:
                    result = "loss"
                elif float(profit_value) > 0.0:
                    result = "win"
            else:
                combined_text = f"{symbol_text}\n{profit_top_text}\n{profit_text_full}\n{stake_text}\n{meta_text}".upper()
                if "LOSS" in combined_text or "LOSE" in combined_text:
                    result = "loss"
                elif "WIN" in combined_text:
                    result = "win"
                elif red_count > max(80, int(green_count * 1.6)):
                    result = "loss"
                elif green_count > max(80, int(red_count * 1.6)):
                    result = "win"

            if debug_tag:
                try:
                    dbg_dir = os.path.join(os.getcwd(), "debug_images")
                    os.makedirs(dbg_dir, exist_ok=True)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_roi_{debug_tag}.png"), crop)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_symbol_{debug_tag}.png"), symbol_area)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_profit_top_{debug_tag}.png"), profit_top_area)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_profit_{debug_tag}.png"), profit_area)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_stake_{debug_tag}.png"), stake_area)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_meta_{debug_tag}.png"), meta_area)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_red_{debug_tag}.png"), red_mask)
                    cv2.imwrite(os.path.join(dbg_dir, f"puma_history_green_{debug_tag}.png"), green_mask)
                except Exception:
                    pass

            out = {
                "result": result,
                "profit": profit_value,
                "text": _normalize_ocr_text(f"{symbol_text} {meta_text}"),
                "profit_text": profit_text,
                "profit_top_text": profit_top_text,
                "profit_text_full": profit_text_full,
                "stake_text": stake_text,
                "symbol_text": symbol_text,
                "meta_text": meta_text,
                "red_count": red_count,
                "green_count": green_count,
                "crop_source": crop_source,
                "method": "ocr",
            }

            if result in ("win", "loss"):
                logger.info(
                    "PUMA histórico OCR: result=%s profit_top='%s' profit_full='%s' stake='%s' symbol='%s' meta='%s' src=%s red=%d green=%d",
                    str(result).upper(),
                    profit_top_text or "-",
                    profit_text_full or "-",
                    stake_text or "-",
                    symbol_text or "-",
                    meta_text or "-",
                    crop_source or "-",
                    int(red_count),
                    int(green_count),
                )
                return out

            fallback = super()._detect_last_trade_from_history_roi(gui, debug_tag=debug_tag)
            if isinstance(fallback, dict) and str(fallback.get("result") or "").strip().lower() in {"win", "loss"}:
                return fallback
            return out if any(str(out.get(k) or "").strip() for k in ("text", "profit_text", "symbol_text")) else fallback
        finally:
            try:
                self._do_click(history_click)
                time.sleep(0.20)
            except Exception:
                pass

    def _normalize_puma_timer_text(self, raw: str) -> str | None:
        txt = str(raw or "").strip().upper()
        if not txt:
            return None
        txt = (
            txt.replace(" ", "")
            .replace("O", "0")
            .replace("I", "1")
            .replace("L", "1")
            .replace("|", "1")
            .replace(";", ":")
            .replace(".", ":")
            .replace(",", ":")
        )

        # Encerramento às vezes vem como HH:MM:SS (ex.: 00:01:43)
        m3 = re.search(r"(\d{1,2})[:](\d{2})[:](\d{2})", txt)
        if m3:
            hh = int(m3.group(1))
            mm = int(m3.group(2))
            ss = int(m3.group(3))
            if mm <= 59 and ss <= 59:
                total = (hh * 3600) + (mm * 60) + ss
                if total <= 59 * 60 + 59:
                    return f"{total // 60:02d}:{total % 60:02d}"

        m = re.search(r"(\d{1,2})[:](\d{2})", txt)
        if m:
            return f"{int(m.group(1)):02d}:{m.group(2)}"

        digits_only = re.sub(r"\D", "", txt)
        if len(digits_only) == 3:
            return f"0{digits_only[0]}:{digits_only[1:]}"
        if len(digits_only) == 4:
            return f"{digits_only[:2]}:{digits_only[2:]}"
        if len(digits_only) == 6:
            hh = int(digits_only[0:2])
            mm = int(digits_only[2:4])
            ss = int(digits_only[4:6])
            if mm <= 59 and ss <= 59:
                total = (hh * 3600) + (mm * 60) + ss
                if total <= 59 * 60 + 59:
                    return f"{total // 60:02d}:{total % 60:02d}"
        return None

    def _capture_timer_crop(self):
        gui = self._gui
        if not gui.timer_roi:
            return None

        _, ui_capturer = self._ensure_capturers()
        win = self._iq_window_rect()
        if win is None:
            return None

        dx, dy, ww, hh = gui.timer_roi.left, gui.timer_roi.top, gui.timer_roi.width, gui.timer_roi.height
        full_screen, _, _ = ui_capturer.grab_bgr_with_origin(win)
        screen_h, screen_w = full_screen.shape[:2]
        pad_x = max(3, int(round(ww * 0.12)))
        pad_y = max(2, int(round(hh * 0.18)))
        left = max(0, dx - pad_x)
        top = max(0, dy - pad_y)
        right = min(screen_w, dx + ww + pad_x)
        bottom = min(screen_h, dy + hh + pad_y)
        crop = full_screen[top:bottom, left:right]
        if crop is None or getattr(crop, "size", 0) == 0:
            return None
        return crop

    def _build_puma_timer_ocr_variants(self, crop):
        import cv2
        import numpy as np

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

        variants: list[tuple[str, object]] = [("gray", gray)]

        try:
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            gray_clahe = clahe.apply(gray)
            variants.append(("gray_clahe", gray_clahe))
        except Exception:
            gray_clahe = gray

        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        variants.append(("otsu", otsu))
        variants.append(("otsu_inv", 255 - otsu))

        _, otsu_clahe = cv2.threshold(gray_clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        variants.append(("otsu_clahe", otsu_clahe))
        variants.append(("otsu_clahe_inv", 255 - otsu_clahe))

        white_mask = cv2.inRange(hsv, np.array([0, 0, 135]), np.array([180, 110, 255]))
        try:
            kernel = np.ones((2, 2), np.uint8)
            white_mask = cv2.morphologyEx(white_mask, cv2.MORPH_CLOSE, kernel, iterations=1)
        except Exception:
            pass
        variants.append(("white_mask", white_mask))

        try:
            white_gray = cv2.bitwise_and(gray_clahe, gray_clahe, mask=white_mask)
            _, white_thr = cv2.threshold(white_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("white_thr", white_thr))
            variants.append(("white_thr_inv", 255 - white_thr))
        except Exception:
            pass

        red_mask_1 = cv2.inRange(hsv, np.array([0, 80, 70]), np.array([12, 255, 255]))
        red_mask_2 = cv2.inRange(hsv, np.array([168, 80, 70]), np.array([180, 255, 255]))
        red_mask = cv2.bitwise_or(red_mask_1, red_mask_2)
        try:
            kernel = np.ones((2, 2), np.uint8)
            red_mask = cv2.morphologyEx(red_mask, cv2.MORPH_CLOSE, kernel, iterations=1)
            red_mask = cv2.dilate(red_mask, kernel, iterations=1)
        except Exception:
            pass
        variants.append(("red_mask", red_mask))

        try:
            red_gray = cv2.bitwise_and(gray_clahe, gray_clahe, mask=red_mask)
            _, red_thr = cv2.threshold(red_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("red_thr", red_thr))
            variants.append(("red_thr_inv", 255 - red_thr))
        except Exception:
            pass

        try:
            bright_mask = cv2.bitwise_or(white_mask, red_mask)
            bright_gray = cv2.bitwise_and(gray_clahe, gray_clahe, mask=bright_mask)
            _, bright_thr = cv2.threshold(bright_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("bright_mix_thr", bright_thr))
            variants.append(("bright_mix_thr_inv", 255 - bright_thr))
        except Exception:
            pass
        return variants

    def _debug_read_timer_text(self) -> dict:
        try:
            import cv2
            import pytesseract
        except Exception as e:
            return {"ok": False, "error": str(e), "variants": []}

        gui = self._gui
        try:
            if gui.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        crop = self._capture_timer_crop()
        if crop is None:
            return {"ok": False, "error": "timer_crop_unavailable", "variants": []}

        debug_dir = os.path.join(os.getcwd(), "debug_images")
        os.makedirs(debug_dir, exist_ok=True)
        tag = str(int(time.time()))

        rows: list[dict[str, object]] = []
        for name, img in self._build_puma_timer_ocr_variants(crop):
            for scale in (3.0, 4.0):
                try:
                    resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                except Exception:
                    continue
                for psm in (7, 8, 13):
                    raw = ""
                    try:
                        raw = str(
                            pytesseract.image_to_string(
                                resized,
                                config=f"--psm {int(psm)} -c tessedit_char_whitelist=0123456789:",
                            )
                            or ""
                        )
                    except Exception:
                        raw = ""
                    parsed = self._normalize_puma_timer_text(raw)
                    row = {
                        "variant": name,
                        "scale": scale,
                        "psm": psm,
                        "raw": raw.strip(),
                        "parsed": parsed,
                    }
                    rows.append(row)
                    if parsed:
                        best = parsed
                        best_row = dict(row)
                        try:
                            best_image = resized.copy()
                        except Exception:
                            best_image = resized
                        best_image_name = None
                        if best_image is not None:
                            try:
                                best_image_name = (
                                    f"puma_timer_best_{str(best_row.get('variant') or 'variant')}"
                                    f"_{str(best_row.get('scale') or 'scale').replace('.', 'x')}"
                                    f"_psm{str(best_row.get('psm') or 'psm')}_{tag}.png"
                                )
                                cv2.imwrite(os.path.join(debug_dir, best_image_name), best_image)
                            except Exception:
                                best_image_name = None
                        return {
                            "ok": True,
                            "best": best,
                            "best_row": best_row,
                            "best_image_name": best_image_name,
                            "variants": rows,
                            "tag": tag,
                        }

        return {
            "ok": True,
            "best": None,
            "best_row": None,
            "best_image_name": None,
            "variants": rows,
            "tag": tag,
        }

    def _read_timer_text(self) -> str | None:
        """OCR específico da PUMA para cronômetro branco sobre fundo escuro/azulado."""
        try:
            import pytesseract
        except Exception:
            return None

        gui = self._gui
        if not gui.timer_roi:
            return None

        try:
            if gui.tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = str(gui.tesseract_cmd)
        except Exception:
            pass

        crop = self._capture_timer_crop()
        if crop is None:
            return None

        seen: set[str] = set()
        for _name, img in self._build_puma_timer_ocr_variants(crop):
            if img is None or getattr(img, "size", 0) == 0:
                continue
            for scale in (3.0, 4.0):
                try:
                    import cv2
                    resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                except Exception:
                    continue
                for psm in (7, 8, 13):
                    try:
                        raw = pytesseract.image_to_string(
                            resized,
                            config=f"--psm {int(psm)} -c tessedit_char_whitelist=0123456789:",
                        )
                    except Exception:
                        continue
                    parsed = self._normalize_puma_timer_text(str(raw or ""))
                    if parsed and parsed not in seen:
                        seen.add(parsed)
                        return parsed
        return None

    def _resolve_operations_click_point(self) -> Point | None:
        gui = getattr(self, "_cfg", None)
        gui = getattr(gui, "gui", None) if gui is not None else None
        pt = getattr(gui, "puma_operations_click", None) if gui is not None else None
        if pt is None:
            pt = getattr(getattr(self, "_gui", None), "puma_operations_click", None)
        if pt is None:
            return None
        win = self._iq_window_rect()
        if win is not None:
            try:
                if 0 <= int(pt.x) <= int(win.width) and 0 <= int(pt.y) <= int(win.height):
                    return Point(x=int(win.left) + int(pt.x), y=int(win.top) + int(pt.y))
            except Exception:
                pass
        return pt

    def open_operations_tab(self) -> bool:
        pt = self._resolve_operations_click_point()
        if pt is None:
            logger.warning("PUMA Operações: puma_operations_click não configurado.")
            return False
        try:
            self._activate_broker_window()
            time.sleep(0.08)
        except Exception:
            pass
        try:
            self._ensure_window_relative_geometry()
        except Exception:
            pass
        try:
            self._do_click(pt)
            time.sleep(0.20)
            logger.info("PUMA: Aba Operações aberta para monitoramento ao vivo do ROI.")
            return True
        except Exception as e:
            logger.warning("PUMA Operações: falha ao clicar: %s", e)
            return False

    def detect_live_operation_bias(self) -> dict[str, object]:
        gui = getattr(self, "_cfg", None)
        gui = getattr(gui, "gui", None) if gui is not None else None
        roi = getattr(gui, "puma_operations_roi", None) if gui is not None else None
        if roi is None:
            roi = getattr(getattr(self, "_gui", None), "puma_operations_roi", None)
        if roi is None:
            return {"bias": "", "result": "", "detection_reason": "operations_roi_missing", "method": "cv"}
        crop = self._grab_puma_roi_bgr(roi)
        if crop is None or getattr(crop, "size", 0) == 0:
            return {"bias": "", "result": "", "detection_reason": "operations_roi_unavailable", "method": "cv"}
        # ROI já deve cobrir só o preço/ROI; limiares mais baixos para texto fino.
        cv_hit = self._detect_history_value_cv(
            crop,
            x_start=0.0,
            y_start=0.0,
            min_pixels=18,
            min_ratio=0.004,
            dominance_factor=1.15,
        )
        result = str(cv_hit.get("result") or "").strip().lower()
        bias = ""
        if result == "win":
            bias = "favor"
        elif result == "loss":
            bias = "contra"
        out = dict(cv_hit)
        out["bias"] = bias
        out["result"] = result
        return out

    def _chart_search_roi(self) -> Rect | None:
        gui = getattr(self, "_cfg", None)
        gui = getattr(gui, "gui", None) if gui is not None else None
        roi = getattr(gui, "puma_chart_roi", None) if gui is not None else None
        if roi is None:
            roi = getattr(getattr(self, "_gui", None), "puma_chart_roi", None)
        if roi is None:
            roi = getattr(getattr(self, "_gui", None), "roi", None)
        return roi

    def _sanitize_live_timer_text(self, parsed: str | None, *, max_minutes: int = 15) -> str | None:
        """Normaliza/valida MM:SS do live timer."""
        if not parsed:
            return None
        txt = str(parsed).strip()
        m = re.search(r"^(\d{1,2}):(\d{2})$", txt)
        if not m:
            return None
        try:
            mm = int(m.group(1))
            ss = int(m.group(2))
        except Exception:
            return None
        if ss > 59 or mm > 59:
            return None
        if mm > int(max_minutes):
            return None
        return f"{mm:02d}:{ss:02d}"

    def _ocr_mmss_from_crop(self, crop, *, lean: bool = True) -> str | None:
        if crop is None or getattr(crop, "size", 0) == 0:
            return None
        try:
            import cv2
            import numpy as np
            import pytesseract
        except Exception:
            return None
        try:
            gui = getattr(self, "_cfg", None)
            gui = getattr(gui, "gui", None) if gui is not None else getattr(self, "_gui", None)
            tcmd = getattr(gui, "tesseract_cmd", None) if gui is not None else None
            if tcmd:
                pytesseract.pytesseract.tesseract_cmd = str(tcmd)
        except Exception:
            pass

        h, w = crop.shape[:2]
        if h < 8 or w < 20:
            return None

        variants = []
        try:
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            white_mask = cv2.inRange(hsv, np.array([0, 0, 150]), np.array([180, 80, 255]))
            # Preferência: máscara branca invertida (texto preto em fundo branco) melhora OCR.
            variants.append(255 - white_mask)
            variants.append(white_mask)
            if not lean:
                variants.append(gray)
                _, thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                variants.append(thr)
                variants.append(255 - thr)
        except Exception:
            try:
                variants = [cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)]
            except Exception:
                return None

        # Lean sem cascata pesada (evita travar a UI/monitor).
        scales = (3.0,) if lean else (2.5, 3.5)
        psms = (7,) if lean else (7, 8)
        max_variants = 2 if lean else 4

        for img in variants[:max_variants]:
            for scale in scales:
                try:
                    resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                except Exception:
                    continue
                for psm in psms:
                    try:
                        raw = pytesseract.image_to_string(
                            resized,
                            config=f"--psm {int(psm)} -c tessedit_char_whitelist=0123456789:",
                        )
                    except Exception:
                        continue
                    parsed = self._normalize_puma_timer_text(str(raw or ""))
                    cleaned = self._sanitize_live_timer_text(parsed)
                    if cleaned:
                        return cleaned
        return None

    @staticmethod
    def _fold_ocr_ascii(txt: str) -> str:
        raw_norm = str(txt or "").lower()
        for a, b in (
            ("á", "a"),
            ("à", "a"),
            ("ã", "a"),
            ("â", "a"),
            ("é", "e"),
            ("í", "i"),
            ("ó", "o"),
            ("ô", "o"),
            ("õ", "o"),
            ("ú", "u"),
            ("ç", "c"),
        ):
            raw_norm = raw_norm.replace(a, b)
        return raw_norm

    def _ocr_chart_top_band_text(self, chart) -> str:
        """OCR do topo do gráfico (Encerramento / Próxima vela)."""
        if chart is None or getattr(chart, "size", 0) == 0:
            return ""
        try:
            import cv2
            import pytesseract
        except Exception:
            return ""
        try:
            gui = getattr(self, "_cfg", None)
            gui = getattr(gui, "gui", None) if gui is not None else getattr(self, "_gui", None)
            tcmd = getattr(gui, "tesseract_cmd", None) if gui is not None else None
            if tcmd:
                pytesseract.pytesseract.tesseract_cmd = str(tcmd)
        except Exception:
            pass
        h, w = chart.shape[:2]
        top = chart[0 : max(40, int(h * 0.20)), int(w * 0.18) : int(w * 0.88)]
        try:
            gray = cv2.cvtColor(top, cv2.COLOR_BGR2GRAY)
            up = cv2.resize(gray, None, fx=2.2, fy=2.2, interpolation=cv2.INTER_CUBIC)
            return str(
                pytesseract.image_to_string(
                    up,
                    config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789: ",
                )
                or ""
            )
        except Exception:
            return ""

    def _read_encerramento_timer_from_chart(self, chart) -> str | None:
        """Lê o timer fixo 'Encerramento' no topo do gráfico (mais estável que o badge).

        Só aceita se o OCR confirmar a palavra Encerramento — evita confundir com
        'Próxima vela em …' (cripto), que gerava locks absurdos (ex.: 07:39).
        """
        raw = self._ocr_chart_top_band_text(chart)
        raw_norm = self._fold_ocr_ascii(raw)
        if "encerramento" not in raw_norm:
            return None
        # Não misturar com próxima vela no mesmo crop.
        if "proxima" in raw_norm and "vela" in raw_norm:
            return None
        parsed = self._normalize_puma_timer_text(raw)
        return self._sanitize_live_timer_text(parsed)

    def _read_proxima_vela_timer_from_chart(self, chart) -> str | None:
        """Lê countdown 'Próxima vela em HH:MM:SS' (cripto/híbrida)."""
        raw = self._ocr_chart_top_band_text(chart)
        raw_norm = self._fold_ocr_ascii(raw)
        if not (("proxima" in raw_norm and "vela" in raw_norm) or ("proxima vela" in raw_norm)):
            return None
        parsed = self._normalize_puma_timer_text(raw)
        return self._sanitize_live_timer_text(parsed, max_minutes=15)

    def read_next_candle_timer_cv(self) -> dict[str, object]:
        """Detecta ordem aguardando a próxima vela (cripto/híbrida).

        Fontes:
        1) Texto fixo no gráfico: "Próxima vela em 00:00:47"
        2) Badge laranja na escala de preço com o mesmo countdown
        """
        try:
            import cv2
            import numpy as np
        except Exception:
            return {"timer": "", "pending": False, "detection_reason": "cv_unavailable", "method": "cv_next_candle"}

        chart_roi = self._chart_search_roi()
        if chart_roi is None:
            return {"timer": "", "pending": False, "detection_reason": "chart_roi_missing", "method": "cv_next_candle"}
        chart = self._grab_puma_roi_bgr(chart_roi)
        if chart is None or getattr(chart, "size", 0) == 0:
            return {"timer": "", "pending": False, "detection_reason": "chart_unavailable", "method": "cv_next_candle"}

        h, w = chart.shape[:2]

        # 1) Texto "Próxima vela em ..." no topo do gráfico.
        cleaned = self._read_proxima_vela_timer_from_chart(chart)
        if cleaned:
            return {
                "timer": cleaned,
                "pending": True,
                "detection_reason": "proxima_vela_text",
                "method": "cv_next_candle",
            }

        # 2) Badge laranja (ordem pendente) na direita do gráfico.
        x0 = int(w * 0.55)
        search = chart[:, x0:w]
        sh, sw = search.shape[:2]
        hsv = cv2.cvtColor(search, cv2.COLOR_BGR2HSV)
        orange = cv2.inRange(hsv, np.array([5, 80, 80]), np.array([28, 255, 255]))
        try:
            kernel = np.ones((3, 3), np.uint8)
            orange = cv2.morphologyEx(orange, cv2.MORPH_CLOSE, kernel, iterations=2)
            orange = cv2.dilate(orange, kernel, iterations=1)
        except Exception:
            pass
        contours, _ = cv2.findContours(orange, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[tuple[float, int, int, int, int]] = []
        for cnt in contours:
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bh < 12 or bh > 70:
                continue
            if bw < 50 or bw > 320:
                continue
            aspect = float(bw) / float(max(1, bh))
            if aspect < 1.8 or aspect > 12.0:
                continue
            area = float(bw * bh)
            if area < 900 or area > 22000:
                continue
            rightness = float(x + bw) / float(max(1, sw))
            score = rightness + min(area, 8000.0) / 8000.0
            candidates.append((score, x, y, bw, bh))
        candidates.sort(key=lambda t: t[0], reverse=True)

        last_y = int(getattr(self, "_last_pending_badge_y", -1) or -1)
        if last_y >= 0 and candidates:
            near = [c for c in candidates if abs(int(c[2]) - last_y) <= 50]
            far = [c for c in candidates if abs(int(c[2]) - last_y) > 50]
            candidates = near + far

        for _score, x, y, bw, bh in candidates[:4]:
            pad_x = max(2, int(bw * 0.05))
            pad_y = max(2, int(bh * 0.15))
            left = max(0, x - pad_x)
            top_y = max(0, y - pad_y)
            right = min(sw, x + bw + pad_x)
            bottom = min(sh, y + bh + pad_y)
            badge = search[top_y:bottom, left:right]
            if badge is None or getattr(badge, "size", 0) == 0:
                continue
            tw = badge.shape[1]
            timer_crop = badge[:, max(0, int(tw * 0.35)) : tw]
            parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(timer_crop, lean=True))
            if not parsed:
                parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(badge, lean=True))
            if parsed:
                self._last_pending_badge_y = int(y)
                return {
                    "timer": parsed,
                    "pending": True,
                    "detection_reason": "orange_pending_badge",
                    "method": "cv_next_candle",
                    "box": (int(x0 + left), int(top_y), int(right - left), int(bottom - top_y)),
                }

        return {"timer": "", "pending": False, "detection_reason": "not_found", "method": "cv_next_candle"}

    def read_live_entry_timer_cv(self, *, fast: bool = True) -> dict[str, object]:
        """Lê o tempo restante da operação ao vivo.

        Preferência:
        1) Timer fixo "Encerramento" (estável)
        2) Badge flutuante da linha de entrada (fallback)
        """
        try:
            import cv2
            import numpy as np
        except Exception:
            return {"timer": "", "detection_reason": "cv_unavailable", "method": "cv_entry_badge"}

        chart_roi = self._chart_search_roi()
        if chart_roi is None:
            return {"timer": "", "detection_reason": "chart_roi_missing", "method": "cv_entry_badge"}

        chart = self._grab_puma_roi_bgr(chart_roi)
        if chart is None or getattr(chart, "size", 0) == 0:
            return {"timer": "", "detection_reason": "chart_unavailable", "method": "cv_entry_badge"}

        h, w = chart.shape[:2]
        if h < 80 or w < 120:
            return {"timer": "", "detection_reason": "chart_too_small", "method": "cv_entry_badge"}

        # 1) Fonte principal: Encerramento (fixo, preciso, não depende do Y do preço).
        #    Exige a palavra "Encerramento" no OCR — sem isso, ignora (evita lixo do "Próxima vela").
        enc = self._read_encerramento_timer_from_chart(chart)
        if enc:
            return {
                "timer": enc,
                "detection_reason": "encerramento_top",
                "method": "cv_encerramento",
                "box": None,
                "candidates": 0,
            }

        # 1b) Cripto/híbrida: durante o trade o countdown continua em "Próxima vela em …".
        prox = self._read_proxima_vela_timer_from_chart(chart)
        if prox:
            return {
                "timer": prox,
                "detection_reason": "proxima_vela_live",
                "method": "cv_proxima_vela",
                "box": None,
                "candidates": 0,
            }

        # 2) Fallback: badge flutuante (caminho rápido com caixa em cache).
        last_box = getattr(self, "_last_entry_timer_box", None)
        if fast and isinstance(last_box, tuple) and len(last_box) == 4:
            try:
                bx, by, bw, bh = [int(v) for v in last_box]
                pad = 18
                left = max(0, bx - pad)
                top = max(0, by - pad)
                right = min(w, bx + bw + pad)
                bottom = min(h, by + bh + pad)
                cached = chart[top:bottom, left:right]
                tw = cached.shape[1]
                timer_crop = cached[:, max(0, int(tw * 0.45)) : tw]
                parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(timer_crop, lean=True))
                if not parsed:
                    parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(cached, lean=True))
                if parsed:
                    return {
                        "timer": parsed,
                        "detection_reason": "entry_badge_cached",
                        "method": "cv_entry_badge",
                        "box": last_box,
                        "candidates": 1,
                    }
            except Exception:
                pass

        x0 = int(w * 0.42)
        search = chart[:, x0:w]
        sh, sw = search.shape[:2]
        hsv = cv2.cvtColor(search, cv2.COLOR_BGR2HSV)

        green = cv2.inRange(hsv, np.array([35, 70, 70]), np.array([95, 255, 255]))
        red = cv2.bitwise_or(
            cv2.inRange(hsv, np.array([0, 70, 70]), np.array([14, 255, 255])),
            cv2.inRange(hsv, np.array([165, 70, 70]), np.array([180, 255, 255])),
        )
        mask = cv2.bitwise_or(green, red)
        try:
            kernel = np.ones((3, 3), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
            mask = cv2.dilate(mask, kernel, iterations=1)
        except Exception:
            pass

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[tuple[float, int, int, int, int]] = []
        for cnt in contours:
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bh < 14 or bh > 70:
                continue
            if bw < 70 or bw > 420:
                continue
            aspect = float(bw) / float(max(1, bh))
            if aspect < 2.2 or aspect > 14.0:
                continue
            area = float(bw * bh)
            if area < 1400 or area > 28000:
                continue
            rightness = float(x + bw) / float(max(1, sw))
            aspect_score = 1.0 - min(1.0, abs(aspect - 5.5) / 5.5)
            score = (rightness * 2.0) + aspect_score + (min(area, 12000.0) / 12000.0)
            candidates.append((score, x, y, bw, bh))

        candidates.sort(key=lambda t: t[0], reverse=True)
        last_y = int(getattr(self, "_last_entry_timer_y", -1) or -1)
        if last_y >= 0 and candidates:
            near = [c for c in candidates if abs(int(c[2]) - last_y) <= 48]
            far = [c for c in candidates if abs(int(c[2]) - last_y) > 48]
            candidates = near + far

        max_try = 2 if fast else 4
        for _score, x, y, bw, bh in candidates[:max_try]:
            pad_x = max(2, int(bw * 0.04))
            pad_y = max(2, int(bh * 0.12))
            left = max(0, x - pad_x)
            top = max(0, y - pad_y)
            right = min(sw, x + bw + pad_x)
            bottom = min(sh, y + bh + pad_y)
            badge = search[top:bottom, left:right]
            if badge is None or getattr(badge, "size", 0) == 0:
                continue
            tw = badge.shape[1]
            timer_crop = badge[:, max(0, int(tw * 0.48)) : tw]
            parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(timer_crop, lean=True))
            if not parsed:
                parsed = self._sanitize_live_timer_text(self._ocr_mmss_from_crop(badge, lean=True))
            if parsed:
                best_box = (int(x0 + left), int(top), int(right - left), int(bottom - top))
                self._last_entry_timer_y = int(y)
                self._last_entry_timer_box = best_box
                return {
                    "timer": parsed,
                    "detection_reason": "entry_badge",
                    "method": "cv_entry_badge",
                    "box": best_box,
                    "candidates": len(candidates),
                }

        return {
            "timer": "",
            "detection_reason": "timer_not_found",
            "method": "cv_entry_badge",
            "candidates": len(candidates),
        }


    def open_history_tab(self) -> bool:
        gui = getattr(self, "_cfg", None)
        gui = getattr(gui, "gui", None) if gui is not None else None
        pt = None
        if gui is not None:
            pt = getattr(gui, "puma_history_click", None)
        if pt is None:
            pt = getattr(getattr(self, "_gui", None), "trading_history_click", None)
        if pt is None:
            pt = getattr(getattr(self, "_gui", None), "puma_history_click", None)
        if pt is None:
            logger.warning("PUMA Histórico: puma_history_click não configurado.")
            return False
        win = self._iq_window_rect()
        click_pt = pt
        if win is not None:
            try:
                if 0 <= int(pt.x) <= int(win.width) and 0 <= int(pt.y) <= int(win.height):
                    click_pt = Point(x=int(win.left) + int(pt.x), y=int(win.top) + int(pt.y))
            except Exception:
                click_pt = pt
        try:
            self._activate_broker_window()
            time.sleep(0.06)
        except Exception:
            pass
        try:
            self._ensure_window_relative_geometry()
        except Exception:
            pass
        try:
            self._do_click(click_pt)
            settle_s = float(getattr(gui, "puma_history_open_settle_seconds", 0.30) or 0.30) if gui else 0.30
            settle_s = max(0.08, min(1.5, settle_s))
            time.sleep(settle_s)
            logger.info("PUMA: Aba Histórico aberta para leitura CV do resultado.")
            return True
        except Exception as e:
            logger.warning("PUMA Histórico: falha ao clicar: %s", e)
            return False

    def detect_history_result_cv_fast(self) -> dict[str, object]:
        """Leitura fluida do ROI do histórico (só CV verde/vermelho)."""
        gui = getattr(self, "_cfg", None)
        gui = getattr(gui, "gui", None) if gui is not None else None
        roi = getattr(gui, "puma_history_roi", None) if gui is not None else None
        if roi is None:
            roi = getattr(getattr(self, "_gui", None), "trading_history_roi", None)
        if roi is None:
            roi = getattr(getattr(self, "_gui", None), "puma_history_roi", None)
        if roi is None:
            return {"result": "", "detection_reason": "history_roi_missing", "method": "cv"}
        crop = self._grab_puma_roi_bgr(roi)
        if crop is None or getattr(crop, "size", 0) == 0:
            return {"result": "", "detection_reason": "history_roi_unavailable", "method": "cv"}
        cv_hit = self._detect_history_value_cv(
            crop,
            x_start=0.0,
            y_start=0.0,
            min_pixels=18,
            min_ratio=0.004,
            dominance_factor=1.15,
        )
        result = str(cv_hit.get("result") or "").strip().lower()
        out = dict(cv_hit)
        out["result"] = result if result in {"win", "loss"} else ""
        return out


class PumaLiveBiasOverlay:
    """Card topmost mostrando bias ao vivo e depois WIN/LOSS."""

    def __init__(self) -> None:
        self._root = None
        self._title_lbl = None
        self._bias_lbl = None
        self._timer_lbl = None
        self._meta_lbl = None
        self._bias = ""
        self._result = ""
        self._mode = ""  # pending | live | result
        self._timer_text = ""
        self._closed = False
        self._symbol = ""
        self._direction = ""

    def ensure(self, *, symbol: str = "", direction: str = "") -> None:
        if self._closed:
            return
        if symbol:
            self._symbol = str(symbol)
        if direction:
            self._direction = str(direction)
        try:
            import tkinter as tk
        except Exception:
            return
        if self._root is not None:
            try:
                self._root.lift()
            except Exception:
                pass
            return
        try:
            root = tk.Tk()
            root.overrideredirect(True)
            try:
                root.attributes("-topmost", True)
            except Exception:
                pass
            root.configure(bg="#101418")
            frame = tk.Frame(root, bg="#101418", padx=18, pady=12)
            frame.pack(fill="both", expand=True)
            self._title_lbl = tk.Label(
                frame,
                text="PUMA — Operação ao vivo",
                fg="#C8D0D8",
                bg="#101418",
                font=("Segoe UI", 10),
            )
            self._title_lbl.pack()
            self._bias_lbl = tk.Label(
                frame,
                text="Lendo ROI...",
                fg="#E8EEF4",
                bg="#101418",
                font=("Segoe UI", 22, "bold"),
            )
            self._bias_lbl.pack(pady=(4, 0))
            self._timer_lbl = tk.Label(
                frame,
                text="Tempo: --:--",
                fg="#F8FAFC",
                bg="#101418",
                font=("Segoe UI", 16, "bold"),
            )
            self._timer_lbl.pack(pady=(2, 2))
            self._meta_lbl = tk.Label(
                frame,
                text="",
                fg="#8A96A3",
                bg="#101418",
                font=("Segoe UI", 10),
            )
            self._meta_lbl.pack()
            self._root = root
            self._apply_texts()
            self._position_top_center()
            self.pump()
        except Exception:
            self._root = None

    def _position_top_center(self) -> None:
        if self._root is None:
            return
        try:
            self._root.update_idletasks()
            w = max(300, int(self._root.winfo_reqwidth()))
            h = max(110, int(self._root.winfo_reqheight()))
            sw = int(self._root.winfo_screenwidth())
            x = max(0, int((sw - w) / 2))
            y = 28
            self._root.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    def _apply_texts(self) -> None:
        result = str(self._result or "").strip().lower()
        bias = str(self._bias or "").strip().lower()
        mode = str(self._mode or "").strip().lower()
        timer_txt = str(self._timer_text or "").strip()
        if result == "win":
            title = "WIN"
            color = "#22C55E"
            title_text = "PUMA — Resultado"
            timer_display = f"Resultado: {result.upper()}"
        elif result == "loss":
            title = "LOSS"
            color = "#EF4444"
            title_text = "PUMA — Resultado"
            timer_display = f"Resultado: {result.upper()}"
        elif mode == "pending" or bias == "pending":
            title = "AGUARDANDO VELA"
            color = "#F59E0B"
            title_text = "PUMA — Próxima vela"
            timer_display = f"Trade iniciará em: {timer_txt}" if timer_txt else "Trade iniciará em: --:--"
        elif bias == "favor":
            title = "A FAVOR"
            color = "#22C55E"
            title_text = "PUMA — Operação ao vivo"
            timer_display = f"Tempo: {timer_txt}" if timer_txt else "Tempo: --:--"
        elif bias == "contra":
            title = "CONTRA"
            color = "#EF4444"
            title_text = "PUMA — Operação ao vivo"
            timer_display = f"Tempo: {timer_txt}" if timer_txt else "Tempo: --:--"
        else:
            title = "Lendo ROI..."
            color = "#E8EEF4"
            title_text = "PUMA — Operação ao vivo"
            timer_display = f"Tempo: {timer_txt}" if timer_txt else "Tempo: --:--"
        try:
            if self._title_lbl is not None:
                self._title_lbl.configure(text=title_text)
            if self._bias_lbl is not None:
                self._bias_lbl.configure(text=title, fg=color)
            if self._timer_lbl is not None:
                self._timer_lbl.configure(
                    text=timer_display,
                    fg=color
                    if (result in {"win", "loss"} or mode == "pending" or bias == "pending")
                    else ("#F8FAFC" if timer_txt else "#8A96A3"),
                )
            if self._meta_lbl is not None:
                meta_parts = []
                if self._symbol:
                    meta_parts.append(str(self._symbol).upper())
                if self._direction:
                    meta_parts.append(str(self._direction).upper())
                self._meta_lbl.configure(text="  ·  ".join(meta_parts))
        except Exception:
            pass

    def update(
        self,
        bias: str,
        *,
        symbol: str = "",
        direction: str = "",
        timer_text: str = "",
        result: str = "",
        mode: str = "",
    ) -> None:
        if self._closed:
            return
        if symbol:
            self._symbol = str(symbol)
        if direction:
            self._direction = str(direction)
        raw_mode = str(mode or "").strip().lower()
        if raw_mode in {"pending", "live", "result"}:
            self._mode = raw_mode
        raw_result = str(result or "").strip().lower()
        if raw_result in {"win", "loss"}:
            self._result = raw_result
            self._mode = "result"
        raw = str(bias or "").strip().lower()
        if raw in {"favor", "a_favor", "green"}:
            norm = "favor"
            if self._mode != "result":
                self._mode = "live"
        elif raw in {"contra", "red"}:
            norm = "contra"
            if self._mode != "result":
                self._mode = "live"
        elif raw == "pending":
            norm = "pending"
            self._mode = "pending"
        elif raw in {"win", "loss"}:
            self._result = raw
            self._mode = "result"
            norm = "favor" if raw == "win" else "contra"
        else:
            norm = ""
        timer_norm = str(timer_text or "").strip()
        bias_changed = norm != self._bias
        timer_changed = timer_norm != self._timer_text and bool(timer_norm or self._timer_text)
        result_changed = bool(raw_result) and raw_result != str(getattr(self, "_prev_result_applied", "") or "")
        if timer_norm:
            self._timer_text = timer_norm
        if norm:
            self._bias = norm
        self.ensure(symbol=self._symbol, direction=self._direction)
        if bias_changed or timer_changed or result_changed or self._root is not None:
            if raw_result in {"win", "loss"}:
                self._prev_result_applied = raw_result
            self._apply_texts()
            self._position_top_center()
        self.pump()

    def pump(self) -> None:
        if self._root is None or self._closed:
            return
        try:
            self._root.update_idletasks()
            self._root.update()
        except Exception:
            self.close()

    def close(self) -> None:
        self._closed = True
        root = self._root
        self._root = None
        self._title_lbl = None
        self._bias_lbl = None
        self._timer_lbl = None
        self._meta_lbl = None
        if root is None:
            return
        try:
            root.destroy()
        except Exception:
            pass
