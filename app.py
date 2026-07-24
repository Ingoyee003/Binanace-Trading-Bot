"""Streamlit UI for the Binance Futures Testnet Trading Bot.

Run with:
    streamlit run app.py

This is a thin presentation layer only — it reuses the exact same
bot.client / bot.orders / bot.validators modules as the CLI, so the UI and
the CLI can never drift out of sync in behavior. No trading logic lives in
this file.
"""

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from bot.client import BinanceFuturesTestnetClient
from bot.exceptions import APIRequestError, NetworkError, ValidationError
from bot.logging_config import LOG_FILE, setup_logging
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

load_dotenv()
setup_logging()

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"

st.set_page_config(page_title="Futures Testnet Trading Bot", page_icon="📈", layout="centered")


# --------------------------------------------------------------------------- #
# Client (cached in session so we don't rebuild it on every widget interaction)
# --------------------------------------------------------------------------- #
def get_client(api_key: str, api_secret: str, base_url: str):
    key = (api_key, api_secret, base_url)
    if st.session_state.get("_client_key") != key:
        st.session_state["_client_key"] = key
        st.session_state["_client"] = BinanceFuturesTestnetClient(
            api_key=api_key, api_secret=api_secret, base_url=base_url
        )
    return st.session_state["_client"]


# --------------------------------------------------------------------------- #
# Sidebar — credentials
# --------------------------------------------------------------------------- #
st.sidebar.title("🔑 Testnet Credentials")
st.sidebar.caption("Loaded from .env by default. You can override below for this session only.")

api_key = st.sidebar.text_input(
    "API Key", value=os.environ.get("BINANCE_TESTNET_API_KEY", ""), type="password"
)
api_secret = st.sidebar.text_input(
    "API Secret", value=os.environ.get("BINANCE_TESTNET_API_SECRET", ""), type="password"
)
base_url = st.sidebar.text_input("Base URL", value=DEFAULT_BASE_URL)

st.sidebar.markdown("---")
st.sidebar.caption(
    "No testnet keys yet? Generate them at "
    "[testnet.binancefuture.com](https://testnet.binancefuture.com)"
)

st.title("📈 Binance Futures Testnet Trading Bot")
st.caption("Place MARKET, LIMIT, and STOP-LIMIT orders on Binance USDT-M Futures Testnet.")

if not api_key or not api_secret:
    st.warning("Enter your Testnet API key and secret in the sidebar to get started.")
    st.stop()

try:
    client = get_client(api_key, api_secret, base_url)
except ValueError as exc:
    st.error(str(exc))
    st.stop()


tab_order, tab_account, tab_logs = st.tabs(["🛒 Place Order", "💰 Account", "📜 Logs"])


# --------------------------------------------------------------------------- #
# Tab 1 — Place Order
# --------------------------------------------------------------------------- #
with tab_order:
    with st.form("order_form"):
        col1, col2 = st.columns(2)
        with col1:
            symbol_input = st.text_input("Symbol", value="BTCUSDT", help="e.g. BTCUSDT, ETHUSDT")
            side_input = st.selectbox("Side", ["BUY", "SELL"])
            order_type_input = st.selectbox("Order Type", ["MARKET", "LIMIT", "STOP_LIMIT"])
        with col2:
            quantity_input = st.text_input("Quantity", value="0.01")
            price_input = st.text_input(
                "Price", value="", disabled=(order_type_input == "MARKET"),
                help="Required for LIMIT and STOP_LIMIT",
            )
            stop_price_input = st.text_input(
                "Stop Price", value="", disabled=(order_type_input != "STOP_LIMIT"),
                help="Required for STOP_LIMIT only",
            )

        time_in_force_input = st.selectbox(
            "Time In Force", ["GTC", "IOC", "FOK"],
            disabled=(order_type_input == "MARKET"),
        )
        skip_check = st.checkbox(
            "Skip live exchange-rules check (faster, less safe)", value=False
        )

        submitted = st.form_submit_button("🚀 Place Order", use_container_width=True)

    if submitted:
        try:
            symbol = validate_symbol(symbol_input)
            side = validate_side(side_input)
            order_type = validate_order_type(order_type_input)
            quantity = validate_quantity(quantity_input)
            price = validate_price(price_input or None, order_type)
            stop_price = validate_stop_price(stop_price_input or None, order_type)
            time_in_force = validate_time_in_force(time_in_force_input)
        except ValidationError as exc:
            st.error(f"❌ Invalid input: {exc}")
        else:
            request = OrderRequest(
                symbol=symbol, side=side, order_type=order_type, quantity=quantity,
                price=price, stop_price=stop_price, time_in_force=time_in_force,
            )
            manager = OrderManager(client, skip_exchange_check=skip_check)

            with st.spinner(f"Sending {order_type} {side} order for {symbol}..."):
                try:
                    response = manager.place_order(request)
                except (ValidationError, APIRequestError, NetworkError) as exc:
                    st.error(f"❌ Order failed: {exc}")
                else:
                    st.success("✅ Order accepted by Binance Futures Testnet")
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Order ID", response.get("orderId", "N/A"))
                    m2.metric("Status", response.get("status", "N/A"))
                    m3.metric("Executed Qty", response.get("executedQty", "N/A"))
                    m4.metric("Avg Price", response.get("avgPrice", response.get("price", "N/A")))
                    with st.expander("Raw API response"):
                        st.json(response)


# --------------------------------------------------------------------------- #
# Tab 2 — Account
# --------------------------------------------------------------------------- #
with tab_account:
    if st.button("🔄 Refresh Account Info"):
        try:
            account = client.get_account_info()
        except (APIRequestError, NetworkError) as exc:
            st.error(f"❌ Could not fetch account info: {exc}")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Wallet Balance", f"{account.get('totalWalletBalance', 'N/A')} USDT")
            c2.metric("Available Balance", f"{account.get('availableBalance', 'N/A')} USDT")
            c3.metric("Unrealized PnL", f"{account.get('totalUnrealizedProfit', 'N/A')} USDT")
            with st.expander("Raw account response"):
                st.json(account)
    else:
        st.info("Click 'Refresh Account Info' to fetch your live testnet balance.")


# --------------------------------------------------------------------------- #
# Tab 3 — Logs
# --------------------------------------------------------------------------- #
with tab_logs:
    st.caption(f"Live tail of `{os.path.relpath(LOG_FILE)}` — every request/response/error is recorded here.")
    if st.button("🔄 Refresh Logs"):
        pass  # button click alone triggers a rerun, which re-reads the file below

    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        st.code("".join(lines[-100:]) or "Log file is empty.", language="log")
    else:
        st.info("No log file yet — place an order or refresh account info to generate one.")

    st.caption(f"Last checked: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
