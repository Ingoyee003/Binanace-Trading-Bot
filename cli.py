#!/usr/bin/env python3
"""CLI entry point for the Binance Futures Testnet trading bot.

Usage examples:

    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

    python cli.py --symbol BTCUSDT --side SELL --type LIMIT \\
        --quantity 0.01 --price 60000 --time-in-force GTC

    python cli.py --symbol ETHUSDT --side BUY --type STOP_LIMIT \\
        --quantity 0.1 --price 3200 --stop-price 3180

    python cli.py --check-account
"""

import argparse
import os
import sys

from dotenv import load_dotenv

from bot.client import BinanceFuturesTestnetClient
from bot.exceptions import APIRequestError, NetworkError, TradingBotError, ValidationError
from bot.logging_config import setup_logging
from bot.orders import OrderManager, OrderRequest
from bot.validators import (
    validate_order_type,
    validate_price,
    validate_quantity,
    validate_side,
    validate_stop_price,
    validate_symbol,
    validate_time_in_force,
)

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading-bot",
        description="Place MARKET / LIMIT / STOP_LIMIT orders on Binance Futures Testnet (USDT-M).",
    )
    parser.add_argument("--symbol", help="Trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", help="BUY or SELL")
    parser.add_argument("--type", dest="order_type", help="MARKET, LIMIT, or STOP_LIMIT")
    parser.add_argument("--quantity", help="Order quantity (base asset units)")
    parser.add_argument("--price", help="Limit price (required for LIMIT / STOP_LIMIT)")
    parser.add_argument(
        "--stop-price", dest="stop_price", help="Stop trigger price (required for STOP_LIMIT)"
    )
    parser.add_argument(
        "--time-in-force", dest="time_in_force", default="GTC",
        help="GTC, IOC, or FOK (default: GTC; ignored for MARKET)",
    )
    parser.add_argument(
        "--skip-exchange-check", action="store_true",
        help="Skip the live exchangeInfo lookup (faster, but no LOT_SIZE/PRICE_FILTER pre-check)",
    )
    parser.add_argument(
        "--check-account", action="store_true",
        help="Instead of placing an order, print account balance/position summary and exit",
    )
    parser.add_argument(
        "--base-url", default=None,
        help=f"Override API base URL (default: {DEFAULT_BASE_URL})",
    )
    return parser


def resolve_credentials() -> tuple:
    load_dotenv()
    api_key = os.environ.get("BINANCE_TESTNET_API_KEY")
    api_secret = os.environ.get("BINANCE_TESTNET_API_SECRET")
    return api_key, api_secret


def run_check_account(client: BinanceFuturesTestnetClient) -> int:
    try:
        account = client.get_account_info()
    except (APIRequestError, NetworkError) as exc:
        print(f"❌ Could not fetch account info: {exc}")
        return 1

    print("\n" + "=" * 52)
    print(" ACCOUNT SUMMARY (Testnet)")
    print("=" * 52)
    print(f"  Total Wallet Balance : {account.get('totalWalletBalance', 'N/A')} USDT")
    print(f"  Available Balance    : {account.get('availableBalance', 'N/A')} USDT")
    print(f"  Total Unrealized PnL : {account.get('totalUnrealizedProfit', 'N/A')} USDT")
    print("=" * 52 + "\n")
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logger = setup_logging()

    api_key, api_secret = resolve_credentials()
    try:
        client = BinanceFuturesTestnetClient(
            api_key=api_key,
            api_secret=api_secret,
            base_url=args.base_url or DEFAULT_BASE_URL,
        )
    except ValueError as exc:
        print(f"❌ Configuration error: {exc}")
        return 1

    if args.check_account:
        return run_check_account(client)

    # --- Validate CLI input for an order placement ---
    try:
        if not all([args.symbol, args.side, args.order_type, args.quantity]):
            parser.error(
                "--symbol, --side, --type, and --quantity are required "
                "(or use --check-account)"
            )

        symbol = validate_symbol(args.symbol)
        side = validate_side(args.side)
        order_type = validate_order_type(args.order_type)
        quantity = validate_quantity(args.quantity)
        price = validate_price(args.price, order_type)
        stop_price = validate_stop_price(args.stop_price, order_type)
        time_in_force = validate_time_in_force(args.time_in_force)
    except ValidationError as exc:
        logger.warning("VALIDATION FAILED: %s", exc)
        print(f"❌ Invalid input: {exc}")
        return 1

    request = OrderRequest(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        time_in_force=time_in_force,
    )

    manager = OrderManager(client, skip_exchange_check=args.skip_exchange_check)

    try:
        manager.place_order(request)
        return 0
    except (ValidationError, APIRequestError, NetworkError) as exc:
        logger.error("ORDER NOT PLACED: %s", exc)
        return 1
    except TradingBotError as exc:
        logger.error("UNEXPECTED BOT ERROR: %s", exc)
        print(f"❌ Unexpected error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
