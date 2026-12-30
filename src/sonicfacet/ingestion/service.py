"""Import orchestration: validate raw rows, normalize events and report results."""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.errors import SourceFormatError
from sonicfacet.identity.normalization import normalize_name
from sonicfacet.identity.resolution import resolve_identities
from sonicfacet.ingestion.base import RawRecord, RawRowError, SourceAdapter
from sonicfacet.ingestion.idempotency import compute_idempotency_key

MAX_INPUT_BYTES = 256 * 1024 * 1024
MAX_ROWS = 1_000_000
# Values at or before this instant are treated as invalid sentinels (ADR 0002).
MIN_VALID_TIMESTAMP = datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC)


class ImportIssueKind(StrEnum):
    REJECTED = "rejected"
    DUPLICATE = "duplicate"


class ImportIssue(BaseModel):
    """Value-free issue entry safe to print, log and export."""

    model_config = ConfigDict(frozen=True)

    kind: ImportIssueKind
    row_number: int
    code: str
    message: str


class ImportReport(BaseModel):
    """Structured result of one import run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    adapter_version: str
    total_rows: int = Field(ge=0)
    accepted: int = Field(ge=0)
    rejected: int = Field(ge=0)
    duplicates: int = Field(ge=0)
    identity_status_counts: dict[str, int]
    mbid_coverage: dict[str, int]
    issues: tuple[ImportIssue, ...]


class ImportResult(BaseModel):
    """Accepted events plus the structured import report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    events: tuple[ListeningEvent, ...]
    report: ImportReport


def import_file(
    path: Path,
    adapter: SourceAdapter,
    *,
    max_rows: int = MAX_ROWS,
    max_bytes: int = MAX_INPUT_BYTES,
    existing_keys: AbstractSet[str] = frozenset(),
) -> ImportResult:
    """Validate and normalize records from a source file without persisting them.

    ``existing_keys`` lets a caller supply idempotency keys already present in
    storage; matching rows are reported as duplicates instead of accepted.
    """
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise SourceFormatError(f"cannot access input file: {exc}") from exc
    if size > max_bytes:
        raise SourceFormatError("input file exceeds the maximum supported size")

    events: list[ListeningEvent] = []
    issues: list[ImportIssue] = []
    seen_keys: set[str] = set()
    total_rows = accepted = rejected = duplicates = 0

    try:
        for item in adapter.iter_records(path):
            total_rows += 1
            if total_rows > max_rows:
                raise SourceFormatError("input exceeds the maximum supported row count")

            if isinstance(item, RawRowError):
                rejected += 1
                issues.append(
                    ImportIssue(
                        kind=ImportIssueKind.REJECTED,
                        row_number=item.row_number,
                        code=item.code,
                        message=item.message,
                    )
                )
                continue

            event_or_error = _build_event(item, adapter)
            if isinstance(event_or_error, tuple):
                code, message = event_or_error
                rejected += 1
                issues.append(
                    ImportIssue(
                        kind=ImportIssueKind.REJECTED,
                        row_number=item.row_number,
                        code=code,
                        message=message,
                    )
                )
                continue

            event = event_or_error
            if event.idempotency_key in existing_keys:
                duplicates += 1
                issues.append(
                    ImportIssue(
                        kind=ImportIssueKind.DUPLICATE,
                        row_number=item.row_number,
                        code="already_imported",
                        message="event already exists in storage",
                    )
                )
                continue

            if event.idempotency_key in seen_keys:
                duplicates += 1
                issues.append(
                    ImportIssue(
                        kind=ImportIssueKind.DUPLICATE,
                        row_number=item.row_number,
                        code="duplicate_event",
                        message="duplicate of an earlier row in this import",
                    )
                )
                continue

            seen_keys.add(event.idempotency_key)
            accepted += 1
            events.append(event)
    except SourceFormatError:
        raise
    except OSError as exc:
        raise SourceFormatError(f"cannot read input file: {exc}") from exc

    resolved_events = resolve_identities(events)
    status_counts = {status.value: 0 for status in IdentityStatus}
    mbid_coverage = {"artist_mbid": 0, "album_mbid": 0, "track_mbid": 0}
    for resolved_event in resolved_events:
        status_counts[resolved_event.identity_status.value] += 1
        if resolved_event.artist_mbid is not None:
            mbid_coverage["artist_mbid"] += 1
        if resolved_event.album_mbid is not None:
            mbid_coverage["album_mbid"] += 1
        if resolved_event.track_mbid is not None:
            mbid_coverage["track_mbid"] += 1

    report = ImportReport(
        source=adapter.source_name,
        adapter_version=adapter.adapter_version,
        total_rows=total_rows,
        accepted=accepted,
        rejected=rejected,
        duplicates=duplicates,
        identity_status_counts=status_counts,
        mbid_coverage=mbid_coverage,
        issues=tuple(issues),
    )
    return ImportResult(events=resolved_events, report=report)


