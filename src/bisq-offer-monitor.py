#!/usr/bin/env python3
"""Monitor Bisq offers and notify state/health changes through Telegram."""

import json
import hashlib
import logging
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from functools import lru_cache
from html import escape
from pathlib import Path

HOME = Path.home()
STATE_DIR = HOME / ".local/state/bisq-monitor"
STATE_FILE = STATE_DIR / "state.json"
CLI = str(HOME / ".local/bin/bisqctl")
OFFER_DETAILS = str(HOME / ".local/bin/bisq-offer-details")
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
INTERVAL = int(os.getenv("MONITOR_INTERVAL", "60"))
OPPORTUNITY_CURRENCIES = tuple(
    item.strip().upper() for item in os.getenv(
        "OPPORTUNITY_CURRENCIES", "BRL,EUR").split(",") if item.strip())
MIN_ADVANTAGE_PCT = float(os.getenv("OPPORTUNITY_MIN_ADVANTAGE_PCT", "1.5"))
REALERT_IMPROVEMENT_PCT = float(os.getenv("OPPORTUNITY_REALERT_IMPROVEMENT_PCT", "1.0"))
MAX_OPPORTUNITY_ALERTS = int(os.getenv("OPPORTUNITY_MAX_ALERTS_PER_CYCLE", "3"))
DEFAULT_MIN_PROFIT_CENTS = 8_000
MIN_PROFIT_COMMANDS = ("/set_min_lucro", "/set-min-lucro")
OPPORTUNITY_RESET_HOURS = int(os.getenv("OPPORTUNITY_RESET_HOURS", "24"))
LOG = logging.getLogger("bisq-monitor")
TAKER_FEE_CURRENCY = os.getenv("OPPORTUNITY_TAKER_FEE_CURRENCY", "BTC").upper()
if TAKER_FEE_CURRENCY not in ("BTC", "BSQ"):
    raise ValueError("OPPORTUNITY_TAKER_FEE_CURRENCY deve ser BTC ou BSQ")
SATOSHIS_PER_BTC = 100_000_000


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temporary.chmod(0o600)
    temporary.replace(STATE_FILE)


def initialize_detector_state(state):
    if state.get("mode") == "detector":
        return False
    # These IDs can still be excluded from public signals. They are not live wallet data.
    state["personal_offer_snapshot"] = state.pop("offers", {})
    state.update(mode="detector", healthy=None, dao_synced=None,
                 last_check=None, last_error=None, opportunity_error=None,
                 price_error=None, market_prices={}, opportunities=[],
                 opportunity_alerts={}, market_offer_count=0)
    return True


