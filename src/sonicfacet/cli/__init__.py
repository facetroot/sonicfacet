"""Command-line adapter over the SonicFacet Core SDK."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from sonicfacet import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI parser. Subcommands are added in later slices."""
    parser = argparse.ArgumentParser(
        prog="sonicfacet",
        description="Local-first engine for understanding musical taste.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    parser = build_parser()
    parser.parse_args(argv)
    return 0
