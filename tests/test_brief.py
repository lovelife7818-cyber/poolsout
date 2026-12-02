"""Brief + dashboard generator tests: deterministic output, correct counts,
every flagged pool shown with its reasons, CoinGecko attribution present."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from poolsout.brief import render_brief, render_dashboard
from poolsout.client import FixtureClient
from poolsout.rules import screen_pools

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def _screened():
    client = FixtureClient(FIXTURES)
    pools = client.get_new_pools("solana")
    infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
             for p in pools}
    return screen_pools(pools, infos, now=NOW)


class TestBrief(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screened = _screened()
        cls.brief = render_brief(cls.screened, NOW)

    def test_counts_and_attribution(self):
        self.assertIn("Screened **6**", self.brief)
        self.assertIn("**1 passed**", self.brief)
        self.assertIn("**5 flagged**", self.brief)
        self.assertIn("Data by CoinGecko API", self.brief)

    def test_pass_and_flag_sections(self):
        self.assertIn("ORBIT / SOL", self.brief)
        for name in ("ZEPH / SOL", "DUST / SOL", "WHALE / SOL",
                     "NOVA / SOL", "FROST / SOL"):
            self.assertIn(name, self.brief)

    def test_reasons_cite_data(self):
        self.assertIn("Mint authority is still live", self.brief)
        self.assertIn("$1,240", self.brief)
        self.assertIn("78.6%", self.brief)

    def test_deterministic(self):
        self.assertEqual(self.brief, render_brief(self.screened, NOW))

    def test_rules_footer_lists_thresholds(self):
        self.assertIn("liquidity ≥ $10,000", self.brief)
        self.assertIn("top-10 holders ≤ 50%", self.brief)


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = render_dashboard(_screened(), NOW)

    def test_dashboard_contents(self):
        self.assertIn("PoolScout", self.page)
        self.assertIn("ORBIT / SOL", self.page)
        self.assertIn(">PASS<", self.page)
        self.assertIn(">FLAG<", self.page)
        self.assertIn("Mint authority is still live", self.page)
        self.assertIn("Data by CoinGecko API", self.page)


if __name__ == "__main__":
    unittest.main()
