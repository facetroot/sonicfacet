"""Local path and configuration resolution.

Secrets and personal data settings are intentionally outside this module's
initial scope. Explicit flags and configuration override platform defaults.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "sonicfacet"


def default_data_dir() -> Path:
    """Return the default local data directory following the XDG layout."""
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data_home).expanduser() if xdg_data_home else Path.home() / ".local" / "share"
    return base / APP_DIR_NAME


def default_database_path() -> Path:
    """Return the default local SQLite database path."""
    return default_data_dir() / f"{APP_DIR_NAME}.db"
