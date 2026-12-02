"""Live-client retry tests (stubbed session — no network).

The keyless public API intermittently returns 401 on pool-list endpoints
when the shared-IP quota is hot; those calls must back off and retry, while
a token-info 401 is the permanent key-gated answer and must surface at once.
"""

import unittest
from unittest import mock

import requests

from poolsout import client as client_mod
from poolsout.client import CoinGeckoClient


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} stubbed")


class _Session:
    def __init__(self, responses):
        self._responses = list(responses)
        self.headers = {}
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self._responses.pop(0)


class TestRetry(unittest.TestCase):
    def _client(self, responses):
        client = CoinGeckoClient(api_key=None)
        client.session = _Session(responses)
        return client

    def test_new_pools_retries_401_then_succeeds(self):
        payload = {"data": [], "included": []}
        client = self._client([_Resp(401), _Resp(401), _Resp(200, payload)])
        with mock.patch.object(client_mod.time, "sleep", lambda s: None):
            pools = client.get_new_pools("solana")
        self.assertEqual(pools, [])
        self.assertEqual(client.session.calls, 3)

    def test_token_info_401_surfaces_immediately(self):
        client = self._client([_Resp(401)])
        with mock.patch.object(client_mod.time, "sleep", lambda s: None):
            info = client.get_token_info("solana", "SomeToken")
        self.assertIsNone(info)
        self.assertEqual(client.session.calls, 1)

    def test_new_pools_gives_up_after_eight_attempts(self):
        client = self._client([_Resp(401)] * 8)
        with mock.patch.object(client_mod.time, "sleep", lambda s: None):
            with self.assertRaises(requests.HTTPError):
                client.get_new_pools("solana")
        self.assertEqual(client.session.calls, 8)


if __name__ == "__main__":
    unittest.main()
