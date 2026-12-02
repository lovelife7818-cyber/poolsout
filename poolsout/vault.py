"""Secure Vault transport for CoinGecko (optional, keyless-by-design).

PoolScout's standard live path reads a CoinGecko API key from the
``COINGECKO_API_KEY`` environment variable / ``.env`` file (see
``client.CoinGeckoClient``). This module is the alternative used by the
author's agent runtime: the Analyst key lives in Muse's Secure Vault as
the connector ``custom.coingecko`` and is *never readable* — not by this
code, not by the user-facing process.

How it works (the "surrogate" pattern):

- ``add_surrogate_to_request`` (from Muse's ``dynamic_credentials``
  helper) attaches an ``hsurr:*`` surrogate value in the
  ``x-cg-pro-api-key`` header of an outgoing ``urllib`` request.
- The runtime swaps the surrogate for the real key only on the approved
  outbound request, and only for the allowed CoinGecko hosts.
- No key material — real or otherwise — is ever stored in this project.

The transport is selected explicitly (``--vault`` CLI flag or
``POOLSCOUT_TRANSPORT=vault``); nothing here runs by default, and the
``dynamic_credentials`` import is lazy so the rest of PoolScout works on
any machine without the helper installed.
"""

from __future__ import annotations

import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

import requests  # imported for requests.HTTPError, the shared error type

from .config import PRO_BASE_URL

CREDENTIAL_NAME = "custom.coingecko"
ALLOWED_HOSTS = ["pro-api.coingecko.com", "api.coingecko.com"]
_HELPERS_DIR = "/opt/muse/skills/custom-connector-setup/bin"
USER_AGENT = "PoolScout/0.1 (Long Tail Hackathon)"

_helpers = None


def _load_helpers():
    """Import (once) Muse's dynamic-credential helpers."""
    global _helpers
    if _helpers is None:
        if _HELPERS_DIR not in sys.path:
            sys.path.insert(0, _HELPERS_DIR)
        from dynamic_credentials import add_surrogate_to_request, read_json_response
        _helpers = (add_surrogate_to_request, read_json_response)
    return _helpers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are refused, mirroring the connector helper's policy."""

    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


class VaultTransport:
    """GET JSON from the CoinGecko Pro API with the vault credential.

    ``surrogate_fn``, ``open_fn`` and ``json_reader`` are injectable so the
    request construction can be unit-tested with the surrogate mocked —
    no vault, no network.
    """

    def __init__(self, base_url: str = PRO_BASE_URL, timeout: int = 30,
                 surrogate_fn=None, open_fn=None, json_reader=None):
        self.base_url = base_url
        self.timeout = timeout
        self._surrogate_fn = surrogate_fn
        self._json_reader = json_reader
        if open_fn is None:
            opener = urllib.request.build_opener(_NoRedirect())
            open_fn = lambda req, timeout=None: opener.open(req, timeout=timeout)
        self._open_fn = open_fn

    def _helpers(self):
        if self._surrogate_fn is None or self._json_reader is None:
            add_surrogate, read_json = _load_helpers()
            if self._surrogate_fn is None:
                self._surrogate_fn = add_surrogate
            if self._json_reader is None:
                self._json_reader = read_json
        return self._surrogate_fn, self._json_reader

    def build_request(self, path: str, params: Optional[dict] = None) -> urllib.request.Request:
        """Build one authorised request (a fresh surrogate per request)."""
        add_surrogate, _ = self._helpers()
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
        add_surrogate(request, CREDENTIAL_NAME, allowed_hosts=ALLOWED_HOSTS)
        return request

    def get_json(self, path: str, params: Optional[dict] = None,
                 retry_unauthorized: bool = False) -> dict:
        """GET with the same retry contract as ``CoinGeckoClient._get``:
        patient 401 retries only when ``retry_unauthorized`` (pool-list
        endpoints), exponential backoff on 429/5xx, and HTTP errors raised
        as ``requests.HTTPError`` so callers handle both live clients
        uniformly."""
        attempts = 8 if retry_unauthorized else 4
        delay = 5.0
        for attempt in range(attempts):
            request = self.build_request(path, params)
            try:
                with self._open_fn(request, timeout=self.timeout) as response:
                    _, read_json = self._helpers()
                    return read_json(response)
            except urllib.error.HTTPError as exc:
                status = exc.code
                if retry_unauthorized and status == 401:
                    wait, retryable = 20.0, True
                elif status in (429, 500, 502, 503, 504):
                    wait, retryable = delay, True
                    delay *= 2
                else:
                    wait, retryable = 0.0, False
                if not retryable or attempt == attempts - 1:
                    raise requests.HTTPError(
                        f"{status} vault transport error for {path}") from exc
                time.sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover
