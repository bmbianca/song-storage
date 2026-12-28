# SongStorage CLI

A command-line tool for managing a local audio storage folder and SQLite metadata database, supporting add/delete/edit operations, multi-criteria searching, custom uncompressed playlist archiving ("savelists"), and audio playback.

## Features

- **Storage & Database Management:** Initializes and maintains a local audio storage directory synchronized with a persistent SQLite database (`songs` table).
- **Add & Delete Songs:** Safely copies audio files into storage (auto-handling filename collisions) with rollback protection on database errors, and removes both the file and DB record by ID.
- **Selective Metadata Editing:** Updates only the fields specified on the CLI (`artist`, `title`, `release_date`, `tags`) with full validation and optional field clearing.
- **Flexible Search Engine:** Filters songs using `field=condition` pairs, `tags contain ...`, comparison operators (`=`, `!=`, `<`, `<=`, `>`, `>=`), and `AND` combinations.
- **Savelist Archive Builder:** Packs songs matching search criteria into a custom uncompressed `.savelist` binary archive containing a JSON metadata index, with built-in inspection and extraction commands.
- **Audio Playback & Logging:** Plays stored songs by ID using `pygame-ce` (stoppable with `Ctrl+C`) and writes detailed operational logs to `songstorage.log`.

## Supported Audio Formats

`.mp3`, `.wav`, `.flac`, `.ogg`, `.m4a`

## Project Structure

```text
song-storage/
├── songstorage/
│   ├── __init__.py       # Package definition
│   ├── config.py         # Default paths and supported audio extensions
│   ├── logger.py         # File and console logging configuration
│   ├── database.py       # SQLite schema and CRUD queries
│   ├── storage.py        # Storage directory initialization and file operations
│   ├── validators.py     # Input, path, date, tag, and ID validators
│   ├── operations.py     # Coordinated add, delete, and edit operations
│   ├── search.py         # Search rule parser and AND filter engine
│   ├── savelist.py       # Custom uncompressed archive builder/reader/extractor
│   ├── player.py         # Audio playback via pygame-ce
│   └── cli.py            # Argument parser, command handlers, and table formatting
├── main.py               # CLI entry point
├── requirements.txt      # Third-party dependencies
└── README.md
```

## Setup

1. Clone the repository and enter the project directory:

```bash
git clone <your-repo-url>
cd song-storage
```

2. Create and activate a virtual environment:

```bash
python -m venv .venv
```

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Linux / macOS / WSL:**
  ```bash
  source .venv/bin/activate
  ```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

### Initialize Storage & Database

```bash
python main.py init
```

### Add a Song

```bash
python main.py add path/to/song.mp3 --artist "Queen" --title "Bohemian Rhapsody" --release-date 1975-10-31 --tags "rock,classic"
```

### List All Songs

```bash
python main.py list
```

### Edit Song Metadata

Update only the specified fields (or clear optional fields):

```bash
python main.py edit 1 --title "Bohemian Rhapsody (Remastered)" --tags "rock,classic,favorite"
python main.py edit 1 --clear-tags
python main.py edit 1 --clear-release-date
```

### Search Songs

Combine one or more case-insensitive filter rules with `AND`:

```bash
python main.py search "artist=Queen"
python main.py search "artist=Queen AND format=mp3"
python main.py search "tags contain rock" "release_date>=1970-01-01"
python main.py search "tags contain pop" AND "artist!=Sabrina Carpenter"
```

Supported fields: `id`, `filename`, `artist`, `title`, `release_date`, `tags`, `format`.

### Create, Inspect, and Extract Savelists

```bash
# Create an archive in savelists/ matching search rules
python main.py savelist rock_mix "tags contain rock" "format=mp3"

# Inspect the metadata index inside an archive
python main.py savelist-info savelists/rock_mix.savelist

# Extract audio files and index.json into a directory
python main.py savelist-extract savelists/rock_mix.savelist --output-dir ./extracted
```

### Play a Song

```bash
python main.py play 1
```

Press `Ctrl+C` to stop playback early.

### Delete a Song

```bash
python main.py delete 1
```

### Global Options

Pass global flags before the subcommand:

```bash
python main.py --storage-dir ./my_storage --db-path ./my_db.sqlite --log-path ./my.log --verbose list
```

Run `python main.py --help` or `python main.py <command> --help` for full option details.

## Custom `.savelist` Archive Format

Each `.savelist` file is an uncompressed binary container structured as follows:

1. **Magic header (8 bytes):** `SVLST01\n`
2. **Index length (4 bytes):** Unsigned 32-bit big-endian integer (`>I`)
3. **Metadata index (UTF-8 JSON):** Archive version, creation timestamp, search criteria, song count, total payload size, and per-song metadata with byte `offset` and `size`
4. **Payload:** Raw audio file bytes concatenated sequentially in index order

