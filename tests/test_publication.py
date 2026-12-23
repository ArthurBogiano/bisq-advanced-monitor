"""Offline checks for onboarding and the published examples."""
from html.parser import HTMLParser
from pathlib import Path
import re
import runpy
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from test_detector import monitor

ROOT = Path(__file__).resolve().parents[1]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        self.targets.extend(value for key, value in attrs if key in ("src", "href"))


class PublicationTests(unittest.TestCase):
    def test_readmes_match_the_same_fictional_pix_report(self):
        offer = dict(id="demo-brl", currency="BRL", direction="SELL", payment="Pix",
                     price="342000", amount_sats=2000000, min_amount_sats=2000000,
                     volume="6840", min_volume="6840", buyer_deposit_sats=500000,
                     tx_fee_rate_sat_vbyte=2, min_taker_fee_sats=23000, max_taker_fee_sats=23000)
        prices = {"BRL": "360000"}
        with patch.object(monitor, "TAKER_FEE_CURRENCY", "BTC"):
            report = monitor.opportunity_report(monitor.opportunity_for(offer, prices), prices)
        for name in ("README.md", "README.pt-BR.md"):
            text = (ROOT / name).read_text().replace("*", "").replace("`", "")
            for line in report.splitlines():
                if line:
                    self.assertIn(line, text)

    def test_local_links_and_assets(self):
        for doc in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
            content = doc.read_text()
            links = Links()
            links.feed(content)
            targets = links.targets + re.findall(r"\]\(([^)]+)\)", content)
            for target in targets:
                if not target.startswith(("https://", "#")):
                    self.assertTrue((doc.parent / target).is_file(), f"{doc.name}: {target}")
        ET.parse(ROOT / "docs/assets/bisq-top.svg")

    def test_group_lookup_filters_non_commands_and_personal_chats(self):
        groups = runpy.run_path(str(ROOT / "tools/chat-id.py"))["groups"]
        def message(kind, text):
            return {"message": {"chat": {"type": kind, "id": -42, "title": "demo"}, "text": text}}
        self.assertEqual(groups([message("private", "/start"), message("group", "hello")]), {})
        self.assertEqual(groups([message("supergroup", "/start@demo_bot")]), {-42: "demo"})
