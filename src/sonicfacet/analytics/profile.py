"""Deterministic baseline profile builder (evidence counts, no learned model)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import OverrideDirection, OverrideTarget, UserOverride
from sonicfacet.domain.profile import (
    PROFILE_ALGORITHM_VERSION,
    PROFILE_SCHEMA_VERSION,
    SIGNAL_METHOD,
    EvidenceSummary,
    PreferenceSignal,
    ProfileCoverage,
    SignalEntityType,
    TasteProfile,
    WindowProfile,
)

WINDOW_DAYS: dict[str, int] = {"all_time": 0, "90d": 90, "1y": 365}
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
    overrides: Sequence[UserOverride] = (),
) -> TasteProfile:
    """Build a deterministic profile from normalized events.

    Windows are anchored to the newest event in the input, not wall-clock time.
    ``90d`` and ``1y`` include events at or after ``anchor - N days`` and at or
    before ``anchor``. ``all_time`` spans the oldest to newest event.

    Active exclusion overrides remove matching events (within their optional
    scope) from signal computation. Affinity overrides are recorded explicitly
    in the profile without inventing weights or evidence.
    """
    if artist_limit < 0 or track_limit < 0:
        raise ValueError("profile limits must be non-negative")

    active_overrides = tuple(
        sorted(
            (override for override in overrides if override.is_active),
            key=lambda override: override.override_id,
        )
    )
    exclusions = tuple(
        override
        for override in active_overrides
        if override.direction is OverrideDirection.EXCLUSION
    )

    facts: list[_EventFact] = []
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
    for window_name, days in WINDOW_DAYS.items():
        if newest is None or oldest is None:
            start: datetime | None = None
        elif days == 0:
            start = oldest
        else:
            start = newest - timedelta(days=days)
        windows.append(
            _build_window(
                name=window_name,
                start=start,
                end=newest,
                facts=facts,
                artist_limit=artist_limit,
                track_limit=track_limit,
            )
        )

    coverage = ProfileCoverage(
        events_included=len(facts),
        excluded_by_override=excluded_by_override,
        identity_status_counts=identity_counts,
        mbid_coverage=mbid_coverage,
        source_counts=dict(sorted(source_counts.items())),
    )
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
    )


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
    facts: list[_EventFact],
    artist_limit: int,
    track_limit: int,
) -> WindowProfile:
    if start is None or end is None:
        return WindowProfile(
            name=name,
            start_utc=None,
            end_utc=None,
            event_count=0,
            total_unique_artists=0,
            total_unique_tracks=0,
            artists_truncated=False,
            tracks_truncated=False,
            artist_signals=(),
            track_signals=(),
        )

    artist_stats: dict[str, _EntityStats] = {}
    track_stats: dict[tuple[str, str], _EntityStats] = {}
    event_count = 0

    for fact in facts:
        if not (start <= fact.timestamp_utc <= end):
            continue
        event_count += 1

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
    return WindowProfile(
        name=name,
        start_utc=start,
        end_utc=end,
        event_count=event_count,
        total_unique_artists=len(artist_stats),
        total_unique_tracks=len(track_stats),
        artists_truncated=len(artist_stats) > artist_limit,
        tracks_truncated=len(track_stats) > track_limit,
        artist_signals=artist_signals,
        track_signals=track_signals,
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
