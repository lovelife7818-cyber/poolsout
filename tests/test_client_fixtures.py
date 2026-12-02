"""Fixture-client parsing tests: the recorded payloads must parse into the
exact field values the rules engine relies on."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from poolsout.client import FixtureClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


class TestFixtureClient(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = FixtureClient(FIXTURES)
        cls.pools = cls.client.get_new_pools("solana")
        cls.by_name = {p.name: p for p in cls.pools}

    def test_loads_all_pools(self):
        self.assertEqual(len(self.pools), 6)
        self.assertEqual(
            set(self.by_name),
            {"ORBIT / SOL", "ZEPH / SOL", "DUST / SOL",
             "WHALE / SOL", "NOVA / SOL", "FROST / SOL"},
        )

    def test_pool_fields_parsed(self):
        orbit = self.by_name["ORBIT / SOL"]
        self.assertEqual(orbit.reserve_in_usd, 86400.0)       # string -> float
        self.assertEqual(orbit.fdv_usd, 412300.0)
        self.assertEqual(orbit.volume_usd_h24, 58200.0)
        self.assertEqual(orbit.txns_h24_total, 342 + 289)
        self.assertEqual(orbit.buyers_h24, 187)
        self.assertEqual(orbit.dex_id, "raydium")
        self.assertEqual(orbit.base_token_symbol, "ORBIT")    # via `included`
        self.assertTrue(orbit.base_token_address.startswith("9dTQ"))
        self.assertEqual(orbit.pool_created_at,
                         datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc))
        self.assertAlmostEqual(orbit.age_hours(NOW), 27.0, places=1)

    def test_token_info_parsed(self):
        orbit = self.client.get_token_info("solana", self.by_name["ORBIT / SOL"].base_token_address)
        self.assertIsNone(orbit.mint_authority)
        self.assertIsNone(orbit.freeze_authority)
        self.assertFalse(orbit.is_honeypot)
        self.assertEqual(orbit.top10_pct, 31.4)
        self.assertEqual(orbit.holder_count, 2431)

        zeph = self.client.get_token_info("solana", self.by_name["ZEPH / SOL"].base_token_address)
        self.assertTrue(zeph.mint_authority.startswith("MintAuth"))

        frost = self.client.get_token_info("solana", self.by_name["FROST / SOL"].base_token_address)
        self.assertTrue(frost.freeze_authority.startswith("FreezeAuth"))

        whale = self.client.get_token_info("solana", self.by_name["WHALE / SOL"].base_token_address)
        self.assertEqual(whale.top10_pct, 78.6)

    def test_missing_token_info_returns_none(self):
        self.assertIsNone(self.client.get_token_info("solana", "NoSuchToken111"))

    def test_megafilter_fixture_filters_by_reserve(self):
        rich = self.client.get_megafilter_pools("solana", min_reserve_in_usd=50_000)
        self.assertEqual({p.name for p in rich}, {"ORBIT / SOL", "WHALE / SOL"})


if __name__ == "__main__":
    unittest.main()
