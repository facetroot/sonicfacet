"""SonicFacet — local-first engine for understanding musical taste."""

from sonicfacet.errors import (
    IdentityResolutionError,
    MigrationError,
    SonicFacetError,
    SourceFormatError,
    StorageError,
    ValidationError,
)

__version__ = "0.2.0.dev0"

__all__ = [
    "IdentityResolutionError",
    "MigrationError",
    "SonicFacetError",
    "SourceFormatError",
    "StorageError",
    "ValidationError",
    "__version__",
]
