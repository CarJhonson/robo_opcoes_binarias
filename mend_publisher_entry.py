from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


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

    cfg = base / "config.toml"
    if not cfg.exists():
        bundled_cfg = bundle / "config.toml"
        if bundled_cfg.exists():
            try:
                cfg.write_text(bundled_cfg.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                cfg = bundled_cfg

    from robo_opcoes_binarias.mend_publisher import main as publisher_main

    return int(publisher_main(sys.argv[1:]))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        base = _base_dir()
        log_path = base / "mend_publisher_error.log"
        tb = traceback.format_exc()
        try:
            log_path.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        raise RuntimeError(f"Falha ao iniciar o MEND Publisher. Veja {log_path}") from None
