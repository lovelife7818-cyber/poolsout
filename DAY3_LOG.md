# PoolScout — Day 3 log (2 Dec 2026)

Scope for the day: wire the CoinGecko Analyst key (Secure Vault connector
`custom.coingecko`, verified live) into PoolScout as a surrogate
transport, run the first keyed live screenings, record keyed fixtures,
create the public GitHub repo, produce the ≤3-minute demo video, and
prepare — but do **not** file — the Earn submission
(`SUBMISSION_PACK.md`). Deadline remains 15 Dec 2026, 23:59 UTC.

## 1. Vault transport (`poolsout/vault.py`)

- New `VaultTransport`: builds `urllib` requests against
  `https://pro-api.coingecko.com/api/v3`, attaches the credential via
  Muse's `add_surrogate_to_request(request, "custom.coingecko",
  allowed_hosts=["pro-api.coingecko.com", "api.coingecko.com"])`
  (header `x-cg-pro-api-key`, `hsurr:*` surrogate — the runtime swaps in
  the real key on the approved outbound request; **the key never enters
  this process and is never readable**). Redirects refused; JSON read via
  `read_json_response`. Same retry contract as the requests client
  (patient 401 retries only for pool-list endpoints, backoff on 429/5xx,
  HTTP errors raised as `requests.HTTPError`).
- `client.py` refactored: the four endpoint methods now live on a shared
  `_OnchainEndpoints` base; `CoinGeckoClient` (env/.env key) and
  `VaultCoinGeckoClient` (vault) differ only in transport.
  `make_client(transport="vault")` / `POOLSCOUT_TRANSPORT=vault` /
  CLI `--vault` select it. Fixtures path and the .env/demo fallback are
  untouched; `.env` remains placeholder-only.
- CLI also gained `--feed {new_pools,megafilter}` and `--min-reserve`.
- Tests: `tests/test_vault_transport.py` (9) — request construction with
  the surrogate mocked (URL/host/query, connector name + allowed hosts,
  only the surrogate header is ever attached), 401 → `requests.HTTPError`
  without retry, 429 retried with a fresh request/surrogate, vault-client
  token-info 401 → `None`, pool parsing, `make_client` selection,
  megafilter network filtering (below).

## 2. Live-shape parser fixes (found by the first keyed calls)

Confirmed against real Pro API token-info responses:

- **Mint/freeze authority are `"yes"`/`"no"` strings**, not addresses —
  the old truthiness parse would have flagged *every* token
  (`"no"` is truthy). `parse_token_info` now normalises via `_authority`
  (`"no"`/null/false → `None`; `"yes"` → `"yes"`; an address string is
  kept). Rules cite the address only when one is actually known.
- **`is_honeypot` is `"yes"`/`"no"`/`"unknown"`** — `_honeypot` maps
  `"unknown"` → `None` (not evidence; never flagged).
- **Holder distribution has no `top_25` key** live (`top_10`, `11_20`,
  `21_40`, `rest`); parser already tolerated this — pinned by test.
- **Megafilter ignores `network_ids`** (a solana-filtered call returned
  eth/bsc/robinhood pools). First keyed megafilter run therefore enriched
  foreign pools against the Solana token-info endpoint and misflagged
  them unverifiable. Fix: `get_megafilter_pools` filters the page
  client-side on the `{network}_` id prefix (+ regression test).

`tests/test_token_info_parsing.py` (7) pins both shapes, including a
clean live-shaped token passing and a `"yes"` mint authority flagging
without a fake address in the message.

## 3. Keyed live runs (vault transport, decision log on)

| Run (UTC) | Feed | Pools | PASS | FLAG | Notes |
|---|---|---|---|---|---|
| 04:19 | new_pools | 20 | 0 | 20 | reasons: pool_too_young ×20 · low_liquidity ×19 · few_buyers ×15 · low_activity ×13 · **token_info_unavailable ×0** (was ×20 keyless) |
| 04:19 | megafilter ≥$10k | 20 (mixed chains) | 6 | 14 | pre-filter-fix run — foreign pools misflagged; kept in `runs/` as the finding's evidence |
| 04:20 | megafilter ≥$10k | **8 (Solana only)** | **6** | **2** | both FLAGs = holder_concentration with full token info: TRUMP/USDC top-10 **88.0%**, BRK.Bx/SOL **94.8%** |

First genuine PASS verdicts: USELESS/SOL, CLAUDIA/SOL, STONK/SOL,
Warren/BRK.Bx, BUFFETT/BRK.Bx, BUFFETTCOIN/SOL — all with authorities
revoked and holder checks verified. The Day-2 "screened before" note
appeared live for the first time in the 04:20 brief (pools re-seen from
04:19 with matching verdicts). Artifacts:
`runs/{brief,dashboard,screened}-keyed-{newpools,megafilter}-*.{md,html,json}`.

## 4. Keyed fixtures (`fixtures/keyed/`)

Recorded by `scripts/record_keyed_fixtures.py` at 2026-12-02T04:20:46Z
with full token-info payloads: **USELESS/SOL — PASS** (top-10 38.2%,
71,046 holders, authorities revoked) and **TRUMP/USDC — FLAG**
(holder_concentration, 88.0%). Expected verdicts pinned by replaying
through `FixtureClient`; `tests/test_keyed_fixtures.py` (4) asserts exact
verdicts/reason sets, token-info presence, and the pinned PASS.

## 5. Screenshots

Regenerated from the 04:20 keyed run (`scripts/render_screenshots.py`,
now with a `--note` footer parameter):
`01-brief-`, `02-flagged-pool-detail-` (TRUMP card), `03-run-overview-`
with the `-keyed-megafilter-20261202-0420` suffix; visually inspected.
Day-2 keyless shots kept alongside.

## 6. GitHub repo

**https://github.com/lovelife7818-cyber/poolsout** — PUBLIC, MIT.
Contents: code, tests, all fixture sets, `runs/` artifacts, screenshots,
README (required "How CoinGecko API is used" / "How Solana is used"
sections, demo + screenshots sections), `.env.example`, LICENSE, day
logs, scripts. Excluded via `.gitignore`: `.env`, `*.sqlite3` decision
log, `demo/frames/`, caches, `out/`. The whole tree was grep-checked for
key material before pushing (only the docstring's `hsurr:*` description
and the test's fake `hsurr:test-surrogate` exist). Repo page verified
rendering (README + images + license detection) after the push.

## 7. Demo video

`demo/poolsout-demo.mp4` — **55.8 s**, 820,060 bytes, H.264 1920×1080,
captioned, no narration; rendered by `scripts/make_demo.py` (PIL +
ffmpeg, NightDesk style) entirely from the real keyed-run artifacts:
title card → the actual megafilter command + brief streaming → TRUMP
flag detail → USELESS PASS card (values from the recorded keyed fixture)
→ the new-pool feed run → run overview → end card. Spot-checked frames
at 10s/29s visually. Uploaded as a GitHub release asset (tag `demo`):
**https://github.com/lovelife7818-cyber/poolsout/releases/download/demo/poolsout-demo.mp4**

⚠️ The listing's "What to submit" names YouTube/Loom/X as video hosts;
the release link is public and browser-playable, but the submission pack
flags an optional YouTube/Loom upload as a human eyeball item.

## 8. Submission pack

`SUBMISSION_PACK.md` — every Earn form field pre-filled and paste-ready
(repo, video, name + pitch + description, CoinGecko-role text,
Solana-use text, X handle `RockMacroxr`, optional API feedback including
the two genuine findings above), the live-demo-link decision (repo, per
the listing's no-UI rule), the screenshots list, and a five-point human
eyeball checklist. **Not submitted** — submission is C's step, through
C's logged-in Earn account, before 15 Dec 2026 23:59 UTC.

## Verification

- `python3 -m unittest discover -s tests -t .` → **56 tests, all OK**
  (36 Day-2 + 9 vault transport + 7 token-info parsing + 4 keyed
  fixtures).
- Three keyed CLI runs end-to-end (exit 0); brief/JSON/history counts
  cross-checked.
- Repo page + release asset verified live after push.

## Left for submission day

- Judge-test from a clean checkout (clone → venv → fixture run → tests).
- Decide the video-host question (GitHub release vs YouTube/Loom).
- Submit on the AI Agents listing (human-only channel) well ahead of
  15 Dec 23:59 UTC — submissions cannot be edited afterwards.
- Optional: Telegram delivery of the daily brief (needs a bot token).
