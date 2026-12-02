"""Regression tests over KEYED recorded live payloads (fixtures/keyed).

Recorded on Day 3 from the CoinGecko Pro API with the Analyst key (via
the Secure Vault transport — see fixtures/keyed/meta.json). Unlike the
keyless Day-2 fixtures, these carry full token-info payloads, so the
authority/holder rules are exercised against real API shapes — including
the live "yes"/"no" authority strings and a distribution block with no
top_25 key. The set contains a genuine PASS and a genuine token-level
FLAG (holder concentration).
"""

import json
import unittest
from datetime import datetime
from pathlib import Path

from poolsout.client import FixtureClient
from poolsout.rules import screen_pools

KEYED = Path(__file__).resolve().parent.parent / "fixtures" / "keyed"


class TestKeyedFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        meta = json.loads((KEYED / "meta.json").read_text(encoding="utf-8"))
        cls.fetched_at = datetime.fromisoformat(meta["fetched_at"])
        cls.expected = json.loads(
            (KEYED / "expected_results.json").read_text(encoding="utf-8"))
        client = FixtureClient(KEYED)
        pools = client.get_new_pools("solana")
        infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
                 for p in pools}
        cls.screened = screen_pools(pools, infos, now=cls.fetched_at)

    def test_pools_recorded(self):
        self.assertEqual(len(self.screened), len(self.expected))
        self.assertGreaterEqual(len(self.screened), 2)

    def test_verdicts_match_recording(self):
        for s in self.screened:
            exp = self.expected[s.pool.address]
            self.assertEqual(s.pool.name, exp["name"])
            self.assertEqual(s.verdict, exp["verdict"])
            self.assertEqual(sorted(r.rule_id for r in s.reasons),
                             exp["reason_ids"])

    def test_keyed_means_token_info_present(self):
        for s in self.screened:
            self.assertIsNotNone(s.token_info)
            self.assertNotIn("token_info_unavailable",
                             [r.rule_id for r in s.reasons])

    def test_a_genuine_pass_is_pinned(self):
        passes = [s for s in self.screened if s.verdict == "PASS"]
        self.assertTrue(passes, "keyed fixtures must pin at least one PASS")
        for s in passes:
            self.assertIsNone(s.token_info.mint_authority)
            self.assertIsNone(s.token_info.freeze_authority)
            self.assertIsNotNone(s.token_info.top10_pct)


if __name__ == "__main__":
    unittest.main()
