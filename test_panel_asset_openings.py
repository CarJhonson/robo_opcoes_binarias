from __future__ import annotations

import argparse
import json
import logging
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from robo_opcoes_binarias.config import load_config
from robo_opcoes_binarias.gui_bot import IqOptionGuiBot
from robo_opcoes_binarias.logging_conf import configure_logging


logger = logging.getLogger("robo.panel_asset_open_test")


def _collect_panel_assets(bot: IqOptionGuiBot) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    seen: set[str] = set()

    cfg = None
    try:
        cfg = bot._panel_fetch_config()
    except Exception:
        cfg = None

    def _append(symbol: str, source: str, enabled: bool = True) -> None:
        sym = str(symbol or "").strip()
        if not sym or sym in seen:
            return
        seen.add(sym)
        items.append({"iq_symbol": sym, "source": source, "enabled": bool(enabled)})

    if isinstance(cfg, dict):
        assets = cfg.get("assets")
        if isinstance(assets, list):
            for it in assets:
                if not isinstance(it, dict):
                    continue
                _append(
                    str(it.get("iq_symbol") or ""),
                    "panel.assets",
                    bool(it.get("enabled", True)),
                )
        levels = cfg.get("levels")
        if isinstance(levels, list):
            for it in levels:
                if not isinstance(it, dict):
                    continue
                _append(
                    str(it.get("iq_symbol") or ""),
                    "panel.levels",
                    bool(it.get("enabled", True)),
                )

    if not items:
        try:
            levels = bot._panel_fetch_levels()
        except Exception:
            levels = None
        if isinstance(levels, list):
            for it in levels:
                if not isinstance(it, dict):
                    continue
                _append(
                    str(it.get("iq_symbol") or ""),
                    "panel.levels_fallback",
                    bool(it.get("enabled", True)),
                )

    return items


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Testa a abertura de todos os ativos do painel na IQ Option e salva um relatorio."
    )
    parser.add_argument("--config", type=str, default="config.toml")
    parser.add_argument("--log-level", type=str, default="INFO")
    parser.add_argument("--step-delay", type=float, default=0.0, help="Atraso antes/depois de cada clique")
    parser.add_argument("--stage-delay", type=float, default=0.0, help="Atraso entre etapas da abertura")
    parser.add_argument("--interval", type=float, default=0.8, help="Pausa entre um ativo e outro")
    parser.add_argument("--limit", type=int, default=0, help="Limita quantidade de ativos (0=todos)")
    parser.add_argument("--debug", action="store_true", help="Ativa logs mais verbosos do fluxo de abertura")
    parser.add_argument("--save-debug-images", action="store_true", help="Salva imagens OCR do 1o resultado")
    parser.add_argument("--include-disabled", action="store_true", help="Inclui ativos desabilitados no painel")
    parser.add_argument("--output", type=str, default="", help="Arquivo JSON de saida")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    configure_logging(str(args.log_level))
    cfg = load_config(args.config)
    bot = IqOptionGuiBot(config=cfg, dry_run=False)

    assets = _collect_panel_assets(bot)
    if not bool(getattr(args, "include_disabled", False)):
        assets = [it for it in assets if bool(it.get("enabled", True))]
    if int(getattr(args, "limit", 0) or 0) > 0:
        assets = assets[: int(args.limit)]

    if not assets:
        raise RuntimeError("Nenhum ativo encontrado no painel para testar.")

    logger.info("Ativos coletados do painel: %d", len(assets))

    results: list[dict[str, object]] = []
    for idx, asset in enumerate(assets, start=1):
        sym = str(asset.get("iq_symbol") or "").strip()
        source = str(asset.get("source") or "").strip()
        logger.info("Teste %d/%d: %s (%s)", idx, len(assets), sym, source or "-")

        panel_is_open = None
        try:
            panel_is_open = bot._panel_asset_is_open(sym)
        except Exception:
            panel_is_open = None

        started_at = time.time()
        error_txt = ""
        try:
            ok = bot._open_asset(
                sym,
                step_delay_seconds=float(getattr(args, "step_delay", 0.0) or 0.0),
                stage_delay_seconds=float(getattr(args, "stage_delay", 0.0) or 0.0),
                debug=bool(getattr(args, "debug", False)),
                save_debug_images=bool(getattr(args, "save_debug_images", False)),
            )
            status = bot.get_last_open_asset_status()
            if not status:
                status = {"ok": bool(ok), "result": ("opened" if ok else "unknown")}
        except Exception as e:
            ok = False
            error_txt = str(e)
            status = {
                "ok": False,
                "result": "exception",
                "reason": error_txt,
            }

        finished_at = time.time()
        row = {
            "index": idx,
            "iq_symbol": sym,
            "source": source,
            "enabled": bool(asset.get("enabled", True)),
            "panel_is_open": panel_is_open,
            "started_at": int(started_at),
            "finished_at": int(finished_at),
            "elapsed_seconds": round(finished_at - started_at, 2),
            "error": error_txt,
        }
        row.update(status)
        results.append(row)

        logger.info(
            "Resultado %s: result=%s ok=%s panel=%s ocr='%s' motivo=%s",
            sym,
            str(row.get("result") or "-"),
            bool(row.get("ok")),
            row.get("panel_is_open"),
            str(row.get("ocr_text") or "-"),
            str(row.get("reason") or "-"),
        )
        time.sleep(max(0.1, float(getattr(args, "interval", 0.8) or 0.8)))

    summary = Counter(str(it.get("result") or "unknown") for it in results)
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_assets": len(results),
        "summary": dict(sorted(summary.items())),
        "results": results,
    }

    output = str(getattr(args, "output", "") or "").strip()
    if not output:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = str(Path.cwd() / f"panel_asset_open_report_{stamp}.json")
    out_path = Path(output).resolve()
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Resumo final: %s", json.dumps(payload["summary"], ensure_ascii=False))
    logger.info("Relatório salvo em: %s", str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
