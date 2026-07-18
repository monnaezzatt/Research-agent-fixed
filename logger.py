"""
utils/logger.py
----------------
Centralized logging setup. Every agent class gets its own named logger
(via get_logger(__name__)-style calls) so log lines are traceable to
the component that emitted them, but all logs share the same format,
file handler, and rotation policy.
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

import config


def get_logger(name: str) -> logging.Logger:
    """
    Create (or retrieve) a configured logger.

    Each call with the same `name` returns the same logger instance,
    so it's safe to call this at the top of every module without
    duplicating handlers.
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        # Already configured (e.g. module imported more than once)
        return logger

    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler: INFO and above, so the terminal stays readable
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # File handler: DEBUG and above, full detail, rotated at 2MB
    log_path = os.path.join(config.LOG_DIR, "agent.log")
    file_handler = RotatingFileHandler(
        log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger