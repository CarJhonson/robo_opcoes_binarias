"""Compatibilidade iqoptionapi ↔ websocket-client / API instável."""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)
_patched = False


def _wait_digital_order_id(api: Any, request_id: Any, *, timeout_seconds: float = 20.0) -> Any:
    """Espera digital-option-placed aceitando request_id str/int/_last."""
    keys = []
    if request_id is not None:
        keys.extend([request_id, str(request_id)])
        try:
            if str(request_id).isdigit():
                keys.append(int(request_id))
        except Exception:
            pass
    keys.append("_last")
    start_t = time.time()
    store = getattr(api, "digital_option_placed_id", None)
    if not isinstance(store, dict):
        api.digital_option_placed_id = {}
        store = api.digital_option_placed_id
    while time.time() - start_t < float(timeout_seconds):
        for k in keys:
            val = store.get(k)
            if val is not None:
                return val
        time.sleep(0.05)
    return None


def apply_iqoptionapi_websocket_compat() -> bool:
    """Aplica patches de compatibilidade na iqoptionapi. Idempotente."""
    return apply_iqoptionapi_compat()


def apply_iqoptionapi_compat() -> bool:
    global _patched
    if _patched:
        return True
    ok_ws = _patch_websocket_on_message()
    ok_dig = _patch_digital_open()
    ok_placed = _patch_digital_placed_handler()
    ok_quotes = _patch_instrument_quotes_handler()
    ok_busy = _patch_busy_waits()
    _patched = bool(ok_ws or ok_dig or ok_placed or ok_quotes or ok_busy)
    return _patched


