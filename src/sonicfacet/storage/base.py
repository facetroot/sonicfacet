"""Storage models and repository ports."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from sonicfacet.domain.events import ListeningEvent
from sonicfacet.domain.feedback import OverrideDraft, UserOverride
from sonicfacet.domain.metadata import MetadataRecord, MetadataRecordDraft

if TYPE_CHECKING:
    from sonicfacet.ingestion.service import ImportReport


@dataclass(frozen=True)
class ImportBatchInfo:
    """Provenance metadata recorded for one import run."""

    source: str
    adapter_version: str
    source_file_hash: str
    imported_at: datetime


@dataclass(frozen=True)
class StoredImportBatch:
    """Persisted import batch with its id and structured report."""

    batch_id: int
    source: str
    adapter_version: str
    source_file_hash: str
    imported_at: datetime
    report: ImportReport


class EventStore(Protocol):
    """Port for persisting listening events and import provenance."""

    def existing_idempotency_keys(self) -> frozenset[str]: ...

    def save_import(
        self,
        batch: ImportBatchInfo,
        events: Sequence[ListeningEvent],
        report: ImportReport,
    ) -> int: ...

    def count_events(self) -> int: ...

    def close(self) -> None: ...


class OverrideStore(Protocol):
    """Port for persisting explicit user overrides."""

    def insert_override(
        self,
        draft: OverrideDraft,
        *,
        normalized_artist: str,
        normalized_track: str | None,
        created_at: datetime,
    ) -> UserOverride: ...

    def list_overrides(self, *, include_retracted: bool = False) -> tuple[UserOverride, ...]: ...

    def retract_override(
        self,
        override_id: int,
        *,
        retracted_at: datetime | None = None,
    ) -> UserOverride | None: ...


class MetadataStore(Protocol):
    """Port for persisting explicit metadata enrichment records."""

    def insert_metadata_records(
        self,
        records: Sequence[MetadataRecordDraft],
    ) -> tuple[MetadataRecord, ...]: ...

    def list_metadata_records(self) -> tuple[MetadataRecord, ...]: ...

    def count_metadata_records(self) -> int: ...
