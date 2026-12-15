"""SQLite database setup and connection management for SongStorage."""

import sqlite3
from pathlib import Path

from songstorage.config import DEFAULT_DB_PATH
from songstorage.logger import get_logger

logger = get_logger(__name__)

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


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Create and return a configured SQLite database connection.

    Configures ``sqlite3.Row`` as the row factory so query results can be
    accessed by column name.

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

    Creates parent directories if needed, creates the database file if it does
    not exist, and ensures the ``songs`` table is present.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        The Path to the initialized database file.

    Raises:
        IsADirectoryError: If the target database path is an existing directory.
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