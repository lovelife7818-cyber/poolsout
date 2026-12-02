"""CoinGecko onchain data layer.

Two sources behind one interface:

- ``CoinGeckoClient`` — live REST calls to CoinGecko's onchain endpoints.
  The API key is read from the ``COINGECKO_API_KEY`` environment variable
  (or a local ``.env`` file). When a key is present it is used automatically;
  with no key the client falls back to the public base URL. Keys are never
  hardcoded anywhere in this project.
- ``VaultCoinGeckoClient`` — same endpoints, but the key never enters this
  process at all: requests go through ``poolsout.vault.VaultTransport``,
  which attaches a Secure Vault surrogate that the runtime swaps for the
  real key on the approved outbound request. Selected explicitly with
  ``make_client(transport="vault")`` / the ``--vault`` CLI flag.
- ``FixtureClient`` — reads recorded API responses from a fixtures directory
  so the whole pipeline (and the test-suite) runs offline with no key.

Endpoints used (CoinGecko onchain / GeckoTerminal-style JSON:API payloads):
- GET /onchain/networks/{network}/new_pools?include=base_token,quote_token
- GET /onchain/pools/megafilter                      (Analyst plan)
- GET /onchain/networks/{network}/tokens/{address}/info
- GET /onchain/networks/{network}/tokens/{address}/top_holders

All parsing is defensive (``.get`` chains + string->float coercion) because
several numeric fields arrive as strings and some token-info fields are only
populated for some chains/tokens. Live field names were confirmed against
real Analyst-key responses on Day 3: the Pro API answers mint/freeze
authority as ``"yes"``/``"no"`` strings (not addresses) and the honeypot
flag as ``"yes"``/``"no"``/``"unknown"`` — ``parse_token_info`` normalises
both shapes (see ``_authority`` / ``_honeypot``).
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

from .config import PRO_BASE_URL, PUBLIC_BASE_URL
from .models import Pool, TokenInfo
from .vault import VaultTransport

USER_AGENT = "PoolScout/0.1 (Long Tail Hackathon)"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _f(value, default=None):
    """Coerce CoinGecko's string-or-number fields to float."""
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _i(value, default=0):
    f = _f(value, None)
    return default if f is None else int(f)


