"""Token-info parsing across API shapes.

The live Pro API (confirmed Day 3 against real Analyst-key responses)
answers mint/freeze authority as "yes"/"no" strings and the honeypot flag
as "yes"/"no"/"unknown"; the recorded Day-1 fixtures carry an authority
address or null and a boolean honeypot. Both shapes must normalise to the
same TokenInfo semantics, or every live token would be misflagged.
"""

import unittest

from poolsout.client import parse_token_info
from poolsout.rules import screen_pool
from poolsout.models import Pool
from datetime import datetime, timezone


def _payload(**attrs):
    base = {"address": "TokAddr", "name": "Tok", "symbol": "TOK"}
    base.update(attrs)
    return {"data": {"attributes": base}}


class TestLiveShape(unittest.TestCase):
    def test_authorities_no_means_renounced(self):
        info = parse_token_info(_payload(mint_authority="no", freeze_authority="no"))
        self.assertIsNone(info.mint_authority)
        self.assertIsNone(info.freeze_authority)

    def test_authorities_yes_means_live(self):
        info = parse_token_info(_payload(mint_authority="yes", freeze_authority="yes"))
        self.assertEqual(info.mint_authority, "yes")
        self.assertEqual(info.freeze_authority, "yes")

    def test_honeypot_unknown_is_not_a_flag(self):
        self.assertIsNone(parse_token_info(_payload(is_honeypot="unknown")).is_honeypot)
        self.assertTrue(parse_token_info(_payload(is_honeypot="yes")).is_honeypot)
        self.assertFalse(parse_token_info(_payload(is_honeypot="no")).is_honeypot)

    def test_holder_distribution_without_top25(self):
        info = parse_token_info(_payload(holders={
            "count": 1234,
            "distribution_percentage": {"top_10": "60.401", "11_20": "4.4",
                                        "21_40": "3.7", "rest": "31.5"},
        }))
        self.assertEqual(info.top10_pct, 60.401)
        self.assertIsNone(info.top25_pct)
        self.assertEqual(info.holder_count, 1234)


class TestLegacyShape(unittest.TestCase):
    def test_address_authority_kept(self):
        addr = "MintAuthZ3ph9kQ2wR8tYpN5xKdF7hJcB6aZ1uWsG4e"
        info = parse_token_info(_payload(mint_authority=addr, is_honeypot=False))
        self.assertEqual(info.mint_authority, addr)
        self.assertFalse(info.is_honeypot)


class TestLiveShapeScreening(unittest.TestCase):
    def _pool(self):
        return Pool(address="Pool1", name="TOK / SOL", dex_id="raydium",
                    base_token_address="TokAddr", base_token_symbol="TOK",
                    quote_token_address="So111",
                    pool_created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
                    reserve_in_usd=50_000.0, fdv_usd=None, volume_usd_h24=5_000.0,
                    txns_h24_buys=60, txns_h24_sells=40, buyers_h24=30,
                    sellers_h24=25)

    def test_clean_live_token_passes(self):
        info = parse_token_info(_payload(
            mint_authority="no", freeze_authority="no", is_honeypot="unknown",
            holders={"count": 900, "distribution_percentage": {"top_10": "31.0"}}))
        screened = screen_pool(self._pool(), info,
                               now=datetime(2026, 12, 2, tzinfo=timezone.utc))
        self.assertEqual(screened.verdict, "PASS")

    def test_live_mint_authority_flagged_without_fake_address(self):
        info = parse_token_info(_payload(mint_authority="yes"))
        screened = screen_pool(self._pool(), info,
                               now=datetime(2026, 12, 2, tzinfo=timezone.utc))
        ids = [r.rule_id for r in screened.reasons]
        self.assertIn("mint_authority_live", ids)
        msg = [r.message for r in screened.reasons
               if r.rule_id == "mint_authority_live"][0]
        self.assertNotIn("(yes)", msg)


if __name__ == "__main__":
    unittest.main()