def cli(method, *args, timeout=25):
    command = [CLI, method, *args]
    for attempt in range(2):
        try:
            result = subprocess.run(command, text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{method} excedeu o limite de {timeout}s") from None
        error = next((line for line in (result.stderr + "\n" + result.stdout).splitlines()
                      if line.startswith("Error:")), None)
        if attempt == 0 and error and "maximum allowed number" in error:
            time.sleep(1.2)
            continue
        if result.returncode or error:
            raise RuntimeError(error or f"{method} falhou ({result.returncode})")
        return result.stdout.strip()


def dao_is_synced():
    status = cli("getdaostatus").lower()
    if status not in ("true", "false"):
        raise RuntimeError("Resposta inesperada ao consultar o DAO do detector.")
    return status == "true"


def telegram(method, data=None, timeout=20):
    encoded = urllib.parse.urlencode(data or {}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/{method}", data=encoded)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "erro desconhecido do Telegram"))
    return payload.get("result")


def send(state, text):
    telegram("sendMessage", {"chat_id": CHAT_ID, "text": text,
                              "disable_web_page_preview": "true"})
    return True


@lru_cache(maxsize=1)
def bot_username():
    return telegram("getMe")["username"].lower()


VALIDATION_FIELDS = ("direction", "currency", "price", "btc_range", "fiat_range",
                     "payment", "buyer_deposit_sats", "seller_deposit_sats")


def validation_snapshot(item):
    return {key: item.get(key) for key in VALIDATION_FIELDS}


def validation_token(state, offer_id):
    direct = "v|" + offer_id
    if len(direct.encode()) <= 64:
        return direct
    token = hashlib.sha256(offer_id.encode()).hexdigest()[:20]
    state.setdefault("validation_tokens", {})[token] = offer_id
    return "v#" + token


def send_offer_report(state, html_text, item, reply_to=None):
    data = {"chat_id": CHAT_ID, "text": html_text, "parse_mode": "HTML",
            "disable_web_page_preview": "true",
            "reply_markup": json.dumps({"inline_keyboard": [[{
                "text": "🔄 Validar oferta",
                "callback_data": validation_token(state, item["id"]),
            }]]})}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    message = telegram("sendMessage", data)
    snapshots = state.setdefault("validation_snapshots", {})
    snapshots[str(message["message_id"])] = validation_snapshot(item)
    while len(snapshots) > 100:
        snapshots.pop(next(iter(snapshots)))
    return message


def process_telegram_updates(state):
    offset = state.get("telegram_update_offset")
    if offset is None:
        updates = telegram("getUpdates", {"offset": -1, "timeout": 0})
        if updates:
            state["telegram_update_offset"] = updates[-1]["update_id"] + 1
        else:
            state["telegram_update_offset"] = 0
        return True
    updates = telegram("getUpdates", {"offset": offset, "timeout": 0,
                                       "allowed_updates": json.dumps(
                                           ["message", "callback_query"])})
    changed = False
    for update in updates:
        state["telegram_update_offset"] = update["update_id"] + 1
        changed = True
        if update.get("callback_query"):
            process_validation_callback(state, update["callback_query"])
            continue
        message = update.get("message", {})
        if str(message.get("chat", {}).get("id")) != str(CHAT_ID):
            continue
        words = message.get("text", "").split(maxsplit=1)
        if not words:
            continue
        command, _, target = words[0].lower().partition("@")
        if target and (command == "/clear" or command in MIN_PROFIT_COMMANDS):
            if target != bot_username():
                continue
        if command == "/clear":
            if state.get("opportunity_rescan_requested"):
                continue
            state["opportunity_alerts"] = {}
            state["opportunity_rescan_requested"] = True
            save_state(state)
            try:
                send(state, "🔄 Fila de alertas zerada. Vou consultar a Bisq de novo e "
                     "reenviar as oportunidades elegíveis.")
            except Exception as exc:
                LOG.warning("Não foi possível confirmar /clear no Telegram: %s", type(exc).__name__)
        elif command in MIN_PROFIT_COMMANDS:
            set_min_profit(state, words[1] if len(words) > 1 else "")
        elif command in ("/deposit", "/deposit_status", "/depositstatus",
                         "/deposit_cancel", "/depositcancel"):
            send(state, "O bot agora só monitora o mercado. Gere endereços e confira "
                 "depósitos na carteira da Bisq gráfica. Não deposite na carteira do detector.")
    return changed


def process_validation_callback(state, callback):
    message = callback.get("message", {})
    if str(message.get("chat", {}).get("id")) != str(CHAT_ID):
        telegram("answerCallbackQuery", {"callback_query_id": callback["id"],
                                          "text": "Chat não autorizado.",
                                          "show_alert": "true"})
        return
    data = callback.get("data", "")
    offer_id = (data[2:] if data.startswith("v|") else
                state.get("validation_tokens", {}).get(data[2:])
                if data.startswith("v#") else None)
    telegram("answerCallbackQuery", {"callback_query_id": callback["id"],
                                      "text": "Consultando a Bisq…"})
    reply_to = message.get("message_id")
    if not offer_id:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "text": "❌ Não consegui identificar esta oferta."})
        return
    try:
        if not dao_is_synced():
            raise RuntimeError("o detector está sincronizando. Tente novamente em instantes.")
        current = collect_market_offers().get(offer_id)
    except Exception as exc:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "text": f"⚠️ Erro ao validar a oferta: {str(exc)[:300]}"})
        return
    if not current:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "parse_mode": "HTML",
                                  "text": "❌ <s>Oferta ativa</s>\n"
                                          "<i>Esta oferta não está mais disponível na Bisq.</i>"})
        return
    # An unchanged offer can fall below the floor as prices or fees move.
    try:
        prices = collect_market_prices()
        eligible = meets_min_profit(current, prices, min_profit_cents(state))
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        eligible = None
    if eligible is None:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "text": "⚠️ A oferta existe, mas não foi possível estimar o resultado agora."})
        return
    if not eligible:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "parse_mode": "HTML",
                                  "text": "⚠️ <b>Oferta não é mais vantajosa.</b>\n"
                                          "O resultado ficou abaixo do mínimo configurado."})
        return
    previous = state.get("validation_snapshots", {}).get(str(reply_to), {})
    if validation_snapshot(current) == previous:
        telegram("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": reply_to,
                                  "parse_mode": "HTML",
                                  "text": "✅ <b>Oferta válida</b> · <i>sem alterações</i>"})
        return
    item = opportunity_for(current, prices)
    report = opportunity_report(item, prices, telegram_html=True)
    send_offer_report(state, "<b>🔄 Oferta atualizada</b>\n\n" + report, item, reply_to=reply_to)


