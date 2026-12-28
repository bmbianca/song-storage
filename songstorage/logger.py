"""Logging configuration for the SongStorage CLI application.

Sets up a package-level logger that writes detailed operational logs to
a file and surfaces errors cleanly to stderr without cluttering CLI
output.
"""

import logging
import sys
from pathlib import Path

from songstorage.config import DEFAULT_LOG_PATH

LOGGER_NAME = "songstorage"


def close_logger() -> None:
    """Close and detach all handlers from the application logger."""
    logger = logging.getLogger(LOGGER_NAME)
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)


def setup_logger(
    log_path: Path = DEFAULT_LOG_PATH,
    file_level: int = logging.INFO,
    console_level: int = logging.ERROR,
) -> logging.Logger:
    """Configure and return the main application logger.

    Creates a UTF-8 file handler for persistent logs and a stream
    handler (stderr) for console error reporting. Existing handlers are
    closed and removed before reconfiguring to prevent duplicate
    entries.

    Args:
        log_path: Path to the log file. Defaults to DEFAULT_LOG_PATH.
        file_level: Minimum logging level written to the log file.
        console_level: Minimum logging level printed to stderr.

    Returns:
        The configured package-level Logger instance.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    close_logger()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    file_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(file_level)
    file_handler.setFormatter(file_formatter)

    console_formatter = logging.Formatter(fmt="%(levelname)s: %(message)s")
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(console_level)
    console_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def get_logger(name: str = LOGGER_NAME) -> logging.Logger:
    """Return a logger within the SongStorage logging hierarchy.

    Args:
        name: Module or component name (typically ``__name__``).

    Returns:
        A Logger instance that propagates records to the main logger.
    """
    return logging.getLogger(name)
