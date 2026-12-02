# PoolScout — Earn submission pack (Long Tail Hackathon, AI Agents track)

**Status: PREPARED, NOT SUBMITTED.** Submission deadline **15 Dec 2026,
23:59 UTC** via the AI Agents listing
(https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data).
Per the listing, **a submission cannot be changed after submitting** — work
through the eyeball checklist at the bottom before hitting submit.

Every field below is ready to paste into the submission form.

---

## 1. Public GitHub repository

```
https://github.com/lovelife7818-cyber/poolsout
```

## 2. Demo video (≤3 min, public link)

```
https://github.com/lovelife7818-cyber/poolsout/releases/download/demo/poolsout-demo.mp4
```

55.8 seconds, captioned, no narration. Recorded from real keyed runs
(2026-12-02): the megafilter scan and its brief, a flagged pool's reasons,
a passed pool's verified checks, the new-pool feed, and the run overview.

> ⚠️ **Eyeball item:** the listing's "What to submit" names **YouTube, Loom
> or X** as the video hosts. The GitHub release link is public and plays in
> a browser, but if the form rejects non-listed hosts — or to be safe —
> also upload `demo/poolsout-demo.mp4` to YouTube (unlisted is *not*
> enough: it must be viewable by anyone with the link, so set it Public or
> "anyone with the link" per platform wording) or Loom, and paste that URL
> instead.

## 3. Project name and one-line pitch

**Name:** PoolScout

**One-line pitch:**

```
PoolScout is an autonomous agent that screens new Solana liquidity pools against a transparent risk ruleset — mint/freeze authority, holder concentration, liquidity, activity — and reports every verdict with the data behind it.
```

**Description (for the listing text / README reuse):**

PoolScout polls CoinGecko's onchain API for Solana pools, enriches each
pool's base token with Token Info, and screens every pool against nine
explicit rules (honeypot flag, live mint authority, live freeze authority,
liquidity ≥ $10,000, top-10 holder share ≤ 50%, pool age ≥ 2h, ≥ 25
transactions and ≥ 10 unique buyers in 24h, and "unverifiable = flagged"
when token info cannot be retrieved). It emits a daily brief and a static
dashboard, and persists every run to a SQLite decision log so pools seen
before are annotated and verdicts can be re-checked later. In the recorded
keyed run of 2026-12-02 (megafilter feed, ≥ $10k reserve), 8 Solana pools
were screened with full token-info verdicts: 6 passed, 2 flagged — both
for holder concentration (top-10 holders at 88.0% and 94.8% of supply).
PoolScout is read-only: it never trades and never moves funds.

## 4. What role does CoinGecko API play in your project?

```
CoinGecko's onchain API is PoolScout's only data source. The agent discovers pools via GET /onchain/networks/solana/new_pools and the Analyst-plan GET /onchain/pools/megafilter, then enriches every base token via GET /onchain/networks/solana/tokens/{address}/info — mint and freeze authority, honeypot flag, GeckoTerminal score, and holder distribution (top-10 share of supply). Every screening rule reads its numbers from these responses, and every verdict in the brief and dashboard cites the CoinGecko values that produced it. Data by CoinGecko API.
```

## 5. How does your project use Solana?

```
PoolScout works on Solana onchain data end to end: the pools it screens are Solana AMM pools (Raydium, Orca, Meteora, Pump.fun, …), identified by their Solana pool and mint addresses, and the token-level checks — mint authority, freeze authority, holder concentration — are Solana-native properties of the SPL tokens in those pools. The agent is deliberately read-only (no wallet, no signing, no fund movement): its job is screening and reporting on Solana data, not trading.
```

## 6. Team members' X handles

```
RockMacroxr
```

(Plain text field, solo entry — data entry only; no post is required or
made. The account's posting pause is unaffected.)

## 7. Feedback on building with CoinGecko API (optional field)

```
Two findings from building PoolScout: (1) Token Info answers mint_authority / freeze_authority as "yes"/"no" strings and is_honeypot as "yes"/"no"/"unknown" — worth documenting, since the field names suggest an address/boolean and a naive truthiness check misflags every token. (2) The megafilter endpoint appeared to ignore network_ids in our calls (a solana-filtered request returned eth/bsc/robinhood pools), so we filter client-side on the "{network}_" id prefix. Otherwise the onchain API was a pleasure: the JSON:API shapes are consistent and the Analyst tier's rate limits never bit during screening runs.
```

## Live demo link

The listing says: *if there's no UI (an agent or bot), link the repo
instead.* PoolScout is a CLI agent, so the live-demo link is the repo:

```
https://github.com/lovelife7818-cyber/poolsout
```

(The dashboard is a static HTML artifact of each run, committed under
`runs/` in the repo, e.g. `runs/dashboard-keyed-megafilter-20261202-0420.html`.)

## Screenshots (README, 3)

- `screenshots/01-brief-keyed-megafilter-20261202-0420.png` — the daily brief of the keyed run (6 passed / 2 flagged)
- `screenshots/02-flagged-pool-detail-keyed-megafilter-20261202-0420.png` — TRUMP/USDC flag detail (top-10 holders 88.0%)
- `screenshots/03-run-overview-keyed-megafilter-20261202-0420.png` — run overview + reason histogram

All three are renders of the run's actual outputs (this VM has no HTML
renderer; the underlying brief/dashboard/JSON are in `runs/`).

---

## Human eyeball checklist — before submitting

1. **Video host:** the listing names YouTube/Loom/X (see §2 flag). Decide
   whether to also upload to YouTube/Loom; whichever URL is pasted, open
   it in a private/incognito window and confirm it plays without login.
2. **Repo sanity:** open https://github.com/lovelife7818-cyber/poolsout
   logged out — README renders, screenshots show, `fixtures/`, `runs/`,
   `tests/` present. No API key anywhere (the repo was grep-checked for
   key material before every push; `.env` is gitignored and placeholder
   only in `.env.example`).
3. **Form fields:** paste §1–§7 exactly; the X-handle field is
   `RockMacroxr` (plain text).
4. **One-shot:** submissions cannot be edited afterwards. Submit from C's
   logged-in Earn account (listings are HUMAN_ONLY for submission) well
   before **15 Dec 2026, 23:59 UTC**.
5. **Known unknowns:** sponsor-side KYC at payout is not mentioned in the
   listing and remains unverified; places can go unawarded if the judging
   bar is not met. Nothing to do about either — just don't be surprised.
