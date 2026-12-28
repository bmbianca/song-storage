"""SQLite database setup and query operations for SongStorage."""

import sqlite3
from pathlib import Path

from songstorage.config import DEFAULT_DB_PATH
from songstorage.logger import get_logger

logger = get_logger(__name__)

SongRecord = dict[str, str | int | None]
EDITABLE_FIELDS = frozenset({"artist", "title", "release_date", "tags"})

CREATE_SONGS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS songs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL UNIQUE,
    artist TEXT NOT NULL,
    title TEXT NOT NULL,
    release_date TEXT,
    tags TEXT,
    format TEXT NOT NULL
);
"""


class SongNotFoundError(Exception):
    """Raised when a requested song ID does not exist in the database."""


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Create and return a configured SQLite database connection.

    Configures ``sqlite3.Row`` as the row factory so query results can
    be accessed by column name.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        An open sqlite3.Connection instance.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Initialize the SQLite database and create the songs schema.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        The Path to the initialized database file.

    Raises:
        IsADirectoryError: If the target database path is an existing
            directory.
        sqlite3.Error: If the schema creation fails.
    """
    if db_path.exists() and db_path.is_dir():
        logger.error("Database path is a directory: %s", db_path)
        raise IsADirectoryError(
            f"Database path cannot be a directory: {db_path}"
        )

    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(CREATE_SONGS_TABLE_SQL)
        logger.info("Database initialized at %s", db_path.resolve())
        return db_path
    except sqlite3.Error as exc:
        logger.error("Failed to initialize database at %s: %s", db_path, exc)
        raise
    finally:
        conn.close()


def insert_song(
    db_path: Path,
    filename: str,
    artist: str,
    title: str,
    release_date: str | None,
    tags: str | None,
    audio_format: str,
) -> int:
    """Insert a new song record into the database.

    Args:
        db_path: Path to the SQLite database file.
        filename: Stored filename inside the storage folder.
        artist: Artist name.
        title: Song title.
        release_date: Optional release date (YYYY-MM-DD).
        tags: Optional comma-separated tags string.
        audio_format: Audio format without leading dot (e.g., 'mp3').

    Returns:
        The auto-generated integer ID of the inserted song.

    Raises:
        sqlite3.Error: If the insert operation fails.
    """
    query = """
        INSERT INTO songs (filename, artist, title, release_date, tags, format)
        VALUES (?, ?, ?, ?, ?, ?)
    """
    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(
                query,
                (filename, artist, title, release_date, tags, audio_format),
            )
            song_id = cursor.lastrowid
        if song_id is None:
            raise sqlite3.Error("Database did not return a song ID.")
        logger.info(
            "Inserted song ID %d ('%s' - '%s')",
            song_id,
            artist,
            title,
        )
        return int(song_id)
    except sqlite3.Error as exc:
        logger.error("Failed to insert song '%s': %s", filename, exc)
        raise
    finally:
        conn.close()


def get_song_by_id(db_path: Path, song_id: int) -> SongRecord | None:
    """Fetch a single song record by its ID.

    Args:
        db_path: Path to the SQLite database file.
        song_id: Numeric song identifier.

    Returns:
        A dictionary containing the song fields, or None if not found.
    """
    query = "SELECT * FROM songs WHERE id = ?"
    conn = get_connection(db_path)
    try:
        row = conn.execute(query, (song_id,)).fetchone()
        return dict(row) if row is not None else None
    finally:
        conn.close()


def get_all_songs(db_path: Path) -> list[SongRecord]:
    """Fetch all song records ordered by ID.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        A list of song metadata dictionaries.
    """
    query = "SELECT * FROM songs ORDER BY id ASC"
    conn = get_connection(db_path)
    try:
        rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def delete_song_by_id(db_path: Path, song_id: int) -> bool:
    """Delete a song record from the database by its ID.

    Args:
        db_path: Path to the SQLite database file.
        song_id: Numeric song identifier.

    Returns:
        True if a row was deleted, False if no matching row existed.

    Raises:
        sqlite3.Error: If the delete query fails.
    """
    query = "DELETE FROM songs WHERE id = ?"
    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(query, (song_id,))
            deleted = cursor.rowcount > 0
        if deleted:
            logger.info("Deleted DB record for song ID %d", song_id)
        return deleted
    except sqlite3.Error as exc:
        logger.error("Failed to delete song ID %d: %s", song_id, exc)
        raise
    finally:
        conn.close()


def update_song_metadata(
    db_path: Path,
    song_id: int,
    updates: dict[str, str | None],
) -> bool:
    """Update only the specified metadata columns for a song.

    Args:
        db_path: Path to the SQLite database file.
        song_id: Numeric song identifier.
        updates: Mapping of column names to their new values. Only keys
            in ``EDITABLE_FIELDS`` are permitted.

    Returns:
        True if a matching song row was updated, False otherwise.

    Raises:
        ValueError: If ``updates`` contains any non-editable column
            name.
        sqlite3.Error: If the update query fails.
    """
    invalid_fields = set(updates) - EDITABLE_FIELDS
    if invalid_fields:
        joined = ", ".join(sorted(invalid_fields))
        raise ValueError(f"Non-editable metadata fields: {joined}")

    if not updates:
        return False

    set_clause = ", ".join(f"{field} = ?" for field in updates)
    query = f"UPDATE songs SET {set_clause} WHERE id = ?"
    params = [*updates.values(), song_id]

    conn = get_connection(db_path)
    try:
        with conn:
            cursor = conn.execute(query, params)
            updated = cursor.rowcount > 0
        if updated:
            changed_fields = ", ".join(updates.keys())
            logger.info(
                "Updated metadata for song ID %d (fields: %s)",
                song_id,
                changed_fields,
            )
        return updated
    except sqlite3.Error as exc:
        logger.error("Failed to update song ID %d: %s", song_id, exc)
        raise
    finally:
        conn.close()
