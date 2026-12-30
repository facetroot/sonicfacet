"""Error hierarchy for SonicFacet (ADR 0004).

Errors must never include secrets or unnecessary personal identifiers.
"""

from __future__ import annotations


class SonicFacetError(Exception):
    """Base class for all SonicFacet domain and boundary errors."""


class ValidationError(SonicFacetError):
    """Malformed or out-of-bounds input."""


class SourceFormatError(SonicFacetError):
    """Unsupported or unreadable source file."""


class IdentityResolutionError(SonicFacetError):
    """Ambiguous or conflicting entity identifiers."""


class StorageError(SonicFacetError):
    """Persistence failure."""


class MigrationError(SonicFacetError):
    """Failed schema migration."""
