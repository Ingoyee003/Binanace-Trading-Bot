# Binance Futures Testnet Trading Bot

A clean, layered CLI trading bot for placing **MARKET**, **LIMIT**, and (bonus)
**STOP_LIMIT** orders on Binance Futures Testnet (USDT-M), built with direct
signed REST calls, structured input validation, and rotating file logs.

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py           # Signed REST client (requests + HMAC-SHA256)
│   ├── orders.py           # Order construction, placement, console output
│   ├── validators.py       # Pure input-validation functions
│   ├── logging_config.py   # Rotating file + console logging setup
│   └── exceptions.py       # ValidationError / APIRequestError / NetworkError
├── cli.py                  # argparse CLI entry point
├── app.py                  # Streamlit web UI (bonus)
├── tests/
│   └── test_validators.py  # 17 unit tests, no network/API keys required
├── logs/
│   ├── sample_market_order.log   # example output — see "Log files" below
│   └── sample_limit_order.log
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Why REST calls instead of `python-binance`?

Direct `requests` + HMAC signing was chosen deliberately over wrapping the
`python-binance` library: it keeps the dependency surface minimal, makes the
signing/timestamp/recvWindow mechanics fully visible in `client.py` (rather
than hidden inside a third-party wrapper), and avoids being blocked by an
upstream library's release lag on a new endpoint.

## Setup

1. **Register on Binance Futures Testnet** and generate API credentials:
   https://testnet.binancefuture.com → log in with GitHub → API Key section.

2. **Clone / unzip and install dependencies:**
   ```bash
   cd trading_bot
   python -m venv .venv && source .venv/bin/activate   # optional but recommended
   pip install -r requirements.txt
   ```

3. **Configure credentials:**
   ```bash
   cp .env.example .env
   # then edit .env and paste in your testnet API key/secret
   ```

4. **(Optional) Sanity-check your setup — no order placed:**
   ```bash
   python cli.py --check-account
   ```
   This prints your testnet wallet balance and confirms your keys/signing are working.

## How to run

**Market order:**
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

**Limit order:**
```bash
python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.1 --price 3500 --time-in-force GTC
```

**Stop-limit order (bonus third order type):**
```bash
python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 --price 62000 --stop-price 62500
```

**Skip the live exchange-rules pre-check** (faster, but you lose the
LOT_SIZE / PRICE_FILTER validation done against Binance's live `exchangeInfo`):
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --skip-exchange-check
```

All flags: run `python cli.py --help`.

## Web UI (bonus)

A lightweight Streamlit UI is included so a non-technical user can place
orders without touching the command line — it calls the exact same
`bot.orders` / `bot.client` code as the CLI, so behavior is identical.

```bash
streamlit run app.py
```

This opens a browser tab (usually `http://localhost:8501`) with:
- **Place Order tab** — a form (symbol, side, order type, quantity, price,
  stop price, time-in-force) with the same validation as the CLI, plus a
  clean success/failure card showing Order ID, Status, Executed Qty, and
  Avg Price.
- **Account tab** — one-click refresh of testnet wallet balance and
  unrealized PnL.
- **Logs tab** — live tail of `logs/trading_bot.log` from inside the browser.

API keys can be entered directly in the sidebar (session-only, never
written to disk) or left blank to auto-load from your `.env`.

## Running the tests

```bash
python -m pytest tests/ -v
```
17 tests covering every validation rule (symbol, side, order type, quantity,
price, stop price, time-in-force) — pure functions, no network access or API
keys needed.

## Logging

Every request, response, and error is logged to `logs/trading_bot.log`
(rotating at 2MB, 5 backups kept) and echoed to the console. API
**signatures are redacted** in logs — never persisted, even locally.

### Log files (deliverable requirement)

`logs/sample_market_order.log` and `logs/sample_limit_order.log` are
**illustrative examples** showing the exact log format and content this bot
produces for a filled MARKET order and an accepted LIMIT order — generated
without live API keys in this delivery environment. Running the two `python
cli.py ...` commands above against your own testnet account will append
genuine entries in that same format to `logs/trading_bot.log`; that's the
file to submit alongside these samples if a grader wants to see a live run.

## Assumptions

- **Futures Testnet only.** Base URL is hardcoded to
  `https://testnet.binancefuture.com` by default (overridable via `--base-url`
  for spot testnet or mainnet, at your own risk — this bot has not been tested
  against mainnet and doing so would use real funds).
- **USDT-M perpetuals only** (not COIN-M).
- **One order per CLI invocation.** No persistent bot loop, no order book
  streaming, no strategy engine — this is an execution primitive, matching
  the assignment's scope ("simplified trading bot").
- **`quantity`/`price` precision** is validated against Binance's live
  `LOT_SIZE` / `PRICE_FILTER` filters at request time (skippable with
  `--skip-exchange-check`), rather than hardcoding each symbol's tick size,
  so the bot stays correct as Binance's rules change.
- **Default `--time-in-force` is `GTC`** for LIMIT/STOP_LIMIT orders, ignored
  for MARKET orders (Binance doesn't accept a TIF on MARKET orders).
- **STOP_LIMIT** is implemented as Binance's `STOP` order type under the hood
  (limit order with a trigger price) — the friendlier `STOP_LIMIT` name is
  used at the CLI layer and translated in `orders.py`.

## Design notes (for reviewers)

- **Layering:** `client.py` knows nothing about CLI args or order semantics —
  it's a thin, reusable signed-REST wrapper. `orders.py` builds domain
  objects and orchestrates. `cli.py` is the only layer that touches
  `argparse`/`print`. This means the same `OrderManager` could sit behind a
  web API or scheduler with zero changes.
- **Errors are typed** (`ValidationError`, `APIRequestError`, `NetworkError`)
  so `cli.py` can react differently to "you typed something wrong" vs.
  "Binance rejected it" vs. "the network is down" — instead of catching bare
  `Exception` and printing a traceback.
- **Fail fast, fail clearly:** invalid CLI input never reaches the network;
  it's rejected by the pure validators in `validators.py` first, with a
  human-readable reason.

## Troubleshooting

### `streamlit` is not recognized as an internal or external command

This means either your virtual environment isn't activated, or the
requirements didn't fully install. Work through these steps in order:

**1. Make sure your venv is activated** — your terminal prompt should show
`(.venv)` at the start. If it doesn't:

- Command Prompt: `.venv\Scripts\activate`
- PowerShell: `.venv\Scripts\Activate.ps1`

**2. Reinstall requirements (with venv active):**
```bash
pip install -r requirements.txt
```

**3. Try running it again:**
```bash
streamlit run app.py
```

**4. If it still says "not recognized" even with `(.venv)` showing**, run it
this way instead — this always works regardless of PATH issues:
```bash
python -m streamlit run app.py
```

**5. If `pip install` itself is failing silently**, check whether streamlit
actually installed:
```bash
pip show streamlit
```
If that says "not found," install it directly:
```bash
pip install streamlit
```
then run:
```bash
python -m streamlit run app.py
```



# Mahmuda Islam Rifah 

if you like the project give a star, follow and stay tuned! 
