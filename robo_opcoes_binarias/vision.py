from __future__ import annotations

from dataclasses import dataclass

from .config import GuiConfig


@dataclass(frozen=True)
class VisionResult:
    support_y: int | None
    resistance_y: int | None
    price_y: int | None


def analyze_frame(frame_bgr, cfg: GuiConfig) -> VisionResult:
    try:
        import cv2  # type: ignore[import-not-found]
        import numpy as np  # type: ignore[import-not-found]
    except Exception as e:
        raise RuntimeError("Dependências ausentes: instale 'opencv-python' e 'numpy'") from e

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

    ignore_mask = None
    if cfg.ignore_blue:
        ignore_mask = cv2.inRange(hsv, np.array(cfg.blue_hsv_lower), np.array(cfg.blue_hsv_upper))

    support_mask = cv2.inRange(hsv, np.array(cfg.support_hsv_lower), np.array(cfg.support_hsv_upper))

    r1 = cv2.inRange(hsv, np.array(cfg.resistance_hsv_lower), np.array(cfg.resistance_hsv_upper))
    r2 = cv2.inRange(hsv, np.array(cfg.resistance2_hsv_lower), np.array(cfg.resistance2_hsv_upper))
    resistance_mask = cv2.bitwise_or(r1, r2)

    price_mask = cv2.inRange(hsv, np.array(cfg.price_hsv_lower), np.array(cfg.price_hsv_upper))

    if ignore_mask is not None:
        keep = cv2.bitwise_not(ignore_mask)
        support_mask = cv2.bitwise_and(support_mask, keep)
        resistance_mask = cv2.bitwise_and(resistance_mask, keep)
        price_mask = cv2.bitwise_and(price_mask, keep)

    support_mask = _prep_line_mask(support_mask, ignore_right_ratio=cfg.ignore_right_ratio)
    resistance_mask = _prep_line_mask(resistance_mask, ignore_right_ratio=cfg.ignore_right_ratio)
    price_mask = _prep_price_mask(price_mask, ignore_right_ratio=cfg.ignore_right_ratio)

    price_y = None
    if not cfg.price_force_from_resistance_mask:
        price_y, _ = _best_horizontal_line_y(price_mask, cfg.min_row_coverage)

    support_y = None
    resistance_y = None
    resistance_strength = 0
    if price_y is not None:
        support_y = _select_support_y(support_mask, cfg.min_row_coverage, price_y)
        resistance_y, resistance_strength = _select_resistance_y(
            resistance_mask, cfg.min_row_coverage, price_y
        )
    else:
        support_y, _ = _best_horizontal_line_y(support_mask, cfg.min_row_coverage)
        resistance_y, resistance_strength = _best_horizontal_line_y(resistance_mask, cfg.min_row_coverage)

    if price_y is None and cfg.price_from_resistance_mask and resistance_y is not None:
        price_y = _secondary_horizontal_line_y(
            resistance_mask,
            min_row_coverage=cfg.min_row_coverage,
            primary_y=resistance_y,
            primary_strength=resistance_strength,
            exclude_band_px=cfg.exclude_line_band_px,
            max_ratio=cfg.price_secondary_max_ratio,
        )
        if price_y is not None:
            support_y = _select_support_y(support_mask, cfg.min_row_coverage, price_y)
            resistance_y, _ = _select_resistance_y(resistance_mask, cfg.min_row_coverage, price_y)

    return VisionResult(support_y=support_y, resistance_y=resistance_y, price_y=price_y)


def _zero_right(mask, ignore_right_ratio: float) -> object:
    try:
        import cv2  # type: ignore[import-not-found]
    except Exception:
        return mask

    if mask is None:
        return mask

    height, width = mask.shape[:2]
    if width <= 0 or height <= 0:
        return mask

    if ignore_right_ratio and ignore_right_ratio > 0:
        cut = int(width * (1.0 - float(ignore_right_ratio)))
        cut = max(0, min(width, cut))
        if cut < width:
            mask[:, cut:] = 0
    return mask


