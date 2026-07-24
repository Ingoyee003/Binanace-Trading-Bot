"""Custom exceptions for the trading bot.

Keeping these separate (rather than raising bare Exception / ValueError
everywhere) lets the CLI layer catch precisely what it expects and print
clean, user-facing error messages instead of raw tracebacks.
"""


class TradingBotError(Exception):
    """Base class for all trading bot errors."""


class ValidationError(TradingBotError):
    """Raised when user-supplied CLI input fails validation."""


class APIRequestError(TradingBotError):
    """Raised when Binance responds with an error payload (4xx/5xx with a
    Binance error code/message body)."""

    def __init__(self, message: str, code: int = None, status_code: int = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class NetworkError(TradingBotError):
    """Raised on connection failures, timeouts, or DNS errors — i.e.
    problems that happened before we ever got a response from Binance."""
