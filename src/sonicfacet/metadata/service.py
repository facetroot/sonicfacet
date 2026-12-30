"""Deterministic metadata record helpers and seed genre lookup."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC

from sonicfacet.domain.metadata import (
    MetadataEntityType,
    MetadataMatchStatus,
    MetadataRecord,
    MetadataRecordDraft,
)
from sonicfacet.identity.normalization import normalize_name


def make_metadata_record(draft: MetadataRecordDraft, metadata_id: int) -> MetadataRecord:
    """Persist a validated draft with normalized matching names and an id."""
    normalized_track = normalize_name(draft.track) if draft.track is not None else None
    return MetadataRecord(
        **draft.model_dump(),
        metadata_id=metadata_id,
        normalized_artist=normalize_name(draft.artist),
        normalized_track=normalized_track,
    )


def _multivalue_key(values: Sequence[str]) -> tuple[str, ...]:
    return tuple(sorted({normalize_name(value) for value in values if value.strip()}))


def metadata_dedupe_key(record: MetadataRecord | MetadataRecordDraft) -> tuple[str, ...]:
    """Return a deterministic key identifying a metadata record's content.

    Normalized names are used for stored records and computed for drafts, so a
    draft and the record made from it share the same key. Multi-value fields
    are case-folded, deduplicated and sorted.
    """
    if isinstance(record, MetadataRecord):
        normalized_artist = record.normalized_artist
        normalized_track = record.normalized_track or ""
    else:
        normalized_artist = normalize_name(record.artist)
        normalized_track = normalize_name(record.track) if record.track is not None else ""

    provenance = (
        normalize_name(record.provenance_note) if record.provenance_note is not None else ""
    )
    return (
        record.entity_type.value,
        normalized_artist,
        normalized_track,
        record.artist_mbid or "",
        record.track_mbid or "",
        record.source,
        record.license,
        record.retrieved_at_utc.astimezone(UTC).isoformat(),
        "|".join(_multivalue_key(record.genres)),
        "|".join(_multivalue_key(record.styles)),
        str(record.release_year) if record.release_year is not None else "",
        record.match_status.value,
        provenance,
    )


def resolve_seed_genres(
    records: Sequence[MetadataRecord],
    *,
    artist: str,
    track: str,
) -> tuple[str, ...]:
    """Return sorted, case-insensitively unique genres for seed similarity.

    Only matched records are considered. Track records for the normalized
    artist and track take precedence; when no matching track record exists,
    matching artist records supply their genres. Genres are deduplicated
    case-insensitively preserving the first display form, then sorted
    case-insensitively with a deterministic display-form tie-breaker.
    """
    normalized_artist = normalize_name(artist)
    normalized_track = normalize_name(track)
    matched = [record for record in records if record.match_status is MetadataMatchStatus.MATCHED]
    track_records = [
        record
        for record in matched
        if record.entity_type is MetadataEntityType.TRACK
        and record.normalized_artist == normalized_artist
        and record.normalized_track == normalized_track
    ]
    source_records = track_records
    if not source_records:
        source_records = [
            record
            for record in matched
            if record.entity_type is MetadataEntityType.ARTIST
            and record.normalized_artist == normalized_artist
        ]

    ordered = sorted(source_records, key=lambda record: record.metadata_id)
    seen: set[str] = set()
    genres: list[str] = []
    for record in ordered:
        for genre in record.genres:
            key = genre.casefold()
            if key not in seen:
                seen.add(key)
                genres.append(genre)
    return tuple(sorted(genres, key=lambda genre: (genre.casefold(), genre)))
