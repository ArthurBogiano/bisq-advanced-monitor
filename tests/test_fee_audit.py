from decimal import Decimal as D
from json import loads
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree

from test_detector import monitor


# Fictional settlement and quotes; no live order or account identifiers.
OFFER = dict(id="demo-sell-eur",
             direction="BUY", currency="EUR", price="63005.77", payment="Revolut",
             amount_sats=3_500_000, min_amount_sats=3_500_000, btc_range="0.03500000",
             volume="2205", min_volume="2205", seller_deposit_sats=875000, buyer_deposit_sats=875000,
             min_taker_fee_sats=40250, max_taker_fee_sats=40250,
             min_taker_fee_bsq_cents=1743, max_taker_fee_bsq_cents=1743,
             maker_fee_sats=0, maker_fee_currency="BSQ", tx_fee_sats=735,
             tx_fee_rate_sat_vbyte=2)
PRICES = {"EUR": "60000", "BRL": "360000"}


class FeeAuditTests(TestCase):
    def test_btc_uses_fiat_settlement_not_raw_price_product(self):
        self.assertEqual(D(OFFER["price"]) * D("0.035"), D("2205.20195"))
        fees = monitor.estimate_take(OFFER, PRICES, "BTC")[0]
        self.assertEqual(fees["transfer"], D("2205"))
        self.assertEqual(fees["reference"], D("2100"))
        self.assertEqual(fees["deposit_btc"], D("0.00875"))
        self.assertEqual(fees["trade_fee"], D("0.00040250"))
        self.assertEqual(fees["miner_btc"], D("0.00001398"))
        self.assertEqual(fees["wallet_btc"], D("0.04416648"))
        self.assertEqual(fees["partial"], D("80.0112"))
        self.assertEqual(f"{fees['partial_brl']:.2f}", "480.07")

    def test_bsq_burn_offsets_at_most_one_miner_fee_and_is_priced_separately(self):
        prices = {**PRICES, "BTC_PER_BSQ": "0.00001450"}  # explicit illustrative quote
        fees = monitor.estimate_take(OFFER, prices, "BSQ")[0]
        self.assertEqual(fees["trade_fee"], D("17.43"))
        self.assertEqual(fees["miner_btc"], D("0.00000932"))
        self.assertEqual(fees["wallet_btc"], D("0.04375932"))
        self.assertEqual(fees["partial"], D("89.2767"))
        with self.assertRaises(KeyError):
            monitor.estimate_take(OFFER, PRICES, "BSQ")
        small = dict(OFFER, min_taker_fee_bsq_cents=3)
        self.assertEqual(monitor.estimate_take(small, prices, "BSQ")[0]["miner_btc"], D("0.00001395"))

    def test_buyer_as_taker_uses_buyer_deposit_and_no_btc_principal(self):
        offer = dict(OFFER, direction="SELL", volume="1800", min_volume="1800",
                     buyer_deposit_sats=800000, min_amount_sats=2_000_000)
        result = monitor.estimate_take(offer, PRICES, "BTC")
        self.assertEqual(result[0]["deposit_btc"], D("0.008"))
        self.assertEqual(result[1]["deposit_btc"], D("0.008"))
        self.assertEqual(result[1]["wallet_btc"], D("0.00841648"))

    def test_dispatch_uses_corrected_estimate_and_never_calls_network(self):
        offers = {OFFER["id"]: OFFER}
        for currency, prices, floor, should_send in (
                ("BTC", PRICES, 8000, True),
                ("BTC", PRICES, 49000, False),
                ("BSQ", PRICES, 8000, False),
                ("BSQ", {**PRICES, "BTC_PER_BSQ": "0.00001450"}, 49000, True)):
            with self.subTest(currency=currency, floor=floor, should_send=should_send):
                state = {"min_profit_brl_cents": floor}
                with (patch.object(monitor, "TAKER_FEE_CURRENCY", currency),
                      patch.object(monitor, "telegram", return_value={"message_id": 1}) as telegram):
                    monitor.evaluate_opportunities(state, offers, prices)
                self.assertEqual(telegram.call_count, int(should_send))
                if should_send:
                    message = telegram.call_args.args[1]
                    text = message["text"]
                    self.assertEqual(message["parse_mode"], "HTML")
                    keyboard = loads(message["reply_markup"])["inline_keyboard"]
                    self.assertEqual(keyboard[0][0]["text"], "🔄 Validar oferta")
                    self.assertIn("Ganho estimado", text)
                    self.assertIn("Após taxas Bisq", text)
                    if currency == "BSQ":
                        self.assertIn("Taxa à parte: <b>17,43 BSQ</b>", text)
                        self.assertEqual(text.count("17,43 BSQ"), 1)
                    else:
                        self.assertNotIn("sats", text)

    def test_eur_report_leads_with_net_gain_and_shows_what_seller_needs(self):
        item = monitor.opportunity_for(OFFER, PRICES)
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            result, funding, transfer, footer = monitor.opportunity_report(item, PRICES).split("\n\n")
        self.assertTrue(result.startswith("📈 Ganho estimado: +3,81%\n💰 € 80,01 (≈ R$ 480,07)"))
        self.assertIn("🔴 VENDA DE BTC · Revolut", result)
        self.assertIn("Tenha na Bisq: 0,04416648 BTC (≈ R$ 15.899,93)", funding)
        self.assertIn("Caução incluída: 0,00875000 BTC (retornável)", funding)
        self.assertIn("Você entrega: 0,03500000 BTC", transfer)
        self.assertIn("Você recebe: € 2.205,00 (≈ R$ 13.230,00)", transfer)
        self.assertIn("Custos externos não incluídos", footer)
        self.assertTrue(footer.endswith("ID: " + OFFER["id"]))

    def test_brl_report_uses_pagar_and_does_not_show_euros(self):
        offer = dict(OFFER, currency="BRL", direction="SELL", price="320000",
                     volume="11200", min_volume="11200", payment="Pix")
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            text = monitor.opportunity_report(monitor.opportunity_for(offer, PRICES), PRICES)
        self.assertTrue(text.startswith("📈 Economia estimada: +"))
        self.assertIn("🟢 COMPRA DE BTC · Pix", text)
        self.assertIn("Você paga: R$ 11.200,00", text)
        self.assertIn("Você recebe: 0,03500000 BTC", text)
        self.assertNotIn("€", text)

    def test_ranged_offer_shows_only_the_maximum_and_labels_the_assumption(self):
        offer = dict(OFFER, min_amount_sats=1_750_000, min_volume="1103", min_taker_fee_sats=20125)
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            text = monitor.opportunity_report(monitor.opportunity_for(offer, PRICES), PRICES)
        self.assertIn("Cálculo no máximo da oferta", text)
        self.assertIn("Você entrega: 0,03500000 BTC", text)
        self.assertNotIn("0,01750000 BTC", text)
        self.assertNotIn("€ 1.103,00", text)

    def test_negative_result_cannot_be_labeled_as_a_gain(self):
        offer = dict(OFFER, price="59950", volume="2098", min_volume="2098")
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            text = monitor.opportunity_report(monitor.opportunity_for(offer, PRICES), PRICES)
        self.assertTrue(text.startswith("📉 Perda estimada: "))
        self.assertNotIn("Ganho estimado", text)

    def test_telegram_styles_text_without_turning_offer_fields_into_markup(self):
        offer = dict(OFFER, payment="A & B <i>teste</i>", id="id<x>&y")
        item = monitor.opportunity_for(offer, PRICES)
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            plain = monitor.opportunity_report(item, PRICES)
            rich = monitor.opportunity_report(item, PRICES, telegram_html=True)
        self.assertIn("<b>📈 Ganho estimado: +3,81%</b>", rich)
        self.assertIn("<b>€ 80,01</b> <i>(≈ R$ 480,07)</i>", rich)
        self.assertIn("<code>id&lt;x&gt;&amp;y</code>", rich)
        self.assertIn("A &amp; B &lt;i&gt;teste&lt;/i&gt;", rich)
        parsed = ElementTree.fromstring(f"<report>{rich}</report>")
        self.assertEqual("".join(parsed.itertext()), plain)

    def validation_reply(self, current, prices, *, original=OFFER, fee_currency="BTC"):
        callback = {"id": "click", "data": "v|" + OFFER["id"],
                    "message": {"message_id": 10, "chat": {"id": -100123}}}
        state = {"validation_snapshots": {"10": monitor.validation_snapshot(original)},
                 "market_prices": PRICES, "min_profit_brl_cents": 15000}
        offers = {OFFER["id"]: current} if current else {}
        with (patch.object(monitor, "TAKER_FEE_CURRENCY", fee_currency),
              patch.object(monitor, "dao_is_synced", return_value=True),
              patch.object(monitor, "collect_market_offers", return_value=offers),
              patch.object(monitor, "collect_market_prices", return_value=prices,
                           side_effect=prices if isinstance(prices, Exception) else None) as quotes,
              patch.object(monitor, "telegram", return_value={"message_id": 11}) as telegram):
            monitor.process_validation_callback(state, callback)
        self.assertEqual(quotes.call_count, int(bool(current)))
        self.assertEqual(telegram.call_count, 2)  # acknowledge the click, then reply once
        method, payload = telegram.call_args.args
        self.assertEqual(method, "sendMessage")
        self.assertEqual(payload["reply_to_message_id"], 10)
        return payload

    def test_validation_strikes_only_an_unavailable_offer(self):
        cases = [
            (None, "<s>Oferta ativa</s>"),
            (OFFER, "<b>Oferta válida</b>"),
            (dict(OFFER, price="63015.77"), "<b>🔄 Oferta atualizada</b>"),
        ]
        for current, expected in cases:
            with self.subTest(expected=expected):
                payload = self.validation_reply(current, PRICES)
                self.assertEqual(payload["parse_mode"], "HTML")
                self.assertIn(expected, payload["text"])
                self.assertEqual("<s>" in payload["text"], not current)

    def test_validation_revolut_price_drop_only_warns(self):
        original = dict(OFFER, price="65000", min_volume="650", volume="650",
                        btc_range="0.01000000", fiat_range="650",
                        min_amount_sats=1000000, amount_sats=1000000,
                        seller_deposit_sats=250000, buyer_deposit_sats=250000,
                        min_taker_fee_sats=11500, max_taker_fee_sats=11500)
        current = dict(original, price="50000", min_volume="500", volume="500", fiat_range="500")
        prices = {"BRL": "360000", "EUR": "60000"}
        payload = self.validation_reply(current, prices, original=original)
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertEqual(payload["text"], "⚠️ <b>Oferta não é mais vantajosa.</b>\n"
                                         "O resultado ficou abaixo do mínimo configurado.")
        self.assertNotIn("reply_markup", payload)

    def test_validation_rechecks_floor_even_if_offer_terms_are_unchanged(self):
        for current, prices in [(OFFER, dict(PRICES, EUR="61750")),
                                (dict(OFFER, tx_fee_rate_sat_vbyte=150), PRICES)]:
            with self.subTest(prices=prices):
                result = monitor.estimate_take(current, prices, "BTC")[-1]["partial_brl"]
                self.assertTrue(80 < result < 150)
                payload = self.validation_reply(current, prices)
                self.assertIn("abaixo do mínimo", payload["text"])
                self.assertNotIn("reply_markup", payload)

    def test_validation_distinguishes_missing_data_from_a_loss(self):
        for current, prices, currency in [
            (OFFER, RuntimeError("offline"), "BTC"),
            (OFFER, PRICES, "BSQ"),
            (dict(OFFER, tx_fee_rate_sat_vbyte=0), PRICES, "BTC"),
        ]:
            with self.subTest(prices=prices, currency=currency):
                payload = self.validation_reply(current, prices, fee_currency=currency)
                self.assertIn("não foi possível estimar", payload["text"])
                self.assertNotIn("reply_markup", payload)
