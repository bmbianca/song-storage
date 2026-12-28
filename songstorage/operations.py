"""Core add, delete, and edit operations across storage and database."""

from pathlib import Path

from songstorage.database import (
    SongNotFoundError,
    SongRecord,
    delete_song_by_id,
    get_song_by_id,
    init_db,
    insert_song,
    update_song_metadata,
)
from songstorage.logger import get_logger
from songstorage.storage import (
    copy_audio_file,
    delete_audio_file,
    init_storage,
)
from songstorage.validators import ValidationError

logger = get_logger(__name__)


def add_song(
    storage_dir: Path,
    db_path: Path,
    source_path: Path,
    artist: str,
    title: str,
    release_date: str | None = None,
    tags: str | None = None,
) -> SongRecord:
    """Copy an audio file into storage and save its metadata in the DB.

    Rolls back the copied file if the database insert fails, keeping
    storage and database state consistent.

    Args:
        storage_dir: Path to the audio storage folder.
        db_path: Path to the SQLite database file.
        source_path: Validated path to the source audio file.
        artist: Validated artist name.
        title: Validated song title.
        release_date: Optional validated release date (YYYY-MM-DD).
        tags: Optional validated comma-separated tags.

    Returns:
        A dictionary containing the newly created song record and ID.
    """
    init_storage(storage_dir)
    init_db(db_path)

    audio_format = source_path.suffix.lstrip(".").lower()
    copied_path = copy_audio_file(source_path, storage_dir)

    try:
        song_id = insert_song(
            db_path=db_path,
            filename=copied_path.name,
            artist=artist,
            title=title,
            release_date=release_date,
            tags=tags,
            audio_format=audio_format,
        )
    except Exception:
        logger.warning(
            "Rolling back copied file '%s' after database error.",
            copied_path.name,
        )
        delete_audio_file(storage_dir, copied_path.name)
        raise

    return {
        "id": song_id,
        "filename": copied_path.name,
        "artist": artist,
        "title": title,
        "release_date": release_date,
        "tags": tags,
        "format": audio_format,
    }


def delete_song(
    storage_dir: Path,
    db_path: Path,
    song_id: int,
) -> SongRecord:
    """Remove a song's audio file from storage and record from the DB.

    Args:
        storage_dir: Path to the audio storage folder.
        db_path: Path to the SQLite database file.
        song_id: Validated positive integer ID of the song to delete.

    Returns:
        The metadata dictionary of the deleted song.

    Raises:
        SongNotFoundError: If no song with ``song_id`` exists in the
            database.
    """
    init_storage(storage_dir)
    init_db(db_path)

    song = get_song_by_id(db_path, song_id)
    if song is None:
        raise SongNotFoundError(f"No song found with ID {song_id}.")

    delete_audio_file(storage_dir, str(song["filename"]))
    delete_song_by_id(db_path, song_id)

    logger.info(
        "Removed song ID %d ('%s' - '%s')",
        song_id,
        song["artist"],
        song["title"],
    )
    return song


def edit_song(
    db_path: Path,
    song_id: int,
    updates: dict[str, str | None],
) -> SongRecord:
    """Selectively update metadata fields for an existing song by ID.

    Args:
        db_path: Path to the SQLite database file.
        song_id: Validated positive integer ID of the song to update.
        updates: Non-empty dictionary of validated fields to modify.

    Returns:
        The updated song metadata dictionary from the database.

    Raises:
        ValidationError: If no fields were provided to update.
        SongNotFoundError: If no song with ``song_id`` exists in the
            database.
    """
    if not updates:
        raise ValidationError("At least one metadata field must be specified.")

    init_db(db_path)

    existing = get_song_by_id(db_path, song_id)
    if existing is None:
        raise SongNotFoundError(f"No song found with ID {song_id}.")

    update_song_metadata(db_path, song_id, updates)

    updated_song = get_song_by_id(db_path, song_id)
    if updated_song is None:
        raise SongNotFoundError(f"No song found with ID {song_id}.")

    logger.info(
        "Edited song ID %d ('%s' - '%s'); updated fields: %s",
        song_id,
        updated_song["artist"],
        updated_song["title"],
        ", ".join(updates.keys()),
    )
    return updated_song
