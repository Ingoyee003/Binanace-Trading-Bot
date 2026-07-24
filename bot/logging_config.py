"""Logging configuration for the trading bot.

Every API request, response, validation failure, and order outcome is
logged to a rotating file (so logs don't grow unbounded across a long
trading session) as well as echoed to the console at INFO level.

Design choice: a dedicated logger named "trading_bot" (not the root
logger) so this package plays nicely if it's ever imported into a larger
application that has its own logging setup.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
LOG_FILE = os.path.join(LOG_DIR, "trading_bot.log")

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(log_file: str = LOG_FILE, level: int = logging.INFO) -> logging.Logger:
    """Configure and return the shared 'trading_bot' logger.

    Safe to call multiple times (e.g. once per CLI invocation) — it won't
    stack duplicate handlers.
    """
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logger = logging.getLogger("trading_bot")
    logger.setLevel(level)

    if logger.handlers:
        # Already configured (e.g. re-entrant call, or imported in tests)
        return logger

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # Rotate at 2MB, keep 5 backups — plenty for a trading session, never
    # silently fills up a disk.
    file_handler = RotatingFileHandler(
        log_file, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False

    return logger