def _parse_dt(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def load_dotenv(path: Path) -> dict:
    """Minimal .env reader (KEY=VALUE lines) — no extra dependency."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def resolve_api_key(env_file: Optional[Path] = None) -> Optional[str]:
    """Key from the process environment first, then a local .env file."""
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        return key
    candidates = []
    if env_file is not None:
        candidates.append(Path(env_file))
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path(__file__).resolve().parent.parent / ".env")
    for candidate in candidates:
        values = load_dotenv(candidate)
        if values.get("COINGECKO_API_KEY"):
            return values["COINGECKO_API_KEY"]
    return None


# --------------------------------------------------------------------------
# payload parsing (shared by live + fixture sources)
# --------------------------------------------------------------------------

def _included_tokens(payload: dict) -> dict:
    """Map token address -> attributes from a JSON:API `included` block."""
    out = {}
    for item in payload.get("included") or []:
        if item.get("type") == "token":
            attrs = item.get("attributes") or {}
            addr = attrs.get("address")
            if addr:
                out[addr] = attrs
    return out


def _token_address(relationship_id: Optional[str]) -> Optional[str]:
    """Relationship ids look like 'solana_<address>'; strip the prefix."""
    if not relationship_id:
        return None
    return relationship_id.split("_", 1)[-1]


def parse_pool(item: dict, included: Optional[dict] = None) -> Pool:
    attrs = item.get("attributes") or {}
    rels = item.get("relationships") or {}
    included = included or {}

    base_id = ((rels.get("base_token") or {}).get("data") or {}).get("id")
    quote_id = ((rels.get("quote_token") or {}).get("data") or {}).get("id")
    dex_id = ((rels.get("dex") or {}).get("data") or {}).get("id")
    base_addr = _token_address(base_id) or ""
    base_attrs = included.get(base_addr) or {}

    txns = (attrs.get("transactions") or {}).get("h24") or {}
    volume = attrs.get("volume_usd") or {}
    change = attrs.get("price_change_percentage") or {}

    return Pool(
        address=attrs.get("address") or _token_address(item.get("id")) or "",
        name=attrs.get("name") or base_attrs.get("symbol") or "unknown pool",
        dex_id=dex_id,
        base_token_address=base_addr,
        base_token_symbol=base_attrs.get("symbol"),
        quote_token_address=_token_address(quote_id),
        pool_created_at=_parse_dt(attrs.get("pool_created_at")),
        reserve_in_usd=_f(attrs.get("reserve_in_usd")),
        fdv_usd=_f(attrs.get("fdv_usd")),
        volume_usd_h24=_f(volume.get("h24")),
        txns_h24_buys=_i(txns.get("buys")),
        txns_h24_sells=_i(txns.get("sells")),
        buyers_h24=_i(txns.get("buyers")),
        sellers_h24=_i(txns.get("sellers")),
        price_change_h24_pct=_f(change.get("h24")),
    )


def parse_pools_payload(payload: dict) -> list[Pool]:
    included = _included_tokens(payload)
    return [parse_pool(item, included) for item in payload.get("data") or []]


def _authority(value) -> Optional[str]:
    """Normalise a mint/freeze authority field across API shapes.

    The live Pro API answers ``"yes"`` / ``"no"`` (confirmed on the first
    keyed run, Day 3); other shapes carry the authority address itself or
    null. Returns ``"yes"`` for a live authority with no address known,
    the address string when one is given, and ``None`` when the authority
    is renounced/absent — so rules can keep testing plain truthiness.
    """
    if value is None or value is False:
        return None
    if value is True:
        return "yes"
    text = str(value).strip()
    if not text or text.lower() == "no":
        return None
    if text.lower() == "yes":
        return "yes"
    return text


def _honeypot(value) -> Optional[bool]:
    """Normalise the honeypot field: live answers "yes"/"no"/"unknown"."""
    if value is True or (isinstance(value, str) and value.strip().lower() == "yes"):
        return True
    if value is False or (isinstance(value, str) and value.strip().lower() == "no"):
        return False
    return None  # "unknown" / missing — not evidence either way


def parse_token_info(payload: dict) -> TokenInfo:
    attrs = (payload.get("data") or {}).get("attributes") or {}
    holders = attrs.get("holders") or {}
    distribution = holders.get("distribution_percentage") or {}
    return TokenInfo(
        address=attrs.get("address") or "",
        name=attrs.get("name"),
        symbol=attrs.get("symbol"),
        mint_authority=_authority(attrs.get("mint_authority")),
        freeze_authority=_authority(attrs.get("freeze_authority")),
        is_honeypot=_honeypot(attrs.get("is_honeypot")),
        gt_score=_f(attrs.get("gt_score")),
        holder_count=_i(holders.get("count"), default=None) if holders.get("count") is not None else None,
        top10_pct=_f(distribution.get("top_10")),
        top25_pct=_f(distribution.get("top_25")),
    )


# --------------------------------------------------------------------------
# live clients (endpoint methods shared; transports differ)
# --------------------------------------------------------------------------

class _OnchainEndpoints:
    """The four CoinGecko onchain calls, written once against ``_get``.

    Subclasses provide ``_get(path, params, retry_unauthorized) -> dict``
    and raise ``requests.HTTPError`` on HTTP failure, so error handling
    (e.g. token-info 401 -> ``None``) is identical for every transport.
    """

    def _get(self, path: str, params: Optional[dict] = None,
             retry_unauthorized: bool = False) -> dict:
        raise NotImplementedError

    def get_new_pools(self, network: str = "solana", page: int = 1) -> list[Pool]:
        payload = self._get(
            f"/onchain/networks/{network}/new_pools",
            params={"include": "base_token,quote_token", "page": page},
            retry_unauthorized=True,
        )
        return parse_pools_payload(payload)

    def get_megafilter_pools(self, network: str = "solana",
                             min_reserve_in_usd: float = 1000.0,
                             page: int = 1) -> list[Pool]:
        """Analyst-only cross-network pool filter; used as an alternate feed.

        The live endpoint ignores ``network_ids`` (verified Day 3: a
        solana-filtered call returned eth/bsc/robinhood pools), so the
        page is filtered client-side on the ``{network}_`` id prefix —
        otherwise foreign-chain pools would be enriched against the wrong
        network's token-info endpoint and misflagged as unverifiable.
        """
        payload = self._get(
            "/onchain/pools/megafilter",
            params={
                "include": "base_token,quote_token",
                "network_ids": network,
                "min_reserve_in_usd": min_reserve_in_usd,
                "page": page,
            },
            retry_unauthorized=True,
        )
        items = [item for item in payload.get("data") or []
                 if str(item.get("id") or "").startswith(f"{network}_")]
        return parse_pools_payload({**payload, "data": items})

    def get_token_info(self, network: str, address: str) -> Optional[TokenInfo]:
        try:
            payload = self._get(f"/onchain/networks/{network}/tokens/{address}/info")
        except requests.HTTPError:
            return None
        return parse_token_info(payload)

    def get_top_holders(self, network: str, address: str) -> list[dict]:
        payload = self._get(f"/onchain/networks/{network}/tokens/{address}/top_holders")
        return (payload.get("data") or {}).get("attributes") or []


class CoinGeckoClient(_OnchainEndpoints):
    """Live CoinGecko onchain client (requests transport, key from env/.env).

    plan: "pro" (Analyst/Demo-Pro keys, pro-api base + x-cg-pro-api-key),
          "demo" (demo keys, public base + x-cg-demo-api-key),
          None -> "pro" when a key is present, keyless public otherwise.
    """

    def __init__(self, api_key: Optional[str] = None, plan: Optional[str] = None,
                 timeout: int = 20):
        self.api_key = api_key if api_key is not None else resolve_api_key()
        plan = plan or os.environ.get("COINGECKO_API_PLAN") or ("pro" if self.api_key else None)
        self.plan = plan
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        if plan == "pro":
            self.base_url = PRO_BASE_URL
            if self.api_key:
                self.session.headers["x-cg-pro-api-key"] = self.api_key
        else:
            self.base_url = PUBLIC_BASE_URL
            if self.api_key and plan == "demo":
                self.session.headers["x-cg-demo-api-key"] = self.api_key

    def _get(self, path: str, params: Optional[dict] = None,
             retry_unauthorized: bool = False) -> dict:
        """GET with backoff. Keyless access to the onchain pool-list
        endpoints is throttled probabilistically (observed 2 Dec 2026: the
        API answers 401 "Requests without API key are not allowed for this
        endpoint" on most attempts, yet identical keyless calls succeed
        roughly one time in four when spaced ~20s apart), so pool-list calls
        opt into patient 401 retries. Token-info calls do not retry 401s —
        there the 401 is consistent and must surface immediately so the
        caller can flag the pool as unverifiable."""
        attempts = 8 if retry_unauthorized else 4
        delay = 5.0
        for attempt in range(attempts):
            resp = self.session.get(f"{self.base_url}{path}",
                                    params=params or {}, timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            if retry_unauthorized and resp.status_code == 401:
                wait, retryable = 20.0, True
            elif resp.status_code in (429, 500, 502, 503, 504):
                wait, retryable = delay, True
                delay *= 2
            else:
                wait, retryable = 0.0, False
            if not retryable or attempt == attempts - 1:
                resp.raise_for_status()
            time.sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover


class VaultCoinGeckoClient(_OnchainEndpoints):
    """Live CoinGecko client whose credential lives in the Secure Vault.

    Identical endpoints and parsing to ``CoinGeckoClient``; only the
    transport differs — see ``poolsout.vault``. No API key is read from
    the environment or ``.env`` by this client.
    """

    def __init__(self, transport: Optional[VaultTransport] = None, timeout: int = 30):
        self.transport = transport or VaultTransport(timeout=timeout)
        self.base_url = self.transport.base_url

    def _get(self, path: str, params: Optional[dict] = None,
             retry_unauthorized: bool = False) -> dict:
        return self.transport.get_json(
            path, params=params, retry_unauthorized=retry_unauthorized)


# --------------------------------------------------------------------------
# fixture client (offline development + tests)
# --------------------------------------------------------------------------

class FixtureClient:
    """Same interface as CoinGeckoClient, backed by recorded JSON files:

    fixtures_dir/
      new_pools.json            (a new_pools / megafilter style payload)
      token_info/<address>.json (a token info payload per base token)
    """

    def __init__(self, fixtures_dir):
        self.fixtures_dir = Path(fixtures_dir)

    def _load(self, relative: str) -> dict:
        return json.loads((self.fixtures_dir / relative).read_text(encoding="utf-8"))

    def get_new_pools(self, network: str = "solana", page: int = 1) -> list[Pool]:
        return parse_pools_payload(self._load("new_pools.json"))

    def get_megafilter_pools(self, network: str = "solana",
                             min_reserve_in_usd: float = 1000.0,
                             page: int = 1) -> list[Pool]:
        pools = self.get_new_pools(network, page)
        return [p for p in pools if (p.reserve_in_usd or 0) >= min_reserve_in_usd]

    def get_token_info(self, network: str, address: str) -> Optional[TokenInfo]:
        path = self.fixtures_dir / "token_info" / f"{address}.json"
        if not path.exists():
            return None
        return parse_token_info(json.loads(path.read_text(encoding="utf-8")))

    def get_top_holders(self, network: str, address: str) -> list[dict]:
        return []


def make_client(fixtures_dir=None, transport: Optional[str] = None):
    """Fixture client when a fixtures dir is given, else a live client.

    ``transport`` selects the live transport: ``"vault"`` for the Secure
    Vault client (also via ``POOLSCOUT_TRANSPORT=vault``), anything else
    for the standard env/.env-key client.
    """
    if fixtures_dir:
        return FixtureClient(fixtures_dir)
    transport = transport or os.environ.get("POOLSCOUT_TRANSPORT")
    if transport == "vault":
        return VaultCoinGeckoClient()
    return CoinGeckoClient()