def _patch_websocket_on_message() -> bool:
    try:
        from iqoptionapi.ws.client import WebsocketClient  # type: ignore[import-not-found]
        import iqoptionapi.global_value as global_value  # type: ignore[import-not-found]
    except Exception as e:
        logger.debug("iqoptionapi compat ws: pacote indisponível (%s)", e)
        return False

    # Reaplica se a versão do patch mudou.
    if getattr(WebsocketClient, "_robo_ws_compat_ver", 0) >= 4:
        return True

    original = WebsocketClient.on_message

    def on_message(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        message = kwargs.get("message")
        if message is None:
            if not args:
                return None
            message = args[-1]
        try:
            try:
                import json

                raw = message
                if isinstance(raw, (bytes, bytearray)):
                    raw = raw.decode("utf-8", errors="ignore")
                if isinstance(raw, str):
                    peek = json.loads(raw)
                    name = str(peek.get("name") or "")
                    api = getattr(self, "api", None)
                    if api is not None:
                        counts = getattr(api, "_robo_ws_msg_counts", None)
                        if isinstance(counts, dict) and name:
                            counts[name] = int(counts.get(name) or 0) + 1
                        # Guarda mensagens digitais úteis p/ diagnóstico
                        low = name.lower()
                        if any(
                            k in low
                            for k in (
                                "strike",
                                "underlying",
                                "instrument-quotes",
                                "digital-option",
                                "quotes",
                            )
                        ):
                            bag = getattr(api, "_robo_ws_interesting", None)
                            if not isinstance(bag, list):
                                bag = []
                                api._robo_ws_interesting = bag
                            bag.append({"name": name, "msg": peek.get("msg")})
                            if len(bag) > 30:
                                del bag[:-30]
            except Exception:
                pass
            return original(self, message)
        except Exception as e:
            logger.warning("iqoptionapi on_message erro: %s", e)
            return None
        finally:
            try:
                global_value.ssl_Mutual_exclusion = False
            except Exception:
                pass

    WebsocketClient.on_message = on_message  # type: ignore[method-assign]
    WebsocketClient._robo_ws_compat = True  # type: ignore[attr-defined]
    WebsocketClient._robo_ws_compat_ver = 4  # type: ignore[attr-defined]
    logger.info("iqoptionapi: patch websocket-client aplicado (on_message+stats+v4).")
    return True


def _patch_digital_placed_handler() -> bool:
    """Normaliza request_id (str/int) e evita KeyError no retorno digital."""
    try:
        import iqoptionapi.ws.received.digital_option_placed as mod  # type: ignore[import-not-found]
    except Exception as e:
        logger.debug("iqoptionapi digital_placed: %s", e)
        return False

    if getattr(mod, "_robo_digital_placed_ver", 0) >= 1:
        return True

    def digital_option_placed(api, message, api_dict_clean):  # type: ignore[no-untyped-def]
        if not isinstance(message, dict) or message.get("name") != "digital-option-placed":
            return
        try:
            msg = message.get("msg")
            if not isinstance(msg, dict):
                msg = {}
            req = message.get("request_id")
            if msg.get("id") is not None:
                try:
                    api_dict_clean(api.digital_option_placed_id)
                except Exception:
                    pass
                val = msg.get("id")
            else:
                val = {
                    "code": "error_place_digital_order",
                    "message": msg.get("message") or msg or "unknown",
                }
            keys = []
            if req is not None:
                keys.append(req)
                keys.append(str(req))
                try:
                    if str(req).isdigit():
                        keys.append(int(req))
                except Exception:
                    pass
            if not keys:
                keys.append("_last")
            for k in keys:
                api.digital_option_placed_id[k] = val
            logger.info(
                "iqoptionapi: digital-option-placed req=%s val=%s",
                req,
                val if not isinstance(val, dict) else val.get("message") or val.get("code"),
            )
        except Exception as e:
            logger.warning("iqoptionapi digital_option_placed: %s raw=%s", e, message)

    mod.digital_option_placed = digital_option_placed
    mod._robo_digital_placed_ver = 1
    # Cliente importa a função no nível do módulo client — precisa reapontar.
    try:
        import iqoptionapi.ws.client as ws_client  # type: ignore[import-not-found]

        ws_client.digital_option_placed = digital_option_placed
    except Exception:
        pass
    logger.info("iqoptionapi: patch digital_option_placed aplicado.")
    return True


def _patch_instrument_quotes_handler() -> bool:
    """Guarda quotes digitais por active_id (o handler original falha/desvia o nome)."""
    try:
        import iqoptionapi.ws.received.instrument_quotes_generated as mod  # type: ignore[import-not-found]
        import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]
    except Exception as e:
        logger.debug("iqoptionapi quotes patch: %s", e)
        return False

    if getattr(mod, "_robo_quotes_ver", 0) >= 1:
        return True

    def instrument_quotes_generated(api, message):  # type: ignore[no-untyped-def]
        if not isinstance(message, dict) or message.get("name") != "instrument-quotes-generated":
            return
        try:
            msg = message.get("msg") or {}
            active_id = msg.get("active")
            expiration = msg.get("expiration") or {}
            period = expiration.get("period")
            quotes = msg.get("quotes") or []
            if active_id is None or period is None:
                return

            ans: dict[str, Any] = {}
            for data in quotes:
                if not isinstance(data, dict):
                    continue
                price = data.get("price") or {}
                ask = price.get("ask")
                if ask is None:
                    profit = None
                else:
                    ask_f = float(ask)
                    profit = ((100 - ask_f) * 100) / ask_f if ask_f else None
                for sym in data.get("symbols") or []:
                    ans[str(sym)] = profit

            names: list[str] = []
            try:
                aid_i = int(active_id)
                for k, v in list(getattr(OP_code, "ACTIVES", {}) or {}).items():
                    try:
                        if int(v) == aid_i:
                            names.append(str(k))
                    except Exception:
                        continue
            except Exception:
                aid_i = active_id

            if not names:
                names = [str(active_id)]

            ts = expiration.get("timestamp")
            for name in names:
                try:
                    api.instrument_quites_generated_timestamp[name][period] = ts
                    api.instrument_quites_generated_data[name][period] = ans
                    api.instrument_quotes_generated_raw_data[name][period] = message
                except Exception:
                    continue

            # Cache próprio — usado pelo broker (não depende do nested_dict/nome).
            if not hasattr(api, "_robo_digital_quotes"):
                api._robo_digital_quotes = {}
            api._robo_digital_quotes[(int(active_id), int(period))] = {
                "symbols": ans,
                "timestamp": ts,
                "names": names,
                "period": int(period),
            }
            api._robo_digital_quotes[(int(active_id), "latest")] = {
                "symbols": ans,
                "timestamp": ts,
                "names": names,
                "period": int(period),
            }
            logger.info(
                "iqoptionapi: digital quotes active_id=%s period=%s symbols=%s names=%s",
                active_id,
                period,
                len(ans),
                names[:4],
            )
        except Exception as e:
            logger.warning("iqoptionapi instrument_quotes_generated: %s", e)

    mod.instrument_quotes_generated = instrument_quotes_generated
    mod._robo_quotes_ver = 1
    try:
        import iqoptionapi.ws.client as ws_client  # type: ignore[import-not-found]

        ws_client.instrument_quotes_generated = instrument_quotes_generated
    except Exception:
        pass
    logger.info("iqoptionapi: patch instrument_quotes_generated aplicado.")
    return True


