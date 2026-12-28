"""Custom uncompressed savelist archive builder and reader.

Binary archive layout (version 1):
    1. Magic header (8 bytes): ``b"SVLST01\\n"``
    2. Index length (4 bytes): unsigned big-endian 32-bit integer
    3. Metadata index (UTF-8 JSON): archive metadata and song entries
       with ``offset`` (from payload start) and ``size`` in bytes
    4. Payload: raw audio file bytes concatenated in index order
"""

import json
import struct
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from songstorage.config import DEFAULT_SAVELISTS_DIR, SAVELIST_EXTENSION
from songstorage.logger import get_logger
from songstorage.search import search_songs
from songstorage.storage import init_storage
from songstorage.validators import ValidationError

logger = get_logger(__name__)

MAGIC_HEADER = b"SVLST01\n"
ARCHIVE_VERSION = 1
_INDEX_LEN_STRUCT = struct.Struct(">I")
_CHUNK_SIZE = 65536  # 64 KiB


def _resolve_output_path(output_target: str | Path) -> Path:
    """Resolve an archive name or path into a ``.savelist`` Path.

    Bare names (without directory separators) are placed inside
    ``DEFAULT_SAVELISTS_DIR``. The ``.savelist`` extension is appended
    if no extension is present.

    Args:
        output_target: Archive name or destination file path.

    Returns:
        Resolved destination Path for the archive file.

    Raises:
        ValidationError: If the target name is blank.
        IsADirectoryError: If the resolved path points to an existing
            folder.
    """
    raw_text = str(output_target).strip()
    if not raw_text:
        raise ValidationError("Savelist output name/path cannot be empty.")

    target = Path(raw_text)
    is_bare_name = target.parent == Path(".") and not raw_text.startswith(
        (".", "/", "\\")
    )
    if is_bare_name:
        target = DEFAULT_SAVELISTS_DIR / target

    if not target.suffix:
        target = target.with_suffix(SAVELIST_EXTENSION)

    if target.exists() and target.is_dir():
        raise IsADirectoryError(
            f"Savelist output path cannot be a directory: {target}"
        )

    return target


