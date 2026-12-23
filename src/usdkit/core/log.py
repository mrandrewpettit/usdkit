"""Logging for usdkit; every logger lives under the "usdkit" namespace."""

from __future__ import annotations

import logging
import sys

ROOT_LOGGER = "usdkit"


def get_logger(name: str) -> logging.Logger:
    """Logger for a module, e.g. get_logger(__name__) inside usdkit."""
    if not name.startswith(ROOT_LOGGER):
        name = f"{ROOT_LOGGER}.{name}"
    return logging.getLogger(name)


def configure(level: int = logging.INFO) -> None:
    """Show usdkit messages as "[usdkit] message" once, without touching other loggers."""
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(level)
    if not any(getattr(handler, "_usdkit", False) for handler in logger.handlers):
        # stdout: Maya's Script Editor shows stderr like errors
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("[usdkit] %(message)s"))
        handler._usdkit = True
        logger.addHandler(handler)
        logger.propagate = False
