# PoolScout — Day 1 log (2 Dec 2026)

Scope for the day: project scaffold + CoinGecko data layer + screening engine
+ brief/dashboard generators, all verified working on recorded fixtures, plus
a keyless live smoke test. No GitHub repo created, nothing registered,
nothing submitted (per brief).

## What was built

```
project/
  poolsout/
    config.py   Settings: every screening threshold in one place
                (env-overridable, e.g. POOLSCOUT_MIN_LIQUIDITY_USD)
    models.py   Pool / TokenInfo / ScreenedPool / Reason dataclasses
    client.py   CoinGeckoClient (live REST) + FixtureClient (recorded JSON)
                behind one interface; .env key loading (COINGECKO_API_KEY,
                COINGECKO_API_PLAN pro/demo); defensive JSON:API parsing
    rules.py    screening engine — 9 explicit rules, each producing a named
                reason that cites the data behind the verdict
    brief.py    deterministic Markdown daily brief + static HTML dashboard
    cli.py      python -m poolsout.cli [--fixtures DIR | --live]
  fixtures/     new_pools.json (6 pools) + token_info/<address>.json ×6,
                shaped like real CoinGecko onchain payloads
  tests/        test_client_fixtures.py · test_rules.py · test_brief.py
  README.md     incl. "How CoinGecko API is used" / "How Solana is used"
  requirements.txt (requests==2.31.0 — the only dependency)
  .env.example  key placeholders only, no real key anywhere
```

Rules (defaults): honeypot flag · mint authority live · freeze authority
live · liquidity < $10,000 · top-10 holders > 50% of supply · pool age < 2h ·
24h transactions < 25 · 24h unique buyers < 10 · token info unavailable
(unverifiable ⇒ FLAG, never a silent pass). Pool-level rules are evaluated
even when token info is missing, so a keyless run still cites liquidity /
age / activity data.

## Verification runs

1. **Unit tests** — `python3 -m unittest discover -s tests -t .`
   → **21 tests, all OK** (parsing of every fixture field; exact verdict +
   reason sets per fixture pool; missing-info and honeypot behaviour;
   threshold configurability both directions; brief counts, data citations,
   determinism; dashboard contents).

2. **Fixture end-to-end** — `python -m poolsout.cli --fixtures fixtures
   --now 2026-12-02T09:00:00Z --out out/brief.md --dashboard out/dashboard.html`
   → brief below; dashboard written (out/dashboard.html).

3. **Live smoke test (keyless, public base URL)** —
   - `GET /onchain/networks/solana/new_pools` works with no key: 20 real
     pools parsed correctly (names, reserves, creation times, DEX ids).
   - **Endpoint surprise:** `GET /onchain/networks/solana/tokens/{address}/info`
     returns **401 without an API key** — token info is key-gated even on the
     public base URL. Consequence: keyless live runs can apply pool-level
     rules only; every pool is (correctly) FLAGged `token_info_unavailable`
     for the authority/holder checks. Full live verdicts need the Analyst key
     (or any demo key). The client already handles this gracefully and will
     use the key automatically once `.env` provides one.
   - Because of the 401, the exact live field names for `mint_authority`,
     `freeze_authority` and `holders.distribution_percentage` could not be
     re-confirmed today; parsing is defensive and Day 2's first keyed run
     will confirm them.

## Sample brief (fixture run, as of 2026-12-02T09:00:00Z)

```markdown
# PoolScout daily brief — 2026-12-02

Screened **6** new Solana pools: **1 passed**, **5 flagged**. Data by CoinGecko API.

## Passed screening

| Pool | Liquidity | Age | 24h txns | 24h volume |
|---|---|---|---|---|
| ORBIT / SOL | $86,400 | 27.0h | 631 | $58,200 |

## Flagged

- **NOVA / SOL** (F2wOu6qZaX4aSdV8hCjH7tPgN3fE9yZkI1xDuQsA5e) — liquidity $12,300, age 0.4h: Pool is only 0.4h old (minimum 2h of history before a pass). Only 3 transactions in the last 24h (3 buys / 0 sells; minimum 25). Only 3 unique buyers in the last 24h (minimum 10).
- **WHALE / SOL** (E1vNt5pYzW3zRcU7gBiH6sOfM2eD8xYjH9wCtPrZ4d) — liquidity $63,700, age 30.5h: Top 10 holders control 78.6% of supply (limit 50%).
- **FROST / SOL** (G3xPv7rAbY5bTeW9iDkH8uQhO4gF1zAmJ2yEvRtB6f) — liquidity $31,800, age 17.2h: Freeze authority is still live (Freeze…Z5uW) — holder wallets can be frozen by the issuer.
- **ZEPH / SOL** (C8tLr3nWyU1xPaS5eZgH4qMdK9cB6vWhF7uAsNpX2b) — liquidity $24,900, age 13.0h: Mint authority is still live (MintAu…sG4e) — the token supply can be inflated at any time.
- **DUST / SOL** (D9uMs4oXzV2yQbT6fAhH5rNeL1dC7wXiG8vBsOqY3c) — liquidity $1,240, age 45.0h: Liquidity is $1,240, below the $10,000 minimum.

---
Rules applied: liquidity ≥ $10,000 · pool age ≥ 2h · top-10 holders ≤ 50% · 24h txns ≥ 25 · 24h buyers ≥ 10 · mint & freeze authority must be revoked · no honeypot flag.
Data by CoinGecko API. Screening only — not financial advice. PoolScout never trades.
```

Fixture verdict summary: ORBIT **PASS**; ZEPH FLAG `mint_authority_live`;
DUST FLAG `low_liquidity`; WHALE FLAG `holder_concentration`;
NOVA FLAG `pool_too_young` + `low_activity` + `few_buyers`;
FROST FLAG `freeze_authority_live`.

## Left for Day 2

- First **keyed live run** when the Analyst key arrives: confirm token-info
  field names against real responses, record real fixtures from live data,
  screen a full day of real new pools.
- SQLite decision log (every verdict traceable to the stored raw data).
- Dashboard polish (sorting, token links, screenshots/GIFs for the README).
- Telegram delivery of the daily brief.
- Demo recording (≤3 min, captioned screen recording of a working run).
- GitHub repo creation + README final pass (screenshots, setup check from a
  clean checkout) — repo/submission steps are for later days, not Day 1.
