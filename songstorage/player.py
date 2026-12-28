"""Audio playback module using pygame-ce for SongStorage."""

import os
import time
from pathlib import Path
from typing import Any

from songstorage.database import (
    SongNotFoundError,
    SongRecord,
    get_song_by_id,
    init_db,
)
from songstorage.logger import get_logger
from songstorage.storage import init_storage

logger = get_logger(__name__)


class PlaybackError(Exception):
    """Raised when an audio file cannot be played."""


def _import_pygame() -> Any:
    """Import pygame with its startup support prompt suppressed.

    Returns:
        The imported ``pygame`` module.

    Raises:
        PlaybackError: If ``pygame-ce`` is not installed in the active
            Python environment.
    """
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    try:
        import pygame  # pylint: disable=import-outside-toplevel
    except ImportError as exc:
        raise PlaybackError(
            "Audio playback requires 'pygame-ce'. "
            "Install it with: pip install pygame-ce"
        ) from exc
    return pygame


def play_song(
    storage_dir: Path,
    db_path: Path,
    song_id: int,
) -> tuple[SongRecord, bool]:
    """Play a stored song by its database ID until completion or Ctrl+C.

    Args:
        storage_dir: Path to the audio storage folder.
        db_path: Path to the SQLite database file.
        song_id: Validated positive integer ID of the song to play.

    Returns:
        A tuple of ``(song_record, completed)``, where ``completed`` is
        True if the track finished naturally and False if stopped early
        by the user.

    Raises:
        SongNotFoundError: If no song with ``song_id`` exists in the
            database.
        FileNotFoundError: If the song's audio file is missing from
            storage.
        PlaybackError: If ``pygame-ce`` is missing or cannot decode or
            play the audio file.
    """
    init_storage(storage_dir)
    init_db(db_path)

    song = get_song_by_id(db_path, song_id)
    if song is None:
        raise SongNotFoundError(f"No song found with ID {song_id}.")

    audio_path = storage_dir / str(song["filename"])
    if not audio_path.is_file():
        raise FileNotFoundError(
            f"Audio file missing from storage for song ID {song_id}: "
            f"{audio_path}"
        )

    pygame = _import_pygame()
    completed = True
    mixer_initialized = False

    try:
        pygame.mixer.init()
        mixer_initialized = True
        pygame.mixer.music.load(str(audio_path))
        pygame.mixer.music.play()

        logger.info(
            "Started playback for song ID %d ('%s' - '%s', file='%s')",
            song_id,
            song["artist"],
            song["title"],
            song["filename"],
        )
        print(
            f"Playing [ID={song['id']}]: {song['artist']} - {song['title']} "
            f"({song['filename']})"
        )
        print("Press Ctrl+C to stop playback...")

        while pygame.mixer.music.get_busy():
            time.sleep(0.1)

    except KeyboardInterrupt:
        completed = False
        logger.info("Playback stopped early by user for song ID %d", song_id)
    except pygame.error as exc:
        raise PlaybackError(
            f"Failed to play '{audio_path.name}' ({song['format']}): {exc}"
        ) from exc
    finally:
        if mixer_initialized:
            try:
                pygame.mixer.music.stop()
                if hasattr(pygame.mixer.music, "unload"):
                    pygame.mixer.music.unload()
            except pygame.error:
                pass
            finally:
                pygame.mixer.quit()

    if completed:
        logger.info("Finished playback for song ID %d", song_id)

    return song, completed
