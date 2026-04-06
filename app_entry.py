from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _show_error(msg: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, str(msg), "Robo OB - Erro ao iniciar", 0x00000010)
    except Exception:
        pass


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        p = getattr(sys, "_MEIPASS", None)
        if p:
            try:
                return Path(p).resolve()
            except Exception:
                return Path(p)
    return _base_dir()


def main() -> int:
    base = _base_dir()
    bundle = _bundle_dir()
    os.chdir(str(base))

    if len(sys.argv) >= 2 and sys.argv[1] == "__cli__":
        from robo_opcoes_binarias.cli import main as cli_main

        return int(cli_main(sys.argv[2:]))

    cfg = base / "config.toml"
    if not cfg.exists():
        bundled_cfg = bundle / "config.toml"
        if bundled_cfg.exists():
            try:
                cfg.write_text(bundled_cfg.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                cfg = bundled_cfg
        else:
            raise RuntimeError(f"config.toml não encontrado em: {cfg}")

    from robo_opcoes_binarias.ui import run_ui

    return int(run_ui(str(cfg)))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        base = _base_dir()
        log_path = base / "ui_startup_error.log"
        tb = traceback.format_exc()
        try:
            log_path.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        _show_error(f"Falha ao iniciar.\n\nDetalhes em:\n{log_path}\n\n{tb.splitlines()[-1] if tb else ''}")
        raise
