"""Deterministic baseline profile builder (evidence counts, no learned model)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sonicfacet.analytics.metadata import compute_metadata
from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import (
    OverrideDirection,
    OverrideTarget,
    UserContext,
    UserFeedback,
    UserOverride,
)
from sonicfacet.domain.metadata import MetadataCoverage, MetadataRecord, MetadataSignal
from sonicfacet.domain.profile import (
    DEFAULT_RECURRENCE_LIMIT,
    PROFILE_ALGORITHM_VERSION,
    PROFILE_SCHEMA_VERSION,
    RECURRENCE_METHOD,
    SIGNAL_METHOD,
    ArtistRecurrence,
    DiversitySummary,
    EvidenceSummary,
    PreferenceSignal,
    ProfileCoverage,
    SignalEntityType,
    TasteProfile,
    WindowProfile,
)

WINDOW_DAYS: dict[str, int] = {
    "all_time": 0,
    "90d": 90,
    "previous_90d": 90,
    "1y": 365,
    "previous_1y": 365,
}
WINDOW_ORDER: tuple[str, ...] = ("all_time", "90d", "previous_90d", "1y", "previous_1y")
RECENT_RECURRENCE_WINDOWS: tuple[str, ...] = ("90d", "previous_90d", "1y", "previous_1y")
DEFAULT_ARTIST_LIMIT = 50
DEFAULT_TRACK_LIMIT = 100


@dataclass(frozen=True, slots=True)
class _EventFact:
    timestamp_utc: datetime
    raw_artist: str
    raw_track: str
    normalized_artist: str
    normalized_track: str
    source: str
    artist_mbid: str | None
    album_mbid: str | None
    track_mbid: str | None
    identity_status: IdentityStatus


@dataclass(slots=True)
class _EntityStats:
    plays: int
    days: set[object]
    first: datetime
    last: datetime
    raw_names: Counter[str]

    def add(self, timestamp: datetime, raw_name: str) -> None:
        self.plays += 1
        self.days.add(timestamp.date())
        if timestamp < self.first:
            self.first = timestamp
        if timestamp > self.last:
            self.last = timestamp
        self.raw_names[raw_name] += 1

    def display_name(self) -> str:
        return min(self.raw_names.items(), key=lambda item: (-item[1], item[0]))[0]


def build_profile(
    events: Iterable[ListeningEvent],
    *,
    artist_limit: int = DEFAULT_ARTIST_LIMIT,
    track_limit: int = DEFAULT_TRACK_LIMIT,
    recurrence_limit: int = DEFAULT_RECURRENCE_LIMIT,
    overrides: Sequence[UserOverride] = (),
    feedback: Sequence[UserFeedback] = (),
    contexts: Sequence[UserContext] = (),
    context_id: int | None = None,
    metadata_records: Sequence[MetadataRecord] = (),
    metadata_coverage: MetadataCoverage | None = None,
    metadata_signals: Sequence[MetadataSignal] = (),
) -> TasteProfile:
    """Build a deterministic profile from normalized events.

    Windows are anchored to the newest event in the input, not wall-clock time.
    ``all_time`` spans the oldest to newest event (inclusive). ``90d`` and ``1y``
    include events in ``[anchor - N days, anchor]``. ``previous_90d`` and
    ``previous_1y`` are half-open previous periods: ``previous_90d`` covers
    ``[anchor - 180 days, anchor - 90 days)`` and ``previous_1y`` covers
    ``[anchor - 730 days, anchor - 365 days)``. The ``window_days`` mapping
    records each window's nominal span in days (``0`` for ``all_time``).

    Active exclusion overrides remove matching events (within their optional
    scope) from signal computation. Affinity overrides are recorded explicitly
    in the profile without inventing weights or evidence.
    """
    if artist_limit < 0 or track_limit < 0 or recurrence_limit < 0:
        raise ValueError("profile limits must be non-negative")
    if context_id is not None and context_id < 1:
        raise ValueError("context_id must be a positive integer or None")

    active_contexts = tuple(
        sorted(
            (context for context in contexts if context.is_active),
            key=lambda context: context.context_id,
        )
    )
    if context_id is not None and all(
        context.context_id != context_id for context in active_contexts
    ):
        raise ValueError("selected context is not an active context")

    active_overrides = tuple(
        sorted(
            (
                override
                for override in overrides
                if override.is_active
                and _declaration_visible_in_context(override.context_id, context_id)
            ),
            key=lambda override: override.override_id,
        )
    )
    active_feedback = tuple(
        sorted(
            (
                item
                for item in feedback
                if item.is_active and _declaration_visible_in_context(item.context_id, context_id)
            ),
            key=lambda item: item.feedback_id,
        )
    )
    exclusions = tuple(
        override
        for override in active_overrides
        if override.direction is OverrideDirection.EXCLUSION
    )

    facts: list[_EventFact] = []
    included_events: list[ListeningEvent] = []
    source_counts: Counter[str] = Counter()
    identity_counts: dict[str, int] = {status.value: 0 for status in IdentityStatus}
    mbid_coverage = {"artist_mbid": 0, "album_mbid": 0, "track_mbid": 0}
    oldest: datetime | None = None
    newest: datetime | None = None
    excluded_by_override = 0

    for event in events:
        ts = event.timestamp_utc.astimezone(UTC)
        if _is_excluded(event, ts, exclusions):
            excluded_by_override += 1
            continue
        included_events.append(event)
        facts.append(
            _EventFact(
                timestamp_utc=ts,
                raw_artist=event.raw_artist,
                raw_track=event.raw_track,
                normalized_artist=event.normalized_artist,
                normalized_track=event.normalized_track,
                source=event.source,
                artist_mbid=event.artist_mbid,
                album_mbid=event.album_mbid,
                track_mbid=event.track_mbid,
                identity_status=event.identity_status,
            )
        )
        source_counts[event.source] += 1
        identity_counts[event.identity_status.value] += 1
        if event.artist_mbid is not None:
            mbid_coverage["artist_mbid"] += 1
        if event.album_mbid is not None:
            mbid_coverage["album_mbid"] += 1
        if event.track_mbid is not None:
            mbid_coverage["track_mbid"] += 1
        oldest = ts if oldest is None else min(oldest, ts)
        newest = ts if newest is None else max(newest, ts)

    windows: list[WindowProfile] = []
    specs: dict[str, tuple[datetime | None, datetime | None, bool]] = {}
    for window_name in WINDOW_ORDER:
        start, end, end_exclusive = _window_bounds(window_name, oldest=oldest, newest=newest)
        specs[window_name] = (start, end, end_exclusive)
        windows.append(
            _build_window(
                name=window_name,
                start=start,
                end=end,
                end_exclusive=end_exclusive,
                facts=facts,
                artist_limit=artist_limit,
                track_limit=track_limit,
            )
        )

    recurrence_artists, recurrence_truncated = _build_recurrence(
        facts=facts,
        specs=specs,
        limit=recurrence_limit,
    )

    coverage = ProfileCoverage(
        events_included=len(facts),
        excluded_by_override=excluded_by_override,
        identity_status_counts=identity_counts,
        mbid_coverage=mbid_coverage,
        source_counts=dict(sorted(source_counts.items())),
    )
    resolved_metadata_coverage = metadata_coverage or MetadataCoverage()
    resolved_metadata_signals = tuple(metadata_signals)
    if metadata_records:
        computed_coverage, computed_signals = compute_metadata(included_events, metadata_records)
        if metadata_coverage is None:
            resolved_metadata_coverage = computed_coverage
        if not metadata_signals:
            resolved_metadata_signals = computed_signals
    return TasteProfile(
        schema_version=PROFILE_SCHEMA_VERSION,
        algorithm_version=PROFILE_ALGORITHM_VERSION,
        window_days=dict(WINDOW_DAYS),
        anchor_utc=newest,
        artist_limit=artist_limit,
        track_limit=track_limit,
        windows=tuple(windows),
        coverage=coverage,
        overrides=active_overrides,
        feedback=active_feedback,
        contexts=active_contexts,
        context_id=context_id,
        metadata_coverage=resolved_metadata_coverage,
        metadata_signals=resolved_metadata_signals,
        recurrence_limit=recurrence_limit,
        recurrence_artists=recurrence_artists,
        recurrence_truncated=recurrence_truncated,
    )


def _window_bounds(
    name: str,
    *,
    oldest: datetime | None,
    newest: datetime | None,
) -> tuple[datetime | None, datetime | None, bool]:
    if newest is None or oldest is None:
        return None, None, name in ("previous_90d", "previous_1y")
    if name == "all_time":
        return oldest, newest, False
    if name == "90d":
        return newest - timedelta(days=90), newest, False
    if name == "previous_90d":
        return newest - timedelta(days=180), newest - timedelta(days=90), True
    if name == "1y":
        return newest - timedelta(days=365), newest, False
    if name == "previous_1y":
        return newest - timedelta(days=730), newest - timedelta(days=365), True
    raise ValueError(f"unknown window: {name}")


def _in_window(
    timestamp: datetime,
    start: datetime,
    end: datetime,
    end_exclusive: bool,
) -> bool:
    if end_exclusive:
        return start <= timestamp < end
    return start <= timestamp <= end


def _build_recurrence(
    *,
    facts: list[_EventFact],
    specs: dict[str, tuple[datetime | None, datetime | None, bool]],
    limit: int,
) -> tuple[tuple[ArtistRecurrence, ...], bool]:
    if not facts:
        return (), False

    presence: dict[str, set[str]] = {name: set() for name in WINDOW_ORDER}
    artist_stats: dict[str, _EntityStats] = {}
    for fact in facts:
        for name in WINDOW_ORDER:
            start, end, end_exclusive = specs[name]
            if start is None or end is None:
                continue
            if _in_window(fact.timestamp_utc, start, end, end_exclusive):
                presence[name].add(fact.normalized_artist)

        entry = artist_stats.get(fact.normalized_artist)
        if entry is None:
            entry = _EntityStats(
                plays=0,
                days=set(),
                first=fact.timestamp_utc,
                last=fact.timestamp_utc,
                raw_names=Counter(),
            )
            artist_stats[fact.normalized_artist] = entry
        entry.add(fact.timestamp_utc, fact.raw_artist)

    candidates: list[tuple[int, int, str, tuple[str, ...], _EntityStats]] = []
    for normalized_artist, entry in artist_stats.items():
        periods = tuple(name for name in WINDOW_ORDER if normalized_artist in presence[name])
        recent_count = sum(1 for name in periods if name in RECENT_RECURRENCE_WINDOWS)
        if recent_count >= 2:
            candidates.append((recent_count, entry.plays, normalized_artist, periods, entry))

    candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))
    truncated = len(candidates) > limit
    selected = candidates[:limit]
    recurrences = tuple(
        ArtistRecurrence(
            artist=entry.display_name(),
            normalized_artist=normalized_artist,
            periods=periods,
            is_recurring=True,
            plays=entry.plays,
            distinct_days=len(entry.days),
            first_played_utc=entry.first,
            last_played_utc=entry.last,
            method=RECURRENCE_METHOD,
            algorithm_version=PROFILE_ALGORITHM_VERSION,
        )
        for _, _, normalized_artist, periods, entry in selected
    )
    return recurrences, truncated


def _declaration_visible_in_context(
    declaration_context_id: int | None,
    selected_context_id: int | None,
) -> bool:
    if declaration_context_id is None:
        return True
    return selected_context_id is not None and declaration_context_id == selected_context_id


def _is_excluded(
    event: ListeningEvent,
    timestamp: datetime,
    exclusions: Sequence[UserOverride],
) -> bool:
    for override in exclusions:
        if override.scope_start_utc is not None and timestamp < override.scope_start_utc.astimezone(
            UTC
        ):
            continue
        if override.scope_end_utc is not None and timestamp > override.scope_end_utc.astimezone(
            UTC
        ):
            continue
        if event.normalized_artist != override.normalized_artist:
            continue
        if override.target_type is OverrideTarget.ARTIST:
            return True
        if event.normalized_track == override.normalized_track:
            return True
    return False


def _build_window(
    *,
    name: str,
    start: datetime | None,
    end: datetime | None,
    end_exclusive: bool,
    facts: list[_EventFact],
    artist_limit: int,
    track_limit: int,
) -> WindowProfile:
    if start is None or end is None:
        return WindowProfile(
            name=name,
            start_utc=None,
            end_utc=None,
            end_exclusive=end_exclusive,
            event_count=0,
            total_unique_artists=0,
            total_unique_tracks=0,
            artists_truncated=False,
            tracks_truncated=False,
            artist_signals=(),
            track_signals=(),
            active_days=0,
            plays_per_active_day=None,
            diversity=DiversitySummary(),
        )

    artist_stats: dict[str, _EntityStats] = {}
    track_stats: dict[tuple[str, str], _EntityStats] = {}
    active_days: set[object] = set()
    event_count = 0

    for fact in facts:
        if not _in_window(fact.timestamp_utc, start, end, end_exclusive):
            continue
        event_count += 1
        active_days.add(fact.timestamp_utc.date())

        artist_key = fact.normalized_artist
        artist_entry = artist_stats.get(artist_key)
        if artist_entry is None:
            artist_entry = _EntityStats(
                plays=0,
                days=set(),
                first=fact.timestamp_utc,
                last=fact.timestamp_utc,
                raw_names=Counter(),
            )
            artist_stats[artist_key] = artist_entry
        artist_entry.add(fact.timestamp_utc, fact.raw_artist)

        track_key = (fact.normalized_artist, fact.normalized_track)
        track_entry = track_stats.get(track_key)
        if track_entry is None:
            track_entry = _EntityStats(
                plays=0,
                days=set(),
                first=fact.timestamp_utc,
                last=fact.timestamp_utc,
                raw_names=Counter(),
            )
            track_stats[track_key] = track_entry
        track_entry.add(fact.timestamp_utc, fact.raw_track)

    artist_signals = _artist_signals(artist_stats, name, artist_limit)
    track_signals = _track_signals(track_stats, artist_stats, name, track_limit)
    plays_per_active_day = (event_count / len(active_days)) if active_days else None
    if event_count > 0:
        artist_plays = sorted((entry.plays for entry in artist_stats.values()), reverse=True)
        track_plays = sorted((entry.plays for entry in track_stats.values()), reverse=True)
        diversity = DiversitySummary(
            top_artist_share=artist_plays[0] / event_count,
            top_5_artists_share=sum(artist_plays[:5]) / event_count,
            top_track_share=track_plays[0] / event_count,
        )
    else:
        diversity = DiversitySummary()
    return WindowProfile(
        name=name,
        start_utc=start,
        end_utc=end,
        end_exclusive=end_exclusive,
        event_count=event_count,
        total_unique_artists=len(artist_stats),
        total_unique_tracks=len(track_stats),
        artists_truncated=len(artist_stats) > artist_limit,
        tracks_truncated=len(track_stats) > track_limit,
        artist_signals=artist_signals,
        track_signals=track_signals,
        active_days=len(active_days),
        plays_per_active_day=plays_per_active_day,
        diversity=diversity,
    )


def _artist_signals(
    stats: dict[str, _EntityStats],
    window: str,
    limit: int,
) -> tuple[PreferenceSignal, ...]:
    ordered = sorted(
        stats.items(),
        key=lambda item: (-item[1].plays, -len(item[1].days), item[0]),
    )
    signals: list[PreferenceSignal] = []
    for normalized_artist, entry in ordered[:limit]:
        signals.append(
            PreferenceSignal(
                entity_type=SignalEntityType.ARTIST,
                artist=entry.display_name(),
                normalized_artist=normalized_artist,
                window=window,
                method=SIGNAL_METHOD,
                algorithm_version=PROFILE_ALGORITHM_VERSION,
                evidence=EvidenceSummary(
                    plays=entry.plays,
                    distinct_days=len(entry.days),
                    first_played_utc=entry.first,
                    last_played_utc=entry.last,
                ),
            )
        )
    return tuple(signals)


def _track_signals(
    stats: dict[tuple[str, str], _EntityStats],
    artist_stats: dict[str, _EntityStats],
    window: str,
    limit: int,
) -> tuple[PreferenceSignal, ...]:
    ordered = sorted(
        stats.items(),
        key=lambda item: (-item[1].plays, -len(item[1].days), item[0][0], item[0][1]),
    )
    signals: list[PreferenceSignal] = []
    for (normalized_artist, normalized_track), entry in ordered[:limit]:
        signals.append(
            PreferenceSignal(
                entity_type=SignalEntityType.TRACK,
                artist=artist_stats[normalized_artist].display_name(),
                track=entry.display_name(),
                normalized_artist=normalized_artist,
                normalized_track=normalized_track,
                window=window,
                method=SIGNAL_METHOD,
                algorithm_version=PROFILE_ALGORITHM_VERSION,
                evidence=EvidenceSummary(
                    plays=entry.plays,
                    distinct_days=len(entry.days),
                    first_played_utc=entry.first,
                    last_played_utc=entry.last,
                ),
            )
        )
    return tuple(signals)
