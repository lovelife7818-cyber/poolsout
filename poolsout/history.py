"""SQLite decision log.

Every screening run is persisted (stdlib ``sqlite3`` only) so each verdict
stays traceable: which pool, when, what the verdict was, the exact reasons
(with the data they cite) and the key metrics behind them. The log also
powers the brief's "screened before" note — when a pool shows up again in a
later run, the brief can say when it was first seen and what the previous
verdict was.

The database is a plain local file (default ``poolsout_history.sqlite3`` in
the working directory); nothing here touches the network.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from .models import ScreenedPool

DEFAULT_DB_PATH = Path("poolsout_history.sqlite3")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS screenings (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at             TEXT    NOT NULL,  -- ISO 8601, UTC
    network            TEXT    NOT NULL,
    pool_address       TEXT    NOT NULL,
    pool_name          TEXT,
    base_token_address TEXT,
    verdict            TEXT    NOT NULL,  -- PASS | FLAG
    reasons            TEXT    NOT NULL,  -- JSON [{rule_id, message}, ...]
    liquidity_usd      REAL,
    volume_usd_h24     REAL,
    txns_h24           INTEGER,
    buyers_h24         INTEGER,
    age_hours          REAL
);
CREATE INDEX IF NOT EXISTS idx_screenings_pool
    ON screenings (pool_address, run_at);
"""


@dataclass
class PriorScreening:
    """Summary of a pool's earlier appearances in the decision log."""

    times_seen: int
    first_seen: datetime
    last_seen: datetime
    last_verdict: str
    last_reason_count: int


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _connect(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(_SCHEMA)
    return conn


def record_run(db_path, screened: Iterable[ScreenedPool], run_at: datetime,
               network: str = "solana") -> int:
    """Persist one screening run. Returns the number of rows written."""
    rows = []
    stamp = _iso(run_at)
    for s in screened:
        p = s.pool
        rows.append((
            stamp,
            network,
            p.address,
            p.name,
            p.base_token_address,
            s.verdict,
            json.dumps([{"rule_id": r.rule_id, "message": r.message}
                        for r in s.reasons], ensure_ascii=False),
            p.reserve_in_usd,
            p.volume_usd_h24,
            p.txns_h24_total,
            p.buyers_h24,
            p.age_hours(run_at),
        ))
    with _connect(db_path) as conn:
        conn.executemany(
            "INSERT INTO screenings (run_at, network, pool_address, pool_name,"
            " base_token_address, verdict, reasons, liquidity_usd,"
            " volume_usd_h24, txns_h24, buyers_h24, age_hours)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def previous_screenings(db_path, addresses: Iterable[str],
                        before: datetime) -> dict[str, PriorScreening]:
    """Prior appearances of each pool address, strictly before ``before``.

    Returns a mapping pool_address -> PriorScreening for addresses that were
    screened in at least one earlier run. A missing database simply means
    "nothing seen before" and yields an empty mapping.
    """
    addresses = list(dict.fromkeys(a for a in addresses if a))
    if not addresses or not Path(db_path).exists():
        return {}
    placeholders = ", ".join("?" for _ in addresses)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT pool_address, run_at, verdict, reasons FROM screenings"
            f" WHERE pool_address IN ({placeholders}) ORDER BY run_at ASC",
            addresses,
        ).fetchall()
    grouped: dict[str, list] = {}
    for pool_address, run_at_raw, verdict, reasons_json in rows:
        run_at = _parse_iso(run_at_raw)
        if run_at >= before:
            continue
        grouped.setdefault(pool_address, []).append((run_at, verdict, reasons_json))
    out: dict[str, PriorScreening] = {}
    for address, entries in grouped.items():
        last_at, last_verdict, last_reasons = entries[-1]
        out[address] = PriorScreening(
            times_seen=len(entries),
            first_seen=entries[0][0],
            last_seen=last_at,
            last_verdict=last_verdict,
            last_reason_count=len(json.loads(last_reasons)),
        )
    return out


def history_note(prior: PriorScreening) -> str:
    """One-line 'screened before' note for a pool with prior appearances."""
    first = prior.first_seen.strftime("%Y-%m-%d %H:%M UTC")
    last = prior.last_seen.strftime("%Y-%m-%d %H:%M UTC")
    n = prior.last_reason_count
    reasons = f" ({n} reason{'s' if n != 1 else ''})" if prior.last_verdict == "FLAG" else ""
    times = f" ×{prior.times_seen}" if prior.times_seen > 1 else ""
    return (f"↻ Screened before{times} — first seen {first}; "
            f"latest prior verdict {prior.last_verdict}{reasons} at {last}.")
