"""End-to-end import pipeline from a source file into a persistent store."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.errors import SourceFormatError
from sonicfacet.ingestion.base import SourceAdapter
from sonicfacet.ingestion.service import ImportResult, import_file
from sonicfacet.storage.base import EventStore, ImportBatchInfo

HASH_CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class PersistedImport:
    """Result of a file import that was persisted to a store."""

    batch_id: int
    result: ImportResult


def import_file_to_store(
    path: Path,
    adapter: SourceAdapter,
    store: EventStore,
    *,
    imported_at: datetime | None = None,
) -> PersistedImport:
    """Import a file idempotently and persist the batch plus new events."""
    existing_keys = store.existing_idempotency_keys()
    result = import_file(path, adapter, existing_keys=existing_keys)
    file_hash = _sha256_file(path)
    timestamp = imported_at if imported_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("imported_at must be timezone-aware")
    batch = ImportBatchInfo(
        source=adapter.source_name,
        adapter_version=adapter.adapter_version,
        source_file_hash=file_hash,
        imported_at=timestamp.astimezone(UTC),
    )
    batch_id = store.save_import(batch, result.events, result.report)
    return PersistedImport(batch_id=batch_id, result=result)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(HASH_CHUNK_SIZE):
                digest.update(chunk)
    except OSError as exc:
        raise SourceFormatError(f"cannot read input file: {exc}") from exc
    return digest.hexdigest()