def _patch_digital_open() -> bool:
    """Evita TypeError quando get_digital_underlying_list_data() retorna None."""
    try:
        from iqoptionapi.stable_api import IQ_Option  # type: ignore[import-not-found]
    except Exception as e:
        logger.debug("iqoptionapi compat digital: pacote indisponível (%s)", e)
        return False

    if getattr(IQ_Option, "_robo_digital_open_compat", False):
        return True

    original = getattr(IQ_Option, "_IQ_Option__get_digital_open", None)
    if original is None:
        return False

    def safe_get_digital_open(self):  # type: ignore[no-untyped-def]
        try:
            data = self.get_digital_underlying_list_data()
        except Exception as e:
            logger.warning("iqoptionapi: get_digital_underlying_list_data falhou: %s", e)
            return
        if not isinstance(data, dict):
            logger.warning("iqoptionapi: digital underlying ausente (None/timeout); ignorando digitais.")
            return
        digital_data = data.get("underlying")
        if not digital_data:
            logger.warning("iqoptionapi: digital underlying vazio; ignorando digitais.")
            return
        for digital in digital_data:
            try:
                name = digital["underlying"]
                schedule = digital.get("schedule") or []
                self.OPEN_TIME["digital"][name]["open"] = False
                now = time.time()
                for schedule_time in schedule:
                    start = schedule_time["open"]
                    end = schedule_time["close"]
                    if start < now < end:
                        self.OPEN_TIME["digital"][name]["open"] = True
            except Exception:
                continue

    setattr(IQ_Option, "_IQ_Option__get_digital_open", safe_get_digital_open)
    IQ_Option._robo_digital_open_compat = True  # type: ignore[attr-defined]
    logger.info("iqoptionapi: patch get_digital_open aplicado (None-safe).")
    return True