def emit(state, kind, title, detail, telegram_text=None, telegram_item=None):
    events = state.setdefault("events", [])
    events.append({"time": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                   "kind": kind, "title": title, "detail": detail})
    del events[:-100]
    if telegram_text:
        try:
            if telegram_item:
                send_offer_report(state, telegram_text, telegram_item)
            else:
                send(state, telegram_text)
        except Exception as exc:
            LOG.error("Falha ao enviar alerta ao Telegram: %s", type(exc).__name__)


def collect_market_prices():
    prices = {}
    for currency in ("BRL", "EUR"):
        output = cli("getbtcprice", f"--currency-code={currency}")
        match = re.search(r"(?:price[^0-9]*|^)([0-9][0-9,]*(?:\.[0-9]+)?)", output,
                          re.IGNORECASE | re.MULTILINE)
        if not match:
            raise RuntimeError(f"Cotação BTC/{currency} inválida: {output}")
        prices[currency] = match.group(1).replace(",", "")
    if TAKER_FEE_CURRENCY == "BSQ":
        try:
            output = cli("getavgbsqprice", "--days=1")
            match = re.search(r"btc price:\s*([0-9.]+)", output)
            if match and decimal_number(match.group(1)) > 0:
                prices["BTC_PER_BSQ"] = match.group(1)
        except (RuntimeError, DecimalException) as exc:
            LOG.warning("Cotação BSQ indisponível; alertas suspensos: %s", exc)
    return prices


