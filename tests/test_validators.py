"""Unit tests for bot.validators.

Run with:  python -m pytest tests/ -v
These require no network access and no API keys — they exercise pure
input-validation logic only.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from bot.exceptions import ValidationError
from bot.validators import (
    validate_order_type,
    validate_price,
    validate_quantity,
    validate_side,
    validate_stop_price,
    validate_symbol,
    validate_time_in_force,
)


def test_validate_symbol_accepts_valid():
    assert validate_symbol("btcusdt") == "BTCUSDT"


def test_validate_symbol_rejects_empty():
    with pytest.raises(ValidationError):
        validate_symbol("")


def test_validate_symbol_rejects_garbage():
    with pytest.raises(ValidationError):
        validate_symbol("$$$")


def test_validate_side_normalizes_case():
    assert validate_side("buy") == "BUY"
    assert validate_side("SELL") == "SELL"


def test_validate_side_rejects_invalid():
    with pytest.raises(ValidationError):
        validate_side("HOLD")


def test_validate_order_type_accepts_known_types():
    assert validate_order_type("market") == "MARKET"
    assert validate_order_type("LIMIT") == "LIMIT"
    assert validate_order_type("stop_limit") == "STOP_LIMIT"


def test_validate_order_type_rejects_unknown():
    with pytest.raises(ValidationError):
        validate_order_type("ICEBERG")


def test_validate_quantity_accepts_positive_number():
    assert validate_quantity("0.01") == 0.01


def test_validate_quantity_rejects_zero_and_negative():
    with pytest.raises(ValidationError):
        validate_quantity(0)
    with pytest.raises(ValidationError):
        validate_quantity(-5)


def test_validate_quantity_rejects_non_numeric():
    with pytest.raises(ValidationError):
        validate_quantity("abc")


def test_validate_price_required_for_limit():
    with pytest.raises(ValidationError):
        validate_price(None, "LIMIT")


def test_validate_price_ignored_for_market():
    assert validate_price(None, "MARKET") is None
    assert validate_price("99999", "MARKET") is None  # MARKET ignores price entirely


def test_validate_price_rejects_negative():
    with pytest.raises(ValidationError):
        validate_price(-100, "LIMIT")


def test_validate_stop_price_required_for_stop_limit():
    with pytest.raises(ValidationError):
        validate_stop_price(None, "STOP_LIMIT")


def test_validate_stop_price_not_required_elsewhere():
    assert validate_stop_price(None, "MARKET") is None
    assert validate_stop_price(None, "LIMIT") is None


def test_validate_time_in_force_defaults_to_gtc():
    assert validate_time_in_force(None) == "GTC"


def test_validate_time_in_force_rejects_invalid():
    with pytest.raises(ValidationError):
        validate_time_in_force("YOLO")
