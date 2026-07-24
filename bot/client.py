"""Thin, dependency-light REST client for Binance Futures Testnet (USDT-M).

Implemented as direct signed REST calls (requests + hmac) rather than
wrapping python-binance. This is a deliberate choice: it keeps the
dependency footprint tiny, makes the signing/timestamp mechanics fully
visible and auditable, and avoids being at the mercy of an upstream
wrapper library's release cadence for a brand-new endpoint.

Only the endpoints this bot actually needs are implemented:
    - GET  /fapi/v1/time          (server time, for clock sync / sanity check)
    - GET  /fapi/v1/exchangeInfo  (symbol trading rules, used for validation)
    - GET  /fapi/v2/account       (account snapshot, used by --check-account)
    - POST /fapi/v1/order         (place an order)
    - GET  /fapi/v1/order         (query an order's status)
"""

import hashlib
import hmac
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from bot.exceptions import APIRequestError, NetworkError

logger = logging.getLogger("trading_bot")

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds
RECV_WINDOW = 5000  # ms — Binance's tolerance for request latency/clock drift


class BinanceFuturesTestnetClient:
    """Minimal signed REST client for Binance USDT-M Futures Testnet."""

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        if not api_key or not api_secret:
            raise ValueError(
                "API key and secret are required. Set BINANCE_TESTNET_API_KEY "
                "and BINANCE_TESTNET_API_SECRET (see .env.example)."
            )
        self.api_key = api_key
        self.api_secret = api_secret.encode()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    # ------------------------------------------------------------------ #
    # Low-level request plumbing
    # ------------------------------------------------------------------ #
    def _sign(self, params: Dict[str, Any]) -> str:
        query_string = urlencode(params, doseq=True)
        signature = hmac.new(self.api_secret, query_string.encode(), hashlib.sha256).hexdigest()
        return signature

    def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        params = dict(params or {})

        if signed:
            params["timestamp"] = int(time.time() * 1000)
            params["recvWindow"] = RECV_WINDOW
            params["signature"] = self._sign(params)

        logger.info("REQUEST %s %s | params=%s", method, endpoint, _redact(params))

        try:
            response = self.session.request(
                method=method, url=url, params=params, timeout=self.timeout
            )
        except requests.exceptions.Timeout as exc:
            logger.error("NETWORK TIMEOUT calling %s: %s", endpoint, exc)
            raise NetworkError(f"Request to {endpoint} timed out after {self.timeout}s") from exc
        except requests.exceptions.ConnectionError as exc:
            logger.error("NETWORK ERROR calling %s: %s", endpoint, exc)
            raise NetworkError(f"Could not connect to {self.base_url}: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("REQUEST FAILED calling %s: %s", endpoint, exc)
            raise NetworkError(f"Unexpected network failure calling {endpoint}: {exc}") from exc

        return self._handle_response(response, endpoint)

    def _handle_response(self, response: requests.Response, endpoint: str) -> Dict[str, Any]:
        try:
            payload = response.json()
        except ValueError:
            payload = {"raw": response.text}

        if response.ok:
            logger.info("RESPONSE %s | status=%s | body=%s", endpoint, response.status_code, payload)
            return payload

        # Binance error payloads look like: {"code": -2010, "msg": "..."}
        code = payload.get("code") if isinstance(payload, dict) else None
        msg = payload.get("msg") if isinstance(payload, dict) else str(payload)
        logger.error(
            "API ERROR %s | http_status=%s | code=%s | msg=%s",
            endpoint, response.status_code, code, msg,
        )
        raise APIRequestError(
            f"Binance API error on {endpoint}: {msg} (code={code})",
            code=code,
            status_code=response.status_code,
        )

    # ------------------------------------------------------------------ #
    # Public endpoints
    # ------------------------------------------------------------------ #
    def get_server_time(self) -> Dict[str, Any]:
        return self._request("GET", "/fapi/v1/time")

    def get_exchange_info(self) -> Dict[str, Any]:
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def get_symbol_filters(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Return the exchangeInfo entry for one symbol, or None if unknown."""
        info = self.get_exchange_info()
        for entry in info.get("symbols", []):
            if entry.get("symbol") == symbol.upper():
                return entry
        return None

    # ------------------------------------------------------------------ #
    # Signed (account/trade) endpoints
    # ------------------------------------------------------------------ #
    def get_account_info(self) -> Dict[str, Any]:
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(self, **order_params: Any) -> Dict[str, Any]:
        """POST /fapi/v1/order — order_params are passed through as-is
        (symbol, side, type, quantity, price, timeInForce, stopPrice, ...).
        None values are stripped so we never send e.g. price=None on a
        MARKET order.
        """
        clean_params = {k: v for k, v in order_params.items() if v is not None}
        return self._request("POST", "/fapi/v1/order", params=clean_params, signed=True)

    def get_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        return self._request(
            "GET", "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )


def _redact(params: Dict[str, Any]) -> Dict[str, Any]:
    """Never write the signature to the log file — it's a secret-derived
    value and there's no reason to persist it."""
    redacted = dict(params)
    if "signature" in redacted:
        redacted["signature"] = "***REDACTED***"
    return redacted