def collect_market_offers():
    result = {}
    cycle_fee_rate = -1
    for currency in OPPORTUNITY_CURRENCIES:
        for direction in ("buy", "sell"):
            try:
                process = subprocess.run([OFFER_DETAILS, direction, currency], text=True,
                                         capture_output=True, timeout=35)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"detalhes de ofertas {direction}/{currency} excederam 35s") from None
            if process.returncode:
                raise RuntimeError(process.stderr.strip() or
                                   f"detalhes de ofertas falharam ({process.returncode})")
            for line in process.stdout.splitlines():
                fields = line.split("\t")
                if len(fields) != 19:
                    continue
                (offer_id, side, price, min_amount, amount, min_volume, volume,
                 payment, buyer_deposit, seller_deposit, tx_fee, maker_fee,
                 maker_fee_btc, created_ms, min_taker_fee, max_taker_fee,
                 fee_rate, min_bsq_fee, max_bsq_fee) = fields
                minimum, maximum = int(min_amount) / 1e8, int(amount) / 1e8
                btc_range = (f"{maximum:.8f}" if minimum == maximum else
                             f"{minimum:.8f} - {maximum:.8f}")
                fiat_range = volume if min_volume == volume else f"{min_volume} - {volume}"
                created = datetime.fromtimestamp(
                    int(created_ms) / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
                reported_fee_rate = int(fee_rate)
                if reported_fee_rate > 0:
                    cycle_fee_rate = reported_fee_rate
                result[offer_id] = {
                    "id": offer_id, "direction": side, "currency": currency,
                    "price": price, "btc_range": btc_range, "fiat_range": fiat_range,
                    "min_volume": min_volume, "volume": volume,
                    "payment": payment, "created": created,
                    "amount_sats": int(amount), "min_amount_sats": int(min_amount),
                    "buyer_deposit_sats": int(buyer_deposit),
                    "seller_deposit_sats": int(seller_deposit),
                    "tx_fee_sats": int(tx_fee), "maker_fee_sats": int(maker_fee),
                    "maker_fee_currency": "BTC" if maker_fee_btc == "true" else "BSQ",
                    "min_taker_fee_sats": int(min_taker_fee),
                    "max_taker_fee_sats": int(max_taker_fee),
                    "min_taker_fee_bsq_cents": int(min_bsq_fee),
                    "max_taker_fee_bsq_cents": int(max_bsq_fee),
                }
    for item in result.values():
        item["tx_fee_rate_sat_vbyte"] = cycle_fee_rate
    return result


def number(value):
    return float(str(value).replace(",", "").strip())


def decimal_number(value):
    parsed = Decimal(str(value).replace(",", "").strip())
    if not parsed.is_finite():
        raise ValueError("valor não finito")
    return parsed


def format_number(value, decimals=2):
    rendered = f"{value:,.{decimals}f}"
    return rendered.replace(",", "X").replace(".", ",").replace("X", ".")


def format_money(value, currency):
    symbol = "R$" if currency == "BRL" else "€"
    return f"{symbol} {format_number(value)}"


def min_profit_cents(state):
    return state.get("min_profit_brl_cents", DEFAULT_MIN_PROFIT_CENTS)


def parse_brl_cents(text):
    value = text.strip().removeprefix("R$").strip()
    if re.fullmatch(r"[0-9]{1,12}(?:[,.][0-9]{1,2})?", value):
        normalized = value.replace(",", ".")
    elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3}){1,3}(?:,[0-9]{1,2})?", value):
        normalized = value.replace(".", "").replace(",", ".")
    else:
        raise ValueError("valor em reais inválido")
    return int(Decimal(normalized) * 100)


def set_min_profit(state, text):
    if not text.strip():
        current = format_money(min_profit_cents(state) / 100, "BRL")
        send(state, f"💰 Lucro mínimo atual: {current}. Para alterar, use /set_min_lucro 80.")
        return
    try:
        cents = parse_brl_cents(text)
    except ValueError:
        send(state, "Informe um valor não negativo em reais, com até duas casas decimais. "
             "Exemplo: /set_min_lucro 80,50")
        return
    state["min_profit_brl_cents"] = cents
    save_state(state)
    send(state, f"✅ Resultado parcial mínimo para alertas: {format_money(cents / 100, 'BRL')}.")


def opportunity_for(offer, market_prices):
    market = number(market_prices[offer["currency"]])
    price = number(offer["price"])
    if offer["direction"] == "SELL":
        action = "COMPRAR BTC"
        advantage = (market - price) / market * 100
    else:
        action = "VENDER BTC"
        advantage = (price - market) / market * 100
    deposit_sats = (offer.get("buyer_deposit_sats", 0) if offer["direction"] == "SELL"
                    else offer.get("seller_deposit_sats", 0))
    amount_sats = offer.get("amount_sats", 0)
    deposit_pct = deposit_sats / amount_sats * 100 if amount_sats else 0
    return {**offer, "action": action, "market_price": market,
            "offer_price": price, "advantage_pct": advantage,
            "taker_deposit_sats": deposit_sats,
            "taker_deposit_pct": deposit_pct}


def opportunity_label(item):
    return (f'{item["action"]} em {item["currency"]} | '
            f'vantagem {item["advantage_pct"]:.2f}% | '
            f'oferta {item["offer_price"]:,.2f} vs mercado '
            f'{item["market_price"]:,.2f} | {item["btc_range"]} BTC | '
            f'{item["payment"]} | ID …{item["id"][-12:]}')


def estimate_take(item, prices, fee_currency, fee_vsize=233):
    """Desktop funding estimate; read-only DAO fees, without wallet selection."""
    if fee_currency not in ("BTC", "BSQ") or fee_vsize <= 0:
        raise ValueError("modelo de taxa inválido")
    rate = item["tx_fee_rate_sat_vbyte"]
    if rate <= 0:
        raise ValueError("taxa de mineração indisponível")
    per_tx = rate * fee_vsize
    currency = item["currency"]
    market = decimal_number(prices[currency])
    brl_per_btc = decimal_number(prices["BRL"])
    if market <= 0 or brl_per_btc <= 0:
        raise ValueError("cotação de referência indisponível")
    fx = brl_per_btc / market
    sell = item["direction"] == "BUY"
    if item["direction"] not in ("BUY", "SELL"):
        raise ValueError("lado da oferta desconhecido")
    deposit = item["seller_deposit_sats" if sell else "buyer_deposit_sats"]
    if deposit <= 0:
        raise ValueError("caução indisponível")
    btc_per_bsq = decimal_number(prices["BTC_PER_BSQ"]) if fee_currency == "BSQ" else Decimal(0)
    if fee_currency == "BSQ" and btc_per_bsq <= 0:
        raise ValueError("cotação BSQ indisponível")
    divisor = SATOSHIS_PER_BTC if fee_currency == "BTC" else 100
    suffix = "sats" if fee_currency == "BTC" else "bsq_cents"
    rows = []
    for prefix, amount_key, volume_key in (("min", "min_amount_sats", "min_volume"),
                                            ("max", "amount_sats", "volume")):
        amount = item[amount_key]
        volume = decimal_number(item[volume_key])
        trade_fee = item[f"{prefix}_taker_fee_{suffix}"]
        if amount <= 0 or trade_fee <= 0 or volume <= 0:
            raise ValueError("quantidade, liquidação ou taxa indisponível")
        btc_fee = trade_fee if fee_currency == "BTC" else 0
        # Only the fee-payment transaction can use the burnt BSQ's satoshis.
        miner = 3 * per_tx - (min(trade_fee, per_tx) if fee_currency == "BSQ" else 0)
        reference = Decimal(amount) * market / SATOSHIS_PER_BTC
        margin = volume - reference if sell else reference - volume
        bsq = Decimal(trade_fee) / 100 if fee_currency == "BSQ" else Decimal(0)
        partial = (margin - Decimal(miner + btc_fee) * market / SATOSHIS_PER_BTC
                   - bsq * btc_per_bsq * market)
        rows.append({"transfer": volume, "reference": reference,
                     "deposit_btc": Decimal(deposit) / SATOSHIS_PER_BTC,
                     "trade_fee": Decimal(trade_fee) / divisor,
                     "miner_btc": Decimal(miner) / SATOSHIS_PER_BTC,
                     "wallet_btc": Decimal((amount if sell else 0) + deposit + btc_fee + miner)
                     / SATOSHIS_PER_BTC,
                     "partial": partial, "partial_brl": partial * fx})
    return rows


def meets_min_profit(item, market_prices, threshold_cents):
    """Return None if costs or quotes are missing, distinct from a known shortfall."""
    try:
        result = estimate_take(item, market_prices, TAKER_FEE_CURRENCY)[-1]
        return result["partial_brl"] * 100 >= threshold_cents
    except (DecimalException, KeyError, ValueError):
        return None


