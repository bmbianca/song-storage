"""Entry point for the SongStorage CLI application."""

import sys

from songstorage.cli import run_cli


def main() -> None:
    """Execute the SongStorage CLI and exit with its return code."""
    sys.exit(run_cli())


if __name__ == "__main__":
    main()
