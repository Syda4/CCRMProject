"""Structured logging setup for FastAPI and background workers."""

import logging
import sys


def configure_logging(level: int = logging.INFO) -> None:
    """Configure consistent structured console logging for CCRM."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        stream=sys.stdout,
        force=True,
    )
