from __future__ import annotations

import dataclasses
import datetime
import re
import time
from difflib import SequenceMatcher

from .config import GuiConfig, Point, Rect
from .gui_bot import IqOptionGuiBot, _click, logger
from .win_input import (
    activate_window,
    find_window_rect,
    move_mouse,
    send_backspace,
    send_ctrl_a,
    send_delete,
    send_escape,
    send_end,
    send_enter,
    send_home,
    type_text,
)


class QuotexGuiBot(IqOptionGuiBot):
    _KNOWN_PAIR_CODES = {
        "AED", "ARS", "AUD", "BDT", "BRL", "CAD", "CHF", "CLP", "CNY", "COP",
        "CZK", "DZD", "EGP", "ETH", "EUR", "GBP", "HKD", "HUF", "IDR", "ILS",
        "INR", "JPY", "KES", "KWD", "LKR", "MAD", "MXN", "MYR", "NGN", "NOK",
        "NZD", "OMR", "PEN", "PHP", "PKR", "PLN", "QAR", "RON", "RUB", "SAR",
        "SEK", "SGD", "THB", "TRY", "TWD", "UAH", "USD", "VND", "XAF", "XAU",
        "XAG", "XPT", "XPD", "ZAR",
    }

    def __init__(self, config, dry_run: bool = False, disable_alerts: bool = False):
        super().__init__(config=config, dry_run=dry_run, disable_alerts=disable_alerts)
        self._gui = self._build_quotex_gui(config.gui)
        self._window_rel_ready = False
        self._rel_window_size = None

    def _build_quotex_gui(self, gui: GuiConfig) -> GuiConfig:
        return dataclasses.replace(
            gui,
            roi=gui.quotex_chart_roi or gui.roi,
            invest_click=gui.quotex_invest_click,
            expiry_click=gui.quotex_expiry_click,
            call_click=gui.quotex_call_click,
            put_click=gui.quotex_put_click,
            options_plus_click=gui.quotex_assets_button_click,
            asset_search_click=gui.quotex_assets_button_click,
            asset_input_click=gui.quotex_asset_input_click,
            asset_first_result_click=None,
            trading_history_click=gui.quotex_history_click,
            trading_history_roi=gui.quotex_history_roi,
            timer_roi=gui.quotex_timer_roi,
            asset_first_result_roi=gui.quotex_asset_first_result_name_roi,
            asset_use_watchlist=False,
            asset_select_by_keyboard=False,
        )

    def _window_name(self) -> str:
        return str(getattr(self._cfg.gui, "quotex_window_title", "") or "Quotex").strip() or "Quotex"

    def _activate_broker_window(self) -> None:
        activate_window(self._window_name())

    def _iq_window_title(self) -> str:
        return self._window_name()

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

    def _grab_quotex_roi_bgr(self, roi: Rect | None):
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

    def _quotex_ocr_text(
        self,
        crop,
        whitelist: str,
        psm_list: tuple[int, ...] = (6, 7, 11),
        symbol_hint: str | None = None,
        prefer_pair: bool = False,
        profile: str = "generic",
    ) -> tuple[str, str]:
        try:
            import cv2
            import pytesseract
        except Exception:
            return "", ""

        try:
            pytesseract.pytesseract.tesseract_cmd = str(self._cfg.gui.tesseract_cmd)
        except Exception:
            pass

        def _normalize(txt: str) -> str:
            txt = str(txt or "").upper()
            txt = txt.replace("0TC", "OTC")
            txt = re.sub(r"\s+", " ", txt).strip()
            return txt

        def _contains_percent(txt: str) -> bool:
            return bool(re.search(r"\d{1,4}(?:[.,]\d+)?\s*%", str(txt or "")))

        best_raw = ""
        best_norm = ""
        best_score = -1
        safe_whitelist = str(whitelist or "").replace(" ", "")
        hint_fmt = self._format_symbol_for_typing(str(symbol_hint or ""))
        clean_hint = re.sub(r"[^A-Z0-9]", "", hint_fmt.upper())
        clean_hint_no_otc = clean_hint.replace("OTC", "")
        pair_a = clean_hint_no_otc[:3] if len(clean_hint_no_otc) >= 6 else ""
        pair_b = clean_hint_no_otc[3:6] if len(clean_hint_no_otc) >= 6 else ""

        variants_map: dict[str, object] = {}
        try:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            try:
                gray = cv2.copyMakeBorder(gray, 10, 10, 12, 12, cv2.BORDER_REPLICATE)
            except Exception:
                pass
            variants_map["gray"] = gray
            try:
                clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8)).apply(gray)
                variants_map["clahe"] = clahe
            except Exception:
                clahe = gray
            try:
                _, bright = cv2.threshold(clahe, 150, 255, cv2.THRESH_BINARY)
                variants_map["bright"] = bright
                variants_map["bright_inv"] = 255 - bright
            except Exception:
                pass
            try:
                _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                variants_map["otsu"] = otsu
                variants_map["otsu_inv"] = 255 - otsu
            except Exception:
                pass
            try:
                adapt = cv2.adaptiveThreshold(
                    clahe,
                    255,
                    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY,
                    31,
                    11,
                )
                variants_map["adapt"] = adapt
                variants_map["adapt_inv"] = 255 - adapt
            except Exception:
                pass
        except Exception:
            variants_map["raw"] = crop

        h_local = int(getattr(crop, "shape", [0, 0])[0] or 0)
        w_local = int(getattr(crop, "shape", [0, 0])[1] or 0)

        stage_definitions: list[tuple[list[str], tuple[float, ...], tuple[int, ...]]] = []
        profile_norm = str(profile or "generic").strip().lower()
        if profile_norm in {"percent", "payout"}:
            stage_definitions = [
                (["gray", "bright", "otsu"], (3.0,), (7, 13)),
                (["clahe", "bright_inv"], (4.5,), (7,)),
            ]
        elif profile_norm in {"pair", "name"}:
            fast_scales = (3.0, 4.5) if max(h_local, w_local) >= 60 else (4.0, 6.0)
            stage_definitions = [
                (["gray", "clahe", "bright"], fast_scales, (7, 8, 13)),
                (["otsu", "adapt", "bright_inv"], (6.0, 8.0), tuple(dict.fromkeys([*psm_list, 8, 13]))),
            ]
        elif profile_norm == "otc":
            stage_definitions = [
                (["gray", "bright", "otsu"], (4.0, 6.0), (7, 8, 13)),
                (["clahe", "adapt"], (8.0,), (7, 8, 13)),
            ]
        else:
            stage_definitions = [
                (["gray", "clahe", "bright"], (4.0, 6.0), tuple(dict.fromkeys([*psm_list, 8, 13]))),
                (["otsu", "adapt", "bright_inv", "otsu_inv", "adapt_inv"], (8.0,), tuple(dict.fromkeys([*psm_list, 8, 13]))),
            ]

        def _should_exit_early(norm: str, score: int) -> bool:
            clean_norm = re.sub(r"[^A-Z0-9]+", "", str(norm or "").upper())
            if profile_norm in {"percent", "payout"}:
                return _contains_percent(norm) and len(clean_norm) >= 2
            if profile_norm == "otc":
                return "OTC" in clean_norm
            if prefer_pair:
                if clean_hint and clean_norm == clean_hint:
                    return True
                if self._match_symbol_text(norm, symbol_hint):
                    return True
                if score >= 620 and len(clean_norm) >= 6:
                    return True
            return score >= 900

        for variant_names, scales, psms in stage_definitions:
            for variant_name in variant_names:
                img = variants_map.get(variant_name)
                if img is None:
                    continue
                for scale in scales:
                    try:
                        interp = cv2.INTER_CUBIC
                        if profile_norm in {"percent", "payout"} and scale <= 3.2:
                            interp = cv2.INTER_LINEAR
                        resized = cv2.resize(img, None, fx=scale, fy=scale, interpolation=interp)
                    except Exception:
                        continue
                    try:
                        resized = cv2.copyMakeBorder(resized, 16, 16, 18, 18, cv2.BORDER_CONSTANT, value=255)
                    except Exception:
                        pass
                    for psm in psms:
                        try:
                            extra_cfg = ""
                            if profile_norm in {"percent", "payout"}:
                                extra_cfg = (
                                    "-c classify_bln_numeric_mode=1 "
                                    "-c tessedit_do_invert=0 "
                                )
                            raw = pytesseract.image_to_string(
                                resized,
                                config=(
                                    f"--oem 1 --psm {int(psm)} "
                                    f"-c tessedit_char_whitelist={safe_whitelist} "
                                    f"{extra_cfg}"
                                    "-c preserve_interword_spaces=1"
                                ),
                            )
                        except Exception:
                            continue
                        norm = _normalize(raw)
                        if not norm:
                            continue
                        clean_norm = re.sub(r"[^A-Z0-9]+", "", norm.upper())
                        clean_norm_no_otc = clean_norm.replace("OTC", "")
                        score = len(clean_norm)
                        if prefer_pair:
                            pair_like = bool(re.search(r"[A-Z]{3}\s*/\s*[A-Z]{3}", norm)) or len(clean_norm_no_otc) == 6
                            score += 120 if pair_like else -80
                            if "/" in norm:
                                score += 40
                        if clean_hint:
                            if clean_norm == clean_hint:
                                score += 1000
                            elif clean_hint in clean_norm:
                                score += 700
                            elif clean_hint_no_otc and clean_hint_no_otc in clean_norm_no_otc:
                                score += 520
                            if pair_a and pair_b and (pair_a in norm and pair_b in norm):
                                score += 420
                            elif clean_hint_no_otc and clean_norm_no_otc:
                                ratio = SequenceMatcher(None, clean_hint_no_otc, clean_norm_no_otc).ratio()
                                score += int(ratio * 180.0)
                            if "OTC" in clean_hint and "OTC" in clean_norm:
                                score += 90
                            if "OTC" not in clean_hint and "OTC" in clean_norm:
                                score += 15
                        if score > best_score:
                            best_score = score
                            best_raw = re.sub(r"\s+", " ", str(raw or "").strip())
                            best_norm = norm
                            if _should_exit_early(best_norm, best_score):
                                return best_norm, best_raw
        return best_norm, best_raw

    def _format_symbol_for_typing(self, sym_raw: str) -> str:
        compact = re.sub(r"[^A-Z]", "", str(sym_raw or "").upper())
        if compact.endswith("OTC") and len(compact) >= 9:
            compact = compact[:-3]
            return f"{compact[:3]}/{compact[3:6]} (OTC)"
        if len(compact) == 6 and compact.isalpha():
            return f"{compact[:3]}/{compact[3:]}"
        return str(sym_raw or "").strip().upper()

    def _match_symbol_text(self, text: str, symbol_hint: str | None) -> bool:
        hint = self._format_symbol_for_typing(str(symbol_hint or ""))
        clean_hint = re.sub(r"[^A-Z0-9]", "", hint.upper())
        clean_text = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
        if not clean_hint or not clean_text:
            return False
        if clean_hint in clean_text:
            return True
        clean_hint_no_otc = clean_hint.replace("OTC", "")
        clean_text_no_otc = clean_text.replace("OTC", "")
        if bool(clean_hint_no_otc) and (clean_hint_no_otc in clean_text_no_otc):
            return True
        if len(clean_hint_no_otc) == 6 and len(clean_text_no_otc) >= 6:
            pair_a = clean_hint_no_otc[:3]
            pair_b = clean_hint_no_otc[3:6]
            if pair_a in str(text or "").upper() and pair_b in str(text or "").upper():
                return True
            common_letters = len(set(clean_hint_no_otc) & set(clean_text_no_otc))
            if common_letters >= 5:
                return True
            ratio = SequenceMatcher(None, clean_hint_no_otc, clean_text_no_otc[: max(6, len(clean_hint_no_otc))]).ratio()
            if ratio >= 0.84:
                return True
        return False

    def _extract_supported_pair(self, text: str, symbol_hint: str | None = None) -> str:
        raw = str(text or "").upper()
        if not raw:
            return ""
        normalized = raw.replace("0TC", "OTC")
        normalized = normalized.replace("\\", "/").replace("-", "/").replace("_", "/")
        normalized = re.sub(r"\s+", "", normalized)
        normalized = re.sub(r"[^A-Z/]", "", normalized)
        explicit = re.findall(r"([A-Z]{3})/([A-Z]{3})", normalized)
        for base, quote in explicit:
            if base in self._KNOWN_PAIR_CODES and quote in self._KNOWN_PAIR_CODES:
                return f"{base}/{quote}"

        compact = re.sub(r"[^A-Z]", "", raw)
        cleaned = str(self._clean_ocr_asset_name(compact) or "").upper()
        if len(cleaned) >= 6:
            for idx in range(0, max(1, len(cleaned) - 5)):
                base = cleaned[idx : idx + 3]
                quote = cleaned[idx + 3 : idx + 6]
                if base in self._KNOWN_PAIR_CODES and quote in self._KNOWN_PAIR_CODES:
                    return f"{base}/{quote}"

        hint_fmt = self._format_symbol_for_typing(str(symbol_hint or ""))
        hint_pair = re.sub(r"[^A-Z/]", "", hint_fmt.upper().split("(")[0]).strip()
        if re.fullmatch(r"[A-Z]{3}/[A-Z]{3}", hint_pair):
            base = hint_pair[:3]
            quote = hint_pair[4:7]
            if base in raw and quote in raw:
                return hint_pair
            compact_raw = re.sub(r"[^A-Z]", "", raw)
            if base in compact_raw and quote in compact_raw:
                return hint_pair
        return ""

    def _looks_like_listed_name_row(self, crop) -> bool:
        try:
            import cv2
            import numpy as np
        except Exception:
            return False
        try:
            if crop is None or getattr(crop, "size", 0) == 0:
                return False
            h_local, w_local = crop.shape[:2]
            if h_local < 18 or w_local < 60:
                return False
            gray_local = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            hsv_local = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            sat_mask = cv2.inRange(hsv_local, np.array([0, 35, 45]), np.array([180, 255, 255]))
            bright_mask = cv2.inRange(gray_local, 120, 255)
            edge_mask = cv2.Canny(gray_local, 35, 110)
            color_ratio = float((sat_mask > 0).sum()) / float(max(1, sat_mask.size))
            bright_ratio = float((bright_mask > 0).sum()) / float(max(1, bright_mask.size))
            edge_ratio = float((edge_mask > 0).sum()) / float(max(1, edge_mask.size))
            right_x = min(w_local - 1, max(0, int(w_local * 0.55)))
            right_bright_ratio = float((bright_mask[:, right_x:] > 0).sum()) / float(max(1, bright_mask[:, right_x:].size))
            n_labels, _, stats, _ = cv2.connectedComponentsWithStats(bright_mask, connectivity=8)
            bright_components = 0
            for idx in range(1, int(n_labels)):
                if int(stats[idx, cv2.CC_STAT_AREA]) >= 8:
                    bright_components += 1
            return (
                (color_ratio >= 0.010 and edge_ratio >= 0.010)
                or (edge_ratio >= 0.014 and bright_ratio >= 0.028 and right_bright_ratio >= 0.020 and bright_components >= 6)
            )
        except Exception:
            return False

    def _read_search_first_result_status(
        self,
        roi_override: Rect | None = None,
        save_debug_images: bool = False,
        symbol_hint: str | None = None,
    ) -> dict[str, object]:
        del save_debug_images
        roi = roi_override or getattr(self._cfg.gui, "quotex_asset_first_result_name_roi", None)
        crop = self._grab_quotex_roi_bgr(roi)
        if crop is None:
            return {
                "text": "",
                "raw_text": "",
                "closed": False,
                "empty": True,
                "listed": False,
                "has_otc": False,
                "ocr_has_otc": False,
                "variant": "",
                "reason": "roi_unavailable",
                "error": "roi_unavailable",
            }
        text, raw = self._quotex_ocr_text(
            crop,
            whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789()/ -",
            symbol_hint=symbol_hint,
            prefer_pair=True,
            profile="pair",
        )
        h_local, w_local = crop.shape[:2]
        focused_text = ""
        focused_raw = ""
        otc_text = ""
        otc_raw = ""
        try:
            if w_local >= 80:
                name_crop = crop[:, max(0, int(w_local * 0.10)) : max(int(w_local * 0.72), int(w_local * 0.10) + 1)]
                focused_text, focused_raw = self._quotex_ocr_text(
                    name_crop,
                    whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZ/() -",
                    psm_list=(7, 8, 13),
                    symbol_hint=symbol_hint,
                    prefer_pair=True,
                    profile="pair",
                )
                otc_crop = crop[:, max(0, int(w_local * 0.58)) :]
                otc_text, otc_raw = self._quotex_ocr_text(
                    otc_crop,
                    whitelist="OTC() ",
                    psm_list=(7, 8, 13),
                    profile="otc",
                )
        except Exception:
            pass
        preferred_text = text
        preferred_raw = raw
        if self._match_symbol_text(focused_text, symbol_hint):
            preferred_text = focused_text
            preferred_raw = focused_raw or raw
        extracted_pair = self._extract_supported_pair(preferred_text, symbol_hint)
        if not extracted_pair:
            extracted_pair = self._extract_supported_pair(text, symbol_hint)
        compact = re.sub(r"[^A-Z0-9]+", "", (extracted_pair or preferred_text).upper())
        listed_visual = self._looks_like_listed_name_row(crop)
        listed = listed_visual or (len(compact) >= 5)
        symbol_match = False
        if extracted_pair:
            symbol_match = self._match_symbol_text(extracted_pair, symbol_hint)
        if not symbol_match:
            symbol_match = self._match_symbol_text(preferred_text, symbol_hint) or self._match_symbol_text(text, symbol_hint)
        if symbol_hint and not symbol_match and not listed_visual and listed:
            listed = False
        if listed_visual and not extracted_pair and symbol_hint:
            hint_fmt = self._format_symbol_for_typing(str(symbol_hint or ""))
            fallback_pair = re.sub(r"[^A-Z/]", "", hint_fmt.upper().split("(")[0]).strip()
            if re.fullmatch(r"[A-Z]{3}/[A-Z]{3}", fallback_pair):
                extracted_pair = fallback_pair
        has_otc = "OTC" in preferred_text.upper() or "OTC" in text.upper() or "OTC" in otc_text.upper() or "OTC" in otc_raw.upper()
        final_text = extracted_pair or preferred_text
        if final_text and has_otc and "OTC" not in final_text.upper():
            final_text = f"{final_text} (OTC)"
        final_reason = "name_match" if symbol_match else ("listed_visual" if listed_visual and listed else ("listed" if listed else "not_listed"))
        if extracted_pair and listed_visual and final_reason != "name_match":
            final_reason = "listed_visual_pair"
        if not extracted_pair and listed_visual and symbol_hint:
            final_reason = "listed_visual_expected_fallback"
        return {
            "text": final_text,
            "raw_text": preferred_raw,
            "closed": False,
            "empty": not listed,
            "listed": listed,
            "has_otc": has_otc,
            "ocr_has_otc": has_otc,
            "variant": "quotex_name_roi",
            "reason": final_reason,
            "error": "",
        }

    def _read_first_result_payout(self) -> dict[str, object]:
        roi = getattr(self._cfg.gui, "quotex_asset_first_result_payout_roi", None)
        min_payout = float(getattr(self._cfg.gui, "quotex_min_payout_percent", 85.0) or 85.0)
        crop = self._grab_quotex_roi_bgr(roi)
        if crop is None:
            return {
                "ok": False,
                "payout": None,
                "text": "",
                "raw_text": "",
                "reason": "roi_unavailable",
                "min_payout": min_payout,
                "accepted": False,
            }

        def _normalize_percent_ocr(txt: str) -> str:
            s = str(txt or "").upper().strip()
            s = s.replace("O", "0").replace("Q", "0").replace("D", "0")
            s = s.replace("I", "1").replace("L", "1").replace("|", "1")
            s = s.replace("S", "5").replace("B", "8")
            s = re.sub(r"\s+", " ", s)
            return s

        def _extract_best_payout(*texts: str) -> tuple[float | None, str, int]:
            best_value: float | None = None
            best_reason = "percent_not_found"
            best_score = -1

            def _register_candidate(candidate_text: str, explicit_percent: bool, origin: str) -> None:
                nonlocal best_value, best_reason, best_score
                digits = re.sub(r"\D+", "", str(candidate_text or ""))
                raw_candidate = str(candidate_text or "").strip().replace(",", ".")
                possibilities: list[tuple[float, str]] = []

                try:
                    if raw_candidate:
                        possibilities.append((float(raw_candidate), origin))
                except Exception:
                    pass

                if len(digits) >= 3:
                    for trim_size in (1, 2):
                        trimmed = digits[:-trim_size]
                        if not trimmed:
                            continue
                        try:
                            possibilities.append((float(trimmed), f"{origin}_trimmed_{digits}"))
                        except Exception:
                            pass

                for parsed, parsed_reason in possibilities:
                    if not (0.0 <= float(parsed) <= 100.0):
                        continue
                    score = 0
                    if explicit_percent:
                        score += 120
                    if len(str(int(parsed))) == 2:
                        score += 12
                    if float(parsed) >= max(0.0, float(min_payout) - 8.0):
                        score += 25
                    if 70.0 <= float(parsed) <= 100.0:
                        score += 10
                    if float(parsed).is_integer():
                        score += 4
                    if score > best_score or (score == best_score and (best_value is None or float(parsed) > float(best_value))):
                        best_value = float(parsed)
                        best_reason = parsed_reason
                        best_score = score

            for idx, source in enumerate(texts, start=1):
                normalized = _normalize_percent_ocr(str(source or ""))
                if not normalized:
                    continue
                for candidate in re.findall(r"(\d{1,4}(?:[.,]\d+)?)\s*%", normalized):
                    _register_candidate(candidate, True, f"ocr_percent_src{idx}")
                for candidate in re.findall(r"\b(\d{1,4}(?:[.,]\d+)?)\b", normalized):
                    _register_candidate(candidate, False, f"ocr_digits_src{idx}")

            return best_value, best_reason, best_score

        text, raw = self._quotex_ocr_text(
            crop,
            whitelist="0123456789%., ",
            psm_list=(7, 13),
            profile="percent",
        )
        payout, reason, score = _extract_best_payout(text, raw)

        if payout is None or float(payout) < max(45.0, float(min_payout) - 10.0):
            try:
                h_local, w_local = crop.shape[:2]
                x0 = max(0, int(w_local * 0.02))
                x1 = min(w_local, int(w_local * 0.98))
                y0 = max(0, int(h_local * 0.08))
                y1 = min(h_local, int(h_local * 0.92))
                focused_crop = crop[y0:y1, x0:x1]
            except Exception:
                focused_crop = None
            if focused_crop is not None and getattr(focused_crop, "size", 0) > 0:
                text2, raw2 = self._quotex_ocr_text(
                    focused_crop,
                    whitelist="0123456789%., ",
                    psm_list=(7, 13),
                    profile="percent",
                )
                payout2, reason2, score2 = _extract_best_payout(text2, raw2)
                if payout2 is not None and (score2 > score or (score2 == score and (payout is None or float(payout2) > float(payout)))):
                    payout = payout2
                    reason = reason2
                    if str(text2 or "").strip():
                        text = text2
                    if str(raw2 or "").strip():
                        raw = raw2
        return {
            "ok": payout is not None,
            "payout": payout,
            "text": text,
            "raw_text": raw,
            "reason": reason,
            "min_payout": min_payout,
            "accepted": (payout is not None and float(payout) >= float(min_payout)),
        }

    def _click_first_result_center(self) -> None:
        roi = getattr(self._cfg.gui, "quotex_asset_first_result_name_roi", None)
        win = self._iq_window_rect()
        if roi is None or win is None:
            raise RuntimeError("config_quotex_incompleta: quotex_asset_first_result_name_roi")
        pt = Point(
            x=int(win.left) + int(roi.left) + int(max(1, int(roi.width)) / 2),
            y=int(win.top) + int(roi.top) + int(max(1, int(roi.height)) / 2),
        )
        self._do_click(pt)

    def _dismiss_asset_search_overlay(self) -> None:
        try:
            self._activate_broker_window()
            time.sleep(0.06)
        except Exception:
            pass
        try:
            send_escape()
            time.sleep(0.08)
        except Exception:
            pass
        try:
            win = self._iq_window_rect()
            target_pt = None
            chart_roi = getattr(self._gui, "roi", None)
            if win is not None and chart_roi is not None:
                target_pt = Point(
                    x=int(win.left) + int(chart_roi.left) + int(max(1, int(chart_roi.width)) / 2),
                    y=int(win.top) + int(chart_roi.top) + int(max(1, int(chart_roi.height)) / 2),
                )
            elif win is not None:
                target_pt = Point(
                    x=int(win.left) + int(max(1, int(win.width)) * 0.55),
                    y=int(win.top) + int(max(1, int(win.height)) * 0.52),
                )
            if target_pt is not None:
                self._do_click(target_pt)
                time.sleep(0.08)
        except Exception:
            pass

    def _open_asset(
        self,
        iq_symbol: str,
        *,
        debug: bool = False,
        step_delay_seconds: float | None = None,
        stage_delay_seconds: float | None = None,
    ) -> bool:
        del debug
        gui = self._gui
        sym_raw = str(iq_symbol or "").strip().upper().replace(" ", "")
        if len(sym_raw) < 3:
            raise ValueError(f"symbol invalido: {sym_raw!r}")

        self._activate_broker_window()
        time.sleep(0.12)
        self._ensure_window_relative_geometry()

        assets_click = self._resolve_relative_point(gui.asset_search_click, self._rel_asset_search_click)
        input_click = self._resolve_relative_point(gui.asset_input_click, self._rel_asset_input_click)
        if assets_click is None or input_click is None:
            raise RuntimeError("config_quotex_incompleta: quotex_assets_button_click/quotex_asset_input_click")

        stage_delay = 0.18
        try:
            if stage_delay_seconds is not None:
                stage_delay = max(0.10, float(stage_delay_seconds))
        except Exception:
            pass

        sym_to_type = self._format_symbol_for_typing(sym_raw)
        expect_otc = "OTC" in sym_raw.upper()
        min_payout = float(getattr(self._cfg.gui, "quotex_min_payout_percent", 85.0) or 85.0)
        self._last_open_asset_status = {
            "iq_symbol": str(iq_symbol),
            "symbol_typed": str(sym_to_type),
            "ok": False,
            "result": "init",
            "reason": "",
            "ocr_text": "",
            "ocr_raw_text": "",
            "ocr_listed": False,
            "ocr_empty": False,
            "ocr_has_otc": False,
            "payout": None,
            "payout_min": float(min_payout),
        }

        logger.info("QUOTEX: Abrindo lista de ativos")
        self._do_click(assets_click)
        time.sleep(max(0.18, stage_delay))
        self._do_click(input_click)
        time.sleep(0.08)
        self._do_click(input_click)
        time.sleep(0.08)

        try:
            send_ctrl_a()
            time.sleep(0.03)
        except Exception:
            pass
        for _ in range(18):
            send_backspace()
            time.sleep(0.01)
        for _ in range(6):
            send_delete()
            time.sleep(0.01)
        logger.info("QUOTEX: Digitando ativo %s", sym_to_type)
        if step_delay_seconds:
            try:
                time.sleep(max(0.0, float(step_delay_seconds)))
            except Exception:
                pass
        type_text(sym_to_type)
        time.sleep(max(0.90, stage_delay * 4.0))

        status = self._read_search_first_result_status(symbol_hint=sym_to_type)
        result_text = str(status.get("text") or "").strip()
        result_raw_text = str(status.get("raw_text") or "").strip()
        self._set_last_open_asset_status(
            symbol_typed=str(sym_to_type),
            ocr_text=result_text,
            ocr_raw_text=result_raw_text,
            ocr_listed=bool(status.get("listed")),
            ocr_empty=bool(status.get("empty")),
            ocr_has_otc=bool(status.get("has_otc")),
            reason=str(status.get("reason") or "").strip().lower(),
        )
        if not bool(status.get("listed")) or bool(status.get("empty")):
            self._set_last_open_asset_status(ok=False, result="not_listed")
            logger.warning(
                "QUOTEX: Ativo %s nao foi listado na busca. Cancelando (texto=%s raw=%s reason=%s).",
                sym_to_type,
                result_text or "-",
                result_raw_text or "-",
                str(status.get("reason") or "-"),
            )
            self._dismiss_asset_search_overlay()
            return False
        if bool(status.get("has_otc")) != expect_otc:
            self._set_last_open_asset_status(ok=False, result="blocked_otc", reason="otc_mismatch")
            logger.warning(
                "QUOTEX: Resultado incompatível com OTC para %s. OCR='%s' raw='%s' otc=%s esperado=%s.",
                sym_to_type,
                result_text or "-",
                result_raw_text or "-",
                "SIM" if bool(status.get("has_otc")) else "NAO",
                "SIM" if expect_otc else "NAO",
            )
            self._dismiss_asset_search_overlay()
            return False

        payout_info = self._read_first_result_payout()
        payout = payout_info.get("payout")
        payout_accepted = bool(payout_info.get("accepted"))
        self._set_last_open_asset_status(
            payout=payout,
            payout_min=float(min_payout),
            payout_reason=str(payout_info.get("reason") or "").strip().lower(),
        )
        logger.info(
            "QUOTEX: Primeiro resultado OCR='%s' raw='%s' payout=%s minimo=%.2f valido=%s",
            result_text or "-",
            result_raw_text or "-",
            "-" if payout is None else f"{float(payout):.2f}%",
            float(min_payout),
            "SIM" if payout_accepted else "NAO",
        )
        if payout is None:
            self._set_last_open_asset_status(ok=False, result="payout_unreadable", reason=str(payout_info.get("reason") or "").strip().lower())
            logger.warning("QUOTEX: Nao foi possivel ler o payout do primeiro resultado. Cancelando por seguranca.")
            self._dismiss_asset_search_overlay()
            return False
        if float(payout) < float(min_payout):
            self._set_last_open_asset_status(ok=False, result="payout_below_min", reason="payout_below_min")
            logger.warning(
                "QUOTEX: Payout %.2f%% abaixo do minimo %.2f%%. Cancelando trade.",
                float(payout),
                float(min_payout),
            )
            self._dismiss_asset_search_overlay()
            return False

        logger.info("QUOTEX: Selecionando ativo %s", sym_to_type)
        self._click_first_result_center()
        time.sleep(0.10)
        self._set_last_open_asset_status(ok=True, result="opened", reason="selected")
        return True

    def _prepare_trade_value_only(self, stake_override: float | None = None) -> float:
        gui = self._gui
        stake_value = float(gui.stake_value)
        try:
            from .config import load_config

            current_cfg = load_config()
            strat_state = current_cfg.strategy_state
            if strat_state.enabled:
                stake_value = float(strat_state.current_stake)
                logger.info("QUOTEX: Estrategia ativa; valor atualizado para %.2f", stake_value)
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
        if invest_click is None:
            logger.warning("QUOTEX: Campo de valor nao configurado (quotex_invest_click)")
            return float(stake_value)

        stake_value_typed = max(1, int(float(stake_value)))
        stake_text = str(stake_value_typed)
        logger.info(
            "QUOTEX: Definindo valor %.2f -> digitando inteiro %s",
            stake_value,
            stake_text,
        )
        self._do_click(invest_click)
        time.sleep(0.08)
        self._do_click(invest_click)
        time.sleep(0.08)
        try:
            send_ctrl_a()
            time.sleep(0.03)
        except Exception:
            pass
        send_end()
        time.sleep(0.02)
        for _ in range(16):
            send_backspace()
            time.sleep(0.01)
        for _ in range(8):
            send_delete()
            time.sleep(0.01)
        type_text(stake_text)
        time.sleep(0.05)
        try:
            send_enter()
        except Exception:
            pass
        time.sleep(0.08)
        return float(stake_value_typed)

    def _format_expiry_input_text(self, seconds: int) -> str:
        safe_seconds = max(60, int(seconds or 0))
        hh = safe_seconds // 3600
        mm = (safe_seconds % 3600) // 60
        ss = safe_seconds % 60
        return f"{hh:02d}:{mm:02d}:{ss:02d}"

    def _format_expiry_input_keys(self, seconds: int) -> str:
        safe_seconds = max(60, int(seconds or 0))
        total_minutes = max(1, int(round(float(safe_seconds) / 60.0)))
        return f"{int(total_minutes):04d}"

    def _apply_trade_expiry(self) -> None:
        gui = self._gui
        self._activate_broker_window()
        time.sleep(0.05)
        self._ensure_window_relative_geometry()

        expiry_click = self._resolve_relative_point(gui.expiry_click, self._rel_expiry_click)
        if expiry_click is None:
            raise RuntimeError("config_quotex_incompleta: quotex_expiry_click")

        expiry_text = self._format_expiry_input_text(int(gui.expiry_seconds))
        expiry_keys = self._format_expiry_input_keys(int(gui.expiry_seconds))
        logger.info("QUOTEX: Definindo tempo %s (teclas=%s)", expiry_text, expiry_keys)
        self._do_click(expiry_click)
        time.sleep(0.08)
        self._do_click(expiry_click)
        time.sleep(0.08)
        try:
            send_home()
            time.sleep(0.03)
        except Exception:
            pass
        for _ in range(12):
            send_delete()
            time.sleep(0.01)
        type_text(expiry_keys)
        time.sleep(0.05)
        try:
            send_enter()
        except Exception:
            pass
        time.sleep(0.08)

    def _prepare_trade_current_asset_only(self, stake_override: float | None = None) -> float:
        stake_value = float(self._prepare_trade_value_only(stake_override=stake_override))
        self._apply_trade_expiry()
        return float(stake_value)

    def _prepare_trade(self, stake_override: float | None = None) -> float:
        return float(self._prepare_trade_current_asset_only(stake_override=stake_override))

    def _find_expiry_finish_time(self, gui: GuiConfig) -> str | None:
        del gui
        try:
            finish_dt = datetime.datetime.now() + datetime.timedelta(seconds=int(self._gui.expiry_seconds))
            return finish_dt.strftime("%H:%M")
        except Exception:
            return None

    def _detect_last_trade_from_history_roi(
        self,
        gui: GuiConfig,
        debug_tag: str | None = None,
    ) -> dict | None:
        del debug_tag
        history_click = self._resolve_relative_point(gui.trading_history_click, self._rel_trading_history_click)
        roi = getattr(self._cfg.gui, "quotex_history_roi", None) or gui.trading_history_roi
        if history_click is None or roi is None:
            return None

        self._activate_broker_window()
        time.sleep(0.10)
        self._do_click(history_click)
        time.sleep(0.90)
        crop = self._grab_quotex_roi_bgr(roi)
        try:
            self._do_click(history_click)
        except Exception:
            pass
        if crop is None:
            return None

        try:
            import cv2
            import numpy as np
        except Exception:
            return None

        return self._analyze_history_value_crop(crop)

    def _analyze_history_value_crop(self, crop) -> dict | None:
        try:
            import cv2
            import numpy as np
        except Exception:
            return None

        read_mode = self._history_result_read_mode(self._cfg.gui)
        cv_hit = self._detect_history_value_cv(crop, x_start=0.45, y_start=0.10)
        cv_result = str(cv_hit.get("result") or "").strip().lower()
        if read_mode == "cv_only" or (read_mode == "cv_first" and cv_result in {"win", "loss"}):
            out = {
                "result": cv_result,
                "text": "",
                "raw_text": "",
                "green_ratio": float(cv_hit.get("green_ratio") or 0.0),
                "red_ratio": float(cv_hit.get("red_ratio") or 0.0),
                "zero_like": False,
                "detection_reason": str(cv_hit.get("detection_reason") or ""),
                "method": "cv",
            }
            if cv_result in {"win", "loss"}:
                logger.info(
                    "QUOTEX histórico CV: result=%s reason=%s green_ratio=%.4f red_ratio=%.4f mode=%s",
                    cv_result.upper(),
                    str(cv_hit.get("detection_reason") or "-"),
                    float(cv_hit.get("green_ratio") or 0.0),
                    float(cv_hit.get("red_ratio") or 0.0),
                    read_mode,
                )
                return out
            if read_mode == "cv_only":
                return out

        text, raw = self._quotex_ocr_text(
            crop,
            whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789$R.+-:/() ",
            profile="generic",
        )
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        green_mask = cv2.inRange(hsv, np.array([35, 60, 60]), np.array([95, 255, 255]))
        red_mask_1 = cv2.inRange(hsv, np.array([0, 60, 60]), np.array([12, 255, 255]))
        red_mask_2 = cv2.inRange(hsv, np.array([168, 60, 60]), np.array([180, 255, 255]))
        red_mask = cv2.bitwise_or(red_mask_1, red_mask_2)
        green_ratio = float(np.count_nonzero(green_mask)) / float(max(1, green_mask.size))
        red_ratio = float(np.count_nonzero(red_mask)) / float(max(1, red_mask.size))

        result = ""
        detection_reason = ""
        text_upper = str(text or "").upper()
        raw_upper = str(raw or "").upper()
        merged_text = f"{text_upper} {raw_upper}".strip()
        compact_ocr = re.sub(r"[^A-Z0-9+\-.,]", "", merged_text)
        zero_like = bool(
            re.search(r"(^|[^0-9])0+[.,]0{1,2}([^0-9]|$)", merged_text)
            or re.search(r"(^|[^0-9])0+[.,]?0*([^0-9]|$)", compact_ocr)
        )

        if re.search(r"\+\s*\d", merged_text) or "WIN" in merged_text:
            result = "win"
            detection_reason = "plus_text"
        elif re.search(r"-\s*\d", merged_text) or "LOSS" in merged_text or "LOSE" in merged_text:
            result = "loss"
            detection_reason = "minus_or_loss_text"
        elif zero_like and red_ratio >= max(0.004, green_ratio * 1.10):
            result = "loss"
            detection_reason = "zero_red"
        elif zero_like and green_ratio >= max(0.004, red_ratio * 1.10):
            result = "win"
            detection_reason = "zero_green"
        elif green_ratio >= max(0.008, red_ratio * 1.25):
            result = "win"
            detection_reason = "green_dominant"
        elif red_ratio >= max(0.008, green_ratio * 1.25):
            result = "loss"
            detection_reason = "red_dominant"

        return {
            "result": result,
            "text": text,
            "raw_text": raw,
            "green_ratio": green_ratio,
            "red_ratio": red_ratio,
            "zero_like": zero_like,
            "detection_reason": detection_reason,
            "method": "ocr",
        }

    def _detect_visual_result(self, gui: GuiConfig) -> str | None:
        hist = self._detect_last_trade_from_history_roi(gui, debug_tag=None)
        if not isinstance(hist, dict):
            return None
        result = str(hist.get("result") or "").strip().lower()
        return result if result in {"win", "loss"} else None
