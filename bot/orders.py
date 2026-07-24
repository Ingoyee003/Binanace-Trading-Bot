"""Order placement logic — the layer between the CLI and the raw REST client.

Responsibilities:
    - translate validated CLI input into a Binance order payload
    - print a clear request summary before sending
    - print a clear, structured response summary after sending
    - log every attempt, success, and failure
"""

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from bot.client import BinanceFuturesTestnetClient
from bot.exceptions import APIRequestError, NetworkError, ValidationError
from bot.validators import validate_against_symbol_filters

logger = logging.getLogger("trading_bot")


@dataclass
class OrderRequest:
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: str = "GTC"

    def to_binance_params(self) -> Dict[str, Any]:
        # Binance's own "type" field uses STOP for a stop-limit futures
        # order; we keep our friendlier STOP_LIMIT name at the CLI/validator
        # layer and translate here, at the boundary.
        binance_type = {"MARKET": "MARKET", "LIMIT": "LIMIT", "STOP_LIMIT": "STOP"}[self.order_type]

        params: Dict[str, Any] = {
            "symbol": self.symbol,
            "side": self.side,
            "type": binance_type,
            "quantity": self.quantity,
        }
        if self.order_type in ("LIMIT", "STOP_LIMIT"):
            params["price"] = self.price
            params["timeInForce"] = self.time_in_force
        if self.order_type == "STOP_LIMIT":
            params["stopPrice"] = self.stop_price
        return params


class OrderManager:
    """High-level order operations used by the CLI."""

    def __init__(self, client: BinanceFuturesTestnetClient, skip_exchange_check: bool = False):
        self.client = client
        self.skip_exchange_check = skip_exchange_check

    def place_order(self, request: OrderRequest) -> Dict[str, Any]:
        self._print_request_summary(request)
        logger.info(
            "ORDER REQUEST | symbol=%s side=%s type=%s qty=%s price=%s stop=%s tif=%s",
            request.symbol, request.side, request.order_type, request.quantity,
            request.price, request.stop_price, request.time_in_force,
        )

        if not self.skip_exchange_check:
            self._validate_against_live_filters(request)

        params = request.to_binance_params()

        try:
            response = self.client.place_order(**params)
        except APIRequestError as exc:
            logger.error("ORDER FAILED (API error): %s", exc)
            self._print_failure(str(exc))
            raise
        except NetworkError as exc:
            logger.error("ORDER FAILED (network error): %s", exc)
            self._print_failure(str(exc))
            raise

        logger.info("ORDER SUCCEEDED | response=%s", response)
        self._print_response_summary(response)
        return response

    def _validate_against_live_filters(self, request: OrderRequest) -> None:
        symbol_info = self.client.get_symbol_filters(request.symbol)
        if symbol_info is None:
            raise ValidationError(
                f"Symbol '{request.symbol}' was not found on Binance Futures "
                f"Testnet. Check spelling (e.g. BTCUSDT)."
            )
        if symbol_info.get("status") != "TRADING":
            raise ValidationError(
                f"Symbol '{request.symbol}' is not currently in TRADING status "
                f"on the testnet (status={symbol_info.get('status')})."
            )
        validate_against_symbol_filters(symbol_info, request.quantity, request.price)

    # ------------------------------------------------------------------ #
    # Console output — separate from logging on purpose: logs are for
    # audit/debugging, this is the human-facing summary.
    # ------------------------------------------------------------------ #
    @staticmethod
    def _print_request_summary(request: OrderRequest) -> None:
        print("\n" + "=" * 52)
        print(" ORDER REQUEST")
        print("=" * 52)
        print(f"  Symbol      : {request.symbol}")
        print(f"  Side        : {request.side}")
        print(f"  Type        : {request.order_type}")
        print(f"  Quantity    : {request.quantity}")
        if request.price is not None:
            print(f"  Price       : {request.price}")
        if request.stop_price is not None:
            print(f"  Stop Price  : {request.stop_price}")
        if request.order_type in ("LIMIT", "STOP_LIMIT"):
            print(f"  TimeInForce : {request.time_in_force}")
        print("=" * 52)

    @staticmethod
    def _print_response_summary(response: Dict[str, Any]) -> None:
        print("\n" + "-" * 52)
        print(" ORDER RESPONSE")
        print("-" * 52)
        print(f"  Order ID     : {response.get('orderId')}")
        print(f"  Status       : {response.get('status')}")
        print(f"  Executed Qty : {response.get('executedQty', 'N/A')}")
        avg_price = response.get("avgPrice")
        if avg_price is not None:
            print(f"  Avg Price    : {avg_price}")
        print("-" * 52)
        print("  ✅ SUCCESS — order accepted by Binance Futures Testnet")
        print("-" * 52 + "\n")

    @staticmethod
    def _print_failure(message: str) -> None:
        print("\n" + "-" * 52)
        print("  ❌ FAILURE — order was not placed")
        print(f"  Reason: {message}")
        print("-" * 52 + "\n")
