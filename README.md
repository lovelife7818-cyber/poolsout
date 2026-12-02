# PoolScout — a Solana new-pool screening agent

PoolScout polls CoinGecko's onchain API for newly created Solana liquidity
pools, enriches each pool's base token with Token Info (mint/freeze
authority, holder concentration, honeypot flag), and screens every pool
against a transparent, configurable ruleset. The output is a short daily
brief — plus a static dashboard page — where **every verdict cites the data
behind it**. PoolScout is read-only: it never trades and never moves funds.

Built for the **Long Tail Hackathon** (Superteam Earn × CoinGecko),
AI Agents track. Work started 1 Dec 2026 (hackathon build window).

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your CoinGecko API key (optional for fixtures)
```

## Run

Offline, against the recorded API fixtures (no key needed):

```bash
python -m poolsout.cli --fixtures fixtures --now 2026-12-02T09:00:00Z \
    --out out/brief.md --dashboard out/dashboard.html
```

Live, against the CoinGecko API (uses `COINGECKO_API_KEY` from `.env`
automatically when present; keyless public access also works at low rate):

```bash
python -m poolsout.cli --live
```

The default feed is the minutes-old `new_pools` page — by construction
almost everything flags as too young/thin. The Analyst-only megafilter
feed reaches slightly older pools and produces full pass/fail verdicts:

```bash
python -m poolsout.cli --live --feed megafilter --min-reserve 10000
```

Every run is persisted to a local SQLite decision log
(`poolsout_history.sqlite3`); pools seen in earlier runs are annotated
with a "screened before" note in the brief and dashboard. Use
`--no-history` to opt out, `--json FILE` for a machine-readable dump.

In the author's agent runtime the key never touches this process at all:
`--vault` selects a Secure Vault transport (`poolsout/vault.py`) that
attaches a credential surrogate the runtime swaps for the real key on the
approved outbound request. It is optional and off by default.

## Demo

A ≤3-minute captioned demo (no narration) recorded from a real keyed run
— the scan, the brief, a flagged pool's reasons, a passed pool, and the
dashboard — is attached to this repo's **`demo` release**:
[poolsout-demo.mp4](https://github.com/lovelife7818-cyber/poolsout/releases/download/demo/poolsout-demo.mp4).

## Screenshots

From the keyed megafilter run of 2026-12-02 04:20 UTC (8 Solana pools:
6 passed, 2 flagged — full token-info verdicts). Rendered from the run's
actual outputs in `runs/`; the same data is in the dashboard HTML there.

![Daily brief — keyed run](screenshots/01-brief-keyed-megafilter-20261202-0420.png)

![Flagged pool detail](screenshots/02-flagged-pool-detail-keyed-megafilter-20261202-0420.png)

![Run overview](screenshots/03-run-overview-keyed-megafilter-20261202-0420.png)

## Tests

```bash
python -m unittest discover -s tests -t .
```

## The ruleset

A pool **FLAG**s once per rule it breaks; it **PASS**es only if no rule
fires and its token info could be verified. Thresholds live in
`poolsout/config.py` and can be overridden by environment variables.

| Rule | Default |
|---|---|
| Honeypot flag in Token Info | flag |
| Mint authority still live | flag |
| Freeze authority still live | flag |
| Liquidity (pool reserve) | ≥ $10,000 |
| Top-10 holder share of supply | ≤ 50% |
| Pool age | ≥ 2h |
| Transactions (24h) | ≥ 25 |
| Unique buyers (24h) | ≥ 10 |
| Token info unavailable | flag (unverifiable) |

## How CoinGecko API is used

PoolScout is built entirely on CoinGecko's onchain endpoints:

- `GET /onchain/networks/solana/new_pools` — the discovery feed of freshly
  created Solana pools (liquidity/reserve, FDV, 24h volume, transaction and
  unique-buyer counts, pool creation time, DEX, base/quote tokens).
- `GET /onchain/pools/megafilter` — the Analyst-plan cross-network filter,
  used as an alternate pre-filtered feed.
- `GET /onchain/networks/solana/tokens/{address}/info` — per-token
  enrichment: mint authority, freeze authority, honeypot flag, GeckoTerminal
  score, and holder distribution (top-10/25 share of supply).
- `GET /onchain/networks/solana/tokens/{address}/top_holders` — holder
  detail (wired in the client; used for deeper checks).

Data by CoinGecko API — attribution is printed in every brief and shown in
the dashboard footer.

## How Solana is used

PoolScout works on **Solana onchain data** end to end: the pools it screens
are Solana AMM pools (Raydium, Orca, Meteora, Pump.fun, …), identified by
their Solana pool and mint addresses, and the token-level checks (mint and
freeze authority, holder concentration) are Solana-native properties of the
SPL tokens in those pools. The agent itself is deliberately read-only — no
wallet, no signing, no fund movement — because its job is screening and
reporting, not trading.

## Layout

```
poolsout/    config.py (thresholds) · client.py (CoinGecko + fixtures)
             vault.py (Secure Vault transport) · models.py
             rules.py (screening engine) · brief.py (brief + dashboard)
             history.py (SQLite decision log) · cli.py
fixtures/    recorded API responses used for offline runs and tests
             (hand-shaped, live/ keyless recordings, keyed/ full-info)
runs/        briefs, dashboards and verdict dumps from real live runs
screenshots/ renders of real run outputs (see above)
tests/       fixture-based tests for parsing, rules, history, transports
```

## License

MIT — see [LICENSE](LICENSE).
