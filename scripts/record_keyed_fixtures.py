"""Record keyed live fixtures from the CoinGecko Pro API (Day 3).

Fetches one megafilter page (min reserve $10k) through the Secure Vault
transport, enriches every Solana pool with its raw token-info payload,
screens everything at the fetch instant, and records up to three pools —
a PASS, a FLAG carrying a token-level reason, and the largest remaining
pool — under fixtures/keyed/ in the FixtureClient layout:

  fixtures/keyed/new_pools.json        (subset JSON:API payload)
  fixtures/keyed/token_info/<addr>.json
  fixtures/keyed/meta.json
  fixtures/keyed/expected_results.json (replayed via FixtureClient, so the
                                        pinned verdicts are self-consistent)

Usage: python scripts/record_keyed_fixtures.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from poolsout.client import FixtureClient, parse_pools_payload
from poolsout.rules import screen_pools
from poolsout.vault import VaultTransport

OUT = ROOT / "fixtures" / "keyed"
TOKEN_LEVEL = {"mint_authority_live", "freeze_authority_live",
               "holder_concentration", "honeypot_flagged"}


def main() -> int:
    transport = VaultTransport()
    fetched_at = datetime.now(timezone.utc)

    payload = transport.get_json("/onchain/pools/megafilter", params={
        "include": "base_token,quote_token", "network_ids": "solana",
        "min_reserve_in_usd": 10000, "page": 1})
    items = [i for i in payload.get("data") or []
             if str(i.get("id") or "").startswith("solana_")]
    pools = parse_pools_payload({**payload, "data": items})

    raw_infos = {}
    for pool in pools:
        if pool.base_token_address not in raw_infos:
            try:
                raw_infos[pool.base_token_address] = transport.get_json(
                    f"/onchain/networks/solana/tokens/{pool.base_token_address}/info")
            except Exception:
                raw_infos[pool.base_token_address] = None

    infos = {}
    from poolsout.client import parse_token_info
    for addr, raw in raw_infos.items():
        infos[addr] = parse_token_info(raw) if raw else None
    screened = screen_pools(pools, infos, now=fetched_at)
    by_addr = {s.pool.address: s for s in screened}

    def pick(candidates):
        return candidates[0] if candidates else None

    selected = []
    passes = sorted((s for s in screened if s.verdict == "PASS"),
                    key=lambda s: -(s.pool.reserve_in_usd or 0))
    token_flags = [s for s in screened if s.verdict == "FLAG"
                   and TOKEN_LEVEL & {r.rule_id for r in s.reasons}]
    rest = sorted(screened, key=lambda s: -(s.pool.reserve_in_usd or 0))
    for cand in (pick(passes), pick(token_flags), pick(rest)):
        if cand is not None and cand.pool.address not in {s.pool.address for s in selected}:
            selected.append(cand)
    if not selected:
        raise SystemExit("no pools recorded — feed returned nothing usable")

    selected_addrs = {s.pool.address for s in selected}
    selected_tokens = {s.pool.base_token_address for s in selected}
    sub_items = [i for i in items if i.get("attributes", {}).get("address") in selected_addrs]
    included = [t for t in payload.get("included") or []
                if (t.get("attributes") or {}).get("address") in
                selected_tokens | {s.pool.quote_token_address for s in selected}]

    (OUT / "token_info").mkdir(parents=True, exist_ok=True)
    (OUT / "new_pools.json").write_text(
        json.dumps({"data": sub_items, "included": included}, indent=1), encoding="utf-8")
    for s in selected:
        raw = raw_infos.get(s.pool.base_token_address)
        if raw is not None:
            (OUT / "token_info" / f"{s.pool.base_token_address}.json").write_text(
                json.dumps(raw, indent=1), encoding="utf-8")

    (OUT / "meta.json").write_text(json.dumps({
        "fetched_at": fetched_at.isoformat(),
        "source": "GET /onchain/pools/megafilter?network_ids=solana"
                  "&min_reserve_in_usd=10000 (CoinGecko Pro API, Analyst key "
                  "via Secure Vault transport; page filtered client-side to "
                  "solana_ ids — the endpoint ignores network_ids)",
        "note": "Keyed recording: full token-info payloads are included, so "
                "verdicts exercise the authority/holder rules for real. "
                "Pools selected: first PASS by reserve, first FLAG with a "
                "token-level reason, largest remaining pool.",
        "pool_count_recorded": len(selected),
    }, indent=1), encoding="utf-8")

    # Pin expected verdicts by replaying exactly what the tests replay.
    client = FixtureClient(OUT)
    replay_pools = client.get_new_pools("solana")
    replay_infos = {p.base_token_address: client.get_token_info("solana", p.base_token_address)
                    for p in replay_pools}
    replayed = screen_pools(replay_pools, replay_infos, now=fetched_at)
    expected = {
        s.pool.address: {
            "name": s.pool.name,
            "verdict": s.verdict,
            "reason_ids": sorted(r.rule_id for r in s.reasons),
        } for s in replayed
    }
    (OUT / "expected_results.json").write_text(
        json.dumps(expected, indent=1), encoding="utf-8")

    for s in replayed:
        print(f"{s.verdict:4}  {s.pool.name:24}  "
              f"{sorted(r.rule_id for r in s.reasons)}")
    print(f"recorded {len(replayed)} pools at {fetched_at.isoformat()} -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
