from __future__ import annotations

from dataclasses import dataclass

from .config import Rect


@dataclass(frozen=True)
class ScreenFrame:
    bgr: object


class ScreenCapturer:
    def __init__(self, roi: Rect | None):
        self._roi = roi
        try:
            import mss  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Dependência ausente: instale 'mss' para captura de tela") from e
        self._mss = mss.mss()

    def grab_bgr(self):
        bgr, _, _ = self.grab_bgr_with_origin()
        return bgr

    def grab_bgr_with_origin(self, roi: Rect | None = None):
        try:
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Dependência ausente: instale 'numpy'") from e

        if roi is None:
            roi = self._roi

        if roi is None:
            monitor = self._mss.monitors[0]
        else:
            monitor = {
                "left": roi.left,
                "top": roi.top,
                "width": roi.width,
                "height": roi.height,
            }
        left = int(monitor["left"])
        top = int(monitor["top"])
        raw = self._mss.grab(monitor)
        img = np.array(raw)
        return img[:, :, :3], left, top
