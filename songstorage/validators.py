"""Input validation utilities for the SongStorage CLI application."""

import re
from datetime import datetime
from pathlib import Path

from songstorage.config import SUPPORTED_AUDIO_FORMATS

_DATE_FORMAT_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(Exception):
    """Raised when user-provided CLI input fails validation."""


def validate_audio_file(file_path: str | Path) -> Path:
    """Validate that a path points to an existing supported audio file.

    Args:
        file_path: File system path to the candidate audio file.

    Returns:
        The resolved Path to the validated audio file.

    Raises:
        ValidationError: If the file does not exist, is not a regular
            file, or has an unsupported audio extension.
    """
    path = Path(file_path)

    if not path.exists():
        raise ValidationError(f"Audio file not found: {path}")

    if not path.is_file():
        raise ValidationError(f"Path is not a file: {path}")

    extension = path.suffix.lower()
    if extension not in SUPPORTED_AUDIO_FORMATS:
        supported = ", ".join(sorted(SUPPORTED_AUDIO_FORMATS))
        raise ValidationError(
            f"Unsupported audio format '{extension or 'none'}'. "
            f"Supported formats: {supported}"
        )

    return path.resolve()


def validate_non_empty(value: str, field_name: str) -> str:
    """Validate that a required text field is not blank.

    Args:
        value: Raw string value provided by the user.
        field_name: Human-readable field label used in error messages.

    Returns:
        The stripped non-empty string.

    Raises:
        ValidationError: If the string is empty or contains only
            whitespace.
    """
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")
    return cleaned


def validate_release_date(date_str: str | None) -> str | None:
    """Validate an optional release date in strict YYYY-MM-DD format.

    Args:
        date_str: Date string to validate, or None if omitted.

    Returns:
        The validated YYYY-MM-DD string, or None if not provided.

    Raises:
        ValidationError: If the string is not a valid calendar date in
            strict YYYY-MM-DD format.
    """
    if date_str is None:
        return None

    cleaned = date_str.strip()
    if not _DATE_FORMAT_PATTERN.match(cleaned):
        raise ValidationError(
            f"Invalid release date '{date_str}'. Expected format: YYYY-MM-DD."
        )

    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValidationError(
            f"Invalid release date '{date_str}'. Expected format: YYYY-MM-DD."
        ) from exc

    return cleaned


def validate_tags(tags_str: str | None) -> str | None:
    """Validate and normalize a comma-separated list of tags.

    Strips surrounding whitespace, converts tags to lowercase, and
    removes duplicates while preserving order.

    Args:
        tags_str: Comma-separated tag string, or None if omitted.

    Returns:
        A normalized comma-separated string of unique lowercase tags,
        or None if not provided.

    Raises:
        ValidationError: If a tags argument was provided but contains no
            valid non-empty tags.
    """
    if tags_str is None:
        return None

    raw_tags = [tag.strip().lower() for tag in tags_str.split(",")]
    unique_tags = list(dict.fromkeys(tag for tag in raw_tags if tag))

    if not unique_tags:
        raise ValidationError(
            "Tags cannot be empty. Provide comma-separated values "
            "(e.g., 'rock,indie')."
        )

    return ",".join(unique_tags)


def validate_song_id(song_id: int) -> int:
    """Validate that a song identifier is a positive integer.

    Args:
        song_id: Numeric song ID.

    Returns:
        The validated positive integer ID.

    Raises:
        ValidationError: If the ID is less than or equal to zero.
    """
    if song_id <= 0:
        raise ValidationError(
            f"Invalid song ID '{song_id}'. ID must be a positive integer."
        )
    return song_id
