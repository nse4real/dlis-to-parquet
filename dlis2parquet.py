"""Thin CLI entrypoint wrapper for `python dlis2parquet.py ...`."""

import sys
from pathlib import Path

# Allow direct execution from repo root without editable install
_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from dlis_to_parquet.cli import app  # noqa: E402

if __name__ == "__main__":
    app()