def opportunity_report(item, market_prices, *, telegram_html=False):
    def style(text, tag):
        return f"<{tag}>{escape(text, quote=False)}</{tag}>" if telegram_html else text

    currency = item["currency"]
    sell = item["direction"] == "BUY"
    action = "🔴 VENDA DE BTC" if sell else "🟢 COMPRA DE BTC"
    headline = style(f"{action} · {item.get('payment', 'não informado')}", "b")
    offer_id = "ID: " + style(item["id"], "code")
    try:
        row = estimate_take(item, market_prices, TAKER_FEE_CURRENCY)[-1]
    except (DecimalException, KeyError, ValueError):
        warning = style("Estimativa indisponível.", "i")
        return f"{headline}\n\n⚠️ {warning}\n\n{offer_id}"

    btc = lambda value: format_number(value, 8) + " BTC"
    brl_per_btc = decimal_number(market_prices["BRL"])
    fx = brl_per_btc / decimal_number(market_prices[currency])
    def money_with_brl(amount, amount_brl):
        primary = style(format_money(amount, currency), "b")
        if currency == "EUR":
            primary += " " + style(f"(≈ {format_money(amount_brl, 'BRL')})", "i")
        return primary

    quantity = style(btc(Decimal(item["amount_sats"]) / SATOSHIS_PER_BTC), "b")
    fiat = money_with_brl(row["transfer"], row["transfer"] * fx)

    if row["partial"] < 0:
        result_label = "📉 Perda estimada" if sell else "📉 Custo acima do mercado"
        result_pct = format_number(abs(row["partial"]) / row["reference"] * 100)
    else:
        result_label = "📈 Ganho estimado" if sell else "📈 Economia estimada"
        sign = "+" if row["partial"] > 0 else ""
        result_pct = sign + format_number(row["partial"] / row["reference"] * 100)
    result = money_with_brl(abs(row["partial"]), abs(row["partial_brl"]))

    lines = [
        style(f"{result_label}: {result_pct}%", "b"),
        f"💰 {result}",
        headline,
    ]
    if item["min_amount_sats"] != item["amount_sats"]:
        lines.append("📌 " + style("Cálculo no máximo da oferta.", "i"))
    wallet = style(btc(row["wallet_btc"]), "b")
    wallet_brl = style(f"(≈ {format_money(row['wallet_btc'] * brl_per_btc, 'BRL')})", "i")
    deposit = style(btc(row["deposit_btc"]), "b")
    lines += [
        "",
        f"👛 Tenha na Bisq: {wallet} {wallet_brl}",
        f"🔒 Caução incluída: {deposit} " + style("(retornável)", "i"),
    ]
    if TAKER_FEE_CURRENCY == "BSQ":
        lines.append("🧾 Taxa à parte: " + style(f"{format_number(row['trade_fee'])} BSQ", "b"))
    lines += [
        "",
        f"📤 Você entrega: {quantity}" if sell else f"📤 Você paga: {fiat}",
        f"📥 Você recebe: {fiat if sell else quantity}",
        "",
        "ℹ️ " + style("Após taxas Bisq, vs. mercado. Custos externos não incluídos.", "i"),
        offer_id,
    ]
    return "\n".join(lines)


def evaluate_opportunities(state, public_offers, market_prices):
    own_ids = state.get("personal_offer_snapshot", {})
    candidates = []
    for offer in public_offers.values():
        if offer["id"] in own_ids or offer["currency"] not in market_prices:
            continue
        try:
            item = opportunity_for(offer, market_prices)
        except (ValueError, ZeroDivisionError):
            continue
        if item["advantage_pct"] >= MIN_ADVANTAGE_PCT:
            candidates.append(item)
    candidates.sort(key=lambda item: item["advantage_pct"], reverse=True)

    now = datetime.now(timezone.utc).astimezone()
    now_stamp = now.isoformat(timespec="seconds")
    alerts = state.setdefault("opportunity_alerts", {})
    threshold = min_profit_cents(state)
    alertable = []
    for item in candidates:
        previous = alerts.get(item["id"])
        if not meets_min_profit(item, market_prices, threshold):
            if previous:
                previous["last_seen"] = now_stamp
            continue
        improved = (previous and item["advantage_pct"] >=
                    float(previous.get("advantage_pct", 0)) + REALERT_IMPROVEMENT_PCT)
        if not previous or improved:
            alertable.append(item)
        best_advantage = max(item["advantage_pct"],
                             float((previous or {}).get("advantage_pct", 0)))
        alerts[item["id"]] = {"advantage_pct": best_advantage,
                              "last_seen": now_stamp}

    for item in alertable[:MAX_OPPORTUNITY_ALERTS]:
        detail = opportunity_label(item)
        emit(state, "opportunity", "OPORTUNIDADE DE MERCADO", detail,
             opportunity_report(item, market_prices, telegram_html=True), telegram_item=item)

    for offer_id in list(alerts):
        try:
            last_seen = datetime.fromisoformat(alerts[offer_id]["last_seen"])
            expired = (now - last_seen).total_seconds() > OPPORTUNITY_RESET_HOURS * 3600
        except (KeyError, TypeError, ValueError):
            expired = True
        if expired:
            alerts.pop(offer_id, None)
    for item in candidates[:20]:
        item["checked_report"] = opportunity_report(item, market_prices)
    return candidates[:20]


