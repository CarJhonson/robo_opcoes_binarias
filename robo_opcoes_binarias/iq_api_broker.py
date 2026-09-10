"""Execução de opções na IQ Option via API (sem OCR/cliques)."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class IqApiOrderResult:
    ok: bool
    order_id: Any = None
    mode: str = ""  # digital | binary
    active: str = ""
    amount: float = 0.0
    direction: str = ""
    duration_minutes: int = 0
    error: str = ""
    profit: float | None = None
    win: bool | None = None


def _strip_otc(sym: str) -> tuple[str, bool]:
    s = str(sym or "").strip().upper()
    is_otc = "OTC" in s
    compact = re.sub(r"[^A-Z0-9]", "", s)
    for suffix in ("OTCIQO", "OTCIQ", "OTC"):
        if compact.endswith(suffix):
            compact = compact[: -len(suffix)]
            is_otc = True
            break
    return compact, is_otc


def normalize_iq_active(symbol: str, *, force_otc: bool | None = None) -> str:
    """Converte EURUSD / EURUSDOTC / EURUSD (OTC) → EURUSD ou EURUSD-OTC."""
    base, is_otc = _strip_otc(symbol)
    if not base:
        return ""
    if force_otc is True:
        is_otc = True
    elif force_otc is False:
        is_otc = False
    if is_otc:
        return f"{base}-OTC"
    return base


def timeframe_to_minutes(tf: str, expiry_seconds: int | None = None) -> int:
    if expiry_seconds is not None and int(expiry_seconds) > 0:
        mins = max(1, int(round(float(expiry_seconds) / 60.0)))
        return min(60, mins)
    s = str(tf or "").strip().upper().replace(" ", "")
    if s.startswith("M"):
        s = s[1:]
    if s.endswith("M"):
        s = s[:-1]
    try:
        n = int(float(s))
    except Exception:
        n = 5
    if n <= 0:
        n = 5
    return min(60, n)


class IqApiBroker:
    """Cliente fino sobre iqoptionapi.stable_api.IQ_Option."""

    def __init__(
        self,
        *,
        email: str = "",
        password: str = "",
        email_env: str = "IQ_EMAIL",
        password_env: str = "IQ_PASSWORD",
        account_type: str = "PRACTICE",
        instrument_mode: str = "auto",
        connect_timeout_seconds: float = 20.0,
    ) -> None:
        self._email = str(email or "").strip()
        self._password = str(password or "").strip()
        self._email_env = str(email_env or "IQ_EMAIL").strip() or "IQ_EMAIL"
        self._password_env = str(password_env or "IQ_PASSWORD").strip() or "IQ_PASSWORD"
        self._account_type = str(account_type or "PRACTICE").strip().upper() or "PRACTICE"
        if self._account_type not in {"PRACTICE", "REAL"}:
            self._account_type = "PRACTICE"
        mode = str(instrument_mode or "auto").strip().lower()
        self._instrument_mode = mode if mode in {"auto", "binary", "digital"} else "auto"
        self._connect_timeout_seconds = max(5.0, float(connect_timeout_seconds or 20.0))
        self._api = None
        self._lock = threading.RLock()
        self._connected = False

    @property
    def account_type(self) -> str:
        return self._account_type

    @property
    def instrument_mode(self) -> str:
        return self._instrument_mode

    def set_account_type(self, account_type: str) -> None:
        acc = str(account_type or "PRACTICE").strip().upper() or "PRACTICE"
        if acc not in {"PRACTICE", "REAL"}:
            acc = "PRACTICE"
        with self._lock:
            if self._account_type == acc:
                return
            self._account_type = acc
            if self._api is not None and self._connected:
                try:
                    self._api.change_balance(acc)
                    logger.info("IQ API: conta alterada para %s", acc)
                except Exception as e:
                    logger.warning("IQ API: falha ao trocar conta para %s: %s", acc, e)

    def set_instrument_mode(self, mode: str) -> None:
        m = str(mode or "auto").strip().lower()
        if m not in {"auto", "binary", "digital"}:
            m = "auto"
        self._instrument_mode = m

    def _resolve_credentials(self) -> tuple[str, str]:
        email = self._email or str(os.environ.get(self._email_env, "") or "").strip()
        password = self._password or str(os.environ.get(self._password_env, "") or "").strip()
        return email, password

    def connect(self, *, refresh_actives: bool = True) -> bool:
        with self._lock:
            if self._connected and self._api is not None:
                return True
            try:
                from .iqoptionapi_compat import apply_iqoptionapi_websocket_compat

                apply_iqoptionapi_websocket_compat()
                from iqoptionapi.stable_api import IQ_Option  # type: ignore[import-not-found]
            except Exception as e:
                raise RuntimeError(
                    "Instale iqoptionapi para execução via API "
                    "(pip install --no-deps git+https://github.com/iqoptionapi/iqoptionapi.git)"
                ) from e

            email, password = self._resolve_credentials()
            if not email or not password:
                raise RuntimeError(
                    f"Defina {self._email_env} e {self._password_env} no ambiente/.env "
                    "para operar a IQ Option via API."
                )

            api = IQ_Option(email, password)
            # connect() da lib pode ficar em loop em balance_id se a sessão conflitar
            box: dict[str, Any] = {}

            def _do_connect() -> None:
                try:
                    box["check"], box["reason"] = api.connect()
                except Exception as e:
                    box["error"] = e

            th = threading.Thread(target=_do_connect, daemon=True)
            th.start()
            # Timeout curto o bastante para a UI não parecer "morta".
            th.join(max(12.0, float(self._connect_timeout_seconds)))
            if th.is_alive():
                raise RuntimeError(
                    "Timeout ao conectar na IQ Option API. "
                    "Pare o monitoramento (Copy Trader) e tente de novo — "
                    "duas sessões IQ ao mesmo tempo costumam travar."
                )
            if "error" in box:
                raise RuntimeError(f"Falha ao conectar na IQ Option API: {box['error']}") from box["error"]
            check = box.get("check")
            reason = box.get("reason")
            if not check:
                raise RuntimeError(f"Falha ao conectar na IQ Option API: {reason}")

            try:
                api.change_balance(self._account_type)
            except Exception as e:
                logger.warning("IQ API: change_balance(%s) falhou: %s", self._account_type, e)

            if refresh_actives:
                try:
                    _refresh_binary_actives(api)
                except Exception as e:
                    logger.warning("IQ API: refresh de ativos falhou: %s", e)

            self._api = api
            self._connected = True
            logger.info("IQ API: conectado (conta=%s, modo=%s)", self._account_type, self._instrument_mode)
            return True

    def ensure_connected(self, *, refresh_actives: bool = True) -> None:
        if self._connected and self._api is not None:
            return
        self.connect(refresh_actives=refresh_actives)

    def refresh_actives(self) -> None:
        """Atualiza opcode turbo/binary (necessário para OTCs que não estão no ACTIVES estático)."""
        self.ensure_connected()
        with self._lock:
            if self._api is not None:
                _refresh_binary_actives(self._api)

    def get_balance(self) -> float | None:
        self.ensure_connected()
        with self._lock:
            try:
                return float(self._api.get_balance())  # type: ignore[union-attr]
            except Exception:
                return None

    def resolve_active(self, symbol: str, *, prefer_otc: bool | None = None) -> str:
        active = normalize_iq_active(symbol, force_otc=prefer_otc)
        if not active:
            raise RuntimeError(f"Símbolo IQ inválido: {symbol}")
        return active

    def _server_timestamp(self) -> float:
        """Timestamp confiável: timesync da IQ, com fallback se estiver travado/atrasado."""
        local = float(time.time())
        server: float | None = None
        api = self._api
        if api is not None:
            try:
                ts = getattr(getattr(api, "api", None), "timesync", None)
                if ts is not None and getattr(ts, "server_timestamp", None):
                    server = float(ts.server_timestamp)
            except Exception:
                pass
            if server is None:
                try:
                    if hasattr(api, "get_server_timestamp"):
                        server = float(api.get_server_timestamp())
                except Exception:
                    pass
        if server is None or server < 1_000_000_000:
            # timesync ainda em ms/1000 do init (epoch ~1970) ou ausente
            return local
        # timesync atrasado em relação ao PC (comum se o WS não atualiza)
        if local - server > 2.0:
            logger.warning(
                "IQ API: timesync atrasado %.1fs vs PC — usando relógio local p/ expiração.",
                local - server,
            )
            return local
        if server - local > 180.0:
            logger.warning(
                "IQ API: timesync adiantado %.1fs vs PC — usando relógio local p/ expiração.",
                server - local,
            )
            return local
        return server

    def _seconds_to_next_candle(self, period_seconds: int) -> float:
        period = max(60, int(period_seconds))
        now = self._server_timestamp()
        into = float(now) % float(period)
        return max(0.0, float(period) - into)

    def _wait_for_entry_candle(
        self,
        duration_min: int,
        *,
        edge_seconds: float = 28.0,
        buffer_after_open: float = 1.5,
    ) -> None:
        """Se o sinal chega perto do fim da vela, espera a abertura da próxima.

        O EA Bollinger arma com alguns segundos de antecedência; nessa janela a IQ
        costuma recusar buy() (expiração / 'asset not available').
        """
        period = max(60, int(duration_min) * 60)
        left = self._seconds_to_next_candle(period)
        if left > float(edge_seconds):
            logger.debug(
                "IQ API: longe da virada da vela (%dm): faltam %.1fs — entra agora.",
                int(duration_min),
                left,
            )
            return
        wait = float(left) + float(buffer_after_open)
        logger.info(
            "IQ API: sinal perto da virada M%d (faltam %.1fs p/ fechar). "
            "Aguardando abertura da próxima vela (sleep %.1fs)…",
            int(duration_min),
            left,
            wait,
        )
        time.sleep(max(0.2, wait))

    def _probe_binary_markets(self, active: str) -> dict[str, Any]:
        """Consulta turbo/binary via get_all_init_v2 (mais leve que get_all_open_time)."""
        out: dict[str, Any] = {
            "active": active,
            "turbo_open": None,
            "binary_open": None,
            "turbo_id": None,
            "binary_id": None,
            "found": False,
            "detail": "",
        }
        api = self._api
        if api is None:
            out["detail"] = "api_none"
            return out
        try:
            _refresh_binary_actives(api)
        except Exception as e:
            out["detail"] = f"refresh_failed:{e}"
        data = None
        try:
            if hasattr(api, "get_all_init_v2"):
                data = api.get_all_init_v2()
        except Exception as e:
            out["detail"] = f"init_v2_failed:{e}"
            return out
        if not isinstance(data, dict):
            out["detail"] = "init_v2_empty"
            return out

        want = str(active or "").strip().upper().replace(" ", "")
        candidates = {want, want.replace("-", ""), want.replace("-OTC", "OTC")}

        def _is_open(info: dict) -> bool:
            suspended = info.get("is_suspended")
            if suspended is True or suspended == 1 or str(suspended).lower() == "true":
                return False
            enabled = info.get("enabled")
            if enabled is False or enabled == 0 or str(enabled).lower() == "false":
                return False
            # Alguns payloads trazem schedule; se existir, exige agora dentro da janela.
            schedule = info.get("schedule")
            if isinstance(schedule, list) and schedule:
                now = self._server_timestamp()
                for slot in schedule:
                    if not isinstance(slot, dict):
                        continue
                    try:
                        start = float(slot.get("open") or 0)
                        end = float(slot.get("close") or 0)
                    except Exception:
                        continue
                    if start and end and start <= now <= end:
                        return True
                return False
            return True

        def _scan(market: str) -> bool | None:
            section = data.get(market)
            if not isinstance(section, dict):
                return None
            actives = section.get("actives")
            if not isinstance(actives, dict):
                return None
            for aid, info in actives.items():
                if not isinstance(info, dict):
                    continue
                raw_name = str(info.get("name") or "")
                name = raw_name.split(".")[-1].strip().upper().replace(" ", "")
                if name not in candidates and str(aid) not in candidates:
                    continue
                out["found"] = True
                try:
                    out[f"{market}_id"] = int(aid)
                except Exception:
                    pass
                return _is_open(info)
            return None

        out["turbo_open"] = _scan("turbo")
        out["binary_open"] = _scan("binary")
        if out["turbo_open"] is True or out["binary_open"] is True:
            out["detail"] = "open"
        elif out["found"]:
            out["detail"] = "closed_or_suspended"
        else:
            out["detail"] = "not_listed"
        return out

    def _wait_purchase_window(self, duration_min: int, *, min_remaining: float = 18.0, max_wait: float = 45.0) -> float | None:
        """Espera janela mínima para buy() (evita recusa perto do fechamento da expiração)."""
        api = self._api
        if api is None:
            return None
        deadline = time.monotonic() + float(max_wait)
        last_rem: float | None = None
        while time.monotonic() < deadline:
            try:
                rem = api.get_remaning(int(duration_min))
                if rem == "ERROR duration" or rem is None:
                    return last_rem
                rem_f = float(rem)
                last_rem = rem_f
                if rem_f >= float(min_remaining):
                    return rem_f
                # muito perto do fim: espera um pouco e reconsulta
                sleep_s = min(3.0, max(0.4, rem_f + 1.0))
                logger.info(
                    "IQ API: janela curta para %dm (resta %.1fs). Aguardando %.1fs…",
                    int(duration_min),
                    rem_f,
                    sleep_s,
                )
                time.sleep(sleep_s)
            except Exception as e:
                logger.debug("IQ API get_remaning: %s", e)
                return last_rem
        return last_rem

    def _ensure_balance_mode(self) -> Any:
        """Garante user_balance_id alinhado com REAL/PRACTICE antes do buy."""
        api = self._api
        assert api is not None
        try:
            api.change_balance(self._account_type)
        except Exception as e:
            logger.warning("IQ API: change_balance(%s) antes do buy: %s", self._account_type, e)
        try:
            import iqoptionapi.global_value as global_value  # type: ignore[import-not-found]

            return getattr(global_value, "balance_id", None)
        except Exception:
            return None

    def _turbo_expiration_candidates(self, duration_min: int) -> list[int]:
        """Expirations turbo (1–5m) com a fórmula estável da comunidade IQ.

        z = início do minuto atual (ou +1 se segundos>30); expired = z + duration*60.
        """
        dur = max(1, min(5, int(duration_min)))
        now = float(self._server_timestamp())
        sec = now % 60.0
        if sec > 30.0:
            z = now - sec + 60.0
        else:
            z = now - sec
        target = int(z + dur * 60)
        offsets = (0, 60, -60, 120, -120)
        out: list[int] = []
        seen: set[int] = set()
        for off in offsets:
            exp = int(target + off)
            if exp - now < 20.0:
                continue
            if exp in seen:
                continue
            seen.add(exp)
            out.append(exp)
        return out

    def _buy_binary_raw(
        self,
        amount: float,
        active_key: str,
        direction: str,
        *,
        option: str,
        expired: int,
        active_id: int | None = None,
    ) -> tuple[bool, Any]:
        """Compra turbo/binary com expiração explícita (evita bug do get_expiration_time)."""
        api = self._api
        assert api is not None
        import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

        old_id = OP_code.ACTIVES.get(active_key)
        if active_id is not None:
            OP_code.ACTIVES[active_key] = int(active_id)
        try:
            if hasattr(api, "buy_by_raw_expirations"):
                return api.buy_by_raw_expirations(
                    float(amount), active_key, direction, str(option), int(expired)
                )
            dur = max(1, int(round((float(expired) - self._server_timestamp()) / 60.0)))
            return api.buy(float(amount), active_key, direction, int(dur))
        finally:
            if old_id is not None:
                OP_code.ACTIVES[active_key] = old_id

    def _buy_binary(self, amount: float, active: str, direction: str, duration_min: int) -> IqApiOrderResult:
        assert self._api is not None
        try:
            active_key = _ensure_active_opcode(self._api, active)
        except Exception as e:
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=f"active_not_found:{e}",
            )

        status = self._probe_binary_markets(active_key)
        turbo_open = status.get("turbo_open")
        binary_open = status.get("binary_open")
        turbo_id = status.get("turbo_id")
        binary_id = status.get("binary_id")
        logger.info(
            "IQ API: status %s turbo=%s(id=%s) binary=%s(id=%s) (%s)",
            active_key,
            turbo_open,
            turbo_id,
            binary_open,
            binary_id,
            status.get("detail"),
        )
        if status.get("found") and turbo_open is not True and binary_open is not True:
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=(
                    f"asset_closed_api:turbo={turbo_open},binary={binary_open} "
                    f"(na API este ativo não está aberto — mesmo que a tela mostre Blitz/Forex)"
                ),
            )

        rem = self._wait_purchase_window(int(duration_min), min_remaining=18.0, max_wait=40.0)
        if rem is not None and rem < 12.0:
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=f"expiry_window_too_short:restam_{rem:.0f}s_para_{duration_min}m",
            )

        balance_id = self._ensure_balance_mode()
        fallback_id = _resolve_active_id(self._api, active_key)
        dur = max(1, int(duration_min))
        errors: list[str] = []

        # 1) Turbo explícito (M1–M5): caminho preferencial.
        if dur <= 5 and turbo_open is not False:
            use_id = int(turbo_id) if turbo_id is not None else fallback_id
            for expired in self._turbo_expiration_candidates(dur):
                left = float(expired) - self._server_timestamp()
                logger.info(
                    "IQ API: buy turbo raw %s %s $%.2f exp=%s (em %.0fs) "
                    "active_id=%s balance_id=%s conta=%s",
                    active_key,
                    direction,
                    float(amount),
                    expired,
                    left,
                    use_id,
                    balance_id,
                    self._account_type,
                )
                try:
                    check, order_id = self._buy_binary_raw(
                        float(amount),
                        active_key,
                        direction,
                        option="turbo",
                        expired=int(expired),
                        active_id=int(use_id) if use_id is not None else None,
                    )
                except KeyError:
                    errors.append(f"turbo_keyerror:{active_key}")
                    break
                except Exception as e:
                    errors.append(f"turbo_exception:{e}")
                    continue
                if check:
                    return IqApiOrderResult(
                        ok=True,
                        order_id=order_id,
                        mode="binary",
                        active=active_key,
                        amount=float(amount),
                        direction=direction,
                        duration_minutes=int(dur),
                    )
                errors.append(f"turbo_exp_{expired}:{order_id}")
                # Valor abaixo do mínimo: não adianta tentar outra expiração.
                if "smaller than the allowed minimum" in str(order_id or "").lower():
                    break

            if dur > 1 and not any(
                "smaller than the allowed minimum" in str(e).lower() for e in errors
            ):
                for expired in self._turbo_expiration_candidates(1)[:2]:
                    logger.info(
                        "IQ API: retry turbo M1 raw %s exp=%s (após falha M%d)",
                        active_key,
                        expired,
                        dur,
                    )
                    try:
                        check, order_id = self._buy_binary_raw(
                            float(amount),
                            active_key,
                            direction,
                            option="turbo",
                            expired=int(expired),
                            active_id=int(use_id) if use_id is not None else None,
                        )
                    except Exception as e:
                        errors.append(f"turbo_m1_exception:{e}")
                        continue
                    if check:
                        return IqApiOrderResult(
                            ok=True,
                            order_id=order_id,
                            mode="binary",
                            active=active_key,
                            amount=float(amount),
                            direction=direction,
                            duration_minutes=1,
                        )
                    errors.append(f"turbo_m1_exp_{expired}:{order_id}")
                    if "smaller than the allowed minimum" in str(order_id or "").lower():
                        break

        # 2) Fallback buy() clássico.
        if any("smaller than the allowed minimum" in str(e).lower() for e in errors):
            msg = "Cannot purchase an option: your investment amount is smaller than the allowed minimum."
            tip = (
                f"buy_binary_failed:{msg}"
                f"|active_id={fallback_id}|balance_id={balance_id}|conta={self._account_type}"
                f"|dica:valor ${float(amount):.2f} abaixo do mínimo da IQ na conta "
                f"{self._account_type} para {active_key} — aumente o valor da mão "
                f"(na REAL forex costuma ser $2 ou mais)"
                f"|tries:{'|'.join(errors[:3])}"
            )
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=tip,
            )

        try:
            use_id = int(binary_id) if binary_id is not None else (
                int(turbo_id) if turbo_id is not None else fallback_id
            )
            if use_id is not None:
                import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

                OP_code.ACTIVES[active_key] = int(use_id)
            logger.info(
                "IQ API: fallback buy() clássico %s %dm active_id=%s balance_id=%s",
                active_key,
                dur,
                use_id,
                balance_id,
            )
            check, order_id = self._api.buy(float(amount), active_key, direction, int(dur))
        except KeyError:
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=f"buy_binary_keyerror:{active_key}|{'|'.join(errors[:4])}",
            )
        except Exception as e:
            return IqApiOrderResult(
                ok=False,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=f"buy_binary_exception:{e}|{'|'.join(errors[:4])}",
            )
        if check:
            return IqApiOrderResult(
                ok=True,
                order_id=order_id,
                mode="binary",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
            )

        msg = str(order_id or "")
        msg_l = msg.lower()
        detail = "|".join(errors[:5])
        tip = (
            f"buy_binary_failed:{order_id}"
            f"|active_id={fallback_id}|balance_id={balance_id}|conta={self._account_type}"
        )
        if "smaller than the allowed minimum" in msg_l or "minimum" in msg_l:
            tip += (
                f"|dica:valor ${float(amount):.2f} abaixo do mínimo da IQ na conta "
                f"{self._account_type} para {active_key} — aumente o valor da mão "
                f"(na REAL forex costuma ser $2 ou mais)"
            )
        elif "not available" in msg_l:
            tip += (
                f"|dica:turbo/binary via API para {active_key} "
                f"(Blitz/Forex na tela NÃO entram por esta API)"
            )
        if detail:
            tip = f"{tip}|tries:{detail}"
        return IqApiOrderResult(
            ok=False,
            mode="binary",
            active=active_key,
            amount=float(amount),
            direction=direction,
            duration_minutes=int(duration_min),
            error=tip,
        )

    def _ensure_digital_ready(self) -> bool:
        """Atualiza underlying digital antes de comprar (lista costuma chegar vazia)."""
        api = self._api
        if api is None:
            return False
        try:
            if hasattr(api, "get_digital_underlying_list_data"):
                data = api.get_digital_underlying_list_data()
                if isinstance(data, dict) and data.get("underlying"):
                    try:
                        getter = getattr(api, "_IQ_Option__get_digital_open", None)
                        if callable(getter):
                            getter()
                    except Exception:
                        pass
                    return True
        except Exception as e:
            logger.warning("IQ API: refresh digital underlying falhou: %s", e)
        return False

    def _prepare_digital_quotes(self, active: str, duration_min: int) -> bool:
        """Assina quotes digitais e espera o primeiro tick."""
        inst, err = self._resolve_digital_spot_instrument(
            active, "call", duration_min, wait_seconds=3.5
        )
        # resolve já assina; aqui só valida se algo chegou
        return bool(inst) or err is None

    def _subscribe_digital_quotes_multi(self, active: str, duration_min: int, active_id: int) -> None:
        """Tenta vários formatos de expiration_period (segundos e minutos)."""
        api = self._api
        assert api is not None
        inner = getattr(api, "api", None)
        if inner is None:
            return
        dur = max(1, int(duration_min))
        periods = []
        for p in (dur * 60, dur, 60, 300, 1, 5):
            if p not in periods:
                periods.append(int(p))
        for period in periods:
            payload = {
                "name": "instrument-quotes-generated",
                "params": {
                    "routingFilters": {
                        "active": int(active_id),
                        "expiration_period": int(period),
                        "kind": "digital-option",
                    }
                },
                "version": "1.0",
            }
            try:
                inner.send_websocket_request("subscribeMessage", payload)
            except Exception as e:
                logger.debug("subscribe digital period=%s: %s", period, e)
        # Também o caminho oficial da lib
        try:
            if hasattr(api, "subscribe_strike_list"):
                api.subscribe_strike_list(active, dur)
        except Exception as e:
            logger.debug("subscribe_strike_list: %s", e)

    def _digital_spot_id_candidates(
        self,
        active: str,
        direction: str,
        duration_min: int,
        *,
        active_id: int | None = None,
    ) -> list[str]:
        """Gera instrument_id digitais SPT (formato v2 moderno + v1 legado)."""
        from datetime import datetime, timedelta, timezone

        dur = max(1, int(duration_min))
        # Digitais costumam aceitar 1 / 5 / 15.
        if dur not in (1, 5, 15):
            if dur < 3:
                dur = 1
            elif dur < 10:
                dur = 5
            else:
                dur = 15
        action = "C" if str(direction).lower() in {"call", "buy", "up"} else "P"
        now = float(self._server_timestamp())
        dt = datetime.fromtimestamp(now, tz=timezone.utc).replace(second=0, microsecond=0)
        minute = int(dt.minute)
        add = dur - (minute % dur)
        if add <= 0:
            add = dur
        base = dt + timedelta(minutes=add)
        if (base.timestamp() - now) < 35.0:
            base = base + timedelta(minutes=dur)

        out: list[str] = []
        seen: set[str] = set()
        for off_min in (0, dur, 2 * dur, -dur, 3 * dur):
            exp_dt = base + timedelta(minutes=off_min)
            if exp_dt.timestamp() - now < 25.0:
                continue
            stamp = exp_dt.strftime("%Y%m%d%H%M")  # UTC
            # Formato moderno (2025+): do{assetId}A{YYYYMMDD}D{HHMM}00T{n}M{C|P}SPT
            if active_id is not None:
                v2 = (
                    f"do{int(active_id)}A{stamp[:8]}D{stamp[8:]}00T"
                    f"{dur}M{action}SPT"
                )
                if v2 not in seen:
                    seen.add(v2)
                    out.append(v2)
            # Formato legado
            v1 = f"do{active}{stamp}PT{dur}M{action}SPT"
            if v1 not in seen:
                seen.add(v1)
                out.append(v1)
        return out

    def _resolve_digital_spot_instrument(
        self,
        active: str,
        direction: str,
        duration_min: int,
        *,
        wait_seconds: float = 6.0,
    ) -> tuple[str | None, str | None]:
        """Obtém instrument_id SPT ao vivo (evita 'invalid instrument')."""
        api = self._api
        if api is None:
            return None, "api_none"
        dur = max(1, int(duration_min))
        period = dur * 60
        action = "C" if str(direction).lower() in {"call", "buy", "up"} else "P"
        inner = getattr(api, "api", None)
        if inner is None:
            return None, "inner_api_none"

        try:
            import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

            active_id = OP_code.ACTIVES.get(active)
            if active_id is None:
                active_id = _resolve_active_id(api, active)
        except Exception:
            active_id = _resolve_active_id(api, active)

        if active_id is None:
            return None, f"subscribe_active_missing:{active}"

        try:
            cache = getattr(inner, "_robo_digital_quotes", None)
            if isinstance(cache, dict):
                cache.pop((int(active_id), int(period)), None)
                cache.pop((int(active_id), "latest"), None)
            # liga contador de msgs WS
            inner._robo_ws_msg_counts = {}
            logger.info(
                "IQ API: subscribe digital quotes active=%s id=%s period=%ss",
                active,
                active_id,
                period,
            )
            self._subscribe_digital_quotes_multi(active, dur, int(active_id))
        except KeyError as e:
            return None, f"subscribe_active_missing:{e}"
        except Exception as e:
            return None, f"subscribe_failed:{e}"

        def _pick_from_map(data: dict) -> str | None:
            spot_exact = None
            spot_any = None
            active_compact = active.upper().replace("-", "")
            for sym in data.keys():
                s = str(sym)
                su = s.upper().replace("-", "")
                if "SPT" not in s.upper():
                    continue
                if active_compact and active_compact not in su:
                    continue
                if s.endswith(f"{action}SPT"):
                    spot_exact = s
                    break
                if f"PT{dur}M{action}" in s and spot_any is None:
                    spot_any = s
            return spot_exact or spot_any

        deadline = time.time() + float(wait_seconds)
        last_sample: list[str] = []
        while time.time() < deadline:
            maps: list[dict] = []
            cache = getattr(inner, "_robo_digital_quotes", None)
            if isinstance(cache, dict):
                for key in ((int(active_id), int(period)), (int(active_id), "latest")):
                    packed = cache.get(key)
                    if isinstance(packed, dict) and packed.get("symbols"):
                        maps.append(packed["symbols"])
            try:
                d1 = inner.instrument_quites_generated_data.get(active, {}).get(period) or {}
                if isinstance(d1, dict) and d1:
                    maps.append(d1)
            except Exception:
                pass
            try:
                import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

                for name, aid in list(getattr(OP_code, "ACTIVES", {}) or {}).items():
                    try:
                        if int(aid) != int(active_id):
                            continue
                    except Exception:
                        continue
                    dd = inner.instrument_quites_generated_data.get(name, {}).get(period) or {}
                    if isinstance(dd, dict) and dd:
                        maps.append(dd)
            except Exception:
                pass

            for data in maps:
                if not isinstance(data, dict) or not data:
                    continue
                last_sample = [str(k) for k in list(data.keys())[:6]]
                chosen = _pick_from_map(data)
                if chosen:
                    logger.info("IQ API: digital instrument via quote %s", chosen)
                    return chosen, None
            time.sleep(0.12)

        tip = ",".join(last_sample) if last_sample else "sem_quotes"
        counts = getattr(inner, "_robo_ws_msg_counts", {}) or {}
        interesting = {
            k: counts[k]
            for k in counts
            if "quote" in k.lower() or "digital" in k.lower() or "instrument" in k.lower()
        }
        return None, f"digital_quotes_timeout:{tip}|ws={interesting or dict(list(counts.items())[:6])}"

    def _digital_expiration_unix(self, duration_min: int) -> int:
        """Expiração digital alinhada (mesmo espírito do strike_list da lib), em UTC."""
        from datetime import datetime, timedelta, timezone

        dur = max(1, int(duration_min))
        now = float(self._server_timestamp())
        dt = datetime.fromtimestamp(now, tz=timezone.utc).replace(second=0, microsecond=0)
        minute = int(dt.minute)
        add = dur - (minute % dur)
        if add <= 0:
            add = dur
        base = dt + timedelta(minutes=add)
        if base.timestamp() - now < 15.0:
            base = base + timedelta(minutes=dur)
        return int(base.timestamp())

    def _fetch_strike_list_instrument_ids(
        self, active: str, direction: str, duration_min: int, *, wait_seconds: float = 8.0
    ) -> tuple[list[str], str | None]:
        """Pede get-strike-list e extrai instrument_ids call/put (inclui SPT se vier)."""
        api = self._api
        if api is None:
            return [], "api_none"
        inner = getattr(api, "api", None)
        if inner is None or not hasattr(inner, "get_strike_list"):
            return [], "no_strike_list"
        dur = max(1, int(duration_min))
        action = "C" if str(direction).lower() in {"call", "buy", "up"} else "P"
        side = "call" if action == "C" else "put"

        try:
            inner.strike_list = None
            logger.info("IQ API: get-strike-list %s %dm", active, dur)
            inner.get_strike_list(active, dur)
        except Exception as e:
            return [], f"strike_list_send:{e}"

        deadline = time.time() + float(wait_seconds)
        while inner.strike_list is None and time.time() < deadline:
            # Se o handler padrão não preencheu, tenta bolsa diagnóstica
            bag = getattr(inner, "_robo_ws_interesting", None)
            if isinstance(bag, list):
                for item in reversed(bag):
                    name = str(item.get("name") or "").lower()
                    if "strike" in name:
                        inner.strike_list = {"name": item.get("name"), "msg": item.get("msg")}
                        break
            if inner.strike_list is not None:
                break
            time.sleep(0.1)
        payload = inner.strike_list
        if not isinstance(payload, dict):
            return [], "strike_list_timeout"

        msg = payload.get("msg") if isinstance(payload.get("msg"), dict) else payload
        ids: list[str] = []
        strikes = msg.get("strike") or msg.get("strikes") or []
        if isinstance(strikes, list):
            for row in strikes:
                if not isinstance(row, dict):
                    continue
                part = row.get(side) or row.get(action) or row.get(action.lower())
                if isinstance(part, dict) and part.get("id"):
                    ids.append(str(part["id"]))
                elif isinstance(part, str) and part.startswith("do"):
                    ids.append(part)
                # alguns payloads trazem call/put como string id
                for k in ("call", "put"):
                    p2 = row.get(k)
                    if isinstance(p2, dict) and p2.get("id"):
                        iid = str(p2["id"])
                        if (k == side or (action == "C" and k == "call") or (action == "P" and k == "put")):
                            if iid not in ids:
                                ids.append(iid)

        # Varredura textual por instrument_id
        raw = str(payload)
        import re

        for m in re.findall(r"do[A-Z0-9\-]+PT\d+M[CP][A-Z0-9]+", raw, flags=re.I):
            s = str(m)
            if f"PT{dur}M{action}" in s.upper() or f"PT{dur}M{action}" in s:
                if s not in ids:
                    ids.append(s)

        # Prefer SPT
        ids_sorted = sorted(ids, key=lambda s: (0 if s.upper().endswith(f"{action}SPT") else 1, s))
        if not ids_sorted:
            sample = str(msg)[:220].replace("\n", " ")
            return [], f"strike_list_empty:{sample}"
        logger.info("IQ API: strike-list ids=%s", ids_sorted[:5])
        return ids_sorted, None

    def _place_digital_instrument(self, amount: float, instrument_id: str, *, active_id: int | None = None) -> IqApiOrderResult:
        """Compra digital; prefere place v2 (responde 'invalid instrument'; v1 costuma timeout)."""
        from .iqoptionapi_compat import _wait_digital_order_id

        api = self._api
        assert api is not None
        self._ensure_balance_mode()
        inner = getattr(api, "api", None)
        if inner is None:
            return IqApiOrderResult(ok=False, mode="digital", error="inner_api_none")

        if not isinstance(getattr(inner, "digital_option_placed_id", None), dict):
            inner.digital_option_placed_id = {}

        errors: list[str] = []
        # v2 (obrigatório para IDs modernos do{id}A...D...T...)
        is_v2_id = "A" in str(instrument_id) and "D" in str(instrument_id) and "T" in str(instrument_id)
        if hasattr(inner, "place_digital_option_v2") and active_id is not None:
            try:
                logger.info(
                    "IQ API: place digital v2 instrument_id=%s active_id=%s $%.2f",
                    instrument_id,
                    active_id,
                    float(amount),
                )
                request_id = inner.place_digital_option_v2(
                    str(instrument_id), str(int(active_id)), float(amount)
                )
                order_val = _wait_digital_order_id(inner, request_id, timeout_seconds=10.0)
                if isinstance(order_val, int):
                    return IqApiOrderResult(
                        ok=True,
                        order_id=order_val,
                        mode="digital",
                        amount=float(amount),
                    )
                if order_val is not None:
                    errors.append(f"v2:{order_val}")
                else:
                    errors.append("v2:timeout")
            except Exception as e:
                errors.append(f"v2ex:{e}")

        # v1 só para IDs legados (doEURUSD...PT...); evita timeout inútil no formato novo
        if not is_v2_id:
            try:
                logger.info("IQ API: place digital v1 instrument_id=%s $%.2f", instrument_id, float(amount))
                request_id = inner.place_digital_option(str(instrument_id), float(amount))
                order_val = _wait_digital_order_id(inner, request_id, timeout_seconds=8.0)
                if isinstance(order_val, int):
                    return IqApiOrderResult(
                        ok=True,
                        order_id=order_val,
                        mode="digital",
                        amount=float(amount),
                    )
                if order_val is not None:
                    errors.append(f"v1:{order_val}")
                else:
                    errors.append("v1:timeout")
            except Exception as e:
                errors.append(f"v1ex:{e}")

        return IqApiOrderResult(
            ok=False,
            mode="digital",
            amount=float(amount),
            error=f"place_digital_failed:{'|'.join(errors)}|instr={instrument_id}",
        )

    def _resolve_digital_underlying_meta(self, active: str) -> dict[str, Any]:
        """Busca active_id/agenda digitais via get-underlying-list (pode diferir do turbo)."""
        out: dict[str, Any] = {
            "active": active,
            "active_id": None,
            "open": None,
            "found": False,
            "detail": "",
        }
        api = self._api
        if api is None:
            out["detail"] = "api_none"
            return out
        inner = getattr(api, "api", None)
        if inner is None:
            out["detail"] = "inner_none"
            return out

        try:
            # Assina mudanças de posição digital (algumas contas só respondem quotes após isso).
            try:
                if hasattr(api, "subscribe_position_changed"):
                    api.subscribe_position_changed(
                        "digital-options.position-changed", "digital-option", "dig1"
                    )
            except Exception:
                pass

            inner.underlying_list_data = None
            if hasattr(inner, "get_digital_underlying"):
                inner.get_digital_underlying()
            elif hasattr(api, "get_digital_underlying_list_data"):
                data = api.get_digital_underlying_list_data()
                if isinstance(data, dict):
                    inner.underlying_list_data = data

            deadline = time.time() + 8.0
            while inner.underlying_list_data is None and time.time() < deadline:
                time.sleep(0.1)

            data = inner.underlying_list_data
            if not isinstance(data, dict):
                out["detail"] = "underlying_timeout"
                return out

            und = data.get("underlying")
            if not isinstance(und, list):
                # às vezes vem encapsulado
                msg = data.get("msg")
                if isinstance(msg, dict):
                    und = msg.get("underlying")
            if not isinstance(und, list):
                out["detail"] = f"underlying_bad_shape:{list(data.keys())[:8]}"
                return out

            want = str(active or "").strip().upper().replace(" ", "")
            candidates = {want, want.replace("-", ""), want.replace("-OTC", "OTC")}
            now = self._server_timestamp()
            for item in und:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("underlying") or item.get("name") or "").strip().upper()
                name_c = name.replace(" ", "").replace("/", "")
                if name_c not in candidates and name not in candidates:
                    continue
                out["found"] = True
                try:
                    out["active_id"] = int(item.get("active_id") or item.get("id"))
                except Exception:
                    out["active_id"] = item.get("active_id")
                out["open"] = False
                schedule = item.get("schedule") or []
                if isinstance(schedule, list) and schedule:
                    for slot in schedule:
                        if not isinstance(slot, dict):
                            continue
                        try:
                            start = float(slot.get("open") or 0)
                            end = float(slot.get("close") or 0)
                        except Exception:
                            continue
                        if start and end and start <= now <= end:
                            out["open"] = True
                            break
                else:
                    # sem schedule: confia em flags
                    if item.get("is_suspended") is True:
                        out["open"] = False
                    elif item.get("is_enabled") is False:
                        out["open"] = False
                    else:
                        out["open"] = True
                out["detail"] = (
                    f"digital_underlying:{name}|id={out['active_id']}|open={out['open']}"
                )
                logger.info("IQ API: %s", out["detail"])
                return out

            sample = [
                str(i.get("underlying"))
                for i in und[:12]
                if isinstance(i, dict)
            ]
            out["detail"] = f"digital_underlying_not_found:{sample}"
            return out
        except Exception as e:
            out["detail"] = f"digital_underlying_err:{e}"
            return out

    def _buy_digital(self, amount: float, active: str, direction: str, duration_min: int) -> IqApiOrderResult:
        assert self._api is not None
        self._ensure_balance_mode()
        try:
            active_key = _ensure_active_opcode(self._api, active)
        except Exception:
            active_key = active

        errors: list[str] = []
        meta = self._resolve_digital_underlying_meta(active_key)
        errors.append(str(meta.get("detail") or "no_digital_meta"))
        active_id = meta.get("active_id")
        if active_id is None:
            active_id = _resolve_active_id(self._api, active_key)
        else:
            # Preferir opcode do underlying digital
            try:
                import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

                OP_code.ACTIVES[active_key] = int(active_id)
            except Exception:
                pass

        if meta.get("found") and meta.get("open") is False:
            return IqApiOrderResult(
                ok=False,
                mode="digital",
                active=active_key,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=(
                    f"digital_closed_by_schedule:{active_key}|id={active_id}|"
                    f"{meta.get('detail')}"
                ),
            )

        # 1) Candidatos SPT no formato moderno v2 (usa active_id do underlying digital)
        cands = self._digital_spot_id_candidates(
            active_key, direction, int(duration_min), active_id=int(active_id) if active_id is not None else None
        )
        logger.info("IQ API: digital candidatos=%s", cands[:4])
        for iid in cands:
            res = self._place_digital_instrument(
                float(amount), iid, active_id=int(active_id) if active_id is not None else None
            )
            res.active = active_key
            res.direction = direction
            res.duration_minutes = int(duration_min)
            if res.ok:
                return res
            errors.append(f"cand:{iid}:{res.error}")

        # 2) get-strike-list (timeout curto)
        strike_ids, serr = self._fetch_strike_list_instrument_ids(
            active_key, direction, int(duration_min), wait_seconds=4.0
        )
        if strike_ids:
            for iid in strike_ids[:6]:
                res = self._place_digital_instrument(
                    float(amount), iid, active_id=int(active_id) if active_id is not None else None
                )
                res.active = active_key
                res.direction = direction
                res.duration_minutes = int(duration_min)
                if res.ok:
                    return res
                err = str(res.error or "")
                errors.append(err)
                if "not enough" in err.lower() or "balance" in err.lower():
                    break
        else:
            errors.append(str(serr or "strike_list_fail"))

        # 3) Quotes ao vivo
        instrument_id, qerr = self._resolve_digital_spot_instrument(
            active_key, direction, int(duration_min), wait_seconds=3.0
        )
        if instrument_id:
            res = self._place_digital_instrument(
                float(amount),
                instrument_id,
                active_id=int(active_id) if active_id is not None else None,
            )
            res.active = active_key
            res.direction = direction
            res.duration_minutes = int(duration_min)
            if res.ok:
                return res
            errors.append(str(res.error or "quote_buy_failed"))
        else:
            errors.append(str(qerr or "no_digital_quotes"))

        # Diagnóstico: nomes WS interessantes
        try:
            inner = getattr(self._api, "api", None)
            bag = getattr(inner, "_robo_ws_interesting", None) if inner else None
            if isinstance(bag, list) and bag:
                names = [str(x.get("name")) for x in bag[-8:]]
                errors.append(f"ws_digital_msgs:{names}")
            counts = getattr(inner, "_robo_ws_msg_counts", {}) if inner else {}
            if isinstance(counts, dict) and counts:
                errors.append(f"ws_counts:{dict(list(counts.items())[:8])}")
        except Exception:
            pass

        joined = "|".join(errors)
        if len(joined) > 650:
            joined = joined[:650] + "…"
        return IqApiOrderResult(
            ok=False,
            mode="digital",
            active=active_key,
            amount=float(amount),
            direction=direction,
            duration_minutes=int(duration_min),
            error=joined or "buy_digital_failed",
        )

    def _has_usable_digital_list(self) -> bool:
        """True se a API já recebeu lista de digitais (evita hang do buy_digital_spot)."""
        try:
            api = self._api
            if api is None:
                return False
            open_time = getattr(api, "OPEN_TIME", None) or {}
            dig = open_time.get("digital") if isinstance(open_time, dict) else None
            if not isinstance(dig, dict) or not dig:
                return False
            # Qualquer entrada válida já indica que o payload chegou.
            return True
        except Exception:
            return False

    def _buy_digital_with_timeout(
        self,
        amount: float,
        active: str,
        direction: str,
        duration_min: int,
        *,
        timeout_seconds: float = 12.0,
    ) -> IqApiOrderResult:
        """Evita ficar preso minutos em buy_digital_spot quando a IQ não responde."""
        box: dict[str, Any] = {}

        def _run() -> None:
            try:
                box["result"] = self._buy_digital(amount, active, direction, duration_min)
            except Exception as e:
                box["error"] = e

        th = threading.Thread(target=_run, daemon=True)
        th.start()
        th.join(max(3.0, float(timeout_seconds)))
        if th.is_alive():
            logger.warning(
                "IQ API: buy_digital_spot timeout (%.0fs) em %s — caindo para binária/turbo.",
                timeout_seconds,
                active,
            )
            return IqApiOrderResult(
                ok=False,
                mode="digital",
                active=active,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=f"buy_digital_timeout:{int(timeout_seconds)}s",
            )
        if "error" in box:
            return IqApiOrderResult(
                ok=False,
                mode="digital",
                active=active,
                amount=float(amount),
                direction=direction,
                duration_minutes=int(duration_min),
                error=str(box["error"]),
            )
        return box.get("result") or IqApiOrderResult(
            ok=False,
            mode="digital",
            active=active,
            amount=float(amount),
            direction=direction,
            duration_minutes=int(duration_min),
            error="buy_digital_empty",
        )

    def place_option(
        self,
        *,
        symbol: str,
        direction: str,
        amount: float,
        timeframe: str = "M5",
        expiry_seconds: int | None = None,
        prefer_otc: bool | None = None,
        dry_run: bool = False,
    ) -> IqApiOrderResult:
        direction_norm = str(direction or "").strip().lower()
        if direction_norm in {"buy", "up"}:
            direction_norm = "call"
        if direction_norm in {"sell", "down"}:
            direction_norm = "put"
        if direction_norm not in {"call", "put"}:
            return IqApiOrderResult(ok=False, error=f"direction_invalid:{direction}")

        amount_f = float(amount or 0.0)
        if amount_f <= 0.0:
            return IqApiOrderResult(ok=False, error="amount_invalid")

        active = self.resolve_active(symbol, prefer_otc=prefer_otc)
        duration_min = timeframe_to_minutes(timeframe, expiry_seconds)

        if dry_run:
            logger.info(
                "IQ API DRY-RUN: %s %s %s $%.2f %dm",
                active,
                direction_norm,
                self._instrument_mode,
                amount_f,
                duration_min,
            )
            return IqApiOrderResult(
                ok=True,
                order_id=f"dry_{int(time.time())}",
                mode=self._instrument_mode,
                active=active,
                amount=amount_f,
                direction=direction_norm,
                duration_minutes=duration_min,
            )

        self.ensure_connected()
        # Espera virada da vela FORA do lock (não segura a fila inteira no sleep).
        try:
            self._wait_for_entry_candle(duration_min)
        except Exception as e:
            logger.debug("IQ API wait_for_entry_candle: %s", e)

        with self._lock:
            mode = self._instrument_mode
            logger.info(
                "IQ API: place_option ativo=%s dir=%s $%.2f %dm modo=%s",
                active,
                direction_norm,
                amount_f,
                duration_min,
                mode,
            )
            if mode == "digital":
                self._ensure_digital_ready()
                dig = self._buy_digital_with_timeout(
                    amount_f, active, direction_norm, duration_min, timeout_seconds=90.0
                )
                if dig.ok:
                    return dig
                # Se a API digital estiver muda (sem quotes/strike), tenta turbo uma vez.
                err_l = str(dig.error or "").lower()
                if any(
                    x in err_l
                    for x in (
                        "sem_quotes",
                        "strike_list",
                        "invalid instrument",
                        "digital_quotes_timeout",
                    )
                ):
                    logger.warning(
                        "IQ API: digital falhou sem mercado utilizável (%s) — fallback turbo/binary",
                        dig.error,
                    )
                    bin_res = self._buy_binary(
                        amount_f, active, direction_norm, duration_min
                    )
                    if bin_res.ok:
                        return bin_res
                    dig.error = f"{dig.error}|turbo_fallback:{bin_res.error}"
                return dig
            if mode == "binary":
                return self._buy_binary(amount_f, active, direction_norm, duration_min)

            # auto: turbo/binary primeiro; se a IQ recusar, força Digital (v1+v2).
            logger.info("IQ API auto: turbo/binary primeiro em %s, depois digital", active)
            bin_res = self._buy_binary(amount_f, active, direction_norm, duration_min)
            if bin_res.ok:
                return bin_res
            logger.warning(
                "IQ API auto: turbo/binary falhou (%s) — forçando Digital em %s",
                bin_res.error,
                active,
            )
            dig_ready = self._ensure_digital_ready()
            logger.info("IQ API auto: digital_ready=%s", dig_ready)
            dig = self._buy_digital_with_timeout(
                amount_f, active, direction_norm, duration_min, timeout_seconds=90.0
            )
            if dig.ok:
                return dig
            dig.error = f"{bin_res.error}|{dig.error}"
            return dig

    def wait_result(
        self,
        order: IqApiOrderResult,
        *,
        timeout_seconds: float | None = None,
        poll_seconds: float = 1.0,
    ) -> IqApiOrderResult:
        if not order.ok or order.order_id is None:
            return order
        if str(order.order_id).startswith("dry_"):
            order.win = True
            order.profit = float(order.amount) * 0.85
            return order

        self.ensure_connected()
        timeout = timeout_seconds
        if timeout is None or timeout <= 0:
            timeout = float(order.duration_minutes * 60 + 45)
        deadline = time.monotonic() + float(timeout)
        poll = max(0.5, float(poll_seconds))

        with self._lock:
            api = self._api
            assert api is not None
            while time.monotonic() < deadline:
                try:
                    if order.mode == "digital" and hasattr(api, "check_win_digital_v2"):
                        check, profit = api.check_win_digital_v2(order.order_id)
                        if check:
                            profit_f = float(profit)
                            order.profit = profit_f
                            order.win = profit_f > 0
                            return order
                    if hasattr(api, "check_win_v4"):
                        check, profit = api.check_win_v4(order.order_id)
                        if check:
                            profit_f = float(profit)
                            order.profit = profit_f
                            order.win = profit_f > 0
                            return order
                    if hasattr(api, "check_win_v3"):
                        check, profit = api.check_win_v3(order.order_id)
                        if check:
                            profit_f = float(profit)
                            order.profit = profit_f
                            order.win = profit_f > 0
                            return order
                except Exception as e:
                    logger.debug("IQ API: wait_result poll: %s", e)
                time.sleep(poll)

        order.error = "result_timeout"
        return order

    def poll_result_once(self, order: IqApiOrderResult) -> IqApiOrderResult | None:
        """Consulta o resultado uma vez (não bloqueia). Retorna order atualizado se pronto."""
        if not order.ok or order.order_id is None:
            return order
        if str(order.order_id).startswith("dry_"):
            order.win = True
            order.profit = float(order.amount) * 0.85
            return order
        self.ensure_connected()
        with self._lock:
            api = self._api
            assert api is not None
            try:
                if order.mode == "digital" and hasattr(api, "check_win_digital_v2"):
                    check, profit = api.check_win_digital_v2(order.order_id)
                    if check:
                        profit_f = float(profit)
                        order.profit = profit_f
                        order.win = profit_f > 0
                        return order
                if hasattr(api, "check_win_v4"):
                    check, profit = api.check_win_v4(order.order_id)
                    if check:
                        profit_f = float(profit)
                        order.profit = profit_f
                        order.win = profit_f > 0
                        return order
                if hasattr(api, "check_win_v3"):
                    check, profit = api.check_win_v3(order.order_id)
                    if check:
                        profit_f = float(profit)
                        order.profit = profit_f
                        order.win = profit_f > 0
                        return order
            except Exception as e:
                logger.debug("IQ API: poll_result_once: %s", e)
        return None

    def get_price(self, symbol: str, *, prefer_otc: bool | None = None) -> float | None:
        """Último close / tick aproximado do ativo."""
        self.ensure_connected()
        active = self.resolve_active(symbol, prefer_otc=prefer_otc)
        with self._lock:
            api = self._api
            assert api is not None
            try:
                from iqoptionapi.constants import ACTIVES  # type: ignore[import-not-found]

                active_id = ACTIVES.get(active) or ACTIVES.get(active.replace("-", ""))
                if active_id is None:
                    # tenta variações comuns
                    for key in (active, active.replace("-OTC", "OTC"), active.replace("-", "")):
                        if key in ACTIVES:
                            active_id = ACTIVES[key]
                            break
                if active_id is None:
                    return None
                active_id = int(active_id)
            except Exception:
                return None

            try:
                if hasattr(api, "get_candles"):
                    candles = api.get_candles(active_id, 60, 1, int(time.time()))
                else:
                    candles = api.getcandles(active_id, 60, 1)
            except Exception:
                try:
                    candles = api.getcandles(active_id, 1, 1)
                except Exception:
                    return None
            row = _pick_last_candle(candles)
            if row is None:
                return None
            for key in ("close", "max", "min", "open"):
                if key in row and row[key] is not None:
                    try:
                        return float(row[key])
                    except Exception:
                        continue
            return None

    def get_candles(
        self,
        symbol: str,
        *,
        size_seconds: int = 300,
        count: int = 120,
        prefer_otc: bool | None = None,
        include_current: bool = True,
    ) -> list[dict[str, float]]:
        """
        Retorna candles OHLC em ordem cronológica.
        Cada item: {ts, open, high, low, close}.
        """
        self.ensure_connected()
        try:
            from .iqoptionapi_compat import apply_iqoptionapi_compat

            apply_iqoptionapi_compat()
        except Exception:
            pass
        active = self.resolve_active(symbol, prefer_otc=prefer_otc)
        size = max(60, int(size_seconds or 300))
        count_i = max(30, int(count or 120))
        endtime = int(time.time())
        with self._lock:
            api = self._api
            assert api is not None
            # stable_api.get_candles(ACTIVES_name, interval, count, endtime)
            # — o 1º arg é o NOME (str), não o opcode numérico.
            try:
                active_name = _ensure_active_opcode(api, active)
            except Exception:
                active_name = active
            if _resolve_active_id(api, active_name) is None:
                raise RuntimeError(f"Ativo IQ não encontrado em ACTIVES: {active_name}")

            candles_raw = None
            last_err = ""
            attempts: list[tuple] = [
                (active_name, size, count_i, endtime),
            ]
            # Algumas forks aceitam opcode numérico direto em getcandles interno
            active_id = _resolve_active_id(api, active_name)
            if active_id is not None:
                attempts.append((active_id, size, count_i, endtime))

            for args in attempts:
                try:
                    if hasattr(api, "get_candles") and isinstance(args[0], str):
                        candles_raw = api.get_candles(*args)
                    elif hasattr(api, "getcandles"):
                        # camada baixa: (active_id, interval, count, endtime)
                        aid = args[0] if isinstance(args[0], int) else active_id
                        if aid is None:
                            continue
                        candles_raw = api.getcandles(aid, size, count_i, endtime)
                    else:
                        candles_raw = api.get_candles(*args)
                    if candles_raw:
                        break
                except TypeError as e:
                    last_err = str(e)
                    candles_raw = None
                except Exception as e:
                    last_err = str(e)
                    candles_raw = None
            if not candles_raw:
                raise RuntimeError(f"Falha get_candles({active_name}): {last_err or 'vazio'}")

            rows = _normalize_candles(candles_raw)
            if not rows:
                raise RuntimeError(f"Candles vazios para {active_name}")
            if not include_current and len(rows) >= 2:
                # remove vela ainda formando se o from for da vela atual
                now = time.time()
                if now - float(rows[-1]["ts"]) < float(size):
                    rows = rows[:-1]
            return rows

    def list_open_actives(self, *, otc_only: bool = True) -> list[str]:
        """Lista ativos abertos via get_all_open_time (turbo/binary/digital)."""
        self.ensure_connected()
        with self._lock:
            api = self._api
            assert api is not None
            try:
                from .iqoptionapi_compat import apply_iqoptionapi_compat

                apply_iqoptionapi_compat()
            except Exception:
                pass
            data = None
            try:
                data = api.get_all_open_time()
            except Exception as e:
                logger.warning("get_all_open_time falhou: %s — usando fallback OTC.", e)
            found: set[str] = set()
            if isinstance(data, dict):
                for market in ("turbo", "binary", "digital"):
                    section = data.get(market)
                    if not isinstance(section, dict):
                        continue
                    for name, info in section.items():
                        nm = str(name or "").strip()
                        if not nm:
                            continue
                        open_flag = False
                        if isinstance(info, dict):
                            open_flag = bool(info.get("open"))
                        elif info:
                            open_flag = True
                        if not open_flag:
                            continue
                        if otc_only and "OTC" not in nm.upper():
                            continue
                        norm = nm.upper().replace(" ", "")
                        if "OTC" in norm and "-OTC" not in norm:
                            base = re.sub(r"\(OTC\)|OTC$", "", norm)
                            base = re.sub(r"[^A-Z0-9]", "", base)
                            if base:
                                found.add(f"{base}-OTC")
                                continue
                        found.add(nm if "-" in nm else nm.upper())
            if found:
                return sorted(found)
            # Fallback: nomes OTC conhecidos no ACTIVES
            return _fallback_otc_actives(api, otc_only=otc_only)

    def list_open_actives_for_trade(self, *, scope: str = "all") -> list[str]:
        """
        Lista ativos abertos para seleção de trade (turbo/binary).
        Evita get_all_open_time completo (que espera digitais ~30s).
        scope: all | otc | non_otc
        """
        self.ensure_connected()
        scope_n = str(scope or "all").strip().lower()
        if scope_n not in {"all", "otc", "non_otc"}:
            scope_n = "all"
        with self._lock:
            api = self._api
            assert api is not None
            found: set[str] = set()
            data = None
            try:
                if hasattr(api, "get_all_init_v2"):
                    data = api.get_all_init_v2()
            except Exception as e:
                logger.warning("list_open_actives_for_trade: get_all_init_v2 falhou: %s", e)
            if isinstance(data, dict):
                for market in ("turbo", "binary"):
                    section = data.get(market)
                    if not isinstance(section, dict):
                        continue
                    actives = section.get("actives")
                    if not isinstance(actives, dict):
                        continue
                    for aid, info in actives.items():
                        if not isinstance(info, dict):
                            continue
                        if info.get("enabled") is False:
                            continue
                        if info.get("is_suspended") is True:
                            continue
                        raw_name = str(info.get("name") or "")
                        name = raw_name.split(".")[-1].strip()
                        if not name:
                            continue
                        # sincroniza opcode para o buy()
                        try:
                            import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

                            OP_code.ACTIVES[name] = int(aid)
                        except Exception:
                            pass
                        found.add(name)
            if not found:
                logger.warning(
                    "list_open_actives_for_trade: init_v2 vazio; usando fallback local (sem get_all_open_time)."
                )
        if not found:
            # Evita get_all_open_time aqui: ele espera digitais e demora ~12–30s.
            found = set(_fallback_otc_actives(api, otc_only=(scope_n == "otc")))

        out: list[str] = []
        for nm in sorted(found):
            is_otc = "OTC" in nm.upper()
            if scope_n == "otc" and not is_otc:
                continue
            if scope_n == "non_otc" and is_otc:
                continue
            out.append(nm)
        return out


def _fallback_otc_actives(api: Any, *, otc_only: bool = True) -> list[str]:
    found: set[str] = set()
    try:
        from iqoptionapi.constants import ACTIVES  # type: ignore[import-not-found]
    except Exception:
        ACTIVES = {}
    try:
        opcode = {}
        if hasattr(api, "get_all_ACTIVES_OPCODE"):
            opcode = api.get_all_ACTIVES_OPCODE() or {}
    except Exception:
        opcode = {}
    keys = set()
    if isinstance(ACTIVES, dict):
        keys.update(str(k) for k in ACTIVES.keys())
    if isinstance(opcode, dict):
        keys.update(str(k) for k in opcode.keys())
    for key in keys:
        ku = key.upper()
        if "OTC" in ku:
            base = re.sub(r"[^A-Z0-9]", "", ku.replace("OTC", ""))
            if base:
                found.add(f"{base}-OTC")
            continue
        if otc_only:
            continue
        # Pares FX de 6 letras sem OTC
        compact = re.sub(r"[^A-Z0-9]", "", ku)
        if len(compact) == 6 and compact.isalpha():
            found.add(compact)
    if not found:
        if otc_only:
            found.update({"EURUSD-OTC", "GBPUSD-OTC", "USDJPY-OTC", "EURJPY-OTC", "AUDUSD-OTC"})
        else:
            found.update(
                {
                    "EURUSD-OTC",
                    "GBPUSD-OTC",
                    "USDJPY-OTC",
                    "EURUSD",
                    "GBPUSD",
                    "USDJPY",
                }
            )
    return sorted(found)


def _refresh_binary_actives(api: Any) -> None:
    """Atualiza iqoptionapi.constants.ACTIVES com turbo/binary ao vivo (inclui OTC)."""
    try:
        import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]
    except Exception:
        return

    # NÃO chamar update_ACTIVES_OPCODE(): em alguns forks o get_all_init() tem
    # `while True` sem saída e trava a UI/CPU por muito tempo.
    data = None
    try:
        if hasattr(api, "get_all_init_v2"):
            data = api.get_all_init_v2()
    except Exception as e:
        logger.debug("get_all_init_v2: %s", e)
        data = None

    added = 0
    if isinstance(data, dict):
        for market in ("turbo", "binary"):
            section = data.get(market)
            if not isinstance(section, dict):
                continue
            actives = section.get("actives")
            if not isinstance(actives, dict):
                continue
            for aid, info in actives.items():
                if not isinstance(info, dict):
                    continue
                raw_name = str(info.get("name") or "")
                # ex.: "front.AUDUSD-OTC" → AUDUSD-OTC
                name = raw_name.split(".")[-1].strip()
                if not name:
                    continue
                try:
                    OP_code.ACTIVES[name] = int(aid)
                    added += 1
                except Exception:
                    continue
    if added:
        logger.info("IQ API: ACTIVES atualizado (+%s entradas turbo/binary).", added)


def _ensure_active_opcode(api: Any, active: str) -> str:
    """Garante que o símbolo existe no dict ACTIVES usado pelo buy()."""
    try:
        import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]
    except Exception as e:
        raise RuntimeError("iqoptionapi.constants indisponível") from e

    actives = getattr(OP_code, "ACTIVES", {}) or {}
    candidates = [
        active,
        active.replace("-", ""),
        active.replace("-OTC", "OTC"),
        active.upper(),
    ]
    for key in candidates:
        if key in actives:
            return str(key)

    _refresh_binary_actives(api)
    actives = getattr(OP_code, "ACTIVES", {}) or {}
    for key in candidates:
        if key in actives:
            return str(key)

    want = re.sub(r"[^A-Z0-9]", "", active.upper())
    for key in list(actives.keys()):
        kn = re.sub(r"[^A-Z0-9]", "", str(key).upper())
        if kn == want:
            return str(key)

    sample = [k for k in actives.keys() if "OTC" in str(k).upper()][:8]
    raise RuntimeError(
        f"{active} não está no opcode da IQ. "
        f"Exemplos OTC disponíveis: {', '.join(sample) or 'nenhum'}."
    )


def _resolve_active_id(api: Any, active: str) -> int | None:
    try:
        from iqoptionapi.constants import ACTIVES  # type: ignore[import-not-found]
    except Exception:
        ACTIVES = {}
    candidates = [
        active,
        active.replace("-", ""),
        active.replace("-OTC", "OTC"),
        active.replace("-OTC", "-otc"),
    ]
    for key in candidates:
        if key in ACTIVES:
            try:
                return int(ACTIVES[key])
            except Exception:
                continue
    # alguns forks expõem get_all_ACTIVES_OPCODE
    try:
        opcode = api.get_all_ACTIVES_OPCODE()
        if isinstance(opcode, dict):
            for key in candidates:
                if key in opcode:
                    return int(opcode[key])
    except Exception:
        pass
    return None


def _pick_last_candle(candles_raw: Any) -> dict | None:
    rows = _normalize_candles(candles_raw)
    return rows[-1] if rows else None


def _normalize_candles(candles_raw: Any) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    if isinstance(candles_raw, dict):
        items = list(candles_raw.values())
    elif isinstance(candles_raw, list):
        items = candles_raw
    else:
        return rows
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            ts = float(item.get("from") or item.get("at") or item.get("ts") or 0)
            o = float(item.get("open"))
            h = float(item.get("max") if item.get("max") is not None else item.get("high"))
            low = float(item.get("min") if item.get("min") is not None else item.get("low"))
            c = float(item.get("close"))
        except Exception:
            continue
        if ts <= 0 or c <= 0:
            continue
        rows.append({"ts": ts, "open": o, "high": h, "low": low, "close": c})
    rows.sort(key=lambda r: r["ts"])
    # dedupe por ts
    dedup: list[dict[str, float]] = []
    seen: set[float] = set()
    for r in rows:
        if r["ts"] in seen:
            continue
        seen.add(r["ts"])
        dedup.append(r)
    return dedup


def iq_api_broker_from_config(cfg) -> IqApiBroker:
    gui = getattr(cfg, "gui", None)
    api = getattr(cfg, "api", None)
    price = getattr(api, "price", None) if api is not None else None
    email_env = str(getattr(price, "iq_email_env", "IQ_EMAIL") or "IQ_EMAIL")
    pass_env = str(getattr(price, "iq_password_env", "IQ_PASSWORD") or "IQ_PASSWORD")
    account = str(
        getattr(gui, "iq_api_account_type", None)
        or getattr(price, "iq_account_type", None)
        or "PRACTICE"
    )
    instrument = str(getattr(gui, "iq_api_instrument_mode", "auto") or "auto")
    return IqApiBroker(
        email_env=email_env,
        password_env=pass_env,
        account_type=account,
        instrument_mode=instrument,
    )
