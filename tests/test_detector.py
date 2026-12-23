import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "monitor", Path(__file__).resolve().parents[1] / "src/bisq-offer-monitor.py")
monitor = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, TELEGRAM_BOT_TOKEN="test", TELEGRAM_CHAT_ID="-100123"):
    spec.loader.exec_module(monitor)


class DetectorTests(unittest.TestCase):
    def test_cli_retries_transient_api_rate_limit(self):
        limited = subprocess.CompletedProcess([], 1, stdout="", stderr=(
            "Error: the maximum allowed number of getdaostatus calls (1/second) has been exceeded"))
        ready = subprocess.CompletedProcess([], 0, stdout="true\n", stderr="INFO: startup\n")
        with (patch.object(monitor.subprocess, "run", side_effect=[limited, ready]) as run,
              patch.object(monitor.time, "sleep") as sleep):
            self.assertTrue(monitor.dao_is_synced())
        self.assertEqual(run.call_count, 2)
        sleep.assert_called_once_with(1.2)

    def test_migration_preserves_history_and_resets_old_opportunities_once(self):
        state = {"offers": {"personal-id": {}}, "deposit_watch": {"address": "old-address"},
                 "opportunities": [{"id": "stale"}], "opportunity_alerts": {"stale": {}},
                 "validation_snapshots": {"10": {}}}
        self.assertTrue(monitor.initialize_detector_state(state))
        self.assertNotIn("offers", state)
        self.assertIn("personal-id", state["personal_offer_snapshot"])
        self.assertEqual(state["deposit_watch"]["address"], "old-address")
        self.assertEqual(state["validation_snapshots"], {"10": {}})
        self.assertEqual(state["opportunities"], [])
        self.assertEqual(state["opportunity_alerts"], {})
        self.assertFalse(monitor.initialize_detector_state(state))

    def test_deposit_only_redirects_to_personal_app(self):
        state = {"telegram_update_offset": 1, "deposit_watch": {"address": "old-address"}}
        updates = [{"update_id": 1, "message": {"chat": {"id": -100123}, "photo": []}},
                   {"update_id": 2, "message": {"chat": {"id": -100123}, "text": "/deposit"}}]
        with patch.object(monitor, "telegram", side_effect=[updates, {}]) as telegram:
            self.assertTrue(monitor.process_telegram_updates(state))
        method, body = telegram.call_args.args
        self.assertEqual(method, "sendMessage")
        self.assertIn("Bisq gráfica", body["text"])
        self.assertNotIn("old-address", body["text"])

    def test_clear_resets_only_alerts_and_makes_same_offer_eligible_again(self):
        item = {"id": "seen", "currency": "BRL", "advantage_pct": 99, "action": "VENDER BTC",
                "offer_price": 420_000, "market_price": 400_000, "btc_range": "0.01",
                "min_amount_sats": 1000000, "amount_sats": 1000000, "direction": "BUY",
                "seller_deposit_sats": 150000, "min_volume": "4200", "volume": "4200",
                "tx_fee_rate_sat_vbyte": 2, "min_taker_fee_sats": 11500, "max_taker_fee_sats": 11500}
        state = {"telegram_update_offset": 1,
                 "opportunity_alerts": {"seen": {"advantage_pct": 99}},
                 "min_profit_brl_cents": 8_500,
                 "events": [{"kind": "opportunity"}],
                 "validation_snapshots": {"10": {}},
                 "opportunities": [item]}
        with (patch.object(monitor, "opportunity_for", return_value=item),
              patch.object(monitor, "opportunity_label", return_value="label"),
              patch.object(monitor, "opportunity_report", return_value="report"),
              patch.object(monitor, "emit") as emit):
            monitor.evaluate_opportunities(state, {"seen": item}, {"BRL": "400000"})
            emit.assert_not_called()

            updates = [{"update_id": 1, "message": {"chat": {"id": -100123}, "text": "/clear"}},
                       {"update_id": 2, "message": {"chat": {"id": -100123}, "text": "/clear"}}]
            with (patch.object(monitor, "telegram", return_value=updates),
                  patch.object(monitor, "send") as send,
                  patch.object(monitor, "save_state") as save):
                self.assertTrue(monitor.process_telegram_updates(state))
            save.assert_called_once_with(state)
            send.assert_called_once()
            self.assertEqual(state["opportunity_alerts"], {})
            self.assertEqual(state["min_profit_brl_cents"], 8_500)
            self.assertTrue(state["opportunity_rescan_requested"])
            self.assertEqual(state["events"], [{"kind": "opportunity"}])
            self.assertEqual(state["validation_snapshots"], {"10": {}})
            self.assertEqual(state["opportunities"], [item])
            self.assertEqual(state["telegram_update_offset"], 3)

            monitor.evaluate_opportunities(state, {"seen": item}, {"BRL": "400000"})
            emit.assert_called_once()

    def test_min_profit_command_is_persisted_and_has_hyphen_alias(self):
        state = {"telegram_update_offset": 1, "opportunity_alerts": {"seen": {}}}
        self.assertEqual(monitor.min_profit_cents(state), 8000)
        updates = [
            {"update_id": 1, "message": {"chat": {"id": -100123}, "text": "/set_min_lucro"}},
            {"update_id": 2, "message": {"chat": {"id": -100123}, "text": "/set-min-lucro R$ 1.250,50"}},
            {"update_id": 3, "message": {"chat": {"id": -100123}, "text": "/set_min_lucro -1"}},
            {"update_id": 4, "message": {"chat": {"id": -111111}, "text": "/set_min_lucro 20"}},
            {"update_id": 5, "message": {"chat": {"id": -100123}, "text": "/set_min_lucro@OutroBot 25"}},
            {"update_id": 6, "message": {"chat": {"id": -100123}, "text": "/set_min_lucro"}},
        ]
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(monitor, "STATE_DIR", Path(tmp)),
              patch.object(monitor, "STATE_FILE", Path(tmp) / "state.json"),
              patch.object(monitor, "telegram", return_value=updates),
              patch.object(monitor, "bot_username", return_value="bisqmonitor_bot"),
              patch.object(monitor, "send") as send):
            self.assertTrue(monitor.process_telegram_updates(state))
            persisted = monitor.load_state()
        self.assertEqual(monitor.min_profit_cents(persisted), 125050)
        self.assertEqual(persisted["opportunity_alerts"], {"seen": {}})
        replies = [call.args[1] for call in send.call_args_list]
        for text, expected in zip(replies, ("R$ 80,00", "R$ 1.250,50", "duas casas", "R$ 1.250,50"), strict=True):
            self.assertIn(expected, text)

    def test_min_profit_filters_telegram_only_using_max_size_after_fees(self):
        prices = {"BRL": "400000", "EUR": "80000"}
        template = {"direction": "BUY", "btc_range": "0.005 - 0.010",
                    "min_amount_sats": 500000, "amount_sats": 1000000,
                    "seller_deposit_sats": 150000,
                    "min_taker_fee_sats": 7500, "max_taker_fee_sats": 11500,
                    "tx_fee_rate_sat_vbyte": 2, "payment": "Pix"}
        offers = {
            "brl": dict(template, id="brl", currency="BRL", price="413100", min_volume="2066", volume="4131"),
            "eur": dict(template, id="eur", currency="EUR", price="82700", min_volume="414", volume="827"),
            "unknown_fee": dict(template, id="unknown_fee", currency="BRL", price="420000",
                                min_volume="2100", volume="4200", tx_fee_rate_sat_vbyte=0),
        }
        state = {}
        with patch.object(monitor, "emit") as emit:
            top = monitor.evaluate_opportunities(state, offers, prices)
            self.assertEqual({item["id"] for item in top}, set(offers))
            self.assertEqual([call.kwargs["telegram_item"]["id"] for call in emit.call_args_list], ["eur"])
            self.assertIn("R$ 83,41", emit.call_args.args[4])
            self.assertNotIn("R$ 34,41", emit.call_args.args[4])
            self.assertNotIn("brl", state["opportunity_alerts"])
            brl = monitor.opportunity_for(offers["brl"], prices)
            self.assertTrue(monitor.meets_min_profit(brl, prices, 7940))
            self.assertFalse(monitor.meets_min_profit(brl, prices, 7941))

            state["min_profit_brl_cents"] = 7940
            emit.reset_mock()
            monitor.evaluate_opportunities(state, offers, prices)
            self.assertEqual([call.kwargs["telegram_item"]["id"] for call in emit.call_args_list], ["brl"])

    def test_clear_does_not_run_outside_group_or_for_another_bot(self):
        updates = [{"update_id": 1, "message": {"chat": {"id": -100999}, "text": "/clear"}},
                   {"update_id": 2, "message": {"chat": {"id": -100123}, "text": "/clear@OutroBot"}}]
        state = {"telegram_update_offset": 1, "opportunity_alerts": {"seen": {}}}
        with (patch.object(monitor, "telegram", return_value=updates),
              patch.object(monitor, "bot_username", return_value="bisqmonitor_bot"),
              patch.object(monitor, "send") as send,
              patch.object(monitor, "save_state") as save):
            monitor.process_telegram_updates(state)
        send.assert_not_called()
        save.assert_not_called()
        self.assertEqual(state["opportunity_alerts"], {"seen": {}})
        self.assertNotIn("opportunity_rescan_requested", state)

    def test_clear_requests_next_scan_without_waiting_for_interval(self):
        state = {"mode": "detector"}
        stages = iter(("initial", "clear", "stop"))

        def process_updates(_):
            stage = next(stages)
            if stage == "stop":
                raise KeyboardInterrupt
            if stage == "clear":
                state["opportunity_rescan_requested"] = True
                return True
            return False

        with (patch.object(monitor, "load_state", return_value=state),
              patch.object(monitor, "save_state"),
              patch.object(monitor, "process_telegram_updates", side_effect=process_updates),
              patch.object(monitor, "check_once") as check,
              patch.object(monitor.time, "monotonic", return_value=1.0),
              patch.object(monitor.time, "sleep") as sleep):
            with self.assertRaises(KeyboardInterrupt):
                monitor.main()
        self.assertEqual(check.call_count, 2)
        sleep.assert_not_called()
        self.assertNotIn("opportunity_rescan_requested", state)

    def test_validation_cannot_mark_an_offer_missing_during_sync(self):
        callback = {"id": "click", "data": "v|offer-id",
                    "message": {"message_id": 10, "chat": {"id": -100123}}}
        with (patch.object(monitor, "dao_is_synced", return_value=False),
              patch.object(monitor, "collect_market_offers") as market,
              patch.object(monitor, "telegram") as telegram):
            monitor.process_validation_callback({}, callback)
        market.assert_not_called()
        method, body = telegram.call_args.args
        self.assertEqual(method, "sendMessage")
        self.assertEqual(body["reply_to_message_id"], 10)
        self.assertIn("sincronizando", body["text"])
        self.assertNotIn("não está mais disponível", body["text"])

    def test_cutover_does_not_report_personal_offer_removed(self):
        state = {"offers": {"personal-id": {"enabled": True}}}
        monitor.initialize_detector_state(state)
        with (patch.object(monitor, "cli", return_value="true") as cli,
              patch.object(monitor, "collect_market_offers", return_value={}),
              patch.object(monitor, "collect_market_prices", return_value={"BRL": "100", "EUR": "20"}),
              patch.object(monitor, "save_state"),
              patch.object(monitor, "telegram") as telegram):
            monitor.check_once(state)
        cli.assert_called_once_with("getdaostatus")
        telegram.assert_not_called()
        self.assertTrue(state["healthy"])
        self.assertEqual(state["market_offer_count"], 0)


if __name__ == "__main__":
    unittest.main()