def check_once(state):
    dao_synced = None
    error = None
    public_offers = None
    try:
        dao_synced = dao_is_synced()
        if dao_synced:
            public_offers = collect_market_offers()
    except Exception as exc:
        error = str(exc)
    healthy = error is None

    market_prices = state.get("market_prices", {})
    price_error = state.get("price_error")
    if healthy:
        try:
            market_prices = collect_market_prices()
            price_error = None
        except Exception as exc:
            price_error = str(exc)

    opportunities = state.get("opportunities", [])
    opportunity_error = None
    if public_offers is not None and not price_error and market_prices:
        try:
            opportunities = evaluate_opportunities(state, public_offers, market_prices)
        except Exception as exc:
            opportunity_error = str(exc)

    previous_price_error = state.get("price_error")
    if price_error and not previous_price_error:
        emit(state, "warning", "COTAÇÃO TEMPORARIAMENTE INDISPONÍVEL", price_error)
    elif previous_price_error and not price_error:
        emit(state, "recovered", "COTAÇÃO RECUPERADA",
             "BTC/BRL e BTC/EUR voltaram a responder.")

    previous_health = state.get("healthy")
    if previous_health is True and not healthy:
        emit(state, "error", "DETECTOR BISQ INDISPONÍVEL", error[:500],
             "🚨 Detector Bisq indisponível. A carteira pessoal não foi afetada.")
    elif previous_health is False and healthy and dao_synced:
        emit(state, "recovered", "DETECTOR BISQ RECUPERADO", "Livro público voltou a responder.",
             "✅ Detector Bisq recuperado. Consultas ao mercado retomadas.")

    previous_dao = state.get("dao_synced")
    if healthy and previous_dao is True and not dao_synced:
        emit(state, "warning", "DETECTOR SINCRONIZANDO", "Consultas ao mercado temporariamente suspensas.",
             "⚠️ Detector Bisq sincronizando. A validação de ofertas será retomada depois da sincronização.")
    elif previous_dao is False and dao_synced and healthy:
        emit(state, "recovered", "DETECTOR SINCRONIZADO", "Sincronização concluída.")

    state.update({"healthy": healthy, "market_prices": market_prices,
                  "market_offer_count": len(public_offers) if public_offers is not None else 0,
                  "opportunities": opportunities, "opportunity_error": opportunity_error,
                  "price_error": price_error, "dao_synced": dao_synced,
                  "last_check": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                  "last_error": error})
    save_state(state)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if TOKEN in ("", "CHANGE_ME") or not re.fullmatch(r"-?[0-9]+", CHAT_ID):
        raise SystemExit("Configure TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no telegram.env.")
    state = load_state()
    if initialize_detector_state(state):
        save_state(state)
    LOG.info("Monitor iniciado; intervalo=%ss", INTERVAL)
    next_check = 0.0
    while True:
        try:
            if process_telegram_updates(state):
                save_state(state)
        except Exception as exc:
            LOG.warning("Falha ao consultar comandos do Telegram: %s", type(exc).__name__)
        now = time.monotonic()
        rescan_requested = state.pop("opportunity_rescan_requested", False)
        if not rescan_requested and now < next_check:
            time.sleep(min(2, next_check - now))
            continue
        try:
            check_once(state)
        except Exception:
            LOG.exception("Falha inesperada no ciclo de monitoramento")
        next_check = time.monotonic() + INTERVAL


if __name__ == "__main__":
    main()
