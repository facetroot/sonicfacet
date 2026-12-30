"""Name normalization for matching only.

Normalization must never replace the raw source values stored on an event.
Fuzzy matching and confidence thresholds are intentionally out of scope for
this slice.
"""

from __future__ import annotations

import unicodedata


def normalize_name(value: str) -> str:
    """Normalize a name for matching: NFKC, trimmed, collapsed whitespace, casefold."""
    normalized = unicodedata.normalize("NFKC", value)
    return " ".join(normalized.split()).casefold()
