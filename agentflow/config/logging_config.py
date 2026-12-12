"""Centralized logging configuration safe for Streamlit reruns."""

from __future__ import annotations

import logging
import sys

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the root 'agentflow' logger without duplicating handlers across reruns.

    Args:
        level: Standard Python logging level name (e.g., 'DEBUG', 'INFO', 'WARNING').

    Returns:
        Configured package-level Logger instance.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger = logging.getLogger("agentflow")
    logger.setLevel(numeric_level)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
        logger.addHandler(handler)

    for handler in logger.handlers:
        handler.setLevel(numeric_level)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced child logger under 'agentflow'."""
    if name.startswith("agentflow"):
        return logging.getLogger(name)
    return logging.getLogger(f"agentflow.{name}")
