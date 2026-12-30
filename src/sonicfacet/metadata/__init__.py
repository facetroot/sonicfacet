"""Local, opt-in metadata enrichment: manual JSON input and record helpers."""

from sonicfacet.metadata.manual_json import (
    MANUAL_METADATA_SCHEMA_VERSION,
    MAX_METADATA_BYTES,
    MAX_METADATA_RECORDS,
    load_manual_metadata_file,
)
from sonicfacet.metadata.service import (
    make_metadata_record,
    metadata_dedupe_key,
    resolve_seed_genres,
)

__all__ = [
    "MANUAL_METADATA_SCHEMA_VERSION",
    "MAX_METADATA_BYTES",
    "MAX_METADATA_RECORDS",
    "load_manual_metadata_file",
    "make_metadata_record",
    "metadata_dedupe_key",
    "resolve_seed_genres",
]
