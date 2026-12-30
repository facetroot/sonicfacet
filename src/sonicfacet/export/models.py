"""Versioned private export bundle models (schema version 3)."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sonicfacet.domain.events import ListeningEvent
from sonicfacet.domain.feedback import UserContext, UserFeedback, UserOverride
from sonicfacet.domain.metadata import MetadataRecord
from sonicfacet.domain.profile import TasteProfile
from sonicfacet.domain.prospective import (
    DiscoveryExposure,
    ProspectiveFeedback,
)
from sonicfacet.ingestion.service import ImportReport

EXPORT_SCHEMA_VERSION = "3"
SUPPORTED_EXPORT_SCHEMA_VERSIONS = frozenset({"1", "2", "3"})


def _require_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(UTC)


class ExportedImportBatch(BaseModel):
    """Provenance record for one import run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_batch_id: int = Field(ge=1)
    source: str
    adapter_version: str
    source_file_hash: str
    imported_at_utc: datetime
    report: ImportReport

    @field_validator("imported_at_utc")
    @classmethod
    def _aware_imported_at(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)


class ExportedEvent(BaseModel):
    """Listening event tied to its source import batch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    import_batch_id: int = Field(ge=1)
    event: ListeningEvent


class ExportedProfileSnapshot(BaseModel):
    """Persisted profile snapshot included in the export."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: int = Field(ge=1)
    created_at_utc: datetime
    profile: TasteProfile

    @field_validator("created_at_utc")
    @classmethod
    def _aware_created_at(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)


class ExportBundle(BaseModel):
    """Complete private export of a local SonicFacet store."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = EXPORT_SCHEMA_VERSION
    exported_at_utc: datetime
    application_version: str
    import_batches: tuple[ExportedImportBatch, ...]
    events: tuple[ExportedEvent, ...]
    overrides: tuple[UserOverride, ...]
    profile_snapshots: tuple[ExportedProfileSnapshot, ...]
    metadata_records: tuple[MetadataRecord, ...] = ()
    contexts: tuple[UserContext, ...] = ()
    user_feedback: tuple[UserFeedback, ...] = ()
    discovery_exposures: tuple[DiscoveryExposure, ...] = ()
    prospective_feedback: tuple[ProspectiveFeedback, ...] = ()

    @field_validator("exported_at_utc")
    @classmethod
    def _aware_exported_at(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)


class RestoreReport(BaseModel):
    """Counts of restored and skipped records from a restore run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    import_batches_restored: int = Field(ge=0)
    import_batches_skipped: int = Field(ge=0)
    events_restored: int = Field(ge=0)
    events_skipped: int = Field(ge=0)
    overrides_restored: int = Field(ge=0)
    overrides_skipped: int = Field(ge=0)
    profile_snapshots_restored: int = Field(ge=0)
    profile_snapshots_skipped: int = Field(ge=0)
    metadata_records_restored: int = Field(default=0, ge=0)
    metadata_records_skipped: int = Field(default=0, ge=0)
    contexts_restored: int = Field(default=0, ge=0)
    contexts_skipped: int = Field(default=0, ge=0)
    feedback_restored: int = Field(default=0, ge=0)
    feedback_skipped: int = Field(default=0, ge=0)
    discovery_exposures_restored: int = Field(default=0, ge=0)
    discovery_exposures_skipped: int = Field(default=0, ge=0)
    prospective_feedback_restored: int = Field(default=0, ge=0)
    prospective_feedback_skipped: int = Field(default=0, ge=0)
