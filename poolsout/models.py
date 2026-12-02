"""Data models for PoolScout.

Everything the screener needs is carried on these dataclasses so a verdict
can always be traced back to the exact numbers that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Pool:
    address: str
    name: str
    dex_id: Optional[str]
    base_token_address: str
    base_token_symbol: Optional[str]
    quote_token_address: Optional[str]
    pool_created_at: Optional[datetime]
    reserve_in_usd: Optional[float]  # liquidity
    fdv_usd: Optional[float]
    volume_usd_h24: Optional[float]
    txns_h24_buys: int = 0
    txns_h24_sells: int = 0
    buyers_h24: int = 0
    sellers_h24: int = 0
    price_change_h24_pct: Optional[float] = None

    @property
    def txns_h24_total(self) -> int:
        return self.txns_h24_buys + self.txns_h24_sells

    def age_hours(self, now: Optional[datetime] = None) -> Optional[float]:
        if self.pool_created_at is None:
            return None
        now = now or datetime.now(timezone.utc)
        return (now - self.pool_created_at).total_seconds() / 3600.0


@dataclass
class TokenInfo:
    address: str
    name: Optional[str]
    symbol: Optional[str]
    mint_authority: Optional[str] = None
    freeze_authority: Optional[str] = None
    is_honeypot: Optional[bool] = None
    gt_score: Optional[float] = None
    holder_count: Optional[int] = None
    top10_pct: Optional[float] = None
    top25_pct: Optional[float] = None


@dataclass
class Reason:
    rule_id: str
    message: str  # human-readable, cites the data behind the verdict


@dataclass
class ScreenedPool:
    pool: Pool
    token_info: Optional[TokenInfo]
    reasons: list[Reason] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        return "FLAG" if self.reasons else "PASS"
