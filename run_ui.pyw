from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def main() -> int:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    os.chdir(str(base))

    cfg = base / "config.toml"
    if not cfg.exists():
        raise RuntimeError(f"config.toml não encontrado em: {cfg}")

    from robo_opcoes_binarias.ui import run_ui

    return int(run_ui(str(cfg)))


def _show_error(msg: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, str(msg), "Robo OB - Erro ao iniciar", 0x00000010)
    except Exception:
        pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        base = Path(__file__).resolve().parent
        log_path = base / "ui_startup_error.log"
        tb = traceback.format_exc()
        try:
            log_path.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        _show_error(f"Falha ao iniciar a UI.\n\nDetalhes em:\n{log_path}\n\n{tb.splitlines()[-1] if tb else ''}")
        raise
