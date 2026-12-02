"""Decision-log tests: persistence round-trip, 'screened before' lookups,
and the brief note that appears on a pool's second appearance."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from poolsout.brief import render_brief
from poolsout.cli import run
from poolsout.client import FixtureClient
from poolsout.history import (history_note, previous_screenings, record_run)
from poolsout.rules import screen_pools

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
T1 = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
T2 = T1 + timedelta(hours=3)


def _screened(now):
    client = FixtureClient(FIXTURES)
    pools = client.get_new_pools("solana")
    infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
             for p in pools}
    return screen_pools(pools, infos, now=now)


class TestDecisionLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "history.sqlite3"

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_lookup_round_trip(self):
        screened = _screened(T1)
        written = record_run(self.db, screened, run_at=T1)
        self.assertEqual(written, len(screened))

        priors = previous_screenings(
            self.db, [s.pool.address for s in screened], before=T2)
        self.assertEqual(len(priors), len(screened))
        orbit = next(s for s in screened if s.pool.name == "ORBIT / SOL")
        prior = priors[orbit.pool.address]
        self.assertEqual(prior.times_seen, 1)
        self.assertEqual(prior.first_seen, T1)
        self.assertEqual(prior.last_verdict, "PASS")
        self.assertEqual(prior.last_reason_count, 0)

    def test_lookup_before_first_run_is_empty(self):
        record_run(self.db, _screened(T1), run_at=T1)
        priors = previous_screenings(
            self.db, [s.pool.address for s in _screened(T1)], before=T1)
        self.assertEqual(priors, {})

    def test_missing_database_is_empty_not_an_error(self):
        priors = previous_screenings(self.db, ["SomePoolAddress"], before=T2)
        self.assertEqual(priors, {})

    def test_second_run_accumulates(self):
        record_run(self.db, _screened(T1), run_at=T1)
        record_run(self.db, _screened(T2), run_at=T2)
        priors = previous_screenings(
            self.db, [s.pool.address for s in _screened(T1)],
            before=T2 + timedelta(hours=1))
        zeph = next(s for s in _screened(T1) if s.pool.name == "ZEPH / SOL")
        prior = priors[zeph.pool.address]
        self.assertEqual(prior.times_seen, 2)
        self.assertEqual(prior.first_seen, T1)
        self.assertEqual(prior.last_seen, T2)
        self.assertEqual(prior.last_verdict, "FLAG")
        self.assertGreaterEqual(prior.last_reason_count, 1)


class TestBriefHistoryNote(unittest.TestCase):
    def test_note_appears_for_repeat_pools_only(self):
        screened = _screened(T1)
        from poolsout.history import PriorScreening
        zeph = next(s for s in screened if s.pool.name == "ZEPH / SOL")
        orbit = next(s for s in screened if s.pool.name == "ORBIT / SOL")
        history = {
            zeph.pool.address: PriorScreening(
                times_seen=1, first_seen=T1, last_seen=T1,
                last_verdict="FLAG", last_reason_count=1),
            orbit.pool.address: PriorScreening(
                times_seen=2, first_seen=T1, last_seen=T2,
                last_verdict="PASS", last_reason_count=0),
        }
        brief = render_brief(screened, T2, history=history)
        self.assertIn("Screened before", brief)
        self.assertIn("latest prior verdict FLAG", brief)
        self.assertIn("seen before (last verdict PASS", brief)
        # Pools without history carry no note.
        dust_line = next(l for l in brief.splitlines() if "DUST / SOL" in l)
        self.assertNotIn("Screened before", dust_line)
        self.assertNotIn("seen before", dust_line)

    def test_no_history_no_note(self):
        brief = render_brief(_screened(T1), T1)
        self.assertNotIn("Screened before", brief)
        self.assertNotIn("seen before", brief)

    def test_history_note_wording(self):
        from poolsout.history import PriorScreening
        note = history_note(PriorScreening(
            times_seen=3, first_seen=T1, last_seen=T2,
            last_verdict="FLAG", last_reason_count=2))
        self.assertIn("×3", note)
        self.assertIn("FLAG (2 reasons)", note)


class TestCliHistoryIntegration(unittest.TestCase):
    def test_second_cli_run_notes_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "h.sqlite3"
            brief1, _ = run(fixtures_dir=FIXTURES, now=T1, history_db=db)
            self.assertNotIn("Screened before", brief1)
            brief2, dash2 = run(fixtures_dir=FIXTURES, now=T2, history_db=db)
            self.assertIn("Screened before", brief2)
            self.assertIn("seen before", dash2)

    def test_no_history_flag_disables_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "h.sqlite3"
            run(fixtures_dir=FIXTURES, now=T1, history_db=db, use_history=False)
            self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
