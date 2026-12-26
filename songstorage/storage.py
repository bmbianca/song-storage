"""Storage directory management and file operations for SongStorage."""

import os
import shutil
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


def copy_audio_file(source_path: Path, storage_dir: Path) -> Path:
    """Copy an audio file into the storage directory without overwriting.

    If a file with the same name already exists in ``storage_dir``, a numeric
    suffix (e.g., ``track_1.mp3``) is appended to generate a unique filename.

    Args:
        source_path: Validated path to the source audio file.
        storage_dir: Target storage directory.

    Returns:
        The Path to the newly copied file inside ``storage_dir``.

    Raises:
        OSError: If copying the file fails.
    """
    destination = storage_dir / source_path.name
    counter = 1

    while destination.exists():
        new_name = f"{source_path.stem}_{counter}{source_path.suffix}"
        destination = storage_dir / new_name
        counter += 1

    shutil.copy2(source_path, destination)
    logger.info("Copied '%s' to '%s'", source_path, destination.resolve())
    return destination


def delete_audio_file(storage_dir: Path, filename: str) -> bool:
    """Remove an audio file from the storage directory.

    Args:
        storage_dir: Path to the storage directory.
        filename: Name of the stored audio file to remove.

    Returns:
        True if the file existed and was deleted, False if it was already
        missing from disk.

    Raises:
        OSError: If the file exists but cannot be deleted (e.g., locked).
    """
    target_path = storage_dir / filename

    if not target_path.exists():
        logger.warning(
            "Audio file missing from storage during delete: %s", target_path
        )
        return False

    target_path.unlink()
    logger.info("Deleted audio file '%s'", target_path.resolve())
    return True