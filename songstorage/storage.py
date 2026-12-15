"""Storage directory management for the SongStorage CLI application."""

import os
from pathlib import Path

from songstorage.config import DEFAULT_STORAGE_DIR
from songstorage.logger import get_logger

logger = get_logger(__name__)


def init_storage(storage_dir: Path = DEFAULT_STORAGE_DIR) -> Path:
    """Initialize and validate the audio storage directory.

    Creates the storage directory (and any missing parent directories) if it
    does not already exist, then verifies that it is a writable directory.

    Args:
        storage_dir: Path to the target storage folder.

    Returns:
        The validated Path to the initialized storage directory.

    Raises:
        NotADirectoryError: If the path exists and is not a directory.
        PermissionError: If the directory cannot be created or is not writable.
    """
    if storage_dir.exists() and not storage_dir.is_dir():
        logger.error("Storage path is not a directory: %s", storage_dir)
        raise NotADirectoryError(
            f"Storage path exists and is not a directory: {storage_dir}"
        )

    storage_dir.mkdir(parents=True, exist_ok=True)

    if not os.access(storage_dir, os.W_OK):
        logger.error("Storage directory is not writable: %s", storage_dir)
        raise PermissionError(
            f"Storage directory is not writable: {storage_dir}"
        )

    logger.info("Storage directory ready at %s", storage_dir.resolve())
    return storage_dir