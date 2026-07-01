"""Central path resolution so the app works the same locally and (later) in the cloud.

Override any of these with environment variables:
  FINANCER_DB         -> path to the SQLite database file
  FINANCER_CONFIG_DIR -> directory holding categories.yaml / sources.yaml
"""
from __future__ import annotations

import os
from pathlib import Path

# Project root = parent of the `financer` package directory.
ROOT = Path(__file__).resolve().parent.parent

CONFIG_DIR = Path(os.environ.get("FINANCER_CONFIG_DIR", ROOT / "config"))
DATA_DIR = Path(os.environ.get("FINANCER_DATA_DIR", ROOT / "data"))

DB_PATH = Path(os.environ.get("FINANCER_DB", DATA_DIR / "finance.db"))
CATEGORIES_FILE = CONFIG_DIR / "categories.yaml"
SOURCES_FILE = CONFIG_DIR / "sources.yaml"


def ensure_dirs() -> None:
    """Create the data directory if it doesn't exist yet."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
