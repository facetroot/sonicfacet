"""Source adapters and import orchestration."""

from sonicfacet.ingestion.base import RawRecord, RawRowError, SourceAdapter
from sonicfacet.ingestion.canonical_json import CanonicalJsonAdapter
from sonicfacet.ingestion.generic_csv import GenericCsvAdapter
from sonicfacet.ingestion.lastfm_csv import LastfmCsvAdapter
from sonicfacet.ingestion.pipeline import PersistedImport, import_file_to_store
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
    "LastfmCsvAdapter",
    "PersistedImport",
    "RawRecord",
    "RawRowError",
    "SourceAdapter",
    "import_file",
    "import_file_to_store",
]
