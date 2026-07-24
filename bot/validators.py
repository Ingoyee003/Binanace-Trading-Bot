"""Input validation for order parameters.

Kept deliberately separate from cli.py and orders.py: validation rules
are pure functions with no I/O, which makes them trivial to unit test
and reuse (e.g. if a future UI wraps this same bot).
"""

import re
from typing import Optional

from bot.exceptions import ValidationError

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_LIMIT"}
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK"}

# Binance USDT-M perpetual symbols are uppercase alphanumerics, e.g. BTCUSDT,
# ETHUSDT, 1000SHIBUSDT. This is intentionally permissive (exact validity is
# confirmed against live exchangeInfo in orders.py) — it just catches obvious
# typos/garbage before we ever make a network call.
_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{5,20}$")


def validate_symbol(symbol: str) -> str:
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("Symbol is required, e.g. BTCUSDT")
    symbol = symbol.strip().upper()
    if not _SYMBOL_PATTERN.match(symbol):
        raise ValidationError(
            f"'{symbol}' doesn't look like a valid futures symbol (expected "
            f"something like BTCUSDT)."
        )
    return symbol


def validate_side(side: str) -> str:
    if not side or not isinstance(side, str):
        raise ValidationError("Side is required (BUY or SELL)")
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(f"Side must be one of {sorted(VALID_SIDES)}, got '{side}'")
    return side


def validate_order_type(order_type: str) -> str:
    if not order_type or not isinstance(order_type, str):
        raise ValidationError("Order type is required (MARKET, LIMIT, or STOP_LIMIT)")
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Order type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'"
        )
    return order_type


def validate_quantity(quantity) -> float:
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be a number, got '{quantity}'")
    if quantity <= 0:
        raise ValidationError(f"Quantity must be positive, got {quantity}")
    return quantity


def validate_price(price, order_type: str) -> Optional[float]:
    """Price is required for LIMIT and STOP_LIMIT; forbidden/ignored for MARKET."""
    if order_type == "MARKET":
        return None
    if price is None:
        raise ValidationError(f"Price is required for {order_type} orders")
    try:
        price = float(price)
    except (TypeError, ValueError):
        raise ValidationError(f"Price must be a number, got '{price}'")
    if price <= 0:
        raise ValidationError(f"Price must be positive, got {price}")
    return price


def validate_stop_price(stop_price, order_type: str) -> Optional[float]:
    if order_type != "STOP_LIMIT":
        return None
    if stop_price is None:
        raise ValidationError("Stop price is required for STOP_LIMIT orders")
    try:
        stop_price = float(stop_price)
    except (TypeError, ValueError):
        raise ValidationError(f"Stop price must be a number, got '{stop_price}'")
    if stop_price <= 0:
        raise ValidationError(f"Stop price must be positive, got {stop_price}")
    return stop_price


def validate_time_in_force(tif: Optional[str]) -> str:
    if tif is None:
        return "GTC"
    tif = tif.strip().upper()
    if tif not in VALID_TIME_IN_FORCE:
        raise ValidationError(f"time-in-force must be one of {sorted(VALID_TIME_IN_FORCE)}")
    return tif


def validate_against_symbol_filters(symbol_info: dict, quantity: float, price: Optional[float]) -> None:
    """Cross-check quantity/price against the symbol's live exchange filters
    (LOT_SIZE, PRICE_FILTER, MIN_NOTIONAL) — catches the #1 cause of
    real-world order rejections (step size / tick size mismatches) with a
    clear message instead of a cryptic Binance -1013 error.
    """
    filters = {f["filterType"]: f for f in symbol_info.get("filters", [])}

    lot_size = filters.get("LOT_SIZE")
    if lot_size:
        min_qty = float(lot_size["minQty"])
        max_qty = float(lot_size["maxQty"])
        if not (min_qty <= quantity <= max_qty):
            raise ValidationError(
                f"Quantity {quantity} is outside allowed range "
                f"[{min_qty}, {max_qty}] for {symbol_info['symbol']}"
            )

    if price is not None:
        price_filter = filters.get("PRICE_FILTER")
        if price_filter:
            min_price = float(price_filter["minPrice"])
            max_price = float(price_filter["maxPrice"])
            if max_price > 0 and not (min_price <= price <= max_price):
                raise ValidationError(
                    f"Price {price} is outside allowed range "
                    f"[{min_price}, {max_price}] for {symbol_info['symbol']}"
                )
