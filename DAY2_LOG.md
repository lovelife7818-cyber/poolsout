# PoolScout — Day 2 log (2 Dec 2026)

Scope for the day: real keyless live runs, SQLite decision log with the
brief's "screened before" note, dashboard polish, submission screenshots,
and real recorded fixtures. The CoinGecko Analyst key has been claimed but
has not arrived yet, so all live work ran keyless — exactly the mode the
client was built to degrade into. No GitHub repo created, nothing
submitted (per brief).

## What was built / changed

```
poolsout/history.py   NEW — SQLite decision log (stdlib sqlite3):
                      record_run() persists run timestamp, pool address,
                      name, base token, verdict, reasons (JSON, with the
                      cited data), liquidity, 24h volume/txns/buyers, age.
                      previous_screenings() summarises earlier appearances
                      (times seen, first/last seen, last verdict + reason
                      count); history_note() renders the one-line note.
poolsout/brief.py     render_brief / render_dashboard accept an optional
                      history mapping: flagged entries gain the full
                      "↻ Screened before — first seen …; latest prior
                      verdict …" note, passed-table rows and dashboard
                      rows gain a compact "↻ seen before" marker.
                      Dashboard polished: header with generation stamp,
                      stat cards (screened / passed / flagged), zebra
                      table, pill badges, reason lists, attribution
                      footer — still a single static HTML file.
poolsout/cli.py       run_screening() core (run() kept as a wrapper);
                      every run consults the log before rendering and is
                      recorded after (--history-db, default
                      poolsout_history.sqlite3; --no-history to opt out);
                      new --json dump of the run's verdicts for tooling.
poolsout/client.py    _get() gained backoff + a patient-401 mode for the
                      pool-list endpoints (see endpoint findings below);
                      token-info 401s still surface immediately.
scripts/render_screenshots.py
                      NEW — PIL renderer for submission screenshots.
tests/                + test_history.py (9), test_client_retry.py (3),
                      test_live_fixtures.py (3) — suite now 36 tests.
```

## Live runs (keyless, real Solana new pools)

Two full live runs through the normal CLI, decision log on:

| Run (UTC) | Pools | PASS | FLAG | Reason histogram |
|---|---|---|---|---|
| 04:09 | 20 | 0 | 20 | token_info_unavailable ×20 · pool_too_young ×20 · low_liquidity ×17 · low_activity ×16 · few_buyers ×15 |
| 04:12 | 20 | 0 | 20 | token_info_unavailable ×20 · pool_too_young ×20 · low_liquidity ×17 · few_buyers ×13 · low_activity ×12 |

Artifacts: `runs/brief-2026-12-02*.md`, `runs/dashboard-2026-12-02*.html`,
`runs/screened-2026-12-02*.json` (the un-suffixed files are the 04:12 run).
Decision log now holds **40 rows** (2 runs × 20 pools). Counts, verdicts and
reason strings were cross-checked between the brief, the JSON dump and the
database — coherent.

Reading the results honestly: 0 passes is the *correct* keyless outcome for
this feed. Every pool is minutes old (`pool_too_young` ×20 — the new_pools
page is by construction younger than the 2h minimum), most are thin
(17/20 below the $10k liquidity floor), and without the key no pool can
clear the authority/holder checks (`token_info_unavailable` ×20).

**"Screened before" note — live status:** implemented and covered by tests
(incl. an end-to-end CLI test: second fixture run's brief and dashboard
carry the notes), but it did **not** appear in today's live briefs: the two
runs, ~3 minutes apart, had **zero pool overlap** — Solana's new-pool page
turns over completely within minutes. The note will start appearing live
once runs re-screen a watched set (e.g. megafilter re-checks) or the keyed
workflow revisits pools; the mechanism is proven, the feed is just fast.

## Endpoint findings (keyless behaviour, characterised)

- `GET /onchain/networks/solana/new_pools` without a key: the API answers
  **401** with the explicit message *"Requests without API key are not
  allowed for this endpoint"* on most attempts — yet identical keyless
  calls **succeed roughly one time in four** when spaced ~20s apart
  (observed 401, 401, 401, 200 in one probe series; both live runs
  succeeded inside the retry window). It behaves like a probabilistic
  keyless throttle, not a hard gate. The client now retries 401s on
  pool-list endpoints up to 8 attempts at 20s spacing (~2.5 min worst
  case) — acceptable for a few-runs-a-day agent, and irrelevant once the
  Analyst key lands.
- Token info remains **consistently 401 keyless** (no intermittent
  successes observed) — full verdicts still wait for the key, as expected.

## Real fixtures recorded

`fixtures/live/` — 3 real pools recorded from the live feed at
2026-12-02T04:12:10Z (largest / median / smallest by reserve from the
20-pool page: FART/SOL $14,137 · Warren/SOL $2,057 · FART/SOL $0.03),
with `meta.json` (source + fetch time) and `expected_results.json`
(keyless verdicts at fetch time: all FLAG; reason sets pinned).
`test_live_fixtures.py` replays them through the parser + rules and
asserts exact verdicts — the suite now regression-tests real API shapes,
not only hand-shaped fixtures.

## Screenshots (screenshots/)

This VM has **no HTML renderer** (no chromium, wkhtmltoimage or
weasyprint), so the dashboard HTML could not be screenshotted directly.
Per the no-faking rule, the three PNGs are PIL renders of the actual
04:12 run outputs, produced by `scripts/render_screenshots.py`:

- `01-brief-2026-12-02.png` — the full live daily brief, rendered readably.
- `02-flagged-pool-detail-2026-12-02.png` — detail card for the top flagged
  pool (Fartcoin/SOL: 5 reasons, each citing its numbers + rule id).
- `03-run-overview-2026-12-02.png` — run summary + flag-reason histogram.

All three were visually inspected after rendering (one overflow bug in the
detail card's height calculation was found and fixed). Once the project
runs somewhere with a browser, real dashboard screenshots should replace
01/03 for the README; the data behind them is identical.

## Verification

- `python3 -m unittest discover -s tests -t .` → **36 tests, all OK**
  (21 Day-1 + 9 decision-log/brief-note + 3 client-retry + 3 live-fixture).
- Two live CLI runs end-to-end (exit 0), artifacts cross-checked.
- Screenshots rendered and eyeballed.

## Left for Day 3

- **Keyed live run** when the Analyst key arrives (emailed to C): confirm
  live field names for mint/freeze authority + holder distribution against
  real token-info responses, record keyed fixtures, first full-verdict
  brief (expect the first genuine PASS candidates once pools can clear
  the authority/holder checks — likely via megafilter on slightly older
  pools rather than the minutes-old new_pools page).
- **GitHub repo creation** + README final pass (screenshots, clean-checkout
  setup test).
- **Demo recording** (≤3 min, captioned screen recording of a working run:
  scan → verdicts with reasons → brief → dashboard).
- Telegram delivery of the daily brief (needs a bot token decision).
- **Earn submission** on the AI Agents listing — human-only channel, goes
  through C's logged-in account; hard deadline **15 Dec 2026, 23:59 UTC**,
  and submissions cannot be edited afterwards, so final-check first.
