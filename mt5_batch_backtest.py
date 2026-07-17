from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


DEFAULT_SYMBOLS = [
    "EURUSD",
    "AUDUSD",
    "GBPUSD",
    "USDJPY",
    "USDCAD",
    "USDCHF",
    "AUDCAD",
    "AUDCHF",
    "AUDNZD",
    "EURAUD",
    "EURCHF",
    "EURGBP",
    "GBPAUD",
    "GBPCHF",
    "NZDUSD",
    "GBPJPY",
    "AUDJPY",
    "CADJPY",
    "CADCHF",
    "CHFJPY",
    "EURCAD",
    "EURJPY",
    "EURNZD",
    "GBPCAD",
    "GBPNZD",
    "NZDJPY",
    "NZDCAD",
    "NZDCHF",
]


@dataclass
class BatchRunResult:
    index: int
    symbol: str
    status: str
    message: str
    started_at: str
    finished_at: str
    elapsed_seconds: float
    report_file: str = ""
    wins: int = 0
    losses: int = 0
    draws: int = 0
    signals: int = 0
    hit_rate: str = "0.0%"
    hit_rate_value: float = 0.0
    period_start: str = ""
    period_end: str = ""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Roda backtests em lote no MT5 para o Expert_BollingerCandles_Bridge_MT5 "
            "e consolida os relatorios TXT gerados em Common\\Files."
        )
    )
    parser.add_argument(
        "--terminal",
        required=True,
        help="Caminho completo do terminal64.exe ou terminal.exe do MT5.",
    )
    parser.add_argument(
        "--data-dir",
        required=True,
        help=(
            "Pasta de dados do MT5 (Arquivo > Abrir pasta de dados). "
            "Usada para copiar o preset .set para MQL5\\Profiles\\Tester."
        ),
    )
    parser.add_argument(
        "--common-files-dir",
        default="",
        help=(
            "Pasta Common\\Files do MetaTrader. "
            "Se vazio, tenta usar %%APPDATA%%\\MetaQuotes\\Terminal\\Common\\Files."
        ),
    )
    parser.add_argument(
        "--expert",
        default="Expert_BollingerCandles_Bridge_MT5",
        help="Nome do expert no Strategy Tester do MT5.",
    )
    parser.add_argument(
        "--set-file",
        default="",
        help=(
            "Arquivo .set opcional com os parametros do EA. "
            "No MT5 ele sera copiado para MQL5\\Profiles\\Tester."
        ),
    )
    parser.add_argument(
        "--symbols",
        default=",".join(DEFAULT_SYMBOLS),
        help="Lista de ativos separada por virgula.",
    )
    parser.add_argument("--period", default="M5", help="Timeframe do backtest. Ex.: M5")
    parser.add_argument(
        "--model",
        default="0",
        help="Valor bruto do campo Model no [Tester]. Ex.: 0.",
    )
    parser.add_argument(
        "--execution-mode",
        default="0",
        help="Valor bruto do campo ExecutionMode no [Tester]. Ex.: 0.",
    )
    parser.add_argument(
        "--optimization",
        default="0",
        help="Valor bruto do campo Optimization no [Tester]. Ex.: 0 para teste simples.",
    )
    parser.add_argument(
        "--from-date",
        default="",
        help="Data inicial no formato YYYY.MM.DD. Se vazio, omite o periodo.",
    )
    parser.add_argument(
        "--to-date",
        default="",
        help="Data final no formato YYYY.MM.DD. Se vazio, omite o periodo.",
    )
    parser.add_argument(
        "--portable",
        action="store_true",
        help="Adiciona /portable ao comando do terminal do MT5.",
    )
    parser.add_argument(
        "--timeout-minutes",
        type=int,
        default=45,
        help="Tempo maximo por ativo antes de abortar a execucao.",
    )
    parser.add_argument(
        "--wait-report-seconds",
        type=int,
        default=30,
        help="Tempo extra de espera apos fechar o terminal para o TXT aparecer.",
    )
    parser.add_argument(
        "--output-dir",
        default="",
        help="Pasta onde salvar os artefatos do lote. Se vazio, cria automaticamente.",
    )
    return parser


