from sonicfacet.errors import (
    IdentityResolutionError,
    MigrationError,
    SonicFacetError,
    SourceFormatError,
    StorageError,
    ValidationError,
)


def test_error_hierarchy() -> None:
    for error_type in (
        ValidationError,
        SourceFormatError,
        IdentityResolutionError,
        StorageError,
        MigrationError,
    ):
        assert issubclass(error_type, SonicFacetError)
    assert issubclass(SonicFacetError, Exception)
