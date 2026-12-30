"""Source adapters and import orchestration."""

from sonicfacet.ingestion.base import RawRecord, RawRowError, SourceAdapter
from sonicfacet.ingestion.canonical_json import CanonicalJsonAdapter
from sonicfacet.ingestion.generic_csv import GenericCsvAdapter
from sonicfacet.ingestion.service import (
    ImportIssue,
    ImportIssueKind,
    ImportReport,
    ImportResult,
    import_file,
)

__all__ = [
    "CanonicalJsonAdapter",
    "GenericCsvAdapter",
    "ImportIssue",
    "ImportIssueKind",
    "ImportReport",
    "ImportResult",
    "RawRecord",
    "RawRowError",
    "SourceAdapter",
    "import_file",
]