def _build_event(record: RawRecord, adapter: SourceAdapter) -> ListeningEvent | tuple[str, str]:
    artist = record.artist.strip()
    track = record.track.strip()
    if not artist or not track:
        return ("missing_field", "artist and track are required")

    timestamp_utc, timestamp_error = _parse_timestamp(record.timestamp)
    if timestamp_error is not None or timestamp_utc is None:
        return (
            timestamp_error or "invalid_timestamp",
            "timestamp must be a valid timezone-aware ISO 8601 value",
        )

    artist_mbid, artist_ok = _normalize_mbid(record.artist_mbid)
    album_mbid, album_ok = _normalize_mbid(record.album_mbid)
    track_mbid, track_ok = _normalize_mbid(record.track_mbid)
    if not (artist_ok and album_ok and track_ok):
        return ("invalid_mbid", "one or more MBID values are not valid UUIDs")

    raw_timestamp_value = (
        record.raw_timestamp if record.raw_timestamp is not None else record.timestamp
    )
    raw_timestamp = raw_timestamp_value.strip()
    source_event_id = _clean_optional(record.source_event_id)
    raw_album = record.album if record.album is not None and record.album != "" else None

    key = compute_idempotency_key(
        source=adapter.source_name,
        source_event_id=source_event_id,
        raw_timestamp=raw_timestamp,
        raw_artist=record.artist,
        raw_track=record.track,
        raw_album=raw_album,
        artist_mbid=artist_mbid,
        album_mbid=album_mbid,
        track_mbid=track_mbid,
    )

    if track_mbid is not None:
        identity_status = IdentityStatus.RESOLVED
        identity_reason = "track_mbid_present"
    else:
        identity_status = IdentityStatus.UNRESOLVED
        identity_reason = "missing_track_mbid"

    return ListeningEvent(
        idempotency_key=key,
        source=adapter.source_name,
        adapter_version=adapter.adapter_version,
        source_event_id=source_event_id,
        raw_timestamp=raw_timestamp,
        timestamp_utc=timestamp_utc,
        raw_artist=record.artist,
        raw_track=record.track,
        raw_album=raw_album,
        normalized_artist=normalize_name(record.artist),
        normalized_track=normalize_name(record.track),
        normalized_album=normalize_name(raw_album) if raw_album is not None else None,
        artist_mbid=artist_mbid,
        album_mbid=album_mbid,
        track_mbid=track_mbid,
        identity_status=identity_status,
        identity_reason=identity_reason,
    )


def _parse_timestamp(raw: str) -> tuple[datetime | None, str | None]:
    text = raw.strip()
    if not text:
        return None, "invalid_timestamp"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None, "invalid_timestamp"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, "naive_timestamp"
    utc_value = parsed.astimezone(UTC)
    if utc_value <= MIN_VALID_TIMESTAMP:
        return None, "sentinel_timestamp"
    return utc_value, None


def _normalize_mbid(value: str | None) -> tuple[str | None, bool]:
    cleaned = _clean_optional(value)
    if cleaned is None:
        return None, True
    try:
        parsed = UUID(cleaned)
    except ValueError:
        return None, False
    return str(parsed), True


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None
