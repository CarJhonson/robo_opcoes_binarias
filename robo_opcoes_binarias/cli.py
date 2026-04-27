from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import logging
import os
import re
import threading
import time
import uuid
from pathlib import Path

try:
    import winsound  # type: ignore[import-not-found]
except Exception:
    winsound = None  # type: ignore[assignment]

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


def _normalize_source_token(value: object) -> str:
    s = str(value or "").strip().casefold()
    if not s:
        return ""
    # Uniformiza separadores para aceitar pequenas variações como
    # "suporte resistencia", "suporte_resistencia" e "suporte-resistencia".
    return re.sub(r"[^a-z0-9]+", "", s)


def _collect_signal_source_candidates(*containers: object) -> list[str]:
    keys = (
        "source",
        "source_name",
        "strategy",
        "strategy_name",
        "provider",
        "provider_name",
        "channel",
        "group",
        "name",
        "origin",
        "tag",
        "fonte",
        "fonte_sinal",
        "signal_source",
        "signal_source_name",
    )
    seen: set[str] = set()
    candidates: list[str] = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        for key in keys:
            val = container.get(key)
            txt = str(val).strip() if val is not None else ""
            if not txt:
                continue
            dedupe_key = txt.casefold()
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            candidates.append(txt)
    return candidates


def _beep_result(result: str) -> None:
    r = str(result or "").strip().lower()
    if r not in ("win", "loss"):
        return
    n = 2 if r == "win" else 3
    freq = 1300 if r == "win" else 900
    logger.info("Som: %s (%d bipes)", r.upper(), int(n))
    if winsound is None:
        try:
            for _ in range(int(n)):
                print("\a", end="", flush=True)
                time.sleep(0.12)
        except Exception:
            pass
        return
    try:
        for _ in range(int(n)):
            winsound.Beep(int(freq), 220)  # type: ignore[attr-defined]
            time.sleep(0.12)
    except Exception:
        pass