def _parse_symbols(raw: str) -> list[str]:
    seen: set[str] = set()
    symbols: list[str] = []
    for item in str(raw or "").replace(";", ",").split(","):
        symbol = item.strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        symbols.append(symbol)
    return symbols


def _safe_name(value: str) -> str:
    out = str(value or "").strip()
    for src in ['\\', '/', ':', '*', '?', '"', '<', '>', '|', ' ']:
        out = out.replace(src, "_")
    return out or "item"


def _default_common_files_dir() -> Path:
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return (Path(appdata) / "MetaQuotes" / "Terminal" / "Common" / "Files").resolve()
    return (Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files").resolve()


def _resolve_common_files_dir(common_files_dir_arg: str) -> Path:
    if str(common_files_dir_arg or "").strip():
        return Path(str(common_files_dir_arg)).expanduser().resolve()
    return _default_common_files_dir()


def _ensure_mt5_paths(terminal_path: Path, data_dir: Path, common_files_dir: Path) -> None:
    if not terminal_path.exists():
        raise FileNotFoundError(f"Executavel do MT5 nao encontrado: {terminal_path}")
    if terminal_path.name.lower() not in {"terminal64.exe", "terminal.exe"}:
        raise ValueError(f"O caminho informado nao aponta para terminal64.exe/terminal.exe: {terminal_path}")
    if not data_dir.exists():
        raise FileNotFoundError(f"Pasta de dados do MT5 nao encontrada: {data_dir}")
    (data_dir / "MQL5" / "Profiles" / "Tester").mkdir(parents=True, exist_ok=True)
    common_files_dir.mkdir(parents=True, exist_ok=True)


def _prepare_set_file(set_file_arg: str, data_dir: Path) -> str:
    set_file_txt = str(set_file_arg or "").strip()
    if not set_file_txt:
        return ""
    src = Path(set_file_txt).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Arquivo .set nao encontrado: {src}")
    dst = data_dir / "MQL5" / "Profiles" / "Tester" / src.name
    if src != dst:
        shutil.copy2(src, dst)
    return dst.name


def _build_ini_content(args: argparse.Namespace, symbol: str, set_file_name: str) -> str:
    lines = [
        "; auto generated by mt5_batch_backtest.py",
        "[Tester]",
        f"Expert={args.expert}",
        f"Symbol={symbol}",
        f"Period={str(args.period).upper()}",
        f"Model={str(args.model).strip()}",
        f"ExecutionMode={str(args.execution_mode).strip()}",
        f"Optimization={str(args.optimization).strip()}",
        "ShutdownTerminal=1",
    ]
    if set_file_name:
        lines.append(f"ExpertParameters={set_file_name}")
    from_date = str(args.from_date or "").strip()
    to_date = str(args.to_date or "").strip()
    if from_date and to_date:
        lines.append(f"FromDate={from_date}")
        lines.append(f"ToDate={to_date}")
    return "\n".join(lines) + "\n"


def _run_mt5(terminal_path: Path, ini_path: Path, portable: bool, timeout_minutes: int) -> tuple[int, str]:
    command = [str(terminal_path)]
    if portable:
        command.append("/portable")
    command.append(f"/config:{ini_path}")
    started = time.time()
    try:
        completed = subprocess.run(
            command,
            check=False,
            timeout=max(60, int(timeout_minutes) * 60),
        )
        return completed.returncode, f"process_exit_{completed.returncode}"
    except subprocess.TimeoutExpired:
        elapsed = round(time.time() - started, 1)
        return -999, f"timeout_after_{elapsed}s"


def _snapshot_reports(common_files_dir: Path, symbol: str, period: str) -> dict[str, int]:
    pattern = f"bb_backtest_report_mt5_{_safe_name(symbol)}_{_safe_name(period.upper())}_*.txt"
    snapshot: dict[str, int] = {}
    for path in common_files_dir.glob(pattern):
        try:
            snapshot[str(path.resolve())] = path.stat().st_mtime_ns
        except OSError:
            continue
    return snapshot


def _find_newest_report(
    common_files_dir: Path,
    symbol: str,
    period: str,
    before: dict[str, int],
    wait_seconds: int,
) -> Path | None:
    deadline = time.time() + max(1, wait_seconds)
    newest: Path | None = None
    newest_mtime = -1
    while time.time() <= deadline:
        for path in common_files_dir.glob(
            f"bb_backtest_report_mt5_{_safe_name(symbol)}_{_safe_name(period.upper())}_*.txt"
        ):
            try:
                mtime = path.stat().st_mtime_ns
            except OSError:
                continue
            old_mtime = before.get(str(path.resolve()))
            if old_mtime is None or mtime > old_mtime:
                if mtime > newest_mtime:
                    newest = path
                    newest_mtime = mtime
        if newest is not None:
            return newest
        time.sleep(1.0)
    return None


def _parse_percent(value: str) -> float:
    text = str(value or "").strip().replace("%", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return 0.0


def _parse_int(value: str) -> int:
    text = str(value or "").strip()
    try:
        return int(text)
    except ValueError:
        return 0


def _parse_bucket_line(line: str, bucket_type: str) -> dict[str, Any] | None:
    parts = [part.strip() for part in str(line or "").split("|")]
    if len(parts) < 7:
        return None
    return {
        "bucket_type": bucket_type,
        "bucket": parts[0],
        "symbol": parts[1],
        "wins": _parse_int(parts[2]),
        "losses": _parse_int(parts[3]),
        "draws": _parse_int(parts[4]),
        "signals": _parse_int(parts[5]),
        "hit": parts[6],
        "hit_value": _parse_percent(parts[6]),
    }


def _parse_ea_report(report_path: Path) -> dict[str, Any]:
    raw_lines = report_path.read_text(encoding="cp1252", errors="replace").splitlines()
    data: dict[str, Any] = {
        "report_path": str(report_path.resolve()),
        "symbol": "",
        "timeframe": "",
        "fonte": "",
        "signal_mode": "",
        "skip_loss": "",
        "period_start": "",
        "period_end": "",
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "signals": 0,
        "hit_rate": "0.0%",
        "hit_rate_value": 0.0,
        "year_rows": [],
        "date_rows": [],
    }
    section = ""
    for raw in raw_lines:
        line = raw.strip()
        if not line:
            continue
        if line == "POR ANO":
            section = "year"
            continue
        if line == "POR DATA":
            section = "date"
            continue
        if line.startswith("Ano | ") or line.startswith("Data | "):
            continue
        if line.startswith("Ativo: "):
            data["symbol"] = line.split(":", 1)[1].strip()
            continue
        if line.startswith("Timeframe: "):
            data["timeframe"] = line.split(":", 1)[1].strip()
            continue
        if line.startswith("Fonte: "):
            data["fonte"] = line.split(":", 1)[1].strip()
            continue
        if line.startswith("Modo do sinal: "):
            data["signal_mode"] = line.split(":", 1)[1].strip()
            continue
        if line.startswith("Skip loss: "):
            data["skip_loss"] = line.split(":", 1)[1].strip()
            continue
        if line.startswith("Periodo analisado: "):
            period_text = line.split(":", 1)[1].strip()
            if " ate " in period_text:
                parts = period_text.split(" ate ", 1)
                data["period_start"] = parts[0].strip()
                data["period_end"] = parts[1].strip()
            continue
        if line.startswith("Wins: "):
            data["wins"] = _parse_int(line.split(":", 1)[1])
            continue
        if line.startswith("Losses: "):
            data["losses"] = _parse_int(line.split(":", 1)[1])
            continue
        if line.startswith("Draws: "):
            data["draws"] = _parse_int(line.split(":", 1)[1])
            continue
        if line.startswith("Sinais: "):
            data["signals"] = _parse_int(line.split(":", 1)[1])
            continue
        if line.startswith("Assertividade: "):
            hit = line.split(":", 1)[1].strip()
            data["hit_rate"] = hit
            data["hit_rate_value"] = _parse_percent(hit)
            continue
        if section == "year":
            parsed = _parse_bucket_line(line, "ano")
            if parsed is not None:
                data["year_rows"].append(parsed)
            continue
        if section == "date":
            parsed = _parse_bucket_line(line, "data")
            if parsed is not None:
                data["date_rows"].append(parsed)
            continue
    return data


def _copy_report(report_path: Path, reports_dir: Path, index: int, symbol: str) -> Path:
    target = reports_dir / f"{index:02d}_{_safe_name(symbol)}_{report_path.name}"
    shutil.copy2(report_path, target)
    return target


def _write_summary_files(
    output_dir: Path,
    results: list[BatchRunResult],
    parsed_reports: list[dict[str, Any]],
    warnings: list[str],
) -> None:
    summary_json_path = output_dir / "batch_summary.json"
    summary_csv_path = output_dir / "batch_summary.csv"
    buckets_csv_path = output_dir / "batch_buckets.csv"
    summary_txt_path = output_dir / "batch_summary.txt"

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "warnings": warnings,
        "results": [asdict(item) for item in results],
        "parsed_reports": parsed_reports,
    }
    summary_json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    with summary_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "index",
                "symbol",
                "status",
                "message",
                "wins",
                "losses",
                "draws",
                "signals",
                "hit_rate",
                "period_start",
                "period_end",
                "report_file",
                "elapsed_seconds",
            ],
        )
        writer.writeheader()
        for item in results:
            writer.writerow(asdict(item))

    bucket_rows: list[dict[str, Any]] = []
    for report in parsed_reports:
        bucket_rows.extend(report.get("year_rows", []))
        bucket_rows.extend(report.get("date_rows", []))

    with buckets_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "bucket_type",
                "bucket",
                "symbol",
                "wins",
                "losses",
                "draws",
                "signals",
                "hit",
                "hit_value",
            ],
        )
        writer.writeheader()
        for row in bucket_rows:
            writer.writerow(row)

    ordered = sorted(
        results,
        key=lambda item: (item.status == "ok", item.hit_rate_value, item.signals),
        reverse=True,
    )
    lines = [
        "RESUMO BATCH BACKTEST MT5",
        f"Gerado em: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total de ativos: {len(results)}",
        f"Sucesso: {sum(1 for item in results if item.status == 'ok')}",
        f"Falha: {sum(1 for item in results if item.status != 'ok')}",
        "",
        "RANKING",
    ]
    for item in ordered:
        lines.append(
            (
                f"{item.index:02d}. {item.symbol} | status={item.status} | "
                f"wins={item.wins} | losses={item.losses} | draws={item.draws} | "
                f"sinais={item.signals} | hit={item.hit_rate} | msg={item.message}"
            )
        )
    if warnings:
        lines.append("")
        lines.append("AVISOS")
        lines.extend(warnings)
    summary_txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    terminal_path = Path(str(args.terminal)).expanduser().resolve()
    data_dir = Path(str(args.data_dir)).expanduser().resolve()
    common_files_dir = _resolve_common_files_dir(str(args.common_files_dir or ""))
    _ensure_mt5_paths(terminal_path, data_dir, common_files_dir)

    symbols = _parse_symbols(str(args.symbols))
    if not symbols:
        raise RuntimeError("Nenhum ativo valido foi informado.")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if str(args.output_dir or "").strip():
        output_dir = Path(str(args.output_dir)).expanduser().resolve()
    else:
        output_dir = (Path.cwd() / "mt5_batch_backtests" / stamp).resolve()
    reports_dir = output_dir / "reports"
    configs_dir = output_dir / "configs"
    output_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    configs_dir.mkdir(parents=True, exist_ok=True)

    set_file_name = _prepare_set_file(str(args.set_file or ""), data_dir)

    warnings: list[str] = []
    if not set_file_name:
        warnings.append(
            "Nenhum .set foi informado. O MT5 pode usar defaults do EA, mas para congelar "
            "exatamente os parametros do tester o ideal e salvar um preset e passar --set-file."
        )

    results: list[BatchRunResult] = []
    parsed_reports: list[dict[str, Any]] = []

    print(f"Terminal MT5: {terminal_path}")
    print(f"Pasta de dados: {data_dir}")
    print(f"Common Files:  {common_files_dir}")
    print(f"Ativos no lote: {len(symbols)}")
    print(f"Saida: {output_dir}")
    if set_file_name:
        print(f"Preset .set: {set_file_name}")
    else:
        print("Preset .set: nao informado")

    for index, symbol in enumerate(symbols, start=1):
        started_dt = datetime.now()
        started_ts = time.time()
        print(f"[{index}/{len(symbols)}] Rodando backtest de {symbol} no MT5...")

        ini_path = configs_dir / f"{index:02d}_{_safe_name(symbol)}.ini"
        ini_path.write_text(_build_ini_content(args, symbol, set_file_name), encoding="utf-8")
        before = _snapshot_reports(common_files_dir, symbol, str(args.period))

        exit_code, exit_message = _run_mt5(
            terminal_path=terminal_path,
            ini_path=ini_path,
            portable=bool(args.portable),
            timeout_minutes=int(args.timeout_minutes),
        )

        report_path = _find_newest_report(
            common_files_dir=common_files_dir,
            symbol=symbol,
            period=str(args.period),
            before=before,
            wait_seconds=int(args.wait_report_seconds),
        )

        finished_dt = datetime.now()
        elapsed = round(time.time() - started_ts, 2)
        result = BatchRunResult(
            index=index,
            symbol=symbol,
            status="error",
            message=exit_message,
            started_at=started_dt.isoformat(timespec="seconds"),
            finished_at=finished_dt.isoformat(timespec="seconds"),
            elapsed_seconds=elapsed,
        )

        if report_path is None:
            result.message = f"{exit_message}; relatorio TXT nao encontrado"
            print(f"  -> falhou: {result.message}")
            results.append(result)
            continue

        copied_report = _copy_report(report_path, reports_dir, index, symbol)
        parsed = _parse_ea_report(copied_report)
        parsed_reports.append(parsed)

        result.status = "ok"
        result.message = f"{exit_message}; relatorio capturado"
        result.report_file = str(copied_report)
        result.wins = int(parsed.get("wins", 0) or 0)
        result.losses = int(parsed.get("losses", 0) or 0)
        result.draws = int(parsed.get("draws", 0) or 0)
        result.signals = int(parsed.get("signals", 0) or 0)
        result.hit_rate = str(parsed.get("hit_rate", "0.0%") or "0.0%")
        result.hit_rate_value = float(parsed.get("hit_rate_value", 0.0) or 0.0)
        result.period_start = str(parsed.get("period_start", "") or "")
        result.period_end = str(parsed.get("period_end", "") or "")

        if exit_code != 0:
            result.message = f"{exit_message}; relatorio capturado apesar do codigo"

        print(
            f"  -> ok: wins={result.wins} losses={result.losses} "
            f"draws={result.draws} sinais={result.signals} hit={result.hit_rate}"
        )
        results.append(result)

    _write_summary_files(output_dir, results, parsed_reports, warnings)

    print("")
    print("Lote concluido.")
    print(f"Resumo JSON: {output_dir / 'batch_summary.json'}")
    print(f"Resumo CSV:  {output_dir / 'batch_summary.csv'}")
    print(f"Buckets CSV: {output_dir / 'batch_buckets.csv'}")
    print(f"Resumo TXT:  {output_dir / 'batch_summary.txt'}")
    print(f"Relatorios:  {reports_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
