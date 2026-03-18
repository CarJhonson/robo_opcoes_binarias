from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from .broker import CsvCandleSource, PaperBroker
from .config import load_config
from .engine import TradingEngine
from .gui_bot import IqOptionGuiBot
from .logging_conf import configure_logging
from .screen_capture import ScreenCapturer
from .strategy import create_strategy
from .vision import analyze_frame
from .coord_wizard import run_multi_assets_wizard
from .win_input import get_cursor_pos

logger = logging.getLogger("robo.cli")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="robo_opcoes_binarias")
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument("--log-level", type=str, default="INFO")

    sub = parser.add_subparsers(dest="cmd", required=True)

    paper = sub.add_parser("paper", help="Executa em modo paper/backtest com CSV")
    paper.add_argument("--csv", type=str, required=True)
    paper.add_argument("--steps", type=int, default=None)
    paper.add_argument("--time-col", type=str, default="time")
    paper.add_argument("--open-col", type=str, default="open")
    paper.add_argument("--high-col", type=str, default="high")
    paper.add_argument("--low-col", type=str, default="low")
    paper.add_argument("--close-col", type=str, default="close")
    paper.add_argument("--volume-col", type=str, default="volume")

    mousepos = sub.add_parser("mousepos", help="Mostra a posição atual do mouse (Windows)")
    mousepos.add_argument("--watch", action="store_true")
    mousepos.add_argument("--interval", type=float, default=0.2)

    gui = sub.add_parser("gui", help="Roda o robô via visão computacional + automação (IQ Option)")
    gui.add_argument("--dry-run", action="store_true")

    api = sub.add_parser("api", help="Monitora preços via API e executa cliques no IQ Option")
    api.add_argument("--dry-run", action="store_true")
    api.add_argument("--ping", action="store_true", help="Imprime preços da API no console continuamente")
    api.add_argument("--ping-interval", type=float, default=1.0, help="Intervalo (s) do ping de preço")
    api.add_argument("--asset-step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique ao abrir ativo")
    api.add_argument("--asset-after-open-delay", type=float, default=0.0, help="Atraso (s) após selecionar o ativo (debug)")
    api.add_argument("--touch-timeout", type=float, default=300.0, help="Tempo máx (s) aguardando toque visual antes de desistir")

    grid = sub.add_parser("grid", help="Monitora 4 gráficos na tela (2x2) e executa trade por toque visual")
    grid.add_argument("--dry-run", action="store_true")
    grid.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    grid.add_argument("--timeout", type=float, default=0.0, help="Tempo máx (s) para rodar (0=até Ctrl+C)")
    grid.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs de status")

    multi = sub.add_parser("multi", help="Monitora múltiplas áreas (1 ativo por ROI) e executa trade por toque visual")
    multi.add_argument("--dry-run", action="store_true")
    multi.add_argument("--timeout", type=float, default=0.0, help="Tempo máx (s) para rodar (0=até Ctrl+C)")

    collect = sub.add_parser(
        "collect-multi",
        help="Assistente para coletar ROIs/botões e gerar gui.multi_assets (Windows)",
    )
    collect.add_argument("--out", type=str, default="multi_assets.generated.toml")
    collect.add_argument("--max-assets", type=int, default=16)

    api_notify = sub.add_parser(
        "api-notify",
        help="Monitora preços via API e só avisa quando bater (não clica)",
    )

    asset_cycle = sub.add_parser(
        "asset-cycle",
        help="Troca ativos na IQ Option em sequência (somente teste)",
    )
    asset_cycle.add_argument("--interval", type=float, default=2.0, help="Pausa (s) entre trocas")
    asset_cycle.add_argument("--loops", type=int, default=1, help="Quantas vezes repetir a lista")
    asset_cycle.add_argument("--step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique")
    asset_cycle.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    asset_open = sub.add_parser(
        "asset-open",
        help="Abre um ativo na IQ Option e confirma por OCR (teste)",
    )
    asset_open.add_argument("--symbol", type=str, required=True, help="Símbolo IQ (ex: NZDCAD ou NZD/CAD)")
    asset_open.add_argument("--step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique")
    asset_open.add_argument("--stage-delay", type=float, default=0.0, help="Atraso (s) entre etapas (debug)")
    asset_open.add_argument("--after-delay", type=float, default=0.0, help="Atraso (s) após selecionar (debug)")
    asset_open.add_argument("--timeout", type=float, default=5.0, help="Tempo máx (s) aguardando confirmação OCR")
    asset_open.add_argument("--debug", action="store_true", help="Loga coordenadas e pausa por etapa (debug)")
    asset_open.add_argument("--ocr", action="store_true", help="Confirma ativo por OCR (pode falhar)")
    asset_open.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    hsv = sub.add_parser("hsv", help="Lê HSV/BGR na posição do mouse (na ROI)")
    hsv.add_argument("--watch", action="store_true")
    hsv.add_argument("--interval", type=float, default=0.3)
    hsv.add_argument("--full", action="store_true")

    detect = sub.add_parser("detect", help="Mostra detecções (preço/suporte/venda) sem clicar")
    detect.add_argument("--watch", action="store_true")
    detect.add_argument("--interval", type=float, default=0.2)

    touch_debug = sub.add_parser("touch-debug", help="Depura o toque visual na linha (sem clicar)")
    touch_debug.add_argument("--direction", type=str, choices=["call", "put"], required=True)
    touch_debug.add_argument("--timeout", type=float, default=60.0, help="Tempo máx (s) aguardando o toque")
    touch_debug.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs")
    touch_debug.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    touch_debug.add_argument("--show", action="store_true", help="Abre uma janela com overlay das detecções")
    touch_debug.add_argument("--save-dir", type=str, default=None, help="Pasta para salvar imagens anotadas (PNG)")
    touch_debug.add_argument("--save-interval", type=float, default=0.0, help="Intervalo (s) para salvar imagens (0=desliga)")
    touch_debug.add_argument("--save-on-touch", action="store_true", help="Salva uma imagem quando detectar toque")

    touch_debug_multi = sub.add_parser(
        "touch-debug-multi",
        help="Depura detecção usando uma ROI do gui.multi_assets (sem clicar)",
    )
    touch_debug_multi.add_argument("--idx", type=int, required=True, help="Índice do multi_assets (0..N-1)")
    touch_debug_multi.add_argument("--direction", type=str, choices=["call", "put"], required=True)
    touch_debug_multi.add_argument("--timeout", type=float, default=60.0, help="Tempo máx (s) aguardando o toque")
    touch_debug_multi.add_argument("--log-interval", type=float, default=1.0, help="Intervalo (s) entre logs")
    touch_debug_multi.add_argument("--show", action="store_true", help="Abre uma janela com overlay das detecções")

    show_multi_rois = sub.add_parser(
        "show-multi-rois",
        help="Mostra um preview das ROIs do gui.multi_assets (sem clicar)",
    )
    show_multi_rois.add_argument("--cols", type=int, default=3, help="Quantidade de colunas no mosaico")
    show_multi_rois.add_argument("--thumb-width", type=int, default=520, help="Largura do thumbnail no mosaico")
    show_multi_rois.add_argument("--interval", type=float, default=0.4, help="Intervalo (s) de atualização")
    show_multi_rois.add_argument("--once", action="store_true", help="Mostra 1 frame e sai (sem loop)")

    finnhub_ws_test = sub.add_parser(
        "finnhub-ws-test",
        help="Testa Finnhub WebSocket e imprime ticks (sem clicar)",
    )
    finnhub_ws_test.add_argument("--symbols", type=str, required=True, help="Lista: AAPL,AMZN,BINANCE:BTCUSDT")
    finnhub_ws_test.add_argument("--timeout", type=float, default=30.0, help="Tempo máx (s) para rodar")

    alerts = sub.add_parser("alerts", help="Detecta alerta e mostra o ponto de clique")
    alerts.add_argument("--watch", action="store_true")
    alerts.add_argument("--interval", type=float, default=0.2)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    configure_logging(args.log_level)
    config = load_config(args.config)

    if args.cmd == "paper":
        source = CsvCandleSource(
            csv_path=Path(args.csv),
            time_column=args.time_col,
            open_column=args.open_col,
            high_column=args.high_col,
            low_column=args.low_col,
            close_column=args.close_col,
            volume_column=args.volume_col or None,
        )
        candles = source.load()
        broker = PaperBroker(candles)
        strategy = create_strategy(config.strategy)
        engine = TradingEngine(broker=broker, strategy=strategy, config=config)
        stats = engine.run_paper(max_steps=args.steps)
        logger.info(
            "Final: trades=%d wins=%d losses=%d profit=%.2f",
            stats.trades,
            stats.wins,
            stats.losses,
            stats.profit,
        )
        return 0

    if args.cmd == "mousepos":
        if not args.watch:
            x, y = get_cursor_pos()
            logger.info("Mouse: x=%d y=%d", x, y)
            return 0
        try:
            while True:
                x, y = get_cursor_pos()
                logger.info("Mouse: x=%d y=%d", x, y)
                import time

                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "gui":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run()
        except KeyboardInterrupt:
            return 0

    if args.cmd == "api":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run_api(
                ping_prices=bool(args.ping),
                ping_interval_seconds=float(args.ping_interval),
                asset_step_delay_seconds=float(getattr(args, "asset_step_delay", 0.0) or 0.0),
                asset_after_open_delay_seconds=float(getattr(args, "asset_after_open_delay", 0.0) or 0.0),
                touch_timeout_seconds=float(getattr(args, "touch_timeout", 300.0) or 300.0),
            )
        except KeyboardInterrupt:
            return 0

    if args.cmd == "grid":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run_grid4(
                auto_adjust=bool(getattr(args, "auto_adjust", False)),
                timeout_seconds=float(getattr(args, "timeout", 0.0) or 0.0),
                log_interval_seconds=float(getattr(args, "log_interval", 1.0) or 1.0),
            )
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "multi":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        try:
            bot.run_multi(timeout_seconds=float(getattr(args, "timeout", 0.0) or 0.0))
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "collect-multi":
        outp = run_multi_assets_wizard(out_path=str(getattr(args, "out", "multi_assets.generated.toml")), max_assets=int(getattr(args, "max_assets", 16) or 16))
        logger.info("Gerado: %s", str(outp))
        logger.info("Copie/cole o conteúdo em [gui] -> multi_assets no config.toml")
        return 0

    if args.cmd == "api-notify":
        bot = IqOptionGuiBot(config=config, dry_run=True)
        try:
            bot.run_api_notify()
        except KeyboardInterrupt:
            return 0

    if args.cmd == "asset-cycle":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        symbols: list[str] = []
        seen: set[str] = set()
        api_cfg = getattr(config, "api", None)
        if api_cfg is not None:
            for lv in list(getattr(api_cfg, "levels", []) or []):
                sym = str(getattr(lv, "iq_symbol", "") or "").strip()
                if not sym:
                    continue
                if sym not in seen:
                    symbols.append(sym)
                    seen.add(sym)
            for t in list(getattr(api_cfg, "triggers", []) or []):
                sym = str(getattr(t, "iq_symbol", "") or "").strip()
                if not sym:
                    continue
                if sym not in seen:
                    symbols.append(sym)
                    seen.add(sym)
        if not symbols:
            raise RuntimeError("Nenhum ativo encontrado em api.levels/api.triggers no config.toml")
        interval = max(0.2, float(args.interval))
        loops = max(1, int(args.loops))
        try:
            import time

            for lap in range(1, loops + 1):
                for idx, sym in enumerate(symbols, start=1):
                    logger.info("Troca de ativo (teste): %s (%d/%d) loop=%d/%d", sym, idx, len(symbols), lap, loops)
                    if not bool(args.dry_run):
                        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
                        bot._open_asset(sym, step_delay_seconds=step_delay)
                    time.sleep(interval)
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "asset-open":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        sym = str(getattr(args, "symbol", "") or "").strip()
        if not sym:
            raise RuntimeError("--symbol está vazio")
        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
        stage_delay = float(getattr(args, "stage_delay", 0.0) or 0.0)
        after_delay = max(0.0, float(getattr(args, "after_delay", 0.0) or 0.0))
        timeout = max(0.5, float(getattr(args, "timeout", 5.0) or 5.0))
        debug = bool(getattr(args, "debug", False))
        use_ocr = bool(getattr(args, "ocr", False))
        logger.info(
            "Teste troca de ativo: symbol=%s step_delay=%.3fs stage_delay=%.3fs timeout=%.1fs debug=%s ocr=%s",
            sym,
            step_delay,
            stage_delay,
            timeout,
            str(debug).lower(),
            str(use_ocr).lower(),
        )
        if bool(args.dry_run):
            return 0
        bot._open_asset(sym, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay, debug=debug)
        if after_delay > 0.0:
            import time

            time.sleep(after_delay)
        if use_ocr:
            raw, norm = bot._read_window_asset_text()
            if raw or norm:
                logger.info("Ativo após seleção (OCR): raw=%s norm=%s", str(raw).replace("\n", " ").strip(), str(norm))
            ok = bot._wait_asset_selected(sym, timeout_seconds=timeout)
            if not ok:
                raise RuntimeError(f"Falha ao confirmar ativo por OCR: {sym}")
            logger.info("OK: ativo confirmado por OCR: %s", sym)
        return 0

    if args.cmd == "hsv":
        capturer = ScreenCapturer(None if bool(args.full) else config.gui.roi)
        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Instale 'opencv-python' e 'numpy' para usar hsv") from e

        def one() -> None:
            x, y = get_cursor_pos()
            bgr, left, top = capturer.grab_bgr_with_origin()
            ix = int(x - left)
            iy = int(y - top)
            h, w = bgr.shape[:2]
            if ix < 0 or iy < 0 or ix >= w or iy >= h:
                logger.info("Fora da captura: mouse=(%d,%d) area=(%d,%d)+(%d,%d)", x, y, left, top, w, h)
                return
            px_bgr = bgr[iy, ix].astype(np.uint8)
            px_hsv = cv2.cvtColor(px_bgr.reshape((1, 1, 3)), cv2.COLOR_BGR2HSV)[0, 0]
            logger.info(
                "mouse=(%d,%d) roi_xy=(%d,%d) BGR=(%d,%d,%d) HSV=(%d,%d,%d)",
                x,
                y,
                ix,
                iy,
                int(px_bgr[0]),
                int(px_bgr[1]),
                int(px_bgr[2]),
                int(px_hsv[0]),
                int(px_hsv[1]),
                int(px_hsv[2]),
            )

        if not args.watch:
            one()
            return 0
        try:
            import time

            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "alerts":
        bot = IqOptionGuiBot(config=config, dry_run=True)

        def one() -> None:
            anchor = bot._find_alert_anchor_point()
            if anchor is None:
                logger.info("Alerta: nenhum")
                return
            open_pt = None
            close_pt = None
            try:
                open_pt = (
                    int(anchor.x) + int(config.gui.alerts_open_offset_x),
                    int(anchor.y) + int(config.gui.alerts_open_offset_y),
                )
                close_pt = (
                    int(anchor.x) + int(config.gui.alerts_close_offset_x),
                    int(anchor.y) + int(config.gui.alerts_close_offset_y),
                )
            except Exception:
                open_pt = None
                close_pt = None
            logger.info("Alerta: anchor=%s open=%s close=%s", anchor, open_pt, close_pt)

        one()
        if not args.watch:
            return 0
        try:
            import time

            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "detect":
        capturer = ScreenCapturer(config.gui.roi)
        try:
            import time

            def one() -> None:
                bgr = capturer.grab_bgr()
                vr = analyze_frame(bgr, config.gui)
                logger.info("Detect: price_y=%s buy_y=%s sell_y=%s", vr.price_y, vr.support_y, vr.resistance_y)

            one()
            if not args.watch:
                return 0
            while True:
                one()
                time.sleep(max(0.05, float(args.interval)))
        except KeyboardInterrupt:
            return 0

    if args.cmd == "touch-debug":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        direction_norm = str(getattr(args, "direction", "") or "").strip().lower()
        timeout_seconds = float(getattr(args, "timeout", 60.0) or 60.0)
        log_interval = float(getattr(args, "log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
        show = bool(getattr(args, "show", False))
        save_dir_raw = getattr(args, "save_dir", None)
        save_interval = float(getattr(args, "save_interval", 0.0) or 0.0)
        save_on_touch = bool(getattr(args, "save_on_touch", False))

        if direction_norm not in {"call", "put"}:
            raise RuntimeError("direction inválida, use --direction call|put")

        cv2 = None
        save_dir: Path | None = None
        if save_dir_raw:
            save_dir = Path(str(save_dir_raw))
        if show or save_dir is not None:
            try:
                import cv2  # type: ignore[import-not-found]
            except Exception as e:
                raise RuntimeError("Instale 'opencv-python' para usar --show/--save-dir") from e

        if save_dir is not None:
            save_dir.mkdir(parents=True, exist_ok=True)

        tolerance_px = int(config.gui.cross_tolerance_px)
        require_entry = bool(config.gui.touch_requires_entry)
        min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
        dt = 1.0 / max(24.0, float(config.gui.fps) * 4.0)

        deadline = time.monotonic() + float(timeout_seconds)
        last_support_y: int | None = None
        last_resistance_y: int | None = None
        was_inside: bool | None = None
        last_adjust_at = 0.0
        last_log_at = 0.0
        last_save_at = 0.0
        stable_line_count = 0
        stable_line_y: int | None = None

        def _annotate(img):
            if cv2 is None:
                return img
            view = img.copy()
            try:
                _, w = view.shape[:2]
                cv2.line(view, (0, int(price_y)), (int(w - 1), int(price_y)), (255, 255, 255), 1)
                if last_support_y is not None:
                    cv2.line(view, (0, int(last_support_y)), (int(w - 1), int(last_support_y)), (0, 255, 0), 2)
                if last_resistance_y is not None:
                    cv2.line(view, (0, int(last_resistance_y)), (int(w - 1), int(last_resistance_y)), (255, 0, 255), 2)
            except Exception:
                pass
            return view

        try:
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)

                if vr.price_y is None:
                    if show and cv2 is not None:
                        cv2.imshow("touch-debug", frame)
                        if int(cv2.waitKey(1)) == 27:
                            break
                    time.sleep(dt)
                    continue

                price_y = int(vr.price_y)
                if vr.support_y is not None:
                    sy = int(vr.support_y)
                    if last_support_y is None or abs(price_y - sy) >= min_update_dist:
                        last_support_y = sy
                if vr.resistance_y is not None:
                    ry = int(vr.resistance_y)
                    if last_resistance_y is None or abs(price_y - ry) >= min_update_dist:
                        last_resistance_y = ry

                line_y = last_support_y if direction_norm == "call" else last_resistance_y
                if line_y is None:
                    if auto_adjust and (now - float(last_adjust_at) >= 0.8):
                        last_adjust_at = now
                        bot._try_make_lines_visible()
                    stable_line_count = 0
                    stable_line_y = None
                else:
                    if stable_line_y is None:
                        stable_line_y = int(line_y)
                        stable_line_count = 1
                    else:
                        if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                            stable_line_count += 1
                        else:
                            stable_line_y = int(line_y)
                            stable_line_count = 1

                inside = None
                touched = False
                if line_y is not None and stable_line_count >= 2:
                    inside = abs(int(price_y) - int(line_y)) <= tolerance_px
                    if require_entry:
                        if was_inside is None:
                            was_inside = inside
                        elif bool(inside) and (not bool(was_inside)):
                            touched = True
                        was_inside = inside
                    else:
                        if bool(inside):
                            touched = True

                if now - float(last_log_at) >= max(0.2, log_interval):
                    last_log_at = now
                    logger.info(
                        "TouchDebug: price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if save_dir is not None and save_interval > 0.0 and (now - float(last_save_at) >= float(save_interval)):
                    last_save_at = now
                    if cv2 is not None:
                        annotated = _annotate(frame)
                        out = save_dir / f"touch_debug_{int(time.time() * 1000)}.png"
                        try:
                            cv2.imwrite(str(out), annotated)
                            logger.info("TouchDebug: snapshot salvo: %s", str(out))
                        except Exception:
                            logger.exception("TouchDebug: falha ao salvar snapshot em %s", str(out))

                if show and cv2 is not None:
                    cv2.imshow("touch-debug", _annotate(frame))
                    if int(cv2.waitKey(1)) == 27:
                        break

                if touched:
                    logger.info("TouchDebug: TOQUE DETECTADO direction=%s line_y=%s price_y=%s", direction_norm, line_y, price_y)
                    if save_dir is not None and save_on_touch and cv2 is not None:
                        annotated = _annotate(frame)
                        out = save_dir / f"touch_debug_touch_{int(time.time() * 1000)}.png"
                        try:
                            cv2.imwrite(str(out), annotated)
                            logger.info("TouchDebug: snapshot do toque salvo: %s", str(out))
                        except Exception:
                            logger.exception("TouchDebug: falha ao salvar snapshot do toque em %s", str(out))
                    return 0

                time.sleep(dt)
        except KeyboardInterrupt:
            return 0
        finally:
            if show and cv2 is not None:
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

        logger.info("TouchDebug: timeout sem detectar toque direction=%s timeout=%ss", direction_norm, timeout_seconds)
        return 2

    if args.cmd == "touch-debug-multi":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        idx = int(getattr(args, "idx", -1))
        direction_norm = str(getattr(args, "direction", "") or "").strip().lower()
        timeout_seconds = float(getattr(args, "timeout", 60.0) or 60.0)
        log_interval = float(getattr(args, "log_interval", 1.0) or 1.0)
        show = bool(getattr(args, "show", False))

        assets = list(getattr(config.gui, "multi_assets", []) or [])
        if idx < 0 or idx >= len(assets):
            raise RuntimeError(f"idx inválido: {idx}. multi_assets tem {len(assets)} itens.")

        roi = assets[idx].roi

        if direction_norm not in {"call", "put"}:
            raise RuntimeError("direction inválida, use --direction call|put")

        cv2 = None
        if show:
            try:
                import cv2  # type: ignore[import-not-found]
            except Exception as e:
                raise RuntimeError("Instale 'opencv-python' para usar --show") from e

        tolerance_px = int(config.gui.cross_tolerance_px)
        require_entry = bool(config.gui.touch_requires_entry)
        min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
        dt = 1.0 / max(24.0, float(config.gui.fps))

        _, ui_capturer = bot._ensure_capturers()
        deadline = time.monotonic() + float(timeout_seconds)
        last_support_y: int | None = None
        last_resistance_y: int | None = None
        was_inside: bool | None = None
        last_log_at = 0.0
        stable_line_count = 0
        stable_line_y: int | None = None

        def _annotate(img, price_y2: int | None):
            if cv2 is None:
                return img
            view = img.copy()
            try:
                _, w = view.shape[:2]
                if price_y2 is not None:
                    cv2.line(view, (0, int(price_y2)), (int(w - 1), int(price_y2)), (255, 255, 255), 1)
                if last_support_y is not None:
                    cv2.line(view, (0, int(last_support_y)), (int(w - 1), int(last_support_y)), (0, 255, 0), 2)
                if last_resistance_y is not None:
                    cv2.line(view, (0, int(last_resistance_y)), (int(w - 1), int(last_resistance_y)), (255, 0, 255), 2)
            except Exception:
                pass
            return view

        try:
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame, _, _ = ui_capturer.grab_bgr_with_origin(roi)
                vr = analyze_frame(frame, config.gui)

                if vr.price_y is None:
                    if show and cv2 is not None:
                        cv2.imshow(f"touch-debug-multi idx={idx}", frame)
                        if int(cv2.waitKey(1)) == 27:
                            break
                    if now - float(last_log_at) >= max(0.2, log_interval):
                        last_log_at = now
                        logger.info("TouchDebugMulti: idx=%d price_y=None (ajuste gui.price_hsv_* ou gui.price_from_resistance_mask)", int(idx))
                    time.sleep(dt)
                    continue

                price_y = int(vr.price_y)
                if vr.support_y is not None:
                    sy = int(vr.support_y)
                    if last_support_y is None or abs(price_y - sy) >= min_update_dist:
                        last_support_y = sy
                if vr.resistance_y is not None:
                    ry = int(vr.resistance_y)
                    if last_resistance_y is None or abs(price_y - ry) >= min_update_dist:
                        last_resistance_y = ry

                line_y = last_support_y if direction_norm == "call" else last_resistance_y
                if line_y is None:
                    stable_line_count = 0
                    stable_line_y = None
                else:
                    if stable_line_y is None:
                        stable_line_y = int(line_y)
                        stable_line_count = 1
                    else:
                        if abs(int(line_y) - int(stable_line_y)) <= max(1, tolerance_px):
                            stable_line_count += 1
                        else:
                            stable_line_y = int(line_y)
                            stable_line_count = 1

                inside = None
                touched = False
                if line_y is not None and stable_line_count >= 2:
                    inside = abs(int(price_y) - int(line_y)) <= tolerance_px
                    if require_entry:
                        if was_inside is None:
                            was_inside = inside
                        elif bool(inside) and (not bool(was_inside)):
                            touched = True
                        was_inside = inside
                    else:
                        if bool(inside):
                            touched = True

                if now - float(last_log_at) >= max(0.2, log_interval):
                    last_log_at = now
                    logger.info(
                        "TouchDebugMulti: idx=%d price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(idx),
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if show and cv2 is not None:
                    cv2.imshow(f"touch-debug-multi idx={idx}", _annotate(frame, price_y))
                    if int(cv2.waitKey(1)) == 27:
                        break

                if touched:
                    logger.info(
                        "TouchDebugMulti: TOQUE DETECTADO idx=%d direction=%s line_y=%s price_y=%s",
                        int(idx),
                        direction_norm,
                        (None if line_y is None else int(line_y)),
                        int(price_y),
                    )
                    return 0

                time.sleep(dt)
        except KeyboardInterrupt:
            return 0
        finally:
            if show and cv2 is not None:
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

        logger.info("TouchDebugMulti: timeout sem detectar toque idx=%d direction=%s timeout=%ss", int(idx), direction_norm, timeout_seconds)
        return 2

    if args.cmd == "finnhub-ws-test":
        import json
        import threading
        import time

        bot = IqOptionGuiBot(config=config, dry_run=True)
        bot._try_load_dotenv(".env")

        key_env = str(getattr(config.api.price, "finnhub_api_key_env", "FINNHUB_API_KEY") or "FINNHUB_API_KEY").strip()
        api_key = str(os.environ.get(key_env, "") or "").strip()
        if not api_key:
            raise RuntimeError(f"Defina a variável de ambiente {key_env}")

        raw_symbols = str(getattr(args, "symbols", "") or "").strip()
        syms_raw = [s.strip() for s in raw_symbols.replace(";", ",").split(",") if s.strip()]
        syms: list[str] = []
        for s in syms_raw:
            try:
                s2 = str(getattr(bot, "_normalize_finnhub_symbol")(s))  # type: ignore[misc]
            except Exception:
                s2 = str(s)
            s2 = str(s2 or "").strip()
            if s2:
                syms.append(s2)
        if not syms:
            raise RuntimeError("--symbols está vazio")

        timeout_seconds = max(1.0, float(getattr(args, "timeout", 30.0) or 30.0))

        try:
            import websocket  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError(
                "Dependência ausente: instale 'websocket-client' (python -m pip install websocket-client)"
            ) from e

        open_ev = threading.Event()
        closed_ev = threading.Event()
        last_tick_at: dict[str, float] = {}

        def _on_open(ws) -> None:  # type: ignore[no-untyped-def]
            for s in syms:
                ws.send(json.dumps({"type": "subscribe", "symbol": s}))
            open_ev.set()

        def _on_close(ws, close_status_code, close_msg) -> None:  # type: ignore[no-untyped-def]
            closed_ev.set()

        def _on_error(ws, error) -> None:  # type: ignore[no-untyped-def]
            logger.warning("Finnhub WS erro: %s", str(error))

        def _on_message(ws, message) -> None:  # type: ignore[no-untyped-def]
            try:
                obj = json.loads(str(message))
            except Exception:
                return
            if not isinstance(obj, dict):
                return
            t = str(obj.get("type") or "").strip().lower()
            if t == "ping":
                return
            if t == "error":
                msg = obj.get("message") or obj.get("code") or obj
                logger.warning("Finnhub WS erro: %s", str(msg))
                return
            if t != "trade":
                return
            data = obj.get("data")
            if not isinstance(data, list):
                return
            now = time.monotonic()
            for item in data:
                if not isinstance(item, dict):
                    continue
                try:
                    s = str(item.get("s") or "").strip()
                    p = float(item.get("p"))  # type: ignore[arg-type]
                except Exception:
                    continue
                if not s:
                    continue
                last_tick_at[s] = now
                logger.info("Finnhub WS tick: symbol=%s price=%s", s, p)

        ws_url = f"wss://ws.finnhub.io?token={api_key}"
        ws = websocket.WebSocketApp(
            ws_url,
            on_open=_on_open,
            on_message=_on_message,
            on_error=_on_error,
            on_close=_on_close,
        )

        def _run() -> None:
            try:
                ws.run_forever(ping_interval=20, ping_timeout=10)
            finally:
                closed_ev.set()

        th = threading.Thread(target=_run, daemon=True, name="finnhub-ws-test")
        th.start()

        open_ev.wait(timeout=5.0)
        deadline = time.monotonic() + timeout_seconds
        try:
            while time.monotonic() < deadline and not closed_ev.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            try:
                ws.close()
            except Exception:
                pass

        any_tick = any((time.monotonic() - float(last_tick_at.get(s, 0.0))) < timeout_seconds for s in syms)
        return 0 if any_tick else 2

    if args.cmd == "show-multi-rois":
        import time

        assets = list(getattr(config.gui, "multi_assets", []) or [])
        if not assets:
            raise RuntimeError("gui.multi_assets está vazio")

        try:
            import cv2  # type: ignore[import-not-found]
            import numpy as np  # type: ignore[import-not-found]
        except Exception as e:
            raise RuntimeError("Instale 'opencv-python' e 'numpy' para usar show-multi-rois") from e

        cols = max(1, int(getattr(args, "cols", 3) or 3))
        thumb_w = max(160, int(getattr(args, "thumb_width", 520) or 520))
        interval = max(0.05, float(getattr(args, "interval", 0.4) or 0.4))
        once = bool(getattr(args, "once", False))

        bot = IqOptionGuiBot(config=config, dry_run=True)
        _, ui_capturer = bot._ensure_capturers()

        def _make_mosaic() -> object:
            thumbs: list[object] = []
            max_h = 0
            for idx, a in enumerate(assets):
                frame, _, _ = ui_capturer.grab_bgr_with_origin(a.roi)
                h, w = frame.shape[:2]
                if w <= 0 or h <= 0:
                    continue
                scale = float(thumb_w) / float(w)
                th = max(1, int(round(float(h) * float(scale))))
                thumb = cv2.resize(frame, (int(thumb_w), int(th)), interpolation=cv2.INTER_AREA)
                label = f"idx={idx}"
                nm = str(getattr(a, "name", "") or "").strip()
                if nm:
                    label += f" {nm}"
                cv2.rectangle(thumb, (0, 0), (int(thumb_w - 1), int(th - 1)), (0, 255, 255), 2)
                cv2.putText(
                    thumb,
                    label,
                    (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
                thumbs.append(thumb)
                max_h = max(int(max_h), int(th))

            if not thumbs:
                return np.zeros((200, 600, 3), dtype=np.uint8)

            rows = int((len(thumbs) + cols - 1) // cols)
            pad = 10
            cell_w = int(thumb_w)
            cell_h = int(max_h)
            canvas_h = int(rows * cell_h + (rows + 1) * pad)
            canvas_w = int(cols * cell_w + (cols + 1) * pad)
            canvas = np.zeros((canvas_h, canvas_w, 3), dtype=np.uint8)

            for i, thumb in enumerate(thumbs):
                r = int(i // cols)
                c = int(i % cols)
                y0 = int(pad + r * (cell_h + pad))
                x0 = int(pad + c * (cell_w + pad))
                th, tw = thumb.shape[:2]
                canvas[y0 : y0 + th, x0 : x0 + tw] = thumb
            return canvas

        try:
            while True:
                mosaic = _make_mosaic()
                cv2.imshow("show-multi-rois", mosaic)
                key = int(cv2.waitKey(1)) if not once else int(cv2.waitKey(250))
                if key == 27:
                    break
                if once:
                    break
                time.sleep(interval)
        finally:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        return 0

    raise RuntimeError("comando não suportado")


if __name__ == "__main__":
    raise SystemExit(main())

