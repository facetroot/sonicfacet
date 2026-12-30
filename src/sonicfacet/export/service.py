"""Private export and idempotent restore services."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError as PydanticValidationError

from sonicfacet import __version__
from sonicfacet.domain.events import ListeningEvent
from sonicfacet.domain.feedback import UserContext, UserFeedback, UserOverride
from sonicfacet.domain.metadata import MetadataRecord
from sonicfacet.domain.profile import ProfileSnapshot
from sonicfacet.domain.prospective import (
    DiscoveryExposure,
    ProspectiveFeedback,
)
from sonicfacet.errors import SourceFormatError
from sonicfacet.export.models import (
    EXPORT_SCHEMA_VERSION,
    SUPPORTED_EXPORT_SCHEMA_VERSIONS,
    ExportBundle,
    ExportedEvent,
    ExportedImportBatch,
    ExportedProfileSnapshot,
    RestoreReport,
)
from sonicfacet.storage.base import StoredImportBatch

MAX_EXPORT_BYTES = 512 * 1024 * 1024


class ExportStore(Protocol):
    """Store operations needed for export and restore."""

    def list_import_batches(self) -> tuple[StoredImportBatch, ...]: ...

    def iter_events_with_batch(self) -> Iterator[tuple[int, ListeningEvent]]: ...

    def list_overrides(self, *, include_retracted: bool = False) -> tuple[UserOverride, ...]: ...

    def list_profile_snapshots(self) -> tuple[ProfileSnapshot, ...]: ...

    def list_metadata_records(self) -> tuple[MetadataRecord, ...]: ...

    def list_contexts(self, *, include_retracted: bool = False) -> tuple[UserContext, ...]: ...

    def list_feedback(self, *, include_retracted: bool = False) -> tuple[UserFeedback, ...]: ...

    def list_discovery_exposures(self) -> tuple[DiscoveryExposure, ...]: ...

    def list_prospective_feedback(
        self,
        *,
        include_retracted: bool = False,
    ) -> tuple[ProspectiveFeedback, ...]: ...

    def restore_export(self, bundle: ExportBundle) -> RestoreReport: ...


def build_export(
    store: ExportStore,
    *,
    exported_at: datetime | None = None,
    application_version: str = __version__,
) -> ExportBundle:
    """Assemble a complete private export bundle from a store."""
    timestamp = exported_at if exported_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("exported_at must be timezone-aware")
    timestamp = timestamp.astimezone(UTC)

    batches = tuple(
        ExportedImportBatch(
            source_batch_id=batch.batch_id,
            source=batch.source,
            adapter_version=batch.adapter_version,
            source_file_hash=batch.source_file_hash,
            imported_at_utc=batch.imported_at,
            report=batch.report,
        )
        for batch in store.list_import_batches()
    )
    events = tuple(
        ExportedEvent(import_batch_id=batch_id, event=event)
        for batch_id, event in store.iter_events_with_batch()
    )
    overrides = store.list_overrides(include_retracted=True)
    snapshots = tuple(
        ExportedProfileSnapshot(
            snapshot_id=snapshot.snapshot_id,
            created_at_utc=snapshot.created_at,
            profile=snapshot.profile,
        )
        for snapshot in store.list_profile_snapshots()
    )
    metadata_records = store.list_metadata_records()
    contexts = store.list_contexts(include_retracted=True)
    user_feedback = store.list_feedback(include_retracted=True)
    discovery_exposures = store.list_discovery_exposures()
    prospective_feedback = store.list_prospective_feedback(include_retracted=True)
    return ExportBundle(
        schema_version=EXPORT_SCHEMA_VERSION,
        exported_at_utc=timestamp,
        application_version=application_version,
        import_batches=batches,
        events=events,
        overrides=overrides,
        profile_snapshots=snapshots,
        metadata_records=metadata_records,
        contexts=contexts,
        user_feedback=user_feedback,
        discovery_exposures=discovery_exposures,
        prospective_feedback=prospective_feedback,
    )


def export_to_file(
    store: ExportStore,
    path: Path,
    *,
    exported_at: datetime | None = None,
    application_version: str = __version__,
) -> ExportBundle:
    """Write a complete private export atomically with owner-only permissions."""
    bundle = build_export(
        store,
        exported_at=exported_at,
        application_version=application_version,
    )
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".sonicfacet-export-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(bundle.model_dump_json(indent=2))
            handle.write("\n")
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, path)
    except OSError:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise
    return bundle


def restore_from_file(
    store: ExportStore,
    path: Path,
    *,
    max_bytes: int = MAX_EXPORT_BYTES,
) -> RestoreReport:
    """Validate an export file and restore it idempotently into a store."""
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > max_bytes:
            raise SourceFormatError("export file exceeds the maximum supported size")
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SourceFormatError(f"cannot read export file: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise SourceFormatError(f"export file is not valid UTF-8: {exc}") from exc

    try:
        raw = json.loads(content)
    except json.JSONDecodeError as exc:
        raise SourceFormatError(f"export file is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise SourceFormatError("export root must be an object")
    schema_version = raw.get("schema_version")
    if (
        not isinstance(schema_version, str)
        or schema_version not in SUPPORTED_EXPORT_SCHEMA_VERSIONS
    ):
        raise SourceFormatError("unsupported export schema_version")

    try:
        bundle = ExportBundle.model_validate(raw)
    except PydanticValidationError as exc:
        raise SourceFormatError(
            f"invalid export bundle: {_summarize_validation_error(exc)}"
        ) from exc
    return store.restore_export(bundle)


def _summarize_validation_error(exc: PydanticValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "export"
        parts.append(f"{location}: {error['type']}")
    return "; ".join(parts)
