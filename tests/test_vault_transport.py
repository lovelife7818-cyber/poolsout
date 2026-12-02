"""Vault transport tests — surrogate mocked, no vault, no network.

The vault transport must build requests against the CoinGecko Pro host,
hand each request to the surrogate helper with the connector name and the
allowed hosts, parse the JSON body, and translate HTTP errors into
``requests.HTTPError`` so the shared endpoint code treats both live
clients identically. No key material exists anywhere in this flow: the
only credential-shaped value is the ``hsurr:*`` surrogate the (mocked)
helper attaches.
"""

import io
import json
import unittest
import urllib.error
import urllib.parse
from unittest import mock

import requests

from poolsout import client as client_mod
from poolsout import vault as vault_mod
from poolsout.client import VaultCoinGeckoClient, make_client
from poolsout.vault import VaultTransport


class _FakeResponse:
    """Minimal stand-in for an HTTPResponse (read(n) + context manager)."""

    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _read_json(response):
    return json.loads(response.read().decode("utf-8"))


class _FakeSurrogate:
    """Mimics add_surrogate_to_request's custom-header placement."""

    def __init__(self):
        self.calls = []

    def __call__(self, request, credential_name, *, allowed_hosts):
        self.calls.append((request.full_url, credential_name, list(allowed_hosts)))
        request.add_header("x-cg-pro-api-key", "hsurr:test-surrogate")


class _FakeOpener:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _http_error(code):
    return urllib.error.HTTPError("https://pro-api.coingecko.com", code, "stub", None, None)


def _transport(outcomes):
    surrogate = _FakeSurrogate()
    opener = _FakeOpener(outcomes)
    transport = VaultTransport(surrogate_fn=surrogate, open_fn=opener,
                               json_reader=_read_json)
    return transport, surrogate, opener


class TestRequestConstruction(unittest.TestCase):
    def test_url_host_path_and_query(self):
        transport, surrogate, opener = _transport([_FakeResponse({"data": []})])
        out = transport.get_json(
            "/onchain/networks/solana/new_pools",
            params={"include": "base_token,quote_token", "page": 1})
        self.assertEqual(out, {"data": []})

        (request,) = opener.requests
        parts = urllib.parse.urlparse(request.full_url)
        self.assertEqual(parts.scheme, "https")
        self.assertEqual(parts.netloc, "pro-api.coingecko.com")
        self.assertEqual(parts.path, "/api/v3/onchain/networks/solana/new_pools")
        query = urllib.parse.parse_qs(parts.query)
        self.assertEqual(query["include"], ["base_token,quote_token"])
        self.assertEqual(query["page"], ["1"])
        self.assertEqual(request.headers.get("Accept"), "application/json")

    def test_surrogate_called_with_connector_and_allowed_hosts(self):
        transport, surrogate, _ = _transport([_FakeResponse({})])
        transport.get_json("/ping")
        ((url, name, hosts),) = surrogate.calls
        self.assertEqual(name, "custom.coingecko")
        self.assertEqual(hosts, ["pro-api.coingecko.com", "api.coingecko.com"])
        self.assertTrue(url.startswith("https://pro-api.coingecko.com/api/v3/ping"))

    def test_only_the_surrogate_is_ever_attached(self):
        transport, _, opener = _transport([_FakeResponse({})])
        transport.get_json("/ping")
        (request,) = opener.requests
        self.assertEqual(request.headers.get("X-cg-pro-api-key"), "hsurr:test-surrogate")


class TestErrorHandling(unittest.TestCase):
    def test_401_raises_requests_error_without_retry(self):
        transport, _, opener = _transport([_http_error(401)])
        with mock.patch.object(vault_mod.time, "sleep", lambda s: None):
            with self.assertRaises(requests.HTTPError):
                transport.get_json("/onchain/networks/solana/tokens/X/info")
        self.assertEqual(len(opener.requests), 1)

    def test_429_is_retried_with_a_fresh_request(self):
        transport, surrogate, opener = _transport(
            [_http_error(429), _FakeResponse({"ok": True})])
        with mock.patch.object(vault_mod.time, "sleep", lambda s: None):
            out = transport.get_json("/ping")
        self.assertEqual(out, {"ok": True})
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(len(surrogate.calls), 2)  # fresh surrogate per attempt
        self.assertIsNot(opener.requests[0], opener.requests[1])


class TestVaultClient(unittest.TestCase):
    def _client(self, outcomes):
        transport, _, _ = _transport(outcomes)
        return VaultCoinGeckoClient(transport=transport)

    def test_token_info_401_returns_none(self):
        client = self._client([_http_error(401)])
        with mock.patch.object(vault_mod.time, "sleep", lambda s: None):
            self.assertIsNone(client.get_token_info("solana", "SomeToken"))

    def test_new_pools_parsed_from_payload(self):
        payload = {
            "data": [{
                "id": "solana_PoolAddr1",
                "type": "pool",
                "attributes": {
                    "address": "PoolAddr1",
                    "name": "TOK / SOL",
                    "pool_created_at": "2026-12-02T00:00:00Z",
                    "reserve_in_usd": "25000.50",
                    "transactions": {"h24": {"buys": 40, "sells": 30,
                                             "buyers": 25, "sellers": 20}},
                    "volume_usd": {"h24": "12000"},
                },
                "relationships": {
                    "base_token": {"data": {"id": "solana_TokenAddr1"}},
                    "quote_token": {"data": {"id": "solana_So111"}},
                    "dex": {"data": {"id": "raydium"}},
                },
            }],
            "included": [{
                "type": "token",
                "attributes": {"address": "TokenAddr1", "symbol": "TOK"},
            }],
        }
        client = self._client([_FakeResponse(payload)])
        (pool,) = client.get_new_pools("solana")
        self.assertEqual(pool.address, "PoolAddr1")
        self.assertEqual(pool.base_token_address, "TokenAddr1")
        self.assertEqual(pool.base_token_symbol, "TOK")
        self.assertEqual(pool.reserve_in_usd, 25000.50)
        self.assertEqual(pool.txns_h24_total, 70)

    def test_make_client_selects_vault(self):
        sentinel = object()
        with mock.patch.object(client_mod, "VaultCoinGeckoClient",
                               return_value=sentinel) as cls:
            self.assertIs(make_client(transport="vault"), sentinel)
            cls.assert_called_once_with()

    def test_megafilter_filters_foreign_networks(self):
        # The live megafilter endpoint ignores network_ids (Day 3 finding),
        # so the client must drop non-solana items itself.
        def item(net, addr):
            return {"id": f"{net}_{addr}", "type": "pool",
                    "attributes": {"address": addr, "name": "T / SOL",
                                   "reserve_in_usd": "20000"},
                    "relationships": {
                        "base_token": {"data": {"id": f"{net}_Tok{addr}"}},
                        "quote_token": {"data": {"id": f"{net}_Q"}},
                        "dex": {"data": {"id": "raydium"}}}}
        payload = {"data": [item("solana", "SolPool1"), item("eth", "0xEthPool"),
                            item("bsc", "0xBscPool")],
                   "included": []}
        client = self._client([_FakeResponse(payload)])
        pools = client.get_megafilter_pools("solana", min_reserve_in_usd=10000)
        self.assertEqual([p.address for p in pools], ["SolPool1"])


if __name__ == "__main__":
    unittest.main()