def _prompt_manual_result(trade_id: str, symbol: str, direction: str, timeout_seconds: float) -> str | None:
    try:
        import tkinter as tk
    except Exception:
        return None

    try:
        try:
            if winsound is not None:
                for _ in range(2):
                    winsound.Beep(1600, 260)  # type: ignore[attr-defined]
                    time.sleep(0.08)
                    winsound.Beep(900, 260)  # type: ignore[attr-defined]
                    time.sleep(0.08)
            else:
                for _ in range(4):
                    print("\a", end="", flush=True)
                    time.sleep(0.12)
        except Exception:
            pass

        root = tk.Tk()
        root.title("Confirmar resultado")
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass

        msg = tk.Label(root, text=f"Trade sem resultado detectado.\n{symbol} {direction.upper()}\nID: {trade_id}")
        msg.pack(padx=14, pady=(12, 8))

        remain_var = tk.StringVar(value="")
        remain_lbl = tk.Label(root, textvariable=remain_var)
        remain_lbl.pack(padx=14, pady=(0, 10))

        res: dict[str, str | None] = {"val": None}

        btns = tk.Frame(root)
        btns.pack(padx=14, pady=(0, 12))

        def _set(v: str) -> None:
            res["val"] = v
            try:
                root.destroy()
            except Exception:
                pass

        tk.Button(btns, text="WIN", width=12, command=lambda: _set("win")).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="LOSS", width=12, command=lambda: _set("loss")).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="Ignorar", width=12, command=lambda: _set(None)).pack(side=tk.LEFT, padx=6)

        start = time.monotonic()

        def _tick() -> None:
            rem = float(timeout_seconds) - float(time.monotonic() - start)
            if rem <= 0:
                try:
                    root.destroy()
                except Exception:
                    pass
                return
            remain_var.set(f"Tempo para responder: {int(rem)}s")
            try:
                root.after(250, _tick)
            except Exception:
                pass

        try:
            root.after(0, _tick)
        except Exception:
            pass

        try:
            root.update_idletasks()
            w = root.winfo_width()
            h = root.winfo_height()
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            x = int((sw - w) / 2)
            y = int((sh - h) / 2)
            root.geometry(f"+{x}+{y}")
        except Exception:
            pass

        root.mainloop()
        v = res.get("val")
        return str(v) if v in ("win", "loss") else None
    except Exception:
        return None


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

    ui = sub.add_parser("ui", help="Abre a interface gráfica (Windows)")

    gui = sub.add_parser("gui", help="Roda o robô via visão computacional + automação (IQ Option)")
    gui.add_argument("--dry-run", action="store_true")
    gui.add_argument("--no-alerts", action="store_true", help="Ignora detecção/abertura de alertas")

    api = sub.add_parser("api", help="Monitora preços via API e executa cliques no IQ Option")
    api.add_argument("--dry-run", action="store_true")
    api.add_argument("--ping", action="store_true", help="Imprime preços da API no console continuamente")
    api.add_argument("--ping-interval", type=float, default=1.0, help="Intervalo (s) do ping de preço")
    api.add_argument("--asset-step-delay", type=float, default=None, help="Atraso (s) antes/depois de cada clique ao abrir ativo (padrão: gui.click_delay_seconds)")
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
    asset_cycle.add_argument("--stage-delay", type=float, default=0.0, help="Atraso (s) entre etapas (debug)")
    asset_cycle.add_argument("--debug", action="store_true", help="Loga coordenadas e pausa por etapa (debug)")
    asset_cycle.add_argument("--panel", action="store_true", help="Inclui ativos vindos do painel (api.panel)")
    asset_cycle.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    asset_open = sub.add_parser(
        "asset-open",
        help="Abre um ativo na IQ Option e confirma por OCR (teste)",
    )
    asset_open.add_argument("--symbol", type=str, required=True, help="Símbolo IQ (ex: NZDCAD ou NZD/CAD)")
    asset_open.add_argument("--panel-price", type=float, default=None, help="Preço vindo do painel (simulação/diagnóstico)")
    asset_open.add_argument("--step-delay", type=float, default=0.0, help="Atraso (s) antes/depois de cada clique")
    asset_open.add_argument("--stage-delay", type=float, default=0.0, help="Atraso (s) entre etapas (debug)")
    asset_open.add_argument("--after-delay", type=float, default=0.0, help="Atraso (s) após selecionar (debug)")
    asset_open.add_argument("--direction", type=str, choices=["call", "put"], default=None, help="Se definido, espera toque e executa trade")
    asset_open.add_argument("--touch-timeout", type=float, default=120.0, help="Tempo máx (s) aguardando toque (quando --direction for usado)")
    asset_open.add_argument("--touch-log-interval", type=float, default=1.0, help="Intervalo (s) entre logs durante espera do toque")
    asset_open.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis durante espera do toque (pode clicar/scroll)")
    asset_open.add_argument("--timeout", type=float, default=5.0, help="Tempo máx (s) aguardando confirmação OCR")
    asset_open.add_argument("--debug", action="store_true", help="Loga coordenadas e pausa por etapa (debug)")
    asset_open.add_argument("--ocr", action="store_true", help="Confirma ativo por OCR (pode falhar)")
    asset_open.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

    arm_vision = sub.add_parser(
        "arm-vision",
        help="Arma por proximidade no preço da API e executa trade por toque visual (suporte/resistência)",
    )
    arm_vision.add_argument("--symbol", type=str, default=None, help="Símbolo IQ (ex: USD/CAD)")
    arm_vision.add_argument("--target-price", type=float, default=None, help="Preço alvo (simulando painel)")
    arm_vision.add_argument("--from-levels", action="store_true", help="Usa api.triggers (derivados de api.levels)")
    arm_vision.add_argument("--iq-symbol", type=str, default=None, help="Filtra por iq_symbol (quando --from-levels)")
    arm_vision.add_argument("--price-tolerance", type=float, default=None, help="Tolerância (abs) no preço para armar (padrão: api.price.touch_tolerance)")
    arm_vision.add_argument("--poll-interval", type=float, default=None, help="Intervalo (s) de consulta do preço (padrão: api.price.poll_interval_seconds)")
    arm_vision.add_argument("--price-timeout", type=float, default=300.0, help="Tempo máx (s) esperando proximidade")
    arm_vision.add_argument("--asset-step-delay", type=float, default=None, help="Atraso (s) antes/depois de cada clique ao abrir ativo")
    arm_vision.add_argument("--asset-stage-delay", type=float, default=None, help="Atraso (s) entre etapas ao abrir ativo")
    arm_vision.add_argument("--touch-timeout", type=float, default=180.0, help="Tempo máx (s) aguardando toque visual")
    arm_vision.add_argument("--touch-log-interval", type=float, default=1.0, help="Intervalo (s) entre logs durante espera do toque")
    arm_vision.add_argument("--auto-adjust", action="store_true", help="Tenta tornar linhas visíveis (pode clicar/scroll)")
    arm_vision.add_argument("--continuous", action="store_true", help="Após operar, continua monitorando e buscando novo armamento")
    arm_vision.add_argument("--max-trades", type=int, default=0, help="Quantidade máxima de operações (0=infinito)")
    arm_vision.add_argument("--debug", action="store_true", help="Log detalhado")
    arm_vision.add_argument("--debug-top", type=int, default=0, help="Quantidade de candidatos (delta) para imprimir quando --debug (0=todos)")
    arm_vision.add_argument("--dry-run", action="store_true", help="Só imprime (não clica)")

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

    mt5 = sub.add_parser("mt5-monitor", help="Monitora sinais vindos do MetaTrader 5 via HTTP")
    mt5.add_argument("--port", type=int, default=8080, help="Porta para o servidor local")
    mt5.add_argument("--bridge-path", type=str, default=None, help="Caminho para a pasta Files do MT4/MT5")
    mt5.add_argument("--asset-step-delay", type=float, default=None)
    mt5.add_argument("--asset-stage-delay", type=float, default=None)
    mt5.add_argument("--touch-timeout", type=float, default=180.0)
    mt5.add_argument("--auto-adjust", action="store_true")
    mt5.add_argument("--dry-run", action="store_true")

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

    if args.cmd == "mt5-monitor":
        import time
        import os
        import json
        from pathlib import Path
        from .mt5_server import Mt5SignalServer
        
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))

        # --- PASSO 0: Verificação de Licença Antes de Iniciar ---
        logger.info("CopyTrader: Validando licença do robô...")
        if not bot._check_license():
            logger.error("CopyTrader: >>> ACESSO NEGADO <<< Licença inválida ou expirada.")
            logger.error("O monitoramento não será iniciado. Verifique o Robot ID no painel.")
            return

        # --- NOVO: Carrega configuração remota (WebSocket/Preços) ---
        # Agora o robô busca ws_config e price_config centralizadamente
        remote_cfg = bot._fetch_remote_config()

        # 1. Tenta iniciar o servidor HTTP (como backup)
        server = Mt5SignalServer(port=int(args.port))
        
        # 2. Configura monitoramento por arquivo (Busca Automática ou Manual)
        def find_mt_dirs():
            manual = getattr(args, "bridge_path", None)
            if manual:
                p = Path(manual)
                if (p / "MQL5" / "Files").exists():
                    return [p / "MQL5" / "Files"]
                if (p / "MQL4" / "Files").exists():
                    return [p / "MQL4" / "Files"]
                return [p]

            base = Path(os.path.expanduser("~")) / "AppData" / "Roaming" / "MetaQuotes" / "Terminal"
            if not base.exists():
                return []
            
            # Encontra todas as pastas MQL4/Files e MQL5/Files e ordena pela data de modificação
            folders_mql4 = list(base.glob("*/MQL4/Files"))
            folders_mql5 = list(base.glob("*/MQL5/Files"))
            all_folders = sorted(folders_mql4 + folders_mql5, key=lambda x: x.stat().st_mtime, reverse=True)
            return all_folders

        # Variáveis globais de monitoramento
        all_dirs = []
        pusher_client = None
        trade_lock = threading.Lock()
        last_license_check = time.time()
        pause_trading = False
        recent_events: dict[str, float] = {}
        recent_events_order: list[str] = []
        last_batch_signal_ts: float | None = None
        last_batch_set_at: float = 0.0
        last_live_cfg = config
        pending_arm: dict[str, object] | None = None

        def _clear_pending_signals():
            """Remove todos os arquivos de sinal pendentes para evitar trades atrasados."""
            for d in all_dirs:
                if not d.exists(): continue
                for sig_file in d.iterdir():
                    if sig_file.is_dir(): continue
                    fname = sig_file.name.lower()
                    if ".signal" in fname or "signal" in fname:
                        try:
                            sig_file.unlink()
                            logger.info("Sinal descartado (Trade em andamento ou finalizado): %s", sig_file.name)
                        except Exception:
                            pass

        asset_step_delay = getattr(args, "asset_step_delay", None)
        asset_stage_delay = getattr(args, "asset_stage_delay", None)

        def process_signal(data: dict):
            nonlocal last_license_check, pause_trading, last_live_cfg, pending_arm
            
            # Verificação de licença a cada 5 minutos (300 segundos)
            now_ts = time.time()
            if now_ts - last_license_check >= 300.0:
                logger.info("MT5: Revalidando licença periódica (5 min)...")
                if not bot._check_license():
                    logger.error("MT5: Licença expirou ou é inválida durante a execução. Desligando robô.")
                    # Atualiza o estado da estratégia para desligado
                    from .ui import ConfigTomlEditor
                    editor = ConfigTomlEditor("config.toml")
                    editor.save_strategy_state_kv({"enabled": False})
                    # O robô vai parar de processar novos sinais até ser religado
                    return
                last_license_check = now_ts

            if pause_trading:
                logger.warning("MT5 sinal IGNORADO: robô pausado (trade sem resultado confirmado).")
                _clear_pending_signals()
                return

            try:
                symbol0 = str(data.get("symbol") or "").strip().upper()
                direction0 = str(data.get("direction") or "").strip().lower()
                timeframe0 = str(data.get("timeframe") or "").strip().upper()
                expiry0 = str(data.get("expiry") or "").strip()
                ts0 = str(data.get("timestamp") or "").strip()
                event_key = f"{symbol0}|{direction0}|{timeframe0}|{expiry0}|{ts0}"
                now_ev = time.monotonic()
                last_ev = recent_events.get(event_key)
                if last_ev is not None and (now_ev - float(last_ev)) < 3.0:
                    logger.warning("MT5 sinal DUPLICADO ignorado: %s", event_key)
                    _clear_pending_signals()
                    return
                recent_events[event_key] = float(now_ev)
                recent_events_order.append(event_key)
                if len(recent_events_order) > 250:
                    old = recent_events_order.pop(0)
                    recent_events.pop(old, None)
                if len(recent_events_order) > 10:
                    cutoff = now_ev - 180.0
                    while recent_events_order:
                        k0 = recent_events_order[0]
                        t0 = recent_events.get(k0)
                        if t0 is None or float(t0) < cutoff:
                            recent_events_order.pop(0)
                            recent_events.pop(k0, None)
                            continue
                        break
            except Exception:
                pass

            # Se já houver um trade em andamento, ignora este sinal e limpa os arquivos
            if not trade_lock.acquire(blocking=False):
                logger.warning("MT5 sinal IGNORADO: O robô já está processando um trade.")
                _clear_pending_signals()
                return

            try:
                orig_gui = bot._gui
                gui_overridden = False
                signal_envelope = data if isinstance(data, dict) else {}
                # Se o sinal vier do WebSocket (Nuvem), os dados podem estar dentro de 'signal'
                if "signal" in data and isinstance(data["signal"], dict):
                    source_info = data.get("source", "cloud/websocket")
                    data = data["signal"]
                    data["source"] = source_info

                symbol = str(data.get("symbol", "")).strip()
                direction = str(data.get("direction", "")).strip().lower()
                action = str(data.get("action", "execute")).strip().lower()
                sig_ts_raw = data.get("timestamp")
                if sig_ts_raw is None:
                    sig_ts_raw = data.get("ts")
                sig_ts: float | None = None
                try:
                    if sig_ts_raw is not None and str(sig_ts_raw).strip():
                        sig_ts = float(str(sig_ts_raw).strip())
                except Exception:
                    sig_ts = None
                
                # Normalização de direção (call/put/buy/sell/up/down)
                if direction in ("buy", "up"): direction = "call"
                if direction in ("sell", "down"): direction = "put"
                
                if action == "ping":
                    # Verifica se o robô deve ignorar pings
                    if getattr(config.gui, "ignore_pings", False):
                        return
                    logger.info("MT5 sinal: PING recebido (via %s) - %s", data.get("source", "rede"), symbol)
                    return

                if not symbol or direction not in ("call", "put"):
                    logger.warning("MT5 sinal: Dados inválidos ou direção não suportada: %s", data)
                    return

                def _tf_to_expiry(tf: str) -> tuple[int, str] | None:
                    s = str(tf or "").strip().lower()
                    if not s:
                        return None
                    s = s.replace(" ", "")
                    if s.startswith("m"):
                        s = s[1:]
                    if s.endswith("m"):
                        s = s[:-1]
                    try:
                        n = int(float(s))
                    except Exception:
                        return None
                    if n in (1, 5, 15):
                        return int(n * 60), f"{n}M"
                    return None

                def _resolve_signal_expiry_seconds() -> int:
                    pick = _tf_to_expiry(tf_raw)
                    if pick is not None:
                        return int(pick[0])
                    try:
                        val = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                        if val > 0:
                            return val
                    except Exception:
                        pass
                    try:
                        val = int(getattr(config, "order_duration_seconds", 0) or 0)
                        if val > 0:
                            return val
                    except Exception:
                        pass
                    return 60

                tf_raw = str(data.get("timeframe") or data.get("tf") or "").strip()
                skip_signal_age_check = False
                if pending_arm is not None and action == "execute":
                    try:
                        pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                        pending_timeframe = str(pending_arm.get("timeframe") or "").strip().upper()
                        incoming_symbol = str(symbol or "").strip().upper()
                        incoming_timeframe = str(tf_raw or "").strip().upper()
                        same_pending_symbol = incoming_symbol == pending_symbol
                        same_pending_timeframe = (
                            not incoming_timeframe
                            or not pending_timeframe
                            or incoming_timeframe == pending_timeframe
                        )
                        skip_signal_age_check = same_pending_symbol and same_pending_timeframe
                    except Exception:
                        skip_signal_age_check = False

                try:
                    now_epoch = float(time.time())
                    if sig_ts is not None:
                        try:
                            max_age = float(getattr(getattr(last_live_cfg, "gui", None), "signal_max_age_seconds", 20.0) or 20.0)
                        except Exception:
                            max_age = 20.0
                        signal_age = float(now_epoch - float(sig_ts))
                        if signal_age > float(max_age):
                            if skip_signal_age_check:
                                logger.info(
                                    "MT5 sinal EXECUTE: ignorando expire de %.1fs porque ha ARM pendente para %s %s.",
                                    float(max_age),
                                    str(symbol or "").strip().upper(),
                                    str(tf_raw or "").strip().upper() or "-",
                                )
                            else:
                                logger.warning(
                                    "MT5 sinal IGNORADO: sinal expirado (age=%.1fs > %.1fs): %s %s ts=%s",
                                    float(signal_age),
                                    float(max_age),
                                    symbol,
                                    direction,
                                    str(sig_ts_raw),
                                )
                                _clear_pending_signals()
                                return
                        if last_batch_signal_ts is not None and int(float(sig_ts)) == int(float(last_batch_signal_ts)):
                            logger.warning(
                                "MT5 sinal IGNORADO: lote de sinais (timestamp) já consumido: %s %s ts=%s",
                                symbol,
                                direction,
                                str(sig_ts_raw),
                            )
                            _clear_pending_signals()
                            return
                except Exception:
                    pass
                
                # Verificação de mercado aberto é feita no painel antes de enviar o sinal.

                live_cfg = None
                try:
                    live_cfg = load_config(args.config)
                    if live_cfg is not None:
                        last_live_cfg = live_cfg
                except Exception:
                    live_cfg = None

                cfg_use = live_cfg or last_live_cfg or config

                if cfg_use is not None:
                    try:
                        source_filter = str(
                            getattr(cfg_use.strategy_state, "signal_source_filter", "") or ""
                        ).strip()
                        if source_filter:
                            candidates = _collect_signal_source_candidates(signal_envelope, data)
                            wanted_raw = source_filter.casefold()
                            wanted_norm = _normalize_source_token(source_filter)
                            matched = any(
                                (wanted_raw and wanted_raw in cand.casefold())
                                or (wanted_norm and wanted_norm in _normalize_source_token(cand))
                                for cand in candidates
                            )
                            if not matched:
                                logger.warning(
                                    "MT5 sinal IGNORADO: filtro de fonte='%s' nao bateu com %s",
                                    source_filter,
                                    candidates or ["<sem fonte>"],
                                )
                                _clear_pending_signals()
                                return
                    except Exception:
                        pass
                    try:
                        pref = str(getattr(cfg_use.strategy_state, "timeframe_preference", "auto") or "auto").lower()
                        pick = None
                        if pref == "auto":
                            pick = _tf_to_expiry(tf_raw)
                        elif pref in ("m1", "m5", "m15"):
                            pick = _tf_to_expiry(pref)
                        if pick is not None:
                            secs, label = pick
                            bot._gui = dataclasses.replace(
                                bot._gui,
                                expiry_seconds=int(secs),
                                expiry_label=str(label),
                                expiry_auto_select=True,
                            )
                            gui_overridden = True
                            logger.info(
                                "MT5: tempo da operação=%s -> expiração=%ss (%s)",
                                (pref if pref != "auto" else tf_raw or "-"),
                                int(secs),
                                str(label),
                            )
                        else:
                            logger.info(
                                "MT5: tempo da operação=%s (timeframe_sinal=%s) -> mantendo expiração atual (%ss)",
                                str(pref),
                                (tf_raw or "-"),
                                int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                            )
                    except Exception:
                        pass
                    try:
                        st_live2 = cfg_use.strategy_state
                        if bool(getattr(st_live2, "first_half_hour_only", False)):
                            now_min = int(datetime.datetime.now().minute)
                            if now_min >= 30:
                                logger.warning(
                                    "MT5 sinal IGNORADO: filtro 30min/h ativo (minuto=%d).", int(now_min)
                                )
                                _clear_pending_signals()
                                return
                    except Exception:
                        pass
                    try:
                        st_live = cfg_use.strategy_state
                        prof = float(st_live.session_profit)
                        stop_win = st_live.stop_win_target
                        stop_loss = st_live.stop_loss_target
                        stop_hit = False
                        if stop_win is not None and prof >= float(stop_win):
                            stop_hit = True
                        if stop_loss is not None and prof <= -abs(float(stop_loss)):
                            stop_hit = True
                        if stop_hit:
                            logger.warning(
                                "MT5 sinal IGNORADO: meta stop atingida (session_profit=%.2f).", float(prof)
                            )
                            _clear_pending_signals()
                            return
                    except Exception:
                        pass

                now_mono = time.monotonic()
                if pending_arm is not None:
                    try:
                        pending_deadline = float(pending_arm.get("deadline_monotonic", 0.0) or 0.0)
                    except Exception:
                        pending_deadline = 0.0
                    if pending_deadline > 0.0 and now_mono >= pending_deadline:
                        pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                        pending_trade_id = str(pending_arm.get("trade_id") or "").strip()
                        pending_tf = str(pending_arm.get("timeframe") or "").strip().upper()
                        logger.warning(
                            "MT5 sinal ARM CANCELADO: timeout aguardando EXECUTE para %s %s.",
                            pending_symbol,
                            pending_tf or "-",
                        )
                        try:
                            bot._panel_emit(
                                "trade_result",
                                {
                                    "trade_id": pending_trade_id,
                                    "iq_symbol": pending_symbol,
                                    "direction": str(pending_arm.get("direction") or "").strip().lower(),
                                    "result": "cancelled",
                                    "is_gale": False,
                                    "status": "cancelado / timeout_execute",
                                    "lucro": 0.0,
                                },
                            )
                        except Exception:
                            pass
                        pending_arm = None
                        _clear_pending_signals()

                if pending_arm is not None:
                    pending_symbol = str(pending_arm.get("symbol") or "").strip().upper()
                    pending_direction = str(pending_arm.get("direction") or "").strip().lower()
                    pending_timeframe = str(pending_arm.get("timeframe") or "").strip().upper()
                    pending_trade_id = str(pending_arm.get("trade_id") or "").strip()
                    incoming_symbol = str(symbol or "").strip().upper()
                    incoming_timeframe = str(tf_raw or "").strip().upper()
                    same_pending_symbol = incoming_symbol == pending_symbol
                    same_pending_timeframe = (
                        not incoming_timeframe
                        or not pending_timeframe
                        or incoming_timeframe == pending_timeframe
                    )
                    if action == "arm" and same_pending_symbol and same_pending_timeframe:
                        wait_expiry_seconds = int(max(60, _resolve_signal_expiry_seconds()))
                        wait_timeout_seconds = int(wait_expiry_seconds + 60)
                        pending_arm["deadline_monotonic"] = float(time.monotonic()) + float(wait_timeout_seconds)
                        pending_arm["expiry_seconds"] = int(wait_expiry_seconds)
                        if incoming_timeframe:
                            pending_arm["timeframe"] = incoming_timeframe
                        if direction in {"call", "put"}:
                            pending_arm["direction"] = direction
                        logger.info(
                            "MT5 sinal ARM RENOVADO: aguardando EXECUTE de %s %s por ate %ds (direcao=%s).",
                            pending_symbol,
                            incoming_timeframe or pending_timeframe or "-",
                            int(wait_timeout_seconds),
                            str(pending_arm.get("direction") or "").strip().lower() or "-",
                        )
                        try:
                            bot._panel_emit(
                                "trade_step",
                                {
                                    "step": "signal_rearmed",
                                    "trade_id": pending_trade_id,
                                    "iq_symbol": pending_symbol,
                                    "direction": str(pending_arm.get("direction") or "").strip().lower(),
                                    "execute_timeout_seconds": float(wait_timeout_seconds),
                                    "expiry_seconds": float(wait_expiry_seconds),
                                },
                            )
                        except Exception:
                            pass
                        _clear_pending_signals()
                        return
                    if action != "execute":
                        logger.warning(
                            "MT5 sinal IGNORADO: aguardando EXECUTE pendente para %s %s.",
                            pending_symbol,
                            pending_timeframe or "-",
                        )
                        _clear_pending_signals()
                        return
                    if symbol.upper() != pending_symbol:
                        logger.warning(
                            "MT5 sinal EXECUTE IGNORADO: aguardando EXECUTE de %s, recebido %s.",
                            pending_symbol,
                            symbol.upper(),
                        )
                        _clear_pending_signals()
                        return
                    if pending_direction in {"call", "put"} and direction != pending_direction:
                        logger.warning(
                            "MT5 sinal EXECUTE IGNORADO: direcao divergente para %s (esperado=%s recebido=%s).",
                            pending_symbol,
                            pending_direction,
                            direction,
                        )
                        _clear_pending_signals()
                        return
                    trade_id = pending_trade_id or f"trd_{uuid.uuid4().hex[:8]}"
                else:
                    trade_id = f"trd_{uuid.uuid4().hex[:8]}"

                logger.info("MT5 sinal: %s %s %s", symbol, direction, action)

                try:
                    now_epoch2 = float(time.time())
                    if sig_ts is not None:
                        last_batch_signal_ts = float(sig_ts)
                        last_batch_set_at = float(now_epoch2)
                    else:
                        if (now_epoch2 - float(last_batch_set_at)) > 5.0:
                            last_batch_signal_ts = float(now_epoch2)
                            last_batch_set_at = float(now_epoch2)
                except Exception:
                    pass
                
                if action == "arm":
                    # Limpa sinais que possam ter acumulado antes de começar a preparação.
                    _clear_pending_signals()

                    # ARM prepara somente o ativo atual, valor, tempo e botão +.
                    ok_open = bot._open_asset(symbol, step_delay_seconds=asset_step_delay, stage_delay_seconds=asset_stage_delay)
                    if not ok_open:
                        logger.warning("MT5 sinal IGNORADO: não foi possível abrir o ativo (fechado/indisponível): %s", symbol)
                        _clear_pending_signals()
                        return

                    time.sleep(1.0)
                    active_asset = bot._get_active_asset_name()
                    if active_asset:
                        logger.info("Ativo detectado na tela (Informativo): %s", active_asset)

                    try:
                        prepared_stake = float(bot._prepare_trade())
                        wait_expiry_seconds = int(max(60, _resolve_signal_expiry_seconds()))
                        wait_timeout_seconds = int(wait_expiry_seconds + 60)
                        pending_arm = {
                            "trade_id": trade_id,
                            "symbol": symbol.upper(),
                            "direction": direction,
                            "timeframe": str(tf_raw or "").strip().upper(),
                            "expiry_seconds": int(wait_expiry_seconds),
                            "deadline_monotonic": float(time.monotonic()) + float(wait_timeout_seconds),
                            "stake": float(prepared_stake),
                        }
                        bot._panel_emit(
                            "trade_step",
                            {
                                "step": "signal_armed",
                                "trade_id": trade_id,
                                "iq_symbol": symbol,
                                "direction": direction,
                                "stake": float(prepared_stake),
                                "expiry_seconds": float(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0),
                                "execute_timeout_seconds": float(wait_timeout_seconds),
                            },
                        )
                    except RuntimeError as e:
                        if "expiry_option_unavailable:" in str(e):
                            reason = str(e).strip()
                            logger.warning(
                                "MT5 sinal ARM IGNORADO: não foi possível preparar a expiração (%s).",
                                reason,
                            )
                            _clear_pending_signals()
                            return
                        raise
                    logger.info(
                        "MT5 sinal ARM: ativo preparado e aguardando EXECUTE de %s por ate %ds.",
                        symbol.upper(),
                        int(wait_timeout_seconds),
                    )
                    _clear_pending_signals()
                    return

                if action != "arm":
                    if pending_arm is None:
                        # Sem ARM pendente, qualquer sinal não-ARM executa o fluxo completo.
                        _clear_pending_signals()
                        ok_open = bot._open_asset(symbol, step_delay_seconds=asset_step_delay, stage_delay_seconds=asset_stage_delay)
                        if not ok_open:
                            logger.warning("MT5 sinal IGNORADO: não foi possível abrir o ativo (fechado/indisponível): %s", symbol)
                            _clear_pending_signals()
                            return

                        time.sleep(1.0)
                        active_asset = bot._get_active_asset_name()
                        if active_asset:
                            logger.info("Ativo detectado na tela (Informativo): %s", active_asset)
                    else:
                        logger.info(
                            "MT5 sinal EXECUTE: ativo ja preparado no modo ARM para %s; realizando somente CALL/PUT.",
                            str(pending_arm.get("symbol") or "").strip().upper(),
                        )

                    bot._panel_emit("trade_opened", {
                        "trade_id": trade_id,
                        "iq_symbol": symbol,
                        "direction": direction,
                        "status": "aberto",
                        "is_gale": False
                    })

                    if pending_arm is not None:
                        logger.info(
                            "MT5 sinal EXECUTE: reutilizando ARM pendente de %s %s.",
                            str(pending_arm.get("symbol") or "").strip().upper(),
                            str(pending_arm.get("timeframe") or "").strip().upper() or "-",
                        )
                    # 1. Tenta ler o horário de término no menu de expiração
                    finish_time = bot._find_expiry_finish_time(bot._gui)
                    
                    # Executa o Trade
                    stake_used = None
                    payout_rate = None
                    if live_cfg is None:
                        try:
                            live_cfg = load_config(args.config)
                        except Exception:
                            live_cfg = None
                    if live_cfg is not None:
                        try:
                            payout_rate = float(live_cfg.payout or 0.85)
                        except Exception:
                            payout_rate = 0.85
                        try:
                            stake_used = float(live_cfg.gui.stake_value)
                        except Exception:
                            stake_used = None
                        try:
                            st_now = live_cfg.strategy_state
                            if st_now.enabled:
                                stake_used = float(st_now.current_stake)
                        except Exception:
                            pass

                    try:
                        if pending_arm is not None:
                            armed_stake = pending_arm.get("stake")
                            stake_used = float(armed_stake) if armed_stake is not None else None
                            bot._apply_trade_expiry()
                            bot._click_trade_direction(direction, stake_value=stake_used)
                        else:
                            stake_used = float(bot._execute_trade(direction))
                    except RuntimeError as e:
                        if "expiry_option_unavailable:" in str(e):
                            reason = str(e).strip()
                            logger.warning(
                                "MT5 sinal IGNORADO: não foi possível selecionar a expiração (%s). Trade cancelado.",
                                reason,
                            )
                            try:
                                bot._panel_emit(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": "cancelled",
                                        "is_gale": False,
                                        "status": f"cancelado / {reason}",
                                        "lucro": 0.0,
                                    },
                                )
                            except Exception:
                                pass
                            _clear_pending_signals()
                            return
                        raise
                    pending_arm = None
                    trade_open_dt = datetime.datetime.now()
                    
                    # 2. Busca ativa por Balão ou Cronômetro Vermelho
                    logger.info("MT5: Iniciando monitoramento IMEDIATO (Balão/Top Timer)...")
                    
                    result = None
                    start_wait = time.monotonic()
                    attempt = 0
                    timer_was_red = False
                    expected_dur = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                    if expected_dur <= 0:
                        expected_dur = int(getattr(config, "order_duration_seconds", 0) or 0)
                    if expected_dur <= 0:
                        expected_dur = 300
                    grace_after_expiry = 120
                    max_wait = int(max(120, min(1800, expected_dur + grace_after_expiry)))
                    end_deadline = float(start_wait) + float(max_wait)
                    last_timer_txt = None
                    red_hits = 0
                    red_lost_hits = 0
                    red_started_at = 0.0
                    result_phase_started_at = 0.0
                    result_phase = False
                    last_status_log_at = 0.0
                    
                    while time.monotonic() < end_deadline:
                        attempt += 1
                        
                        # NOVO: Ping do cronômetro no console (se ROI configurado)
                        timer_txt = bot._read_timer_text()
                        if timer_txt and timer_txt != last_timer_txt:
                            last_timer_txt = timer_txt
                            logger.info("MT5: Cronômetro detectado: %s", timer_txt)
                        elapsed = time.monotonic() - start_wait

                        try:
                            is_red = bool(bot._detect_top_timer_is_red())
                        except Exception:
                            is_red = False
                        if is_red:
                            red_hits += 1
                            red_lost_hits = 0
                            if (not timer_was_red) and red_hits >= 2:
                                timer_was_red = True
                                if red_started_at <= 0.0:
                                    red_started_at = float(time.monotonic())
                                logger.info("MT5: Cronômetro superior está VERMELHO (contagem regressiva).")
                        else:
                            red_hits = 0
                            if timer_was_red:
                                red_lost_hits += 1
                        red_ready = bool(timer_was_red) and (red_started_at > 0.0) and ((time.monotonic() - float(red_started_at)) >= 30.0)
                        trade_over = elapsed >= float(expected_dur)
                        if (not result_phase) and (time.monotonic() - float(last_status_log_at)) >= 30.0:
                            last_status_log_at = float(time.monotonic())
                            rem = max(0, int(float(expected_dur) - float(elapsed)))
                            if timer_was_red and red_started_at > 0.0 and (not red_ready):
                                waited = max(0, int(time.monotonic() - float(red_started_at)))
                                logger.info(
                                    "MT5: Vermelho detectado. Aguardando janela mínima (30s). waited=%ds faltam=%ds p/ habilitar verificação.",
                                    int(waited),
                                    max(0, 30 - int(waited)),
                                )
                            elif not timer_was_red:
                                logger.info("MT5: Aguardando cronômetro ficar vermelho... faltam~%ds p/ expiração.", int(rem))
                        if (not result_phase) and (red_ready or trade_over):
                            result_phase = True
                            result_phase_started_at = float(time.monotonic())
                            if trade_over and (not timer_was_red):
                                logger.warning(
                                    "MT5: Tempo máximo do trade atingido (expiração=%ds) sem detectar cronômetro vermelho. Iniciando verificação de resultado...",
                                    int(expected_dur),
                                )
                            else:
                                logger.info("MT5: Janela de verificação habilitada (vermelho>=30s ou expiração atingida).")

                        if result_phase:
                            visual_res = bot._detect_visual_result(bot._gui)
                            if visual_res:
                                logger.info("MT5: Balão detectado (%s) na tentativa %d.", visual_res.upper(), attempt)
                                result = visual_res
                                break
                            if (time.monotonic() - float(result_phase_started_at)) >= 70.0:
                                break
                        
                        if attempt % 5 == 0:
                            logger.info("MT5: Monitorando trade... (%ds decorridos)", int(time.monotonic() - start_wait))
                            
                        if result_phase:
                            sleep_s = 1.0
                        elif timer_was_red or is_red:
                            sleep_s = 1.0
                        else:
                            sleep_s = 2.0
                        time.sleep(float(sleep_s))

                    if not result:
                        try:
                            tag = f"{trade_id}_t{int(time.time())}"
                            res_dbg = bot._detect_result_balloon_cv_only(bot._gui, debug_tag=tag)
                            if res_dbg:
                                result = res_dbg
                        except Exception:
                            pass

                    if not result:
                        try:
                            g = bot._gui
                            hist_roi = getattr(g, "trading_history_roi", None)
                            if g.trading_history_click is not None and hist_roi is not None:
                                tag = f"{trade_id}_hist_t{int(time.time())}"
                                hist = bot._detect_last_trade_from_history_roi(g, debug_tag=tag)
                                if isinstance(hist, dict):
                                    rr = str(hist.get("result") or "").strip().lower()
                                    txt = str(hist.get("text") or "").upper()
                                    sym_norm = re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())
                                    if rr in ("win", "loss") and (not sym_norm or sym_norm in txt):
                                        logger.info("MT5: Resultado via histórico (%s).", rr.upper())
                                        result = rr
                                    else:
                                        logger.warning("MT5: Histórico não confirmou resultado (result=%s sym_ok=%s).", rr, bool(sym_norm and sym_norm in txt))
                        except Exception:
                            pass

                    if not result:
                        try:
                            g = bot._gui
                            if bool(getattr(g, "manual_result_prompt_enabled", True)):
                                timeout_s = float(getattr(g, "manual_result_prompt_timeout_seconds", 120.0) or 120.0)
                                logger.warning(
                                    "MT5: Resultado não confirmado. Aguardando confirmação manual (até %.0fs)...",
                                    float(timeout_s),
                                )
                                manual = _prompt_manual_result(trade_id, symbol, direction, timeout_s)
                                if manual in ("win", "loss"):
                                    result = manual
                        except Exception:
                            pass

                    if result:
                        _beep_result(result)
                        bot._update_strategy_after_result(result, stake_used=float(stake_used))

                        from .config import load_config

                        updated_cfg = load_config(args.config)
                        st = updated_cfg.strategy_state

                        used = float(stake_used) if stake_used is not None else float(st.current_stake)
                        pr = payout_rate if payout_rate is not None else float(updated_cfg.payout or 0.85)
                        profit_val = (float(used) * float(pr)) if result == "win" else -float(used)

                        bot._panel_emit(
                            "trade_result",
                            {
                                "trade_id": trade_id,
                                "iq_symbol": symbol,
                                "direction": direction,
                                "result": result,
                                "is_gale": False,
                                "status": "fechado / " + result.lower(),
                                "lucro": profit_val,
                                "session_profit": st.session_profit,
                                "stop_win": st.stop_win_target,
                                "stop_loss": st.stop_loss_target,
                            },
                        )

                        try:
                            prof = float(st.session_profit)
                            stop_hit = False
                            if st.stop_win_target is not None and prof >= float(st.stop_win_target):
                                stop_hit = True
                            if st.stop_loss_target is not None and prof <= -abs(float(st.stop_loss_target)):
                                stop_hit = True
                            if stop_hit:
                                logger.warning("MT5: Meta atingida. Ignorando próximos sinais até religar.")
                                _clear_pending_signals()
                                return
                        except Exception:
                            pass

                        if result == "loss":
                            try:
                                live_cfg_after = load_config(args.config)
                                st_after = live_cfg_after.strategy_state
                                gale1_ok = bool(getattr(st_after, "gale1_enabled", True))
                            except Exception:
                                gale1_ok = True

                            if not gale1_ok:
                                logger.info("MT5: LOSS confirmado. Re-entrada (Gale 1) desativada nas estratégias.")
                                return

                            logger.info("MT5: LOSS confirmado. Executando Re-entrada (Gale 1)...")
                            logger.info("MT5 (Gale): mantendo ativo atual (sem reabrir) para Re-entrada.")

                            finish_time_gale = bot._find_expiry_finish_time(bot._gui)

                            bot._panel_emit(
                                "trade_opened",
                                {
                                    "trade_id": trade_id,
                                    "iq_symbol": symbol,
                                    "direction": direction,
                                    "status": "gale 1",
                                    "is_gale": True,
                                    "gale_step": 1,
                                },
                            )

                            stake_gale_used = float(stake_used) if stake_used is not None else None
                            payout_gale = None
                            try:
                                live_cfg_g = load_config(args.config)
                            except Exception:
                                live_cfg_g = None
                            if live_cfg_g is not None:
                                try:
                                    payout_gale = float(live_cfg_g.payout or 0.85)
                                except Exception:
                                    payout_gale = 0.85
                            if stake_gale_used is None:
                                try:
                                    stake_gale_used = float(live_cfg_g.gui.stake_value) if live_cfg_g is not None else None
                                except Exception:
                                    stake_gale_used = None
                            try:
                                stake_gale_used = float(bot._execute_trade(direction, stake_override=stake_gale_used))
                            except RuntimeError as e:
                                if "expiry_option_unavailable:" in str(e):
                                    reason = str(e).strip()
                                    logger.warning(
                                        "MT5 (Gale) CANCELADO: não foi possível selecionar a expiração (%s).",
                                        reason,
                                    )
                                    try:
                                        bot._panel_emit(
                                            "trade_result",
                                            {
                                                "trade_id": trade_id,
                                                "iq_symbol": symbol,
                                                "direction": direction,
                                                "result": "cancelled",
                                                "is_gale": True,
                                                "gale_step": 1,
                                                "status": f"cancelado / {reason}",
                                                "lucro": 0.0,
                                            },
                                        )
                                    except Exception:
                                        pass
                                    _clear_pending_signals()
                                    return
                                raise
                            trade_open_dt_gale = datetime.datetime.now()

                            logger.info(
                                "MT5 (Gale): Iniciando busca ativa IMEDIATA de resultado (Balão/Top Timer)..."
                            )
                            final_res = None
                            start_wait_gale = time.monotonic()
                            attempt_gale = 0
                            timer_was_red_gale = False
                            expected_dur_gale = int(getattr(getattr(bot, "_gui", None), "expiry_seconds", 0) or 0)
                            if expected_dur_gale <= 0:
                                expected_dur_gale = int(getattr(config, "order_duration_seconds", 0) or 0)
                            if expected_dur_gale <= 0:
                                expected_dur_gale = 300
                            grace_after_expiry_gale = 120
                            max_wait_gale = int(max(120, min(1800, expected_dur_gale + grace_after_expiry_gale)))
                            end_deadline_gale = float(start_wait_gale) + float(max_wait_gale)
                            red_hits_gale = 0
                            red_lost_hits_gale = 0
                            red_started_at_gale = 0.0
                            result_phase_started_at_gale = 0.0
                            result_phase_gale = False
                            last_status_log_at_gale = 0.0

                            while time.monotonic() < end_deadline_gale:
                                attempt_gale += 1

                                timer_txt = bot._read_timer_text()
                                if timer_txt:
                                    logger.info("MT5 (Gale): Cronômetro detectado: %s", timer_txt)
                                elapsed_gale = time.monotonic() - start_wait_gale

                                try:
                                    is_red_gale = bool(bot._detect_top_timer_is_red())
                                except Exception:
                                    is_red_gale = False
                                if is_red_gale:
                                    red_hits_gale += 1
                                    red_lost_hits_gale = 0
                                    if (not timer_was_red_gale) and red_hits_gale >= 2:
                                        timer_was_red_gale = True
                                        if red_started_at_gale <= 0.0:
                                            red_started_at_gale = float(time.monotonic())
                                        logger.info("MT5 (Gale): Cronômetro superior está VERMELHO.")
                                else:
                                    red_hits_gale = 0
                                    if timer_was_red_gale:
                                        red_lost_hits_gale += 1
                                red_ready_gale = bool(timer_was_red_gale) and (red_started_at_gale > 0.0) and (
                                    (time.monotonic() - float(red_started_at_gale)) >= 30.0
                                )
                                trade_over_gale = elapsed_gale >= float(expected_dur_gale)
                                if (not result_phase_gale) and (time.monotonic() - float(last_status_log_at_gale)) >= 30.0:
                                    last_status_log_at_gale = float(time.monotonic())
                                    rem = max(0, int(float(expected_dur_gale) - float(elapsed_gale)))
                                    if timer_was_red_gale and red_started_at_gale > 0.0 and (not red_ready_gale):
                                        waited = max(0, int(time.monotonic() - float(red_started_at_gale)))
                                        logger.info(
                                            "MT5 (Gale): Vermelho detectado. Aguardando janela mínima (30s). waited=%ds faltam=%ds p/ habilitar verificação.",
                                            int(waited),
                                            max(0, 30 - int(waited)),
                                        )
                                    elif not timer_was_red_gale:
                                        logger.info("MT5 (Gale): Aguardando cronômetro ficar vermelho... faltam~%ds p/ expiração.", int(rem))
                                if (not result_phase_gale) and (red_ready_gale or trade_over_gale):
                                    result_phase_gale = True
                                    result_phase_started_at_gale = float(time.monotonic())
                                    if trade_over_gale and (not timer_was_red_gale):
                                        logger.warning(
                                            "MT5 (Gale): Tempo máximo do trade atingido (expiração=%ds) sem detectar cronômetro vermelho. Iniciando verificação de resultado...",
                                            int(expected_dur_gale),
                                        )
                                    else:
                                        logger.info("MT5 (Gale): Janela de verificação habilitada (vermelho>=30s ou expiração atingida).")

                                if result_phase_gale:
                                    visual_res_gale = bot._detect_visual_result(bot._gui)
                                    if visual_res_gale:
                                        logger.info(
                                            "MT5 (Gale): Balão detectado (%s) na tentativa %d.",
                                            visual_res_gale.upper(),
                                            attempt_gale,
                                        )
                                        final_res = visual_res_gale
                                        break
                                    if (time.monotonic() - float(result_phase_started_at_gale)) >= 70.0:
                                        break

                                if result_phase_gale:
                                    sleep_s = 1.0
                                elif timer_was_red_gale or is_red_gale:
                                    sleep_s = 1.0
                                else:
                                    sleep_s = 2.0
                                time.sleep(float(sleep_s))

                            if not final_res:
                                try:
                                    tag = f"{trade_id}_g1_t{int(time.time())}"
                                    res_dbg = bot._detect_result_balloon_cv_only(bot._gui, debug_tag=tag)
                                    if res_dbg:
                                        final_res = res_dbg
                                except Exception:
                                    pass

                            if not final_res:
                                try:
                                    g = bot._gui
                                    hist_roi = getattr(g, "trading_history_roi", None)
                                    if g.trading_history_click is not None and hist_roi is not None:
                                        tag = f"{trade_id}_g1_hist_t{int(time.time())}"
                                        hist = bot._detect_last_trade_from_history_roi(g, debug_tag=tag)
                                        if isinstance(hist, dict):
                                            rr = str(hist.get("result") or "").strip().lower()
                                            txt = str(hist.get("text") or "").upper()
                                            sym_norm = re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())
                                            if rr in ("win", "loss") and (not sym_norm or sym_norm in txt):
                                                logger.info("MT5 (Gale): Resultado via histórico (%s).", rr.upper())
                                                final_res = rr
                                            else:
                                                logger.warning(
                                                    "MT5 (Gale): Histórico não confirmou resultado (result=%s sym_ok=%s).",
                                                    rr,
                                                    bool(sym_norm and sym_norm in txt),
                                                )
                                except Exception:
                                    pass

                            if not final_res:
                                try:
                                    g = bot._gui
                                    if bool(getattr(g, "manual_result_prompt_enabled", True)):
                                        timeout_s = float(
                                            getattr(g, "manual_result_prompt_timeout_seconds", 120.0) or 120.0
                                        )
                                        logger.warning(
                                            "MT5 (Gale): Resultado não confirmado. Aguardando confirmação manual (até %.0fs)...",
                                            float(timeout_s),
                                        )
                                        manual = _prompt_manual_result(trade_id, symbol, direction, timeout_s)
                                        if manual in ("win", "loss"):
                                            final_res = manual
                                except Exception:
                                    pass

                            if final_res:
                                _beep_result(final_res)
                                bot._update_strategy_after_result(final_res, stake_used=float(stake_gale_used))

                                updated_cfg = load_config(args.config)
                                st = updated_cfg.strategy_state

                                used_g = (
                                    float(stake_gale_used)
                                    if stake_gale_used is not None
                                    else float(st.current_stake)
                                )
                                pr_g = payout_gale if payout_gale is not None else float(updated_cfg.payout or 0.85)
                                profit_gale = (float(used_g) * float(pr_g)) if final_res == "win" else -float(used_g)

                                bot._panel_emit(
                                    "trade_result",
                                    {
                                        "trade_id": trade_id,
                                        "iq_symbol": symbol,
                                        "direction": direction,
                                        "result": final_res,
                                        "is_gale": True,
                                        "gale_step": 1,
                                        "status": "fechado / " + final_res.lower(),
                                        "lucro": profit_gale,
                                        "session_profit": st.session_profit,
                                        "stop_win": st.stop_win_target,
                                        "stop_loss": st.stop_loss_target,
                                    },
                                )
                            else:
                                try:
                                    updated_cfg = load_config(args.config)
                                    st = updated_cfg.strategy_state
                                    bot._panel_emit(
                                        "trade_result",
                                        {
                                            "trade_id": trade_id,
                                            "iq_symbol": symbol,
                                            "direction": direction,
                                            "result": "unknown",
                                            "is_gale": True,
                                            "gale_step": 1,
                                            "status": "fechado / unknown",
                                            "lucro": 0.0,
                                            "session_profit": st.session_profit,
                                            "stop_win": st.stop_win_target,
                                            "stop_loss": st.stop_loss_target,
                                        },
                                    )
                                except Exception:
                                    pass
                                logger.warning(
                                    "MT5 (Gale): Resultado não confirmado. Gale ignorado e robô liberado para novos sinais."
                                )
                    else:
                        try:
                            from .config import load_config

                            updated_cfg = load_config(args.config)
                            st = updated_cfg.strategy_state
                            bot._panel_emit(
                                "trade_result",
                                {
                                    "trade_id": trade_id,
                                    "iq_symbol": symbol,
                                    "direction": direction,
                                    "result": "unknown",
                                    "is_gale": False,
                                    "status": "fechado / unknown",
                                    "lucro": 0.0,
                                    "session_profit": st.session_profit,
                                    "stop_win": st.stop_win_target,
                                    "stop_loss": st.stop_loss_target,
                                },
                            )
                        except Exception:
                            pass
                        logger.warning(
                            "MT5: Resultado não confirmado. Trade ignorado e robô liberado para novos sinais."
                        )
                
                # FIM DO CICLO: Limpa qualquer sinal que tenha chegado durante a operação
                _clear_pending_signals()
                
            except Exception as e:
                logger.error("Erro ao processar sinal: %s", e)
                # Em caso de erro, também limpa para não entrar em loop de erro com o mesmo sinal
                _clear_pending_signals()
            finally:
                try:
                    if gui_overridden:
                        bot._gui = orig_gui
                except Exception:
                    pass
                # O release só acontece aqui, garantindo que o robô ignore sinais 
                # durante todo o processo (incluindo leitura do histórico)
                trade_lock.release()

        # Inicia o servidor HTTP de backup
        server.start(process_signal)

        # --- NOVO: Inicialização do Pusher (Configuração Dinâmica via API) ---
        if config.api.pusher.enabled:
            if not remote_cfg:
                logger.error("CopyTrader: >>> ERRO DE AUTENTICAÇÃO <<<")
                logger.error("Não foi possível validar sua API Key. O robô não receberá sinais da nuvem.")
            
            ws_config = remote_cfg.get("ws_config") if remote_cfg else None
            
            if ws_config and isinstance(ws_config, dict):
                try:
                    import pysher
                    app_key = ws_config.get("app_key")
                    cluster = ws_config.get("cluster", "sa1")
                    channel_name = ws_config.get("channel", "trading-signals")
                    event_name = ws_config.get("event", "signal.received")
                    
                    if not app_key:
                        logger.error("CopyTrader: Configuração do painel incompleta (App Key ausente).")
                    else:
                        logger.info("CopyTrader: Credenciais obtidas. Conectando à nuvem (Cluster: %s)...", cluster)
                        
                        pusher_client = pysher.Pusher(
                            key=app_key,
                            cluster=cluster
                        )

                        def pusher_callback(data):
                            try:
                                if isinstance(data, str):
                                    data = json.loads(data)
                                
                                logger.info("CopyTrader: SINAL RECEBIDO via Nuvem: %s", data)
                                data["source"] = "cloud/websocket"
                                process_signal(data)
                            except Exception as e:
                                logger.error("CopyTrader: Erro ao processar sinal da nuvem: %s", e)

                        def connect_handler(data):
                            channel = pusher_client.subscribe(channel_name)
                            channel.bind(event_name, pusher_callback)
                            logger.info("CopyTrader: >>> CONEXÃO ESTABELECIDA <<< Recebendo sinais no canal '%s'", channel_name)

                        def error_handler(data):
                            logger.error("CopyTrader: Erro na conexão WebSocket. Verifique sua licença. Detalhes: %s", data)

                        pusher_client.connection.bind('pusher:connection_established', connect_handler)
                        pusher_client.connection.bind('pusher:error', error_handler)
                        pusher_client.connect()
                except ImportError:
                    logger.error("CopyTrader: Biblioteca 'pysher' não instalada. Execute: pip install pysher")
                except Exception as e:
                    logger.error("CopyTrader: Falha ao iniciar conexão: %s", e)
            else:
                if remote_cfg:
                    logger.warning("CopyTrader: Painel não autorizou o uso de WebSockets para este Robot ID.")
                else:
                    logger.warning("CopyTrader: WebSocket desativado devido à falha na API.")

        try:
            # Se o usuário escolheu WebSockets (config.api.pusher.enabled), o modo Local NÃO deve ser iniciado.
            if config.api.pusher.enabled:
                if pusher_client is None:
                    logger.error("CopyTrader: >>> FALHA CRÍTICA NO MODO NUVEM <<<")
                    logger.error("O cliente WebSocket não pôde ser iniciado. Verifique se a biblioteca 'pysher' está instalada.")
                    logger.error("O robô ficará em espera e NÃO monitorará pastas locais por segurança.")
                    while True:
                        time.sleep(30)
                
                logger.info("CopyTrader: >>> MODO NUVEM ATIVO <<< Ignorando pastas locais.")
                logger.info("Ouvindo sinais apenas via WebSockets.")
                while True:
                    time.sleep(10) # Mantém o loop vivo apenas para o WebSocket
            else:
                # --- MODO LOCAL: Configura pastas locais APENAS se não for nuvem ---
                all_dirs = find_mt_dirs()
                if not all_dirs:
                    logger.warning("Nenhuma pasta MQL4/Files ou MQL5/Files encontrada no MetaQuotes/Terminal. Usando pasta local mt4_bridge.")
                    bridge_dir = Path.cwd() / "mt4_bridge"
                    bridge_dir.mkdir(exist_ok=True)
                    all_dirs = [bridge_dir]
                else:
                    bridge_dir = all_dirs[0] # Padrão: a mais recente
                    logger.info("Monitor de ARQUIVOS: %d pastas detectadas.", len(all_dirs))
                    for i, d in enumerate(all_dirs):
                        logger.info("  [%d] Pasta: %s", i, d)
                    logger.info(">>> MONITORANDO ATIVAMENTE: %s", bridge_dir)
                    logger.info("Se esta não for a pasta correta, cole o caminho da 'Pasta de Dados' na aba MetaTrader do Robô.")

                # Limpeza inicial: apaga arquivos de sinal residuais para evitar trades fantasmas
                logger.info("Limpando arquivos de sinal antigos antes de iniciar...")
                for d in all_dirs:
                    if not d.exists(): continue
                    for sig_file in d.iterdir():
                        if sig_file.is_dir(): continue
                        fname = sig_file.name.lower()
                        if ".signal" in fname or "signal" in fname:
                            try:
                                sig_file.unlink()
                                logger.info("Arquivo antigo removido: %s", sig_file.name)
                            except Exception:
                                pass

                logger.info("CopyTrader: >>> MODO LOCAL ATIVO <<< Monitorando pastas do MetaTrader.")
                logger.info("Ouvindo sinais (Rede + Arquivo Local)...")
                
                while True:
                    # Agora monitoramos TODAS as pastas detectadas (caso o usuário tenha vários MT4 abertos)
                    found_any = False
                    for d in all_dirs:
                        if not d.exists(): continue
                        
                        for sig_file in d.iterdir():
                            if sig_file.is_dir(): continue
                            
                            fname = sig_file.name.lower()
                            if ".signal" in fname or "signal" in fname:
                                found_any = True
                                try:
                                    # Tenta ler com um pequeno delay para garantir que o MT4 terminou de escrever
                                    time.sleep(0.04) 
                                    content = sig_file.read_text(encoding="utf-8", errors="replace").strip()
                                    
                                    if not content: continue
                                    
                                    logger.info("Arquivo detectado em %s: %s", d.parent.parent.name, sig_file.name)
                                    sig_file.unlink() # Deleta IMEDIATAMENTE
                                    
                                    try:
                                        data = json.loads(content)
                                    except Exception as json_err:
                                        logger.error("Erro ao ler JSON do arquivo %s: %s | Conteúdo: %s", sig_file.name, json_err, content)
                                        continue

                                    data["source"] = f"arquivo ({d.parent.parent.name})"
                                    process_signal(data)
                                except Exception as e:
                                    logger.error("Erro ao processar arquivo %s: %s", sig_file.name, e)
                                    pass
                    
                    time.sleep(0.05 if found_any else 0.15) 
        except KeyboardInterrupt:
            server.stop()
            return 0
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

    if args.cmd == "ui":
        cfg_path = str(getattr(args, "config", None) or "config.toml")
        if not Path(cfg_path).is_absolute():
            cfg_path = str((Path.cwd() / cfg_path).resolve())
        from .ui import run_ui

        return int(run_ui(cfg_path))

    if args.cmd == "gui":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run), disable_alerts=bool(getattr(args, "no_alerts", False)))
        try:
            bot.run()
        except KeyboardInterrupt:
            return 0

    if args.cmd == "api":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        
        # --- NOVO: Carrega configuração remota (Preços/WebSocket) ---
        # Isso injeta ROBO_PRICE_PROVIDER e ROBO_PRICE_API_KEY no environ
        logger.info("API: Solicitando credenciais de preços ao painel...")
        bot._fetch_remote_config()
        
        try:
            asset_step_delay = getattr(args, "asset_step_delay", None)
            if asset_step_delay is None:
                api_step = float(getattr(getattr(config, "api", None).price, "asset_step_delay_seconds", 0.0) or 0.0)
                if api_step > 0.0:
                    asset_step_delay = api_step
                else:
                    asset_step_delay = float(getattr(config.gui, "click_delay_seconds", 0.0) or 0.0)
            asset_after_delay = getattr(args, "asset_after_open_delay", None)
            if asset_after_delay is None:
                asset_after_delay = float(
                    getattr(getattr(config, "api", None).price, "asset_after_open_delay_seconds", 0.0) or 0.0
                )
            bot.run_api(
                ping_prices=bool(args.ping),
                ping_interval_seconds=float(args.ping_interval),
                asset_step_delay_seconds=float(asset_step_delay or 0.0),
                asset_after_open_delay_seconds=float(asset_after_delay or 0.0),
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
        
        # Garante que as coordenadas dos pontos de clique estejam carregadas no bot
        # (Importante para o teste de histórico)
        bot._gui = config.gui
        
        symbols: list[str] = []
        seen: set[str] = set()
        api_cfg = getattr(config, "api", None)
        if api_cfg is not None:
            for lv in list(getattr(api_cfg, "levels", []) or []):
                try:
                    if hasattr(lv, "enabled") and (not bool(getattr(lv, "enabled"))):
                        continue
                except Exception:
                    pass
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
        if bool(getattr(args, "panel", False)):
            try:
                cfg = bot._panel_fetch_config()
            except Exception:
                cfg = None
            levels = None
            assets = None
            if isinstance(cfg, dict):
                levels = cfg.get("levels")
                assets = cfg.get("assets")
            if isinstance(levels, list):
                lv = [dict(it) for it in levels if isinstance(it, dict)]
            else:
                try:
                    lv = bot._panel_fetch_levels()
                except Exception:
                    lv = None
            if isinstance(lv, list):
                for it in lv:
                    if not isinstance(it, dict):
                        continue
                    sym = str(it.get("iq_symbol") or "").strip()
                    if not sym:
                        continue
                    if sym not in seen:
                        symbols.append(sym)
                        seen.add(sym)
            if isinstance(assets, list):
                for it in assets:
                    if not isinstance(it, dict):
                        continue
                    if ("enabled" in it) and (not bool(it.get("enabled"))):
                        continue
                    sym = str(it.get("iq_symbol") or "").strip()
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
                    logger.info("Teste de Ciclo Completo: %s (%d/%d) loop=%d/%d", sym, idx, len(symbols), lap, loops)
                    
                    if not bool(args.dry_run):
                        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
                        stage_delay = float(getattr(args, "stage_delay", 0.0) or 0.0)
                        debug = bool(getattr(args, "debug", False))

                        try:
                            api_cfg0 = getattr(config, "api", None)
                            panel_cfg = getattr(api_cfg0, "panel", None) if api_cfg0 is not None else None
                            if panel_cfg is not None and bool(getattr(panel_cfg, "enabled", False)) and str(getattr(panel_cfg, "base_url", "") or "").strip():
                                logger.info("Teste IQ: consultando painel se o ativo está aberto: %s", sym)
                                is_open = bot._panel_asset_is_open(sym)
                                if is_open is True:
                                    logger.info("Teste IQ: painel informou ABERTO: %s", sym)
                                elif is_open is False:
                                    logger.warning("Teste IQ: painel informou FECHADO, ignorando: %s", sym)
                                    continue
                                else:
                                    logger.warning("Teste IQ: painel não retornou status. Ignorando para não selecionar/operar: %s", sym)
                                    continue
                        except Exception:
                            pass
                        
                        # 2. Abre o ativo
                        ok_open = bot._open_asset(sym, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay, debug=debug)
                        if not ok_open:
                            logger.warning("Ativo %s IGNORADO: não foi possível abrir (fechado/indisponível).", sym)
                            continue
                        
                        # NOVO: Apenas informativo no modo de teste
                        logger.info("Verificando ativo aberto (Informativo)...")
                        time.sleep(1.0)
                        active_asset = bot._get_active_asset_name()
                        if active_asset:
                            logger.info("Ativo na tela: %s", active_asset)
                        
                        # 3. Executa ciclo de trade completo (sem travas de OCR)
                        logger.info("Executando ciclo de trade completo (TESTE)...")
                        try:
                            # 3.1. Tenta ler o horário de término antes do clique (para simular fluxo real)
                            finish_time = bot._find_expiry_finish_time(config.gui)
                            
                            # 3.2. Simula clique (apenas se não for dry-run)
                            bot._execute_trade(direction="call")
                            trade_open_dt = datetime.datetime.now()
                            
                            # 3.3. AGUARDA EXPIRAÇÃO (Removido o sleep longo para monitorar imediatamente)
                            logger.info("Teste: Iniciando monitoramento IMEDIATO (Balão/Top Timer)...")
                            
                            hist_res = None
                            start_wait = time.time()
                            attempt = 0
                            timer_was_red = False
                            expected_dur = int(getattr(getattr(config, "gui", None), "expiry_seconds", 0) or 0)
                            if expected_dur <= 0:
                                expected_dur = int(getattr(config, "order_duration_seconds", 0) or 0)
                            if expected_dur <= 0:
                                expected_dur = 300
                            expected_end_dt = None
                            seconds_to_end = None
                            try:
                                if finish_time:
                                    h_f, m_f = map(int, str(finish_time).split(":")[:2])
                                    now_dt = datetime.datetime.now()
                                    end_dt = now_dt.replace(hour=h_f, minute=m_f, second=0, microsecond=0)
                                    if end_dt > now_dt + datetime.timedelta(minutes=1):
                                        end_dt -= datetime.timedelta(days=1)
                                    if end_dt < now_dt - datetime.timedelta(minutes=30):
                                        end_dt += datetime.timedelta(days=1)
                                    raw_secs = float((end_dt - now_dt).total_seconds())
                                    min_plausible = 2.0
                                    max_plausible = float(expected_dur) + 900.0
                                    if min_plausible <= raw_secs <= max_plausible:
                                        expected_end_dt = end_dt
                                        seconds_to_end = raw_secs
                            except Exception:
                                expected_end_dt = None
                                seconds_to_end = None

                            base_gate = float(expected_dur)
                            if seconds_to_end is not None:
                                base_gate = min(float(expected_dur), float(seconds_to_end))
                            min_end_gate = max(20, int(base_gate * 0.75))
                            grace_after_expiry = 15
                            max_wait = int(max(120, min(900, expected_dur + grace_after_expiry)))
                            if seconds_to_end is not None:
                                max_wait = int(max(120, min(900, seconds_to_end + grace_after_expiry)))
                            end_deadline = float(start_wait) + float(max_wait)
                            zero_hits = 0
                            last_zero_hit_at = 0.0
                            red_hits = 0
                            red_lost_hits = 0
                            red_started_at = 0.0
                            
                            while time.time() < end_deadline:
                                attempt += 1
                                
                                # NOVO: Ping do cronômetro no console
                                timer_txt = bot._read_timer_text()
                                if timer_txt:
                                    logger.info("Teste: Cronômetro detectado: %s", timer_txt)
                                if timer_txt == "00:00":
                                    now0 = time.monotonic()
                                    if (now0 - float(last_zero_hit_at)) <= 1.5:
                                        zero_hits += 1
                                    else:
                                        zero_hits = 1
                                    last_zero_hit_at = float(now0)
                                else:
                                    zero_hits = 0

                                now_dt = datetime.datetime.now()
                                secs_left = None
                                if expected_end_dt is not None:
                                    secs_left = float((expected_end_dt - now_dt).total_seconds())
                                    if zero_hits >= 2:
                                        try:
                                            is_red0 = bool(bot._detect_top_timer_is_red())
                                        except Exception:
                                            is_red0 = False
                                        if is_red0 and now_dt >= (expected_end_dt - datetime.timedelta(seconds=10)):
                                            timer_was_red = True
                                            logger.info("Teste: Cronômetro zerado (00:00) no vermelho. Iniciando verificação de resultado imediatamente.")
                                            break
                                    if now_dt < (expected_end_dt + datetime.timedelta(seconds=2)):
                                        if attempt % 5 == 0:
                                            logger.info("Teste: Aguardando expiração... (faltam ~%ds)", max(0, int(secs_left)))
                                        time.sleep(2.0)
                                        continue

                                trade_over = (expected_end_dt is not None and now_dt >= expected_end_dt) or (
                                    expected_end_dt is None and (time.time() - start_wait) >= float(expected_dur)
                                )
                                red_ready = bool(timer_was_red) and (red_started_at > 0.0) and ((time.monotonic() - float(red_started_at)) >= 30.0)
                                visual_res = None
                                if trade_over or red_ready:
                                    visual_res = bot._detect_visual_result(config.gui)
                                if visual_res:
                                    if trade_over or red_ready:
                                        logger.info("Teste: Balão detectado (%s) na tentativa %d.", visual_res.upper(), attempt)
                                        hist_res = visual_res
                                        break

                                elapsed = time.time() - start_wait
                                if expected_end_dt is None and zero_hits >= 2 and elapsed >= float(max(0, expected_dur - 15)):
                                    try:
                                        is_red0 = bool(bot._detect_top_timer_is_red())
                                    except Exception:
                                        is_red0 = False
                                    if is_red0:
                                        timer_was_red = True
                                        logger.info("Teste: Cronômetro zerado (00:00) no vermelho. Iniciando verificação de resultado imediatamente.")
                                        break
                                if expected_end_dt is not None and now_dt >= (expected_end_dt + datetime.timedelta(seconds=8)):
                                    res_try = bot._detect_visual_result(config.gui)
                                    if res_try:
                                        hist_res = res_try
                                        break
                                
                                if elapsed >= float(min_end_gate):
                                    is_red = bot._detect_top_timer_is_red()
                                    if is_red:
                                        red_hits += 1
                                        red_lost_hits = 0
                                        if (not timer_was_red) and red_hits >= 2:
                                            timer_was_red = True
                                            if red_started_at <= 0.0:
                                                red_started_at = float(time.monotonic())
                                            logger.info("Teste: Cronômetro superior está VERMELHO.")
                                    else:
                                        red_hits = 0
                                        if timer_was_red:
                                            red_lost_hits += 1
                                    if timer_was_red and (not is_red) and red_lost_hits >= 2:
                                        if red_started_at > 0.0 and (time.monotonic() - float(red_started_at)) < 30.0:
                                            timer_was_red = False
                                            red_started_at = 0.0
                                            red_hits = 0
                                            red_lost_hits = 0
                                        else:
                                            logger.info("Teste: Cronômetro vermelho sumiu. Buscando resultado...")
                                            time.sleep(2.0)
                                            visual_res2 = bot._detect_visual_result(config.gui)
                                            if visual_res2:
                                                hist_res = visual_res2
                                                break
                                
                                if expected_end_dt is None and elapsed >= float(expected_dur + 8) and (attempt % 5 == 0):
                                    res_try = bot._detect_visual_result(config.gui)
                                    if res_try:
                                        hist_res = res_try
                                        break
                                
                                if attempt % 5 == 0:
                                    logger.info("Teste: Monitorando trade... (%ds decorridos)", int(time.time() - start_wait))
                                    
                                time.sleep(2.0 if expected_end_dt is not None else 10.0)

                            if hist_res:
                                _beep_result(hist_res)
                                logger.info("Teste SUCESSO: Resultado encontrado: '%s' para %s", hist_res.upper(), sym)
                            else:
                                logger.error("Teste FALHA: Não foi possível detectar o resultado para %s. Interrompendo ciclo para não pular trade.", sym)
                                return 2
                                
                        except Exception as e:
                            logger.error("Erro ao executar trade no ciclo de teste: %s", e)
                    
                    time.sleep(interval)
        except KeyboardInterrupt:
            return 0
        return 0

    if args.cmd == "asset-open":
        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        sym = str(getattr(args, "symbol", "") or "").strip()
        if not sym:
            raise RuntimeError("--symbol está vazio")
        panel_price = getattr(args, "panel_price", None)
        step_delay = float(getattr(args, "step_delay", 0.0) or 0.0)
        stage_delay = float(getattr(args, "stage_delay", 0.0) or 0.0)
        after_delay = max(0.0, float(getattr(args, "after_delay", 0.0) or 0.0))
        direction_norm = getattr(args, "direction", None)
        if direction_norm is not None:
            direction_norm = str(direction_norm or "").strip().lower()
            if direction_norm not in {"call", "put"}:
                raise RuntimeError("--direction inválido, use call|put")
        touch_timeout_seconds = float(getattr(args, "touch_timeout", 120.0) or 120.0)
        touch_log_interval = float(getattr(args, "touch_log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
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
        if panel_price is not None:
            try:
                api_px = bot._fetch_price_from_api(sym)
            except Exception:
                api_px = None
            if api_px is not None:
                delta = float(api_px) - float(panel_price)
                logger.info(
                    "Comparação painel vs API: symbol=%s panel=%.6f api=%.6f delta=%.6f",
                    sym,
                    float(panel_price),
                    float(api_px),
                    float(delta),
                )
            else:
                logger.warning("Comparação painel vs API: não foi possível obter preço da API para %s", sym)
        if bool(args.dry_run):
            return 0
        ok_open = bot._open_asset(sym, step_delay_seconds=step_delay, stage_delay_seconds=stage_delay, debug=debug)
        if not ok_open:
            raise RuntimeError(f"Falha ao abrir ativo (fechado/indisponível): {sym}")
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
        if direction_norm is not None:
            import time

            tolerance_px = int(config.gui.cross_tolerance_px)
            require_entry = bool(config.gui.touch_requires_entry)
            min_update_dist = max(0, int(config.gui.line_update_min_distance_px))
            dt = 1.0 / max(24.0, float(config.gui.fps) * 4.0)

            deadline = time.monotonic() + float(touch_timeout_seconds)
            last_support_y: int | None = None
            last_resistance_y: int | None = None
            was_inside: bool | None = None
            last_adjust_at = 0.0
            last_log_at = 0.0
            stable_line_count = 0
            stable_line_y: int | None = None

            logger.info("Aguardando toque: direction=%s timeout=%ss", direction_norm, float(touch_timeout_seconds))
            while time.monotonic() < deadline:
                now = time.monotonic()
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)
                if vr.price_y is None:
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

                touched = False
                inside = None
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

                if now - float(last_log_at) >= max(0.2, float(touch_log_interval)):
                    last_log_at = now
                    logger.info(
                        "TouchWait: price_y=%s support_y=%s resistance_y=%s line_y=%s stable=%s inside=%s tol=%s require_entry=%s",
                        int(price_y),
                        (None if last_support_y is None else int(last_support_y)),
                        (None if last_resistance_y is None else int(last_resistance_y)),
                        (None if line_y is None else int(line_y)),
                        int(stable_line_count),
                        inside,
                        int(tolerance_px),
                        bool(require_entry),
                    )

                if touched:
                    logger.info("TOQUE DETECTADO: direction=%s line_y=%s price_y=%s", direction_norm, line_y, price_y)
                    bot._execute_trade(direction_norm)
                    
                    # 2. Após o trade, aguarda o resultado (Win/Loss) para atualizar a estratégia
                    # Nota: O tempo de expiração real pode variar, aqui usamos um valor base do config
                    expiry_wait = int(config.order_duration_seconds or 60) + 5
                    logger.info("Aguardando %ds para processar resultado da estratégia...", expiry_wait)
                    time.sleep(expiry_wait)
                    
                    # Busca resultado (Simulado ou Real se implementado)
                    # Para este MVP, vamos assumir que o usuário/bot detectará o resultado via OCR ou API
                    # Por enquanto, como o bot já tem lógica de Win/Loss via API em outros pontos,
                    # vamos disparar a atualização (o bot precisaria de uma forma real de ler o win/loss aqui)
                    # bot._update_strategy_after_result("win") # Exemplo
                    
                    return 0

                time.sleep(dt)

            logger.info("Sem toque (timeout): direction=%s timeout=%ss", direction_norm, float(touch_timeout_seconds))
            return 2
        return 0

    if args.cmd == "arm-vision":
        import time

        bot = IqOptionGuiBot(config=config, dry_run=bool(args.dry_run))
        price_cfg = getattr(config, "api", None).price if getattr(config, "api", None) is not None else None
        poll_interval = float(getattr(args, "poll_interval", None) or 0.0)
        if poll_interval <= 0.0:
            poll_interval = float(getattr(price_cfg, "poll_interval_seconds", 0.25) or 0.25) if price_cfg is not None else 0.25
        poll_interval = max(0.1, float(poll_interval))

        tol = getattr(args, "price_tolerance", None)
        if tol is None:
            tol = float(getattr(price_cfg, "touch_tolerance", 0.0) or 0.0) if price_cfg is not None else 0.0
        tol = max(0.0, float(tol))

        from_levels = bool(getattr(args, "from_levels", False))
        sym = str(getattr(args, "symbol", "") or "").strip()
        target_price = getattr(args, "target_price", None)
        iq_filter = str(getattr(args, "iq_symbol", "") or "").strip()
        if not from_levels:
            if not sym:
                raise RuntimeError("--symbol é obrigatório (ou use --from-levels)")
            if target_price is None:
                raise RuntimeError("--target-price é obrigatório (ou use --from-levels)")
        else:
            if iq_filter:
                sym = iq_filter

        step_delay = getattr(args, "asset_step_delay", None)
        stage_delay = getattr(args, "asset_stage_delay", None)
        touch_timeout_seconds = float(getattr(args, "touch_timeout", 180.0) or 180.0)
        touch_log_interval = float(getattr(args, "touch_log_interval", 1.0) or 1.0)
        auto_adjust = bool(getattr(args, "auto_adjust", False))
        continuous = bool(getattr(args, "continuous", False))
        max_trades = int(getattr(args, "max_trades", 0) or 0)
        debug = bool(getattr(args, "debug", False))
        debug_top = int(getattr(args, "debug_top", 12) or 12)
        price_timeout = float(getattr(args, "price_timeout", 300.0) or 300.0)

        def _iter_candidates() -> list[tuple[str, str, float, str, bool, float]]:
            out: list[tuple[str, str, float, str, bool, float]] = []
            if not from_levels:
                out.append((sym, sym, float(target_price), f"manual:{sym}:{float(target_price)}", False, 0.0))  # iq_symbol, api_symbol, target, id, once, cooldown
                return out
            for tr in getattr(config.api, "triggers", []):
                if iq_filter and str(tr.iq_symbol).strip().upper() != iq_filter.strip().upper():
                    continue
                api_sym = str(tr.api_symbol or tr.iq_symbol).strip()
                if not api_sym:
                    continue
                out.append(
                    (
                        str(tr.iq_symbol).strip(),
                        api_sym,
                        float(tr.target_price),
                        str(getattr(tr, "id", "") or f"trigger:{api_sym}:{float(tr.target_price)}"),
                        bool(getattr(tr, "once", False)),
                        float(getattr(tr, "cooldown_seconds", 0.0) or 0.0),
                    )
                )
            if not out:
                raise RuntimeError("Nenhum trigger encontrado em api.triggers/api.levels para armar")
            return out

        cooldown_until: dict[str, float] = {}
        fired_once: set[str] = set()
        trades_done = 0
        trade_lock_until = 0.0
        last_panel_ping_at = 0.0
        latest_prices: dict[str, float] = {}

        def _maybe_panel_ping(now: float, phase: str, extra: dict | None = None) -> None:
            nonlocal last_panel_ping_at
            if now - float(last_panel_ping_at) < 30.0:
                return
            
            # Ping de preço no console a cada 30 segundos
            if latest_prices:
                prices_str = ", ".join([f"{s}: {p:.6f}" for s, p in latest_prices.items()])
                logger.info("Ping Preços (API): %s", prices_str)

            try:
                panel = bot._panel_cfg()
            except Exception:
                panel = None
            if panel is None:
                return
            last_panel_ping_at = now
            payload = {
                "step": "ping", 
                "mode": "arm-vision", 
                "phase": str(phase or "").strip(),
                "prices": latest_prices, # Envia a lista de preços para o painel
                "continuous": bool(continuous),
                "trades_done": int(trades_done)
            }
            if isinstance(extra, dict) and extra:
                payload.update({str(k): v for k, v in extra.items()})
            try:
                bot._panel_emit("trade_step", payload)
            except Exception:
                pass

        def _eligible(now: float, trigger_id: str, once: bool) -> bool:
            if once and trigger_id in fired_once:
                return False
            until = cooldown_until.get(trigger_id)
            if until is not None and now < float(until):
                return False
            return True

        while True:
            now = time.monotonic()
            _maybe_panel_ping(now, "loop", {"continuous": bool(continuous), "trades_done": int(trades_done)})
            if float(trade_lock_until) > 0.0 and now < float(trade_lock_until):
                _maybe_panel_ping(now, "trade_lock", {"until": float(trade_lock_until)})
                time.sleep(0.10)
                continue

            candidates = _iter_candidates()
            eligible = [c for c in candidates if _eligible(now, c[3], bool(c[4]))]
            logger.info(
                "ArmVision: candidates=%d eligible=%d tol=%.8f poll=%.3fs price_timeout=%.1fs touch_timeout=%.1fs continuous=%s",
                int(len(candidates)),
                int(len(eligible)),
                float(tol),
                float(poll_interval),
                float(price_timeout),
                float(touch_timeout_seconds),
                str(continuous).lower(),
            )
            if not eligible:
                logger.info("ArmVision: nenhum candidato elegível (once/cooldown). Encerrando.")
                return 0

            by_api_symbol: dict[str, list[tuple[str, float, str, bool, float]]] = {}
            for iq_sym, api_sym, tgt, tid, once, cd in eligible:
                by_api_symbol.setdefault(str(api_sym), []).append((str(iq_sym), float(tgt), str(tid), bool(once), float(cd)))

            deadline = None if float(price_timeout) <= 0.0 else (time.monotonic() + max(1.0, float(price_timeout)))
            armed_iq: str | None = None
            armed_api: str | None = None
            armed_target: float | None = None
            armed_id: str | None = None
            armed_once: bool = False
            armed_cooldown: float = 0.0
            last_log_at = 0.0
            last_debug_dump_at = 0.0
            while True:
                if deadline is not None and time.monotonic() >= float(deadline):
                    break
                _maybe_panel_ping(time.monotonic(), "proximity", {"eligible": int(len(eligible))})
                best_delta = None
                best_iq = None
                best_api = None
                best_target = None
                best_px = None
                best_id = None
                best_once = False
                best_cd = 0.0
                all_deltas: list[tuple[float, str, str, float, float, str]] = []
                for api_sym, lst in by_api_symbol.items():
                    try:
                        px = bot._fetch_price_from_api(api_sym)
                    except Exception:
                        px = None
                    if px is not None:
                        latest_prices[api_sym] = float(px)
                    
                    if px is None:
                        continue
                    for iq_sym, tgt, tid, once, cd in lst:
                        d = abs(float(px) - float(tgt))
                        all_deltas.append((float(d), str(iq_sym), str(api_sym), float(px), float(tgt), str(tid)))
                        if (best_delta is None) or (float(d) < float(best_delta)):
                            best_delta = float(d)
                            best_iq = str(iq_sym)
                            best_api = str(api_sym)
                            best_target = float(tgt)
                            best_px = float(px)
                            best_id = str(tid)
                            best_once = bool(once)
                            best_cd = float(cd)
                now2 = time.monotonic()
                if (now2 - float(last_log_at)) >= max(0.2, float(poll_interval)):
                    last_log_at = now2
                    if best_delta is not None:
                        within = bool(float(best_delta) <= float(tol))
                        logger.info(
                            "ArmVision: best iq=%s api=%s px=%.6f target=%.6f delta=%.6f tol=%.6f within=%s",
                            str(best_iq),
                            str(best_api),
                            float(best_px),
                            float(best_target),
                            float(best_delta),
                            float(tol),
                            str(within).lower(),
                        )
                        if bool(debug) and all_deltas:
                            all_deltas.sort(key=lambda x: float(x[0]))
                            n = len(all_deltas) if int(debug_top) <= 0 else min(int(debug_top), len(all_deltas))
                            top = all_deltas[:n]
                            dump_now = within or (now2 - float(last_debug_dump_at) >= 5.0)
                            if dump_now:
                                last_debug_dump_at = now2
                                for d, iq_sym, api_sym, px, tgt, tid in top:
                                    logger.info(
                                        "ArmVision: cand iq=%s api=%s px=%.6f target=%.6f delta=%.6f within=%s id=%s",
                                        str(iq_sym),
                                        str(api_sym),
                                        float(px),
                                        float(tgt),
                                        float(d),
                                        str(float(d) <= float(tol)).lower(),
                                        str(tid),
                                    )
                    else:
                        logger.info("ArmVision: sem preço da API disponível (aguardando)")
                if best_delta is not None and float(best_delta) <= float(tol):
                    armed_iq = str(best_iq)
                    armed_api = str(best_api)
                    armed_target = float(best_target)
                    armed_id = str(best_id)
                    armed_once = bool(best_once)
                    armed_cooldown = float(best_cd)
                    break
                time.sleep(float(poll_interval))

            if armed_iq is None:
                logger.info("ArmVision: sem proximidade (timeout): price_timeout=%.1fs", float(price_timeout))
                if not bool(continuous):
                    return 2
                continue

            logger.info(
                "ArmVision: ARMADO: iq=%s api=%s target=%.6f tol=%.6f id=%s",
                str(armed_iq),
                str(armed_api),
                float(armed_target),
                float(tol),
                str(armed_id),
            )
            if bool(args.dry_run):
                if not bool(continuous):
                    return 0
                continue

            ok_open = bot._open_asset(
                armed_iq,
                step_delay_seconds=(None if step_delay is None else float(step_delay)),
                stage_delay_seconds=(None if stage_delay is None else float(stage_delay)),
                debug=bool(debug),
            )
            if not ok_open:
                logger.warning("ArmVision: ativo fechado/indisponível na lista: %s", str(armed_iq))
                if not bool(continuous):
                    return 2
                continue

            tolerance_px = int(config.gui.cross_tolerance_px)
            require_entry = bool(config.gui.touch_requires_entry)
            dt = 1.0 / max(60.0, float(config.gui.fps) * 6.0)

            touch_deadline = time.monotonic() + max(1.0, float(touch_timeout_seconds))
            last_support_y: int | None = None
            last_resistance_y: int | None = None
            was_in_support: bool | None = None
            was_in_resistance: bool | None = None
            stable_support = 0
            stable_resistance = 0
            stable_support_y: int | None = None
            stable_resistance_y: int | None = None
            last_adjust_at = 0.0
            last_touch_log_at = 0.0

            logger.info("ArmVision: aguardando toque (auto direção) timeout=%.1fs", float(touch_timeout_seconds))
            touched = False
            while time.monotonic() < touch_deadline:
                now3 = time.monotonic()
                _maybe_panel_ping(now3, "touch", {"iq_symbol": str(armed_iq)})
                frame = bot._grab_frame_for_vision()
                vr = analyze_frame(frame, config.gui)
                if vr.price_y is None:
                    time.sleep(dt)
                    continue
                price_y = int(vr.price_y)

                if vr.support_y is not None:
                    last_support_y = int(vr.support_y)
                if vr.resistance_y is not None:
                    last_resistance_y = int(vr.resistance_y)

                if last_support_y is None:
                    stable_support = 0
                    stable_support_y = None
                else:
                    if stable_support_y is None:
                        stable_support_y = int(last_support_y)
                        stable_support = 1
                    else:
                        if abs(int(last_support_y) - int(stable_support_y)) <= max(1, tolerance_px):
                            stable_support += 1
                        else:
                            stable_support_y = int(last_support_y)
                            stable_support = 1

                if last_resistance_y is None:
                    stable_resistance = 0
                    stable_resistance_y = None
                else:
                    if stable_resistance_y is None:
                        stable_resistance_y = int(last_resistance_y)
                        stable_resistance = 1
                    else:
                        if abs(int(last_resistance_y) - int(stable_resistance_y)) <= max(1, tolerance_px):
                            stable_resistance += 1
                        else:
                            stable_resistance_y = int(last_resistance_y)
                            stable_resistance = 1

                if (stable_support_y is None and stable_resistance_y is None) and auto_adjust and (now3 - float(last_adjust_at) >= 0.8):
                    last_adjust_at = now3
                    bot._try_make_lines_visible()

                inside_support = None
                inside_resistance = None
                touched_support = False
                touched_resistance = False
                if stable_support_y is not None and stable_support >= 1:
                    inside_support = abs(int(price_y) - int(stable_support_y)) <= tolerance_px
                    if require_entry:
                        if was_in_support is None:
                            was_in_support = inside_support
                        elif bool(inside_support) and (not bool(was_in_support)):
                            touched_support = True
                        was_in_support = inside_support
                    else:
                        if bool(inside_support):
                            touched_support = True
                if stable_resistance_y is not None and stable_resistance >= 1:
                    inside_resistance = abs(int(price_y) - int(stable_resistance_y)) <= tolerance_px
                    if require_entry:
                        if was_in_resistance is None:
                            was_in_resistance = inside_resistance
                        elif bool(inside_resistance) and (not bool(was_in_resistance)):
                            touched_resistance = True
                        was_in_resistance = inside_resistance
                    else:
                        if bool(inside_resistance):
                            touched_resistance = True

                if now3 - float(last_touch_log_at) >= max(0.2, float(touch_log_interval)):
                    last_touch_log_at = now3
                    logger.info(
                        "ArmVisionTouch: price_y=%s support_y=%s resistance_y=%s inside_support=%s inside_resistance=%s tol=%s",
                        int(price_y),
                        (None if stable_support_y is None else int(stable_support_y)),
                        (None if stable_resistance_y is None else int(stable_resistance_y)),
                        inside_support,
                        inside_resistance,
                        int(tolerance_px),
                    )

                if touched_support or touched_resistance:
                    if touched_support and touched_resistance:
                        ds = abs(int(price_y) - int(stable_support_y)) if stable_support_y is not None else 10**9
                        dr = abs(int(price_y) - int(stable_resistance_y)) if stable_resistance_y is not None else 10**9
                        direction = "call" if ds <= dr else "put"
                    elif touched_resistance:
                        direction = "put"
                    else:
                        direction = "call"
                    logger.info("ArmVision: TOQUE DETECTADO: direction=%s price_y=%s", direction, int(price_y))
                    
                    # Captura o preço da API no momento do trade
                    trade_px = None
                    if armed_api:
                        try:
                            trade_px = bot._fetch_price_from_api(armed_api)
                        except Exception:
                            trade_px = None
                    
                    bot._execute_trade(direction)
                    
                    # Envia evento de trade iniciado para o painel
                    if armed_iq:
                        try:
                            bot._panel_emit("trade_step", {
                                "step": "trade_opened",
                                "iq_symbol": str(armed_iq),
                                "api_symbol": str(armed_api or ""),
                                "direction": str(direction),
                                "target_price": float(armed_target or 0.0),
                                "entry_price": float(trade_px) if trade_px is not None else None,
                                "trigger_id": str(armed_id or "")
                            })
                        except Exception:
                            pass

                    touched = True
                    break

                time.sleep(dt)

            if not touched:
                logger.info("ArmVision: Sem toque (timeout): timeout=%.1fs", float(touch_timeout_seconds))
                if not bool(continuous):
                    return 2
            else:
                trades_done += 1
                if armed_id is not None:
                    if bool(armed_once):
                        fired_once.add(str(armed_id))
                    cd = max(0.0, float(armed_cooldown))
                    if cd > 0.0:
                        cooldown_until[str(armed_id)] = time.monotonic() + cd
                trade_lock_until = time.monotonic() + max(1.0, float(config.gui.expiry_seconds))
                if int(max_trades) > 0 and int(trades_done) >= int(max_trades):
                    logger.info("ArmVision: max_trades atingido: %d", int(trades_done))
                    return 0
                
                # Aguarda o tempo de expiração para verificar o resultado
                expiry_sec = float(config.gui.expiry_seconds)
                logger.info("ArmVision: aguardando %ds de expiração para checar resultado...", int(expiry_sec))
                
                # Espera 5 segundos a menos para não perder o timing da próxima operação, 
                # mas o suficiente para o preço ter se movido
                time.sleep(max(1.0, expiry_sec - 5.0))
                
                result_px = None
                if armed_api:
                    try:
                        result_px = bot._fetch_price_from_api(armed_api)
                    except Exception:
                        result_px = None
                
                if trade_px is not None and result_px is not None:
                    win = False
                    if direction == "call":
                        win = float(result_px) > float(trade_px)
                    else:
                        win = float(result_px) < float(trade_px)
                    
                    status = "WIN" if win else "LOSS"
                    logger.info("ArmVision: RESULTADO: %s (Entry: %.6f, Exit: %.6f)", status, float(trade_px), float(result_px))
                    
                    # Envia resultado para o painel
                    try:
                        bot._panel_emit("trade_result", {
                            "iq_symbol": str(armed_iq),
                            "api_symbol": str(armed_api or ""),
                            "direction": str(direction),
                            "entry_price": float(trade_px),
                            "exit_price": float(result_px),
                            "win": bool(win),
                            "status": status,
                            "trigger_id": str(armed_id or "")
                        })
                    except Exception:
                        pass
                else:
                    logger.info("ArmVision: não foi possível determinar resultado (preço API indisponível)")

            if not bool(continuous):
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

