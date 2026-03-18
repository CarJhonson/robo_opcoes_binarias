from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .config import GuiMultiAssetConfig, Point, Rect
from .win_input import get_cursor_pos


user32 = ctypes.WinDLL("user32", use_last_error=True)

VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_BACK = 0x08


def _is_down(vk: int) -> bool:
    try:
        return bool(user32.GetAsyncKeyState(int(vk)) & 0x8000)
    except Exception:
        return False


def _edge_pressed(vk: int, prev_down: bool) -> tuple[bool, bool]:
    down = _is_down(int(vk))
    return (down and (not prev_down)), down


def _clear_line() -> None:
    sys.stdout.write("\r" + (" " * 120) + "\r")
    sys.stdout.flush()


def _print_live(step: str, x: int, y: int) -> None:
    msg = f"{step} | mouse x={x} y={y} | Ctrl/Enter=salvar | Back=voltar | Esc=sair"
    sys.stdout.write("\r" + msg[:120].ljust(120))
    sys.stdout.flush()


@dataclass
class _AssetDraft:
    name: str
    roi_tl: Point | None = None
    roi_br: Point | None = None
    invest: Point | None = None
    expiry: Point | None = None
    expiry_option: Point | None = None
    call: Point | None = None
    put: Point | None = None

    def to_config(self) -> GuiMultiAssetConfig | None:
        if (
            self.roi_tl is None
            or self.roi_br is None
            or self.invest is None
            or self.expiry is None
            or self.expiry_option is None
            or self.call is None
            or self.put is None
        ):
            return None
        tl = self.roi_tl
        br = self.roi_br
        left = min(int(tl.x), int(br.x))
        top = min(int(tl.y), int(br.y))
        right = max(int(tl.x), int(br.x))
        bottom = max(int(tl.y), int(br.y))
        w = int(right - left)
        h = int(bottom - top)
        if w <= 0 or h <= 0:
            return None
        return GuiMultiAssetConfig(
            name=str(self.name or "").strip(),
            roi=Rect(left=int(left), top=int(top), width=int(w), height=int(h)),
            invest_click=self.invest,
            expiry_click=self.expiry,
            expiry_option_click=self.expiry_option,
            call_click=self.call,
            put_click=self.put,
        )


def _toml_point(p: Point) -> str:
    return f"[{int(p.x)}, {int(p.y)}]"


def _toml_rect(r: Rect) -> str:
    return f"[{int(r.left)}, {int(r.top)}, {int(r.width)}, {int(r.height)}]"


def _escape_toml_string(s: str) -> str:
    v = str(s or "")
    v = v.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{v}"'


def render_multi_assets_toml(assets: list[GuiMultiAssetConfig]) -> str:
    lines: list[str] = []
    lines.append("multi_assets = [")
    for a in assets:
        parts: list[str] = []
        if str(a.name or "").strip():
            parts.append(f"name={_escape_toml_string(a.name)}")
        parts.append(f"roi={_toml_rect(a.roi)}")
        parts.append(f"invest_click={_toml_point(a.invest_click)}")
        parts.append(f"expiry_click={_toml_point(a.expiry_click)}")
        parts.append(f"expiry_option_click={_toml_point(a.expiry_option_click)}")
        parts.append(f"call_click={_toml_point(a.call_click)}")
        parts.append(f"put_click={_toml_point(a.put_click)}")
        inner = ", ".join(parts)
        lines.append(f"  {{ {inner} }},")
    lines.append("]")
    return "\n".join(lines) + "\n"


def run_multi_assets_wizard(
    out_path: str | Path = "multi_assets.generated.toml",
    max_assets: int = 16,
) -> Path:
    outp = Path(out_path)
    assets: list[GuiMultiAssetConfig] = []

    try:
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
    except Exception:
        pass

    asset_idx = 0
    while asset_idx < int(max_assets):
        draft = _AssetDraft(name=f"TELA{asset_idx}")

        steps: list[tuple[str, str]] = [
            ("ROI canto superior esquerdo", "roi_tl"),
            ("ROI canto inferior direito", "roi_br"),
            ("Clique Invest", "invest"),
            ("Clique Expiration", "expiry"),
            ("Clique opção 5min", "expiry_option"),
            ("Clique COMPRA (Higher)", "call"),
            ("Clique VENDA (Lower)", "put"),
        ]
        step_i = 0
        prev_ctrl = False
        prev_enter = False
        prev_esc = False
        prev_back = False

        _clear_line()
        sys.stdout.write(
            f"Iniciando coleta da TELA {asset_idx}. Posicione o mouse e pressione Ctrl/Enter.\n"
        )
        sys.stdout.flush()

        while step_i < len(steps):
            label, attr = steps[step_i]
            x, y = get_cursor_pos()
            _print_live(f"[TELA {asset_idx}] {label}", int(x), int(y))

            esc_pressed, prev_esc = _edge_pressed(VK_ESCAPE, prev_esc)
            back_pressed, prev_back = _edge_pressed(VK_BACK, prev_back)
            ctrl_pressed, prev_ctrl = _edge_pressed(VK_CONTROL, prev_ctrl)
            enter_pressed, prev_enter = _edge_pressed(VK_RETURN, prev_enter)

            if esc_pressed:
                _clear_line()
                sys.stdout.write("\nCancelado.\n")
                sys.stdout.flush()
                if assets:
                    outp.write_text(render_multi_assets_toml(assets), encoding="utf-8")
                raise SystemExit(1)

            if back_pressed:
                if step_i > 0:
                    step_i -= 1
                    continue

            if ctrl_pressed or enter_pressed:
                setattr(draft, attr, Point(x=int(x), y=int(y)))
                step_i += 1
                continue

            time.sleep(0.05)

        _clear_line()
        cfg = draft.to_config()
        if cfg is None:
            sys.stdout.write("\nFalha: ROI inválido ou faltando algum ponto.\n")
            sys.stdout.flush()
            raise SystemExit(2)
        assets.append(cfg)

        sys.stdout.write(
            f"\nTELA {asset_idx} salva. Enter para adicionar próxima, Back para finalizar, Esc para sair.\n"
        )
        sys.stdout.flush()

        prev_enter = False
        prev_esc = False
        prev_back = False
        while True:
            esc_pressed, prev_esc = _edge_pressed(VK_ESCAPE, prev_esc)
            back_pressed, prev_back = _edge_pressed(VK_BACK, prev_back)
            enter_pressed, prev_enter = _edge_pressed(VK_RETURN, prev_enter)
            if esc_pressed:
                outp.write_text(render_multi_assets_toml(assets), encoding="utf-8")
                raise SystemExit(1)
            if back_pressed:
                outp.write_text(render_multi_assets_toml(assets), encoding="utf-8")
                sys.stdout.write(f"Gerado: {str(outp)}\n")
                sys.stdout.flush()
                return outp
            if enter_pressed:
                asset_idx += 1
                break
            time.sleep(0.05)

    outp.write_text(render_multi_assets_toml(assets), encoding="utf-8")
    return outp

