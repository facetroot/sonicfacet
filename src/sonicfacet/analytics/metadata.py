"""Deterministic aggregation of optional metadata over included events."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.metadata import (
    MetadataCoverage,
    MetadataDimension,
    MetadataEntityType,
    MetadataMatchStatus,
    MetadataRecord,
    MetadataSignal,
)


@dataclass(slots=True)
class _SignalBucket:
    display: str
    plays: int = 0
    artists: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)


def compute_metadata(
    events: Iterable[ListeningEvent],
    metadata_records: Sequence[MetadataRecord],
) -> tuple[MetadataCoverage, tuple[MetadataSignal, ...]]:
    """Aggregate metadata values across already-included registering events.

    ``events`` must already reflect any user override exclusions applied by the
    caller. Ambiguous-identity events are skipped. Only matched metadata records
    are used; MBID-bearing records fail closed when the event's MBID is absent
    or differs. When a record matches, its genres, styles and release year are
    unioned case-insensitively (first display form preserved in ascending
    ``metadata_id`` order).

    ``source_counts`` counts records by source, not events.
    """
    records_by_id: dict[int, MetadataRecord] = {}
    source_counts: dict[str, int] = {}
    for record in metadata_records:
        records_by_id.setdefault(record.metadata_id, record)
        source_counts[record.source] = source_counts.get(record.source, 0) + 1
    records = tuple(
        sorted(
            (
                record
                for record in records_by_id.values()
                if record.match_status is MetadataMatchStatus.MATCHED
            ),
            key=lambda record: record.metadata_id,
        )
    )

    events_with_metadata = 0
    events_without_metadata = 0
    events_skipped_ambiguous = 0
    buckets: dict[tuple[MetadataDimension, str], _SignalBucket] = {}

    for event in events:
        if event.identity_status is IdentityStatus.AMBIGUOUS:
            events_skipped_ambiguous += 1
            continue

        matched = [record for record in records if _matches_record(event, record)]
        values_by_dimension: dict[MetadataDimension, dict[str, tuple[str, set[str]]]] = {
            MetadataDimension.GENRE: {},
            MetadataDimension.STYLE: {},
            MetadataDimension.RELEASE_YEAR: {},
        }
        for record in matched:
            _collect(
                values_by_dimension[MetadataDimension.GENRE],
                record.genres,
                record.source,
            )
            _collect(
                values_by_dimension[MetadataDimension.STYLE],
                record.styles,
                record.source,
            )
            if record.release_year is not None:
                _collect(
                    values_by_dimension[MetadataDimension.RELEASE_YEAR],
                    (str(record.release_year),),
                    record.source,
                )

        if not any(values_by_dimension.values()):
            events_without_metadata += 1
            continue
        events_with_metadata += 1

        for dimension, values in values_by_dimension.items():
            for normalized_value, (display, sources) in values.items():
                bucket = buckets.get((dimension, normalized_value))
                if bucket is None:
                    bucket = _SignalBucket(display=display)
                    buckets[(dimension, normalized_value)] = bucket
                bucket.plays += 1
                bucket.artists.add(event.normalized_artist)
                bucket.sources.update(sources)

    signals = [
        MetadataSignal(
            dimension=dimension,
            value=bucket.display,
            play_count=bucket.plays,
            artist_count=len(bucket.artists),
            sources=tuple(sorted(bucket.sources)),
        )
        for (dimension, _), bucket in buckets.items()
    ]
    signals.sort(
        key=lambda signal: (
            -signal.play_count,
            -signal.artist_count,
            signal.dimension.value,
            signal.value,
        )
    )

    coverage = MetadataCoverage(
        records_total=len(metadata_records),
        events_with_metadata=events_with_metadata,
        events_without_metadata=events_without_metadata,
        events_skipped_ambiguous=events_skipped_ambiguous,
        source_counts=dict(sorted(source_counts.items())),
    )
    return coverage, tuple(signals)


def _matches_record(event: ListeningEvent, record: MetadataRecord) -> bool:
    if record.entity_type is MetadataEntityType.ARTIST:
        if record.artist_mbid is not None:
            return event.artist_mbid == record.artist_mbid
        return event.normalized_artist == record.normalized_artist

    if record.track_mbid is not None:
        if event.track_mbid != record.track_mbid:
            return False
    else:
        if (
            event.normalized_artist != record.normalized_artist
            or event.normalized_track != record.normalized_track
        ):
            return False
    return not (
        record.artist_mbid is not None
        and event.artist_mbid is not None
        and event.artist_mbid != record.artist_mbid
    )


def _collect(
    target: dict[str, tuple[str, set[str]]],
    values: Sequence[str],
    source: str,
) -> None:
    for value in values:
        key = value.casefold()
        existing = target.get(key)
        if existing is None:
            target[key] = (value, {source})
        else:
            existing[1].add(source)
