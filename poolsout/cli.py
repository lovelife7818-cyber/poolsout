"""PoolScout command-line entry point.

Usage:
  python -m poolsout.cli --fixtures fixtures --now 2026-12-02T09:00:00Z
  python -m poolsout.cli --live            # uses COINGECKO_API_KEY if set

Writes the Markdown brief (stdout, and --out if given) and, with
--dashboard, a static HTML dashboard page. Unless --no-history is given,
every run is persisted to the SQLite decision log (--history-db, default
poolsout_history.sqlite3) and pools seen in earlier runs get a
"screened before" note in the brief and dashboard.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .brief import render_brief, render_dashboard
from .client import make_client
from .config import Settings
from .history import DEFAULT_DB_PATH, previous_screenings, record_run
from .models import ScreenedPool
from .rules import screen_pools


def _parse_now(raw: str | None) -> datetime:
    if raw is None:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def screened_to_json(screened: list[ScreenedPool], generated_at: datetime,
                     network: str) -> dict:
    """Machine-readable dump of one run's verdicts (for tooling/demos)."""
    return {
        "generated_at": generated_at.isoformat(),
        "network": network,
        "pools": [
            {
                "pool_address": s.pool.address,
                "name": s.pool.name,
                "dex_id": s.pool.dex_id,
                "base_token_address": s.pool.base_token_address,
                "verdict": s.verdict,
                "reasons": [{"rule_id": r.rule_id, "message": r.message}
                            for r in s.reasons],
                "liquidity_usd": s.pool.reserve_in_usd,
                "volume_usd_h24": s.pool.volume_usd_h24,
                "txns_h24": s.pool.txns_h24_total,
                "buyers_h24": s.pool.buyers_h24,
                "age_hours": s.pool.age_hours(generated_at),
            }
            for s in screened
        ],
    }


def run_screening(fixtures_dir=None, live: bool = False, network: str = "solana",
                  limit: int | None = None, now: datetime | None = None,
                  settings: Settings | None = None,
                  history_db=None, use_history: bool = True,
                  transport: str | None = None, feed: str = "new_pools",
                  min_reserve: float = 1000.0
                  ) -> tuple[list[ScreenedPool], str, str]:
    """Full pipeline: fetch -> screen -> consult + write decision log -> render.

    Returns (screened pools, markdown brief, html dashboard).
    """
    now = now or datetime.now(timezone.utc)
    settings = settings or Settings.from_env()
    client = make_client(fixtures_dir=fixtures_dir, transport=transport)

    if feed == "megafilter":
        pools = client.get_megafilter_pools(
            network=network, min_reserve_in_usd=min_reserve)
    else:
        pools = client.get_new_pools(network=network)
    if limit:
        pools = pools[:limit]

    infos = {}
    for pool in pools:
        if pool.base_token_address not in infos:
            infos[pool.base_token_address] = client.get_token_info(
                network, pool.base_token_address)

    screened = screen_pools(pools, infos, settings=settings, now=now)

    history = {}
    if use_history:
        db_path = Path(history_db) if history_db else DEFAULT_DB_PATH
        history = previous_screenings(
            db_path, [s.pool.address for s in screened], before=now)
        record_run(db_path, screened, run_at=now, network=network)

    brief = render_brief(screened, now, settings=settings, network=network,
                         history=history)
    dashboard = render_dashboard(screened, now, network=network, history=history)
    return screened, brief, dashboard


def run(fixtures_dir=None, live: bool = False, network: str = "solana",
        limit: int | None = None, now: datetime | None = None,
        settings: Settings | None = None,
        history_db=None, use_history: bool = True,
        transport: str | None = None, feed: str = "new_pools",
        min_reserve: float = 1000.0) -> tuple[str, str]:
    """Backwards-compatible wrapper returning (brief, dashboard)."""
    _, brief, dashboard = run_screening(
        fixtures_dir=fixtures_dir, live=live, network=network, limit=limit,
        now=now, settings=settings, history_db=history_db,
        use_history=use_history, transport=transport, feed=feed,
        min_reserve=min_reserve)
    return brief, dashboard


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poolsout", description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fixtures", metavar="DIR",
                        help="read recorded API responses from DIR (offline)")
    source.add_argument("--live", action="store_true",
                        help="call the live CoinGecko API (key from .env if set)")
    parser.add_argument("--network", default="solana")
    parser.add_argument("--vault", action="store_true",
                        help="live runs only: use the Secure Vault transport "
                             "(custom.coingecko) instead of an env/.env key")
    parser.add_argument("--feed", choices=("new_pools", "megafilter"),
                        default="new_pools",
                        help="pool feed to screen (megafilter is Analyst-only "
                             "and reaches slightly older pools)")
    parser.add_argument("--min-reserve", type=float, default=1000.0,
                        help="megafilter feed: minimum pool reserve in USD")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--now", default=None,
                        help="ISO timestamp to screen 'as of' (fixture demos/tests)")
    parser.add_argument("--out", metavar="FILE", help="also write the brief to FILE")
    parser.add_argument("--dashboard", metavar="FILE",
                        help="also write the HTML dashboard to FILE")
    parser.add_argument("--json", metavar="FILE",
                        help="also write a machine-readable verdict dump to FILE")
    parser.add_argument("--history-db", metavar="FILE", default=None,
                        help=f"decision-log database (default {DEFAULT_DB_PATH})")
    parser.add_argument("--no-history", action="store_true",
                        help="do not read or write the decision log")
    args = parser.parse_args(argv)

    now = _parse_now(args.now)
    screened, brief, dashboard = run_screening(
        fixtures_dir=args.fixtures,
        live=args.live,
        network=args.network,
        limit=args.limit,
        now=now,
        history_db=args.history_db,
        use_history=not args.no_history,
        transport="vault" if args.vault else None,
        feed=args.feed,
        min_reserve=args.min_reserve,
    )
    print(brief)
    if args.out:
        Path(args.out).write_text(brief, encoding="utf-8")
    if args.dashboard:
        Path(args.dashboard).write_text(dashboard, encoding="utf-8")
    if args.json:
        Path(args.json).write_text(
            json.dumps(screened_to_json(screened, now, args.network),
                       indent=2, ensure_ascii=False),
            encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
