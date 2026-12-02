"""Regression tests over REAL recorded live payloads (fixtures/live).

The payloads were recorded keyless from the live CoinGecko new_pools feed
on 2 Dec 2026 (see fixtures/live/meta.json). Screening them at the recorded
fetch time must reproduce the recorded verdicts exactly — this pins the
parser + rules against real API shapes, not just hand-shaped fixtures.
Token info is key-gated, so every recorded pool is expected to carry the
token_info_unavailable flag.
"""

import json
import unittest
from datetime import datetime
from pathlib import Path

from poolsout.client import FixtureClient
from poolsout.rules import screen_pools

LIVE = Path(__file__).resolve().parent.parent / "fixtures" / "live"


class TestLiveFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        meta = json.loads((LIVE / "meta.json").read_text(encoding="utf-8"))
        cls.fetched_at = datetime.fromisoformat(meta["fetched_at"])
        cls.expected = json.loads(
            (LIVE / "expected_results.json").read_text(encoding="utf-8"))
        client = FixtureClient(LIVE)
        pools = client.get_new_pools("solana")
        infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
                 for p in pools}
        cls.screened = screen_pools(pools, infos, now=cls.fetched_at)

    def test_three_real_pools_recorded(self):
        self.assertEqual(len(self.screened), 3)
        self.assertEqual(len(self.expected), 3)

    def test_verdicts_match_recording(self):
        for s in self.screened:
            exp = self.expected[s.pool.address]
            self.assertEqual(s.pool.name, exp["name"])
            self.assertEqual(s.verdict, exp["verdict"])
            self.assertEqual(sorted(r.rule_id for r in s.reasons),
                             exp["reason_ids"])

    def test_keyless_means_token_info_unavailable(self):
        for s in self.screened:
            self.assertIsNone(s.token_info)
            self.assertIn("token_info_unavailable",
                          [r.rule_id for r in s.reasons])


if __name__ == "__main__":
    unittest.main()
