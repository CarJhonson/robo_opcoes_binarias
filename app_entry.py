from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

_DLL_DIR_HANDLES: list[object] = []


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


def _configure_frozen_runtime(bundle: Path) -> None:
    if not getattr(sys, "frozen", False):
        return

    dll_dirs: list[Path] = [bundle]
    for relative in ("PySide6", "shiboken6"):
        candidate = bundle / relative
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

    plugins_dir = bundle / "PySide6" / "plugins"
    if plugins_dir.exists():
        os.environ.setdefault("QT_PLUGIN_PATH", str(plugins_dir))

    qml_dir = bundle / "PySide6" / "qml"
    if qml_dir.exists():
        os.environ.setdefault("QML2_IMPORT_PATH", str(qml_dir))


def _configure_tls_cert_store() -> None:
    try:
        import certifi

        cert_path = str(Path(certifi.where()).resolve())
    except Exception:
        return

    # Forca um CA bundle conhecido para requests/websocket/pysher em VPS com store raiz incompleto.
    os.environ["SSL_CERT_FILE"] = cert_path
    os.environ["REQUESTS_CA_BUNDLE"] = cert_path
    os.environ["CURL_CA_BUNDLE"] = cert_path


def main() -> int:
    base = _base_dir()
    bundle = _bundle_dir()
    os.chdir(str(base))
    _configure_frozen_runtime(bundle)
    _configure_tls_cert_store()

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