def _patch_busy_waits() -> bool:
    """
    Substitui 'while ...: pass' da lib por sleep + timeout.
    Busy-wait trava a UI inteira (GIL/CPU) mesmo em thread secundária.
    """
    try:
        from iqoptionapi.stable_api import IQ_Option  # type: ignore[import-not-found]
        import iqoptionapi.global_value as global_value  # type: ignore[import-not-found]
    except Exception as e:
        logger.debug("iqoptionapi compat busy-wait: pacote indisponível (%s)", e)
        return False

    if getattr(IQ_Option, "_robo_busy_wait_compat_ver", 0) >= 2:
        return True

    # --- connect: espera balance_id com sleep/timeout ---
    original_connect = IQ_Option.connect

    def connect_soft(self, sms_code=None):  # type: ignore[no-untyped-def]
        try:
            self.api.close()
        except Exception:
            pass

        from iqoptionapi.api import IQOptionAPI  # type: ignore[import-not-found]
        import json

        self.api = IQOptionAPI("iqoption.com", self.email, self.password)

        if sms_code is not None:
            self.api.setTokenSMS(self.resp_sms)
            status, reason = self.api.connect2fa(sms_code)
            if not status:
                return status, reason

        self.api.set_session(headers=self.SESSION_HEADER, cookies=self.SESSION_COOKIE)
        check, reason = self.api.connect()
        if check is True:
            self.re_subscribe_stream()
            start_t = time.time()
            while global_value.balance_id is None:
                if time.time() - start_t >= 20:
                    logger.warning("iqoptionapi: balance_id timeout (20s) no connect.")
                    break
                time.sleep(0.05)
            try:
                if global_value.balance_id is not None:
                    self.position_change_all("subscribeMessage", global_value.balance_id)
            except Exception:
                pass
            try:
                self.order_changed_all("subscribeMessage")
            except Exception:
                pass
            try:
                self.api.setOptions(1, True)
            except Exception:
                pass
            return True, None

        try:
            payload = json.loads(reason)
            if payload.get("code") == "verify":
                response = self.api.send_sms_code(payload["token"])
                if response.json()["code"] != "success":
                    return False, response.json()["message"]
                self.resp_sms = response
                return False, "2FA"
        except Exception:
            pass
        return False, reason

    # Preferir wrapping conservador se reimplementar connect for arriscado:
    # só patchamos o busy-wait injetando sleep via monkeypatch do trecho crítico.
    # Como o while balance_id está hardcoded, substituímos connect por versão soft.
    IQ_Option.connect = connect_soft  # type: ignore[method-assign]

    # --- get_all_init_v2: sleep + timeout menor ---
    def get_all_init_v2_soft(self, timeout_seconds: float = 12.0):  # type: ignore[no-untyped-def]
        self.api.api_option_init_all_result_v2 = None
        if self.check_connect() is False:
            self.connect()
        self.api.get_api_option_init_all_v2()
        start_t = time.time()
        while self.api.api_option_init_all_result_v2 is None:
            if time.time() - start_t >= float(timeout_seconds):
                logger.warning(
                    "iqoptionapi: get_all_init_v2 timeout (%.0fs)", float(timeout_seconds)
                )
                return None
            time.sleep(0.05)
        return self.api.api_option_init_all_result_v2

    IQ_Option.get_all_init_v2 = get_all_init_v2_soft  # type: ignore[method-assign]

    # --- get_digital_underlying_list_data: sleep ---
    def get_digital_underlying_list_data_soft(self, timeout_seconds: float = 12.0):  # type: ignore[no-untyped-def]
        self.api.underlying_list_data = None
        self.api.get_digital_underlying()
        start_t = time.time()
        while self.api.underlying_list_data is None:
            if time.time() - start_t >= float(timeout_seconds):
                logging_error = logging.getLogger("root")
                logging_error.error("**warning** get_digital_underlying_list_data late %.0f sec", float(timeout_seconds))
                return None
            time.sleep(0.05)
        return self.api.underlying_list_data

    IQ_Option.get_digital_underlying_list_data = get_digital_underlying_list_data_soft  # type: ignore[method-assign]

    # --- buy_digital_spot: sleep no wait do order id ---
    original_buy_digital = getattr(IQ_Option, "buy_digital_spot", None)
    if callable(original_buy_digital):
        def buy_digital_spot_soft(self, active, amount, action, duration):  # type: ignore[no-untyped-def]
            from datetime import datetime, timedelta, timezone
            from iqoptionapi.expiration import get_expiration_time  # type: ignore[import-not-found]

            action = str(action or "").lower()
            if action == "put":
                action_c = "P"
            elif action == "call":
                action_c = "C"
            else:
                logger.error("buy_digital_spot active error")
                return -1, None

            timestamp = int(self.api.timesync.server_timestamp)
            if timestamp < 1_000_000_000:
                timestamp = int(time.time())
            if int(duration) == 1:
                exp, _ = get_expiration_time(timestamp, duration)
            else:
                now_date = datetime.fromtimestamp(timestamp, tz=timezone.utc) + timedelta(
                    minutes=1, seconds=30
                )
                while True:
                    if now_date.minute % int(duration) == 0 and (int(now_date.timestamp()) - timestamp > 30):
                        break
                    now_date = now_date + timedelta(minutes=1)
                exp = int(now_date.timestamp())

            date_formated = datetime.fromtimestamp(int(exp), tz=timezone.utc).strftime("%Y%m%d%H%M")
            instrument_id = (
                "do" + str(active) + date_formated + "PT" + str(duration) + "M" + action_c + "SPT"
            )
            logger.info("iqoptionapi digital v1 instrument_id=%s", instrument_id)
            request_id = self.api.place_digital_option(instrument_id, amount)
            digital_order_id = _wait_digital_order_id(self.api, request_id, timeout_seconds=20.0)
            if digital_order_id is None:
                logger.warning("iqoptionapi: buy_digital_spot timeout (20s) req=%s", request_id)
                return False, "digital_place_timeout"
            if isinstance(digital_order_id, int):
                return True, digital_order_id
            return False, digital_order_id

        IQ_Option.buy_digital_spot = buy_digital_spot_soft  # type: ignore[method-assign]

    # --- buy_digital_spot_v2: sleep no wait do order id ---
    if callable(getattr(IQ_Option, "buy_digital_spot_v2", None)):
        def buy_digital_spot_v2_soft(self, active, amount, action, duration):  # type: ignore[no-untyped-def]
            from datetime import datetime, timedelta, timezone
            from iqoptionapi.expiration import get_expiration_time  # type: ignore[import-not-found]
            import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

            action = str(action or "").lower()
            if action == "put":
                action_c = "P"
            elif action == "call":
                action_c = "C"
            else:
                logger.error("buy_digital_spot_v2 active error")
                return -1, None

            timestamp = int(self.api.timesync.server_timestamp)
            if timestamp < 1_000_000_000:
                timestamp = int(time.time())
            if int(duration) == 1:
                exp, _ = get_expiration_time(timestamp, duration)
            else:
                now_date = datetime.fromtimestamp(timestamp, tz=timezone.utc) + timedelta(
                    minutes=1, seconds=30
                )
                while True:
                    if now_date.minute % int(duration) == 0 and (int(now_date.timestamp()) - timestamp > 30):
                        break
                    now_date = now_date + timedelta(minutes=1)
                exp = int(now_date.timestamp())

            date_formated = datetime.fromtimestamp(int(exp), tz=timezone.utc).strftime("%Y%m%d%H%M")
            active_id = str(OP_code.ACTIVES[active])
            instrument_id = (
                "do"
                + active_id
                + "A"
                + date_formated[:8]
                + "D"
                + date_formated[8:]
                + "00T"
                + str(duration)
                + "M"
                + action_c
                + "SPT"
            )
            logger.info("iqoptionapi digital v2 instrument_id=%s", instrument_id)
            request_id = self.api.place_digital_option_v2(instrument_id, active_id, amount)
            digital_order_id = _wait_digital_order_id(self.api, request_id, timeout_seconds=20.0)
            if digital_order_id is None:
                logger.warning("iqoptionapi: buy_digital_spot_v2 timeout (20s) req=%s", request_id)
                return False, "digital_v2_place_timeout"
            if isinstance(digital_order_id, int):
                return True, digital_order_id
            return False, digital_order_id

        IQ_Option.buy_digital_spot_v2 = buy_digital_spot_v2_soft  # type: ignore[method-assign]

    # --- get_candles: sleep + timeout no wait de candles_data ---
    def get_candles_soft(self, ACTIVES, interval, count, endtime):  # type: ignore[no-untyped-def]
        import iqoptionapi.constants as OP_code  # type: ignore[import-not-found]

        self.api.candles.candles_data = None
        start_all = time.time()
        while True:
            try:
                if ACTIVES not in OP_code.ACTIVES:
                    logger.warning("iqoptionapi get_candles: asset %s not in ACTIVES", ACTIVES)
                    break
                self.api.getcandles(OP_code.ACTIVES[ACTIVES], interval, count, endtime)
                start_t = time.time()
                while self.check_connect and self.api.candles.candles_data is None:
                    if time.time() - start_t >= 12:
                        logger.warning("iqoptionapi: get_candles timeout (12s) active=%s", ACTIVES)
                        break
                    time.sleep(0.05)
                if self.api.candles.candles_data is not None:
                    break
            except Exception:
                logger.error("**error** get_candles need reconnect")
                try:
                    self.connect()
                except Exception:
                    pass
            if time.time() - start_all >= 20:
                logger.warning("iqoptionapi: get_candles abort após 20s active=%s", ACTIVES)
                break
            time.sleep(0.05)
        return self.api.candles.candles_data

    IQ_Option.get_candles = get_candles_soft  # type: ignore[method-assign]

    # --- send_websocket_request: sleep no lock (evita spin + deadlocks) ---
    try:
        from iqoptionapi.api import IQOptionAPI  # type: ignore[import-not-found]

        original_send = IQOptionAPI.send_websocket_request

        def send_websocket_request_soft(  # type: ignore[no-untyped-def]
            self, name, msg, request_id="", no_force_send=True
        ):
            import json

            data = json.dumps(dict(name=name, msg=msg, request_id=request_id))
            start_t = time.time()
            while (
                global_value.ssl_Mutual_exclusion or global_value.ssl_Mutual_exclusion_write
            ) and no_force_send:
                if time.time() - start_t >= 8.0:
                    logger.warning("iqoptionapi: send_websocket_request lock timeout (8s)")
                    break
                time.sleep(0.01)
            global_value.ssl_Mutual_exclusion_write = True
            try:
                self.websocket.send(data)
            finally:
                global_value.ssl_Mutual_exclusion_write = False
            return None

        IQOptionAPI.send_websocket_request = send_websocket_request_soft  # type: ignore[method-assign]
    except Exception as e:
        logger.debug("iqoptionapi send patch: %s", e)
        original_send = None  # type: ignore[assignment]

    IQ_Option._robo_busy_wait_compat = True  # type: ignore[attr-defined]
    IQ_Option._robo_busy_wait_compat_ver = 2  # type: ignore[attr-defined]
    logger.info("iqoptionapi: patch busy-wait aplicado (sleep+timeout).")
    # silencia unused
    _ = original_connect
    return True
