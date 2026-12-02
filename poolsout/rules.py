"""PoolScout screening engine.

Every rule is explicit, reads its threshold from ``Settings``, and produces a
named ``Reason`` whose message cites the actual data behind the verdict.
A pool PASSes only when no rule fires and its token info could be verified;
anything unverifiable is FLAGged, never silently passed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional

from .config import Settings
from .models import Pool, Reason, ScreenedPool, TokenInfo


def fmt_usd(value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    return f"${value:,.0f}"


def _short(addr: Optional[str], head: int = 6, tail: int = 4) -> str:
    if not addr or len(addr) <= head + tail + 1:
        return addr or "unknown"
    return f"{addr[:head]}…{addr[-tail:]}"


def _authority_cite(value: Optional[str]) -> str:
    """Cite the authority address when one is known; the live API often
    answers a bare "yes", which is not an address and is not cited."""
    if value and len(value) > 11:
        return f" ({_short(value)})"
    return ""


def screen_pool(pool: Pool, info: Optional[TokenInfo],
                settings: Optional[Settings] = None,
                now: Optional[datetime] = None) -> ScreenedPool:
    settings = settings or Settings()
    now = now or datetime.now(timezone.utc)
    reasons: list[Reason] = []

    # --- token-level safety (only when token info could be retrieved) -----
    if info is None:
        if settings.flag_missing_token_info:
            reasons.append(Reason(
                "token_info_unavailable",
                "Token info could not be retrieved, so mint/freeze authority "
                "and holder concentration are unverified.",
            ))
    else:
        if settings.flag_honeypot and info.is_honeypot:
            reasons.append(Reason(
                "honeypot_flagged",
                "CoinGecko token info flags this token as a honeypot.",
            ))

        if settings.flag_mint_authority and info.mint_authority:
            reasons.append(Reason(
                "mint_authority_live",
                f"Mint authority is still live{_authority_cite(info.mint_authority)} — "
                "the token supply can be inflated at any time.",
            ))

        if settings.flag_freeze_authority and info.freeze_authority:
            reasons.append(Reason(
                "freeze_authority_live",
                f"Freeze authority is still live{_authority_cite(info.freeze_authority)} — "
                "holder wallets can be frozen by the issuer.",
            ))

        if info.top10_pct is not None and info.top10_pct > settings.max_top10_holder_pct:
            reasons.append(Reason(
                "holder_concentration",
                f"Top 10 holders control {info.top10_pct:.1f}% of supply "
                f"(limit {settings.max_top10_holder_pct:.0f}%).",
            ))

    # --- pool-level rules (always evaluated) --------------------------------
    if pool.reserve_in_usd is not None and pool.reserve_in_usd < settings.min_liquidity_usd:
        reasons.append(Reason(
            "low_liquidity",
            f"Liquidity is {fmt_usd(pool.reserve_in_usd)}, below the "
            f"{fmt_usd(settings.min_liquidity_usd)} minimum.",
        ))

    age = pool.age_hours(now)
    if age is not None and age < settings.min_pool_age_hours:
        reasons.append(Reason(
            "pool_too_young",
            f"Pool is only {age:.1f}h old (minimum {settings.min_pool_age_hours:.0f}h "
            "of history before a pass).",
        ))

    if pool.txns_h24_total < settings.min_txns_h24:
        n = pool.txns_h24_total
        reasons.append(Reason(
            "low_activity",
            f"Only {n} transaction{'s' if n != 1 else ''} in the last 24h "
            f"({pool.txns_h24_buys} buys / {pool.txns_h24_sells} sells; "
            f"minimum {settings.min_txns_h24}).",
        ))

    if pool.buyers_h24 < settings.min_buyers_h24:
        n = pool.buyers_h24
        reasons.append(Reason(
            "few_buyers",
            f"Only {n} unique buyer{'s' if n != 1 else ''} in the last 24h "
            f"(minimum {settings.min_buyers_h24}).",
        ))

    return ScreenedPool(pool=pool, token_info=info, reasons=reasons)


def screen_pools(pools: Iterable[Pool], infos: dict,
                 settings: Optional[Settings] = None,
                 now: Optional[datetime] = None) -> list[ScreenedPool]:
    """Screen pools; ``infos`` maps base-token address -> TokenInfo (or None)."""
    return [
        screen_pool(pool, infos.get(pool.base_token_address), settings=settings, now=now)
        for pool in pools
    ]
