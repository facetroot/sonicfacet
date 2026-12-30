"""Storage models and repository ports."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sonicfacet.domain.events import ListeningEvent
from sonicfacet.ingestion.service import ImportReport


@dataclass(frozen=True)
class ImportBatchInfo:
    """Provenance metadata recorded for one import run."""

    source: str
    adapter_version: str
    source_file_hash: str
    imported_at: datetime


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
