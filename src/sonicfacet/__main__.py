"""Allow running the CLI with ``python -m sonicfacet``."""

from __future__ import annotations

import sys

from sonicfacet.cli import main

if __name__ == "__main__":
    sys.exit(main())