def _prep_line_mask(mask, ignore_right_ratio: float) -> object:
    try:
        import cv2  # type: ignore[import-not-found]
    except Exception:
        return mask

    if mask is None:
        return mask

    height, width = mask.shape[:2]
    if width <= 0 or height <= 0:
        return mask

    mask = _zero_right(mask, ignore_right_ratio=ignore_right_ratio)

    k_close = max(9, width // 120)
    k_open = max(35, width // 35)
    kernel_close = cv2.getStructuringElement(cv2.MORPH_RECT, (int(k_close), 1))
    kernel_open = cv2.getStructuringElement(cv2.MORPH_RECT, (int(k_open), 1))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel_close, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel_open, iterations=1)
    return mask


def _prep_price_mask(mask, ignore_right_ratio: float) -> object:
    try:
        import cv2  # type: ignore[import-not-found]
    except Exception:
        return mask

    if mask is None:
        return mask

    height, width = mask.shape[:2]
    if width <= 0 or height <= 0:
        return mask

    mask = _zero_right(mask, ignore_right_ratio=ignore_right_ratio)

    k = max(9, width // 40)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    return mask


def _best_horizontal_line_y(mask, min_row_coverage: float) -> tuple[int | None, int]:
    try:
        import numpy as np  # type: ignore[import-not-found]
    except Exception:
        return None, 0

    if mask is None:
        return None, 0

    height, width = mask.shape[:2]
    if height <= 0 or width <= 0:
        return None, 0

    row_counts = (mask > 0).sum(axis=1).astype(np.int64)
    best_idx = int(row_counts.argmax())
    best = int(row_counts[best_idx])

    if best < int(width * max(0.0, min_row_coverage)):
        return None, best
    return best_idx, best


def _line_candidates(mask, min_row_coverage: float) -> list[tuple[int, int]]:
    try:
        import numpy as np  # type: ignore[import-not-found]
    except Exception:
        return []

    height, width = mask.shape[:2]
    if height <= 0 or width <= 0:
        return []

    row_counts = (mask > 0).sum(axis=1).astype(np.int64)
    threshold = int(width * max(0.0, min_row_coverage))
    ok = row_counts >= threshold

    candidates: list[tuple[int, int]] = []
    i = 0
    while i < height:
        if not bool(ok[i]):
            i += 1
            continue
        start = i
        while i < height and bool(ok[i]):
            i += 1
        end = i
        seg = row_counts[start:end]
        if seg.size > 0:
            off = int(seg.argmax())
            y = start + off
            candidates.append((int(y), int(row_counts[y])))
    return candidates


def _select_support_y(mask, min_row_coverage: float, price_y: int) -> int | None:
    candidates = _line_candidates(mask, min_row_coverage)
    below = [c for c in candidates if c[0] >= price_y]
    if not below:
        return None
    below.sort(key=lambda x: (-x[1], x[0] - price_y))
    return int(below[0][0])


def _select_resistance_y(mask, min_row_coverage: float, price_y: int) -> tuple[int | None, int]:
    candidates = _line_candidates(mask, min_row_coverage)
    above = [c for c in candidates if c[0] <= price_y]
    if not above:
        return None, 0
    above.sort(key=lambda x: (-x[1], price_y - x[0]))
    y, strength = above[0]
    return int(y), int(strength)


def _secondary_horizontal_line_y(
    mask,
    min_row_coverage: float,
    primary_y: int,
    primary_strength: int,
    exclude_band_px: int,
    max_ratio: float,
) -> int | None:
    try:
        import numpy as np  # type: ignore[import-not-found]
    except Exception:
        return None

    height, width = mask.shape[:2]
    if height <= 0 or width <= 0:
        return None

    row_counts = (mask > 0).sum(axis=1).astype(np.int64)
    min_count = int(width * max(0.0, min_row_coverage))
    max_count = int(primary_strength * float(max_ratio))
    if max_count < min_count:
        max_count = min_count

    candidates = np.where((row_counts >= min_count) & (row_counts <= max_count))[0]
    if candidates.size == 0:
        return None

    band = max(0, int(exclude_band_px))
    filtered: list[int] = []
    for idx in candidates.tolist():
        if abs(int(idx) - int(primary_y)) <= band:
            continue
        filtered.append(int(idx))

    if not filtered:
        return None

    filtered.sort(key=lambda i: int(row_counts[i]), reverse=True)
    return int(filtered[0])
