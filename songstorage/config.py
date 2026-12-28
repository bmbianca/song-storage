"""Configuration constants and default paths for SongStorage."""

from pathlib import Path

DEFAULT_STORAGE_DIR = Path("storage")

DEFAULT_DB_PATH = Path("songstorage.db")

DEFAULT_LOG_PATH = Path("songstorage.log")

SUPPORTED_AUDIO_FORMATS = [".mp3", ".wav", ".flac", ".m4a", ".ogg"]

DEFAULT_SAVELISTS_DIR = Path("savelists")

SAVELIST_EXTENSION = ".savelist"