def create_savelist(
    storage_dir: Path,
    db_path: Path,
    raw_criteria: list[str],
    output_target: str | Path,
) -> tuple[Path, dict[str, Any]]:
    """Build a custom uncompressed savelist archive for matching songs.

    Evaluates the search criteria against the database, verifies that
    every matching audio file exists in ``storage_dir``, and writes an
    archive containing a JSON metadata index and raw audio payloads.

    Args:
        storage_dir: Path to the audio storage folder.
        db_path: Path to the SQLite database file.
        raw_criteria: Search criteria strings combined with logical AND.
        output_target: Output archive name or file path.

    Returns:
        A tuple of ``(archive_path, metadata_index)``.

    Raises:
        ValidationError: If criteria are invalid or no songs match.
        FileNotFoundError: If a matched song's audio file is missing on
            disk.
        OSError: If writing the archive file fails.
    """
    init_storage(storage_dir)
    matches = search_songs(db_path=db_path, raw_criteria=raw_criteria)

    if not matches:
        raise ValidationError(
            "No songs matched the given criteria. Savelist was not created."
        )

    output_path = _resolve_output_path(output_target)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    song_entries: list[dict[str, Any]] = []
    file_paths: list[Path] = []
    current_offset = 0

    for song in matches:
        filename = str(song["filename"])
        audio_path = storage_dir / filename
        if not audio_path.is_file():
            raise FileNotFoundError(
                f"Audio file missing from storage for song ID {song['id']}: "
                f"{audio_path}"
            )

        file_size = audio_path.stat().st_size
        song_entries.append(
            {
                "id": song["id"],
                "filename": filename,
                "artist": song["artist"],
                "title": song["title"],
                "release_date": song["release_date"],
                "tags": song["tags"],
                "format": song["format"],
                "offset": current_offset,
                "size": file_size,
            }
        )
        file_paths.append(audio_path)
        current_offset += file_size

    metadata_index: dict[str, Any] = {
        "version": ARCHIVE_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "criteria": raw_criteria,
        "song_count": len(song_entries),
        "total_audio_bytes": current_offset,
        "songs": song_entries,
    }
    index_bytes = json.dumps(
        metadata_index,
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")

    try:
        with output_path.open("wb") as archive_file:
            archive_file.write(MAGIC_HEADER)
            archive_file.write(_INDEX_LEN_STRUCT.pack(len(index_bytes)))
            archive_file.write(index_bytes)

            for audio_path, entry in zip(file_paths, song_entries):
                written = 0
                with audio_path.open("rb") as src_file:
                    while chunk := src_file.read(_CHUNK_SIZE):
                        archive_file.write(chunk)
                        written += len(chunk)

                if written != entry["size"]:
                    raise OSError(
                        "File size changed while archiving "
                        f"'{audio_path.name}'."
                    )
    except OSError:
        if output_path.exists():
            output_path.unlink(missing_ok=True)
        raise

    logger.info(
        "Created savelist '%s' containing %d song(s) (%d audio bytes)",
        output_path.resolve(),
        len(song_entries),
        current_offset,
    )
    return output_path, metadata_index


def _read_index_from_stream(archive_file: Any) -> tuple[dict[str, Any], int]:
    """Read and validate the header and JSON index from a binary stream.

    Args:
        archive_file: Binary file object opened for reading at byte 0.

    Returns:
        A tuple of ``(metadata_index, payload_start_offset)``.

    Raises:
        ValidationError: If the archive header or JSON index is invalid.
    """
    magic = archive_file.read(len(MAGIC_HEADER))
    if magic != MAGIC_HEADER:
        raise ValidationError(
            "Invalid savelist archive: unrecognized file header."
        )

    length_bytes = archive_file.read(_INDEX_LEN_STRUCT.size)
    if len(length_bytes) != _INDEX_LEN_STRUCT.size:
        raise ValidationError(
            "Corrupted savelist archive: truncated index length."
        )

    (index_length,) = _INDEX_LEN_STRUCT.unpack(length_bytes)
    index_bytes = archive_file.read(index_length)
    if len(index_bytes) != index_length:
        raise ValidationError(
            "Corrupted savelist archive: truncated metadata index."
        )

    try:
        metadata_index = json.loads(index_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(
            f"Corrupted savelist archive: invalid JSON index ({exc})."
        ) from exc

    if not isinstance(metadata_index, dict) or "songs" not in metadata_index:
        raise ValidationError(
            "Corrupted savelist archive: missing 'songs' index field."
        )

    payload_start = len(MAGIC_HEADER) + _INDEX_LEN_STRUCT.size + index_length
    return metadata_index, payload_start


def read_savelist_index(archive_path: Path) -> dict[str, Any]:
    """Read and return the metadata index from a savelist archive.

    Args:
        archive_path: Path to the ``.savelist`` archive file.

    Returns:
        The parsed metadata index dictionary.

    Raises:
        ValidationError: If the file does not exist or is not a valid
            archive.
    """
    if not archive_path.is_file():
        raise ValidationError(f"Savelist archive not found: {archive_path}")

    with archive_path.open("rb") as archive_file:
        metadata_index, _ = _read_index_from_stream(archive_file)

    logger.info(
        "Inspected savelist '%s' (%d song(s))",
        archive_path.resolve(),
        metadata_index.get("song_count", len(metadata_index["songs"])),
    )
    return metadata_index


def extract_savelist(
    archive_path: Path,
    output_dir: Path,
) -> tuple[Path, list[Path]]:
    """Extract all songs and ``index.json`` from a savelist archive.

    Args:
        archive_path: Path to the ``.savelist`` archive file.
        output_dir: Directory where extracted files will be written.

    Returns:
        A tuple of ``(index_json_path, extracted_audio_paths)``.

    Raises:
        ValidationError: If the archive is missing or corrupted.
        NotADirectoryError: If ``output_dir`` conflicts with an existing
            regular file.
    """
    if not archive_path.is_file():
        raise ValidationError(f"Savelist archive not found: {archive_path}")

    if output_dir.exists() and not output_dir.is_dir():
        raise NotADirectoryError(
            f"Extraction target exists and is not a directory: {output_dir}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    extracted_files: list[Path] = []

    with archive_path.open("rb") as archive_file:
        metadata_index, payload_start = _read_index_from_stream(archive_file)

        index_path = output_dir / "index.json"
        index_path.write_text(
            json.dumps(metadata_index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        for entry in metadata_index["songs"]:
            safe_name = Path(str(entry["filename"])).name
            dest_path = output_dir / safe_name
            expected_size = int(entry["size"])
            offset = int(entry["offset"])

            archive_file.seek(payload_start + offset)
            remaining = expected_size

            with dest_path.open("wb") as out_file:
                while remaining > 0:
                    chunk = archive_file.read(min(_CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ValidationError(
                            f"Corrupted savelist archive: unexpected EOF "
                            f"while extracting '{safe_name}'."
                        )
                    out_file.write(chunk)
                    remaining -= len(chunk)

            extracted_files.append(dest_path)

    logger.info(
        "Extracted %d song(s) from '%s' into '%s'",
        len(extracted_files),
        archive_path.resolve(),
        output_dir.resolve(),
    )
    return index_path, extracted_files
