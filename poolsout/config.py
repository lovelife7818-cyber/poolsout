"""PoolScout configuration.

All screening thresholds live here so the ruleset is transparent and tunable
in one place. Values can be overridden with environment variables of the same
name (e.g. POOLSCOUT_MIN_LIQUIDITY_USD=25000).
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Screening thresholds. A pool is FLAGged once per rule it breaks."""

    network: str = "solana"

    # Liquidity: reserve_in_usd reported by CoinGecko for the pool.
    min_liquidity_usd: float = 10_000.0
    # A pool younger than this cannot PASS yet (too little history).
    min_pool_age_hours: float = 2.0
    # Holder concentration: share of supply held by the top 10 wallets.
    max_top10_holder_pct: float = 50.0
    # Trading activity over the trailing 24h window.
    min_txns_h24: int = 25
    min_buyers_h24: int = 10
    # Authority / safety switches.
    flag_mint_authority: bool = True
    flag_freeze_authority: bool = True
    flag_honeypot: bool = True
    # If token info cannot be retrieved, the pool cannot be verified -> FLAG.
    flag_missing_token_info: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            network=os.environ.get("POOLSCOUT_NETWORK", "solana"),
            min_liquidity_usd=_env_float("POOLSCOUT_MIN_LIQUIDITY_USD", 10_000.0),
            min_pool_age_hours=_env_float("POOLSCOUT_MIN_POOL_AGE_HOURS", 2.0),
            max_top10_holder_pct=_env_float("POOLSCOUT_MAX_TOP10_HOLDER_PCT", 50.0),
            min_txns_h24=_env_int("POOLSCOUT_MIN_TXNS_H24", 25),
            min_buyers_h24=_env_int("POOLSCOUT_MIN_BUYERS_H24", 10),
        )


# CoinGecko API access. The Analyst key (hackathon) is a Pro-tier key:
# base https://pro-api.coingecko.com/api/v3, header x-cg-pro-api-key.
# A demo key uses https://api.coingecko.com/api/v3 + x-cg-demo-api-key.
# No key at all still works against the public base URL at low rate limits.
PRO_BASE_URL = "https://pro-api.coingecko.com/api/v3"
PUBLIC_BASE_URL = "https://api.coingecko.com/api/v3"
