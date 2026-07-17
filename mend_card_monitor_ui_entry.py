from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

_DLL_DIR_HANDLES: list[object] = []


def _configure_frozen_runtime(base: Path) -> None:
    if not getattr(sys, "frozen", False):
        return

    bundle = getattr(sys, "_MEIPASS", None)
    runtime_root = Path(bundle).resolve() if bundle else base / "_internal"

    dll_dirs: list[Path] = [runtime_root]
    for relative in ("PySide6", "shiboken6"):
        candidate = runtime_root / relative
        if candidate.exists():
            dll_dirs.append(candidate)

    path_parts = [str(path) for path in dll_dirs if path.exists()]
    current_path = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join(path_parts + ([current_path] if current_path else []))

    add_dll_directory = getattr(os, "add_dll_directory", None)
    if add_dll_directory is not None:
        for path in dll_dirs:
            if not path.exists():
                continue
            try:
                _DLL_DIR_HANDLES.append(add_dll_directory(str(path)))
            except OSError:
                pass

    plugins_dir = runtime_root / "PySide6" / "plugins"
    if plugins_dir.exists():
        os.environ.setdefault("QT_PLUGIN_PATH", str(plugins_dir))

    qml_dir = runtime_root / "PySide6" / "qml"
    if qml_dir.exists():
        os.environ.setdefault("QML2_IMPORT_PATH", str(qml_dir))


def _configure_tls_cert_store() -> None:
    try:
        import certifi

        cert_path = str(Path(certifi.where()).resolve())
    except Exception:
        return

    os.environ["SSL_CERT_FILE"] = cert_path
    os.environ["REQUESTS_CA_BUNDLE"] = cert_path
    os.environ["CURL_CA_BUNDLE"] = cert_path


def main() -> int:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    os.chdir(str(base))
    _configure_frozen_runtime(base)
    _configure_tls_cert_store()

    cfg = base / "config.toml"
    if not cfg.exists():
        raise RuntimeError(f"config.toml não encontrado em: {cfg}")

    from robo_opcoes_binarias.mend_card_monitor_ui import run_mend_card_monitor_ui

    return int(run_mend_card_monitor_ui(str(cfg)))


def _show_error(msg: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, str(msg), "MEND Card Monitor - Erro ao iniciar", 0x00000010)
    except Exception:
        pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        base = Path(__file__).resolve().parent
        log_path = base / "mend_card_monitor_ui_startup_error.log"
        tb = traceback.format_exc()
        try:
            log_path.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        _show_error(
            f"Falha ao iniciar a UI.\n\nDetalhes em:\n{log_path}\n\n{tb.splitlines()[-1] if tb else ''}"
        )
        raise
