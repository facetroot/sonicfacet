"""Bounded loader for local manual metadata JSON files.

The format is an explicit, user-supplied metadata file. Each accepted record
inherits ``source``, ``license``, ``retrieved_at`` and ``provenance_note`` from
the document root. Invalid records are reported with value-free messages.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from sonicfacet.domain.metadata import (
    MetadataImportReport,
    MetadataImportResult,
    MetadataIssue,
    MetadataRecordDraft,
)
from sonicfacet.errors import SourceFormatError
from sonicfacet.metadata.service import metadata_dedupe_key

MANUAL_METADATA_SCHEMA_VERSION = "1"
MAX_METADATA_BYTES = 64 * 1024 * 1024
MAX_METADATA_RECORDS = 100_000

ALLOWED_ROOT_FIELDS = frozenset(
    {
        "schema_version",
        "source",
        "license",
        "retrieved_at",
        "provenance_note",
        "records",
    }
)
ALLOWED_RECORD_FIELDS = frozenset(
    {
        "entity_type",
        "artist",
        "track",
        "artist_mbid",
        "track_mbid",
        "genres",
        "styles",
        "release_year",
        "match_status",
        "match_reason",
    }
)


def load_manual_metadata_file(path: Path) -> MetadataImportResult:
    """Load and validate a manual metadata JSON file.

    Raises:
        SourceFormatError: when the document is unreadable, too large, or its
            root envelope is invalid. Individual invalid records are collected
            as value-free issues instead of failing the whole file.
    """
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_METADATA_BYTES + 1)
    except OSError as exc:
        raise SourceFormatError(f"cannot read metadata JSON file: {exc}") from exc
    if len(raw) > MAX_METADATA_BYTES:
        raise SourceFormatError("metadata JSON file exceeds maximum size")

    try:
        payload: Any = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceFormatError(f"cannot read metadata JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise SourceFormatError("metadata JSON root must be an object")
    if not _is_schema_version_supported(payload.get("schema_version")):
        raise SourceFormatError("unsupported metadata JSON schema_version")
    unknown_root = set(payload) - ALLOWED_ROOT_FIELDS
    if unknown_root:
        raise SourceFormatError("metadata JSON root contains unsupported fields")

    source = _require_root_string(payload.get("source"), "source")
    license_name = _require_root_string(payload.get("license"), "license")
    retrieved_at = _parse_retrieved_at(payload.get("retrieved_at"))
    provenance_note = payload.get("provenance_note")
    if provenance_note is not None and not isinstance(provenance_note, str):
        raise SourceFormatError("metadata root provenance_note must be a string")

    records = payload.get("records")
    if not isinstance(records, list):
        raise SourceFormatError("metadata JSON 'records' must be a list")
    if len(records) > MAX_METADATA_RECORDS:
        raise SourceFormatError("metadata JSON exceeds maximum record count")

    accepted: list[MetadataRecordDraft] = []
    issues: list[MetadataIssue] = []
    seen_keys: set[tuple[str, ...]] = set()
    rejected = 0
    duplicates = 0

    for row_number, item in enumerate(records, start=1):
        if not isinstance(item, dict):
            rejected += 1
            issues.append(
                MetadataIssue(
                    row_number=row_number,
                    code="validation_error",
                    message="record: value must be an object",
                )
            )
            continue
        unknown_record = set(item) - ALLOWED_RECORD_FIELDS
        if unknown_record:
            rejected += 1
            issues.append(
                MetadataIssue(
                    row_number=row_number,
                    code="validation_error",
                    message="record: unsupported field",
                )
            )
            continue
        draft_data: dict[str, Any] = {
            **item,
            "source": source,
            "license": license_name,
            "retrieved_at_utc": retrieved_at,
            "provenance_note": provenance_note,
        }
        try:
            draft = MetadataRecordDraft.model_validate(draft_data)
        except ValidationError as exc:
            rejected += 1
            issues.append(
                MetadataIssue(
                    row_number=row_number,
                    code="validation_error",
                    message=_summarize_validation_error(exc),
                )
            )
            continue

        key = metadata_dedupe_key(draft)
        if key in seen_keys:
            duplicates += 1
            issues.append(
                MetadataIssue(
                    row_number=row_number,
                    code="duplicate_record",
                    message="duplicate metadata record skipped",
                )
            )
            continue
        seen_keys.add(key)
        accepted.append(draft)

    report = MetadataImportReport(
        source=source,
        total_records=len(records),
        accepted=len(accepted),
        rejected=rejected,
        duplicates=duplicates,
        issues=tuple(issues),
    )
    return MetadataImportResult(records=tuple(accepted), report=report)


def _is_schema_version_supported(value: Any) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and str(value) == MANUAL_METADATA_SCHEMA_VERSION
    )


def _require_root_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SourceFormatError(f"metadata root {field_name} must be a non-blank string")
    return value.strip()


def _parse_retrieved_at(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise SourceFormatError("metadata root retrieved_at must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise SourceFormatError("metadata root retrieved_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SourceFormatError("metadata root retrieved_at must be timezone-aware")
    return parsed.astimezone(UTC)


def _summarize_validation_error(exc: ValidationError) -> str:
    """Return a compact, value-free validation summary safe for reports."""
    parts: list[str] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "record"
        parts.append(f"{location}: {error['type']}")
    return "; ".join(parts)
