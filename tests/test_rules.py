"""Rules-engine tests: each fixture pool must produce exactly the verdict
and named reasons it was designed for, and thresholds must be configurable."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from poolsout.client import FixtureClient
from poolsout.config import Settings
from poolsout.models import TokenInfo
from poolsout.rules import screen_pool, screen_pools

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def _screened():
    client = FixtureClient(FIXTURES)
    pools = client.get_new_pools("solana")
    infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
             for p in pools}
    screened = screen_pools(pools, infos, now=NOW)
    return {s.pool.name: s for s in screened}


class TestFixtureVerdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.by_name = _screened()

    def rule_ids(self, name):
        return {r.rule_id for r in self.by_name[name].reasons}

    def test_clean_pool_passes(self):
        orbit = self.by_name["ORBIT / SOL"]
        self.assertEqual(orbit.verdict, "PASS")
        self.assertEqual(orbit.reasons, [])

    def test_mint_authority_flagged(self):
        self.assertEqual(self.by_name["ZEPH / SOL"].verdict, "FLAG")
        self.assertEqual(self.rule_ids("ZEPH / SOL"), {"mint_authority_live"})

    def test_low_liquidity_flagged_and_cites_amount(self):
        self.assertEqual(self.rule_ids("DUST / SOL"), {"low_liquidity"})
        message = self.by_name["DUST / SOL"].reasons[0].message
        self.assertIn("$1,240", message)
        self.assertIn("$10,000", message)

    def test_holder_concentration_flagged_and_cites_pct(self):
        self.assertEqual(self.rule_ids("WHALE / SOL"), {"holder_concentration"})
        self.assertIn("78.6%", self.by_name["WHALE / SOL"].reasons[0].message)

    def test_young_inactive_pool_flagged_three_ways(self):
        self.assertEqual(
            self.rule_ids("NOVA / SOL"),
            {"pool_too_young", "low_activity", "few_buyers"},
        )

    def test_freeze_authority_flagged(self):
        self.assertEqual(self.rule_ids("FROST / SOL"), {"freeze_authority_live"})

    def test_counts(self):
        verdicts = [s.verdict for s in self.by_name.values()]
        self.assertEqual(verdicts.count("PASS"), 1)
        self.assertEqual(verdicts.count("FLAG"), 5)


class TestRuleBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        client = FixtureClient(FIXTURES)
        cls.pools = {p.name: p for p in client.get_new_pools("solana")}
        cls.orbit_info = client.get_token_info(
            "solana", cls.pools["ORBIT / SOL"].base_token_address)

    def test_missing_token_info_is_flagged_not_passed(self):
        screened = screen_pool(self.pools["ORBIT / SOL"], None, now=NOW)
        self.assertEqual(screened.verdict, "FLAG")
        self.assertEqual({r.rule_id for r in screened.reasons},
                         {"token_info_unavailable"})

    def test_honeypot_flagged(self):
        info = TokenInfo(address="x", name="Orbit", symbol="ORBIT",
                         is_honeypot=True, top10_pct=10.0)
        screened = screen_pool(self.pools["ORBIT / SOL"], info, now=NOW)
        self.assertIn("honeypot_flagged", {r.rule_id for r in screened.reasons})

    def test_thresholds_are_configurable(self):
        strict = Settings(min_liquidity_usd=100_000.0)
        screened = screen_pool(self.pools["ORBIT / SOL"], self.orbit_info,
                               settings=strict, now=NOW)
        self.assertEqual(screened.verdict, "FLAG")
        self.assertIn("low_liquidity", {r.rule_id for r in screened.reasons})

        lenient = Settings(max_top10_holder_pct=90.0)
        whale_pool = self.pools["WHALE / SOL"]
        client = FixtureClient(FIXTURES)
        whale_info = client.get_token_info("solana", whale_pool.base_token_address)
        screened = screen_pool(whale_pool, whale_info, settings=lenient, now=NOW)
        self.assertEqual(screened.verdict, "PASS")


if __name__ == "__main__":
    unittest.main()
