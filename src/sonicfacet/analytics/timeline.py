"""Deterministic anchored timeline and lifecycle builder (v0.3).

Periods are anchored to the newest included event, not wall-clock time.
Period ``0`` covers ``[anchor - period_days, anchor]`` inclusively; period
``i >= 1`` covers ``[anchor - (i + 1) * period_days, anchor - i * period_days)``
half-open so boundary events are counted exactly once. Lifecycle labels are
explicit presence/count rules over those periods and never claim inner states.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import OverrideDirection, OverrideTarget, UserOverride
from sonicfacet.domain.profile import SignalEntityType
from sonicfacet.domain.timeline import (
    LIFECYCLE_METHOD,
    LIFECYCLE_RULE_VERSION,
    TIMELINE_ALGORITHM_VERSION,
    TIMELINE_SCHEMA_VERSION,
    TIMELINE_SIGNAL_METHOD,
    LifecycleSignal,
    LifecycleStatus,
    TimelineCaveat,
    TimelineCoverage,
    TimelineInsight,
    TimelineInsightKind,
    TimelinePeriod,
    TimelineReport,
    TimelineSignal,
)

DEFAULT_PERIOD_DAYS = 90
DEFAULT_PERIOD_COUNT = 8
DEFAULT_TIMELINE_ARTIST_LIMIT = 10
DEFAULT_TIMELINE_TRACK_LIMIT = 10
DEFAULT_LIFECYCLE_LIMIT = 50


@dataclass(frozen=True, slots=True)
class _Fact:
    timestamp_utc: datetime
    raw_artist: str
    raw_track: str
    normalized_artist: str
    normalized_track: str
    identity_status: IdentityStatus


@dataclass(slots=True)
class _EntityStats:
    plays: int = 0
    days: set[object] = field(default_factory=set)
    raw_names: Counter[str] = field(default_factory=Counter)

    def add(self, timestamp: datetime, raw_name: str) -> None:
        self.plays += 1
        self.days.add(timestamp.date())
        self.raw_names[raw_name] += 1

    def display_name(self) -> str:
        return min(self.raw_names.items(), key=lambda item: (-item[1], item[0]))[0]


@dataclass(slots=True)
class _PeriodStats:
    event_count: int
    active_days: int
    artists: dict[str, _EntityStats]
    tracks: dict[tuple[str, str], _EntityStats]


def _display_name(counts: Counter[str]) -> str:
    return min(counts.items(), key=lambda item: (-item[1], item[0]))[0]


def _override_context_id(override: UserOverride) -> int | None:
    value = getattr(override, "context_id", None)
    return value if isinstance(value, int) else None


def _visible_overrides(
    overrides: Sequence[UserOverride],
    context_id: int | None,
) -> tuple[UserOverride, ...]:
    visible: list[UserOverride] = []
    for override in overrides:
        if not override.is_active:
            continue
        override_context = _override_context_id(override)
        if context_id is None:
            if override_context is not None:
                continue
        elif override_context is not None and override_context != context_id:
            continue
        visible.append(override)
    return tuple(sorted(visible, key=lambda override: override.override_id))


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


def _in_window(
    timestamp: datetime,
    start: datetime,
    end: datetime,
    end_exclusive: bool,
) -> bool:
    if end_exclusive:
        return start <= timestamp < end
    return start <= timestamp <= end


def _period_bounds(
    anchor: datetime,
    period_days: int,
    period_count: int,
) -> list[tuple[datetime, datetime, bool]]:
    bounds: list[tuple[datetime, datetime, bool]] = []
    for index in range(period_count):
        end = anchor - timedelta(days=index * period_days)
        start = anchor - timedelta(days=(index + 1) * period_days)
        bounds.append((start, end, index != 0))
    return bounds


def build_timeline(
    events: Iterable[ListeningEvent],
    *,
    period_days: int = DEFAULT_PERIOD_DAYS,
    period_count: int = DEFAULT_PERIOD_COUNT,
    artist_limit: int = DEFAULT_TIMELINE_ARTIST_LIMIT,
    track_limit: int = DEFAULT_TIMELINE_TRACK_LIMIT,
    lifecycle_limit: int = DEFAULT_LIFECYCLE_LIMIT,
    overrides: Sequence[UserOverride] = (),
    context_id: int | None = None,
) -> TimelineReport:
    """Build a deterministic anchored timeline with observable lifecycle labels.

    Active exclusion overrides visible in the selected context remove matching
    events (within their optional timestamp scope). Affinity overrides are
    ignored here because the timeline reports observation counts only.
    """
    if period_days < 1:
        raise ValueError("period_days must be positive")
    if period_count < 1:
        raise ValueError("period_count must be positive")
    if artist_limit < 0 or track_limit < 0 or lifecycle_limit < 0:
        raise ValueError("timeline limits must be non-negative")

    visible = _visible_overrides(overrides, context_id)
    exclusions = tuple(
        override for override in visible if override.direction is OverrideDirection.EXCLUSION
    )

    facts: list[_Fact] = []
    identity_counts: dict[str, int] = {status.value: 0 for status in IdentityStatus}
    excluded_by_override = 0
    for event in events:
        timestamp = event.timestamp_utc.astimezone(UTC)
        if _is_excluded(event, timestamp, exclusions):
            excluded_by_override += 1
            continue
        facts.append(
            _Fact(
                timestamp_utc=timestamp,
                raw_artist=event.raw_artist,
                raw_track=event.raw_track,
                normalized_artist=event.normalized_artist,
                normalized_track=event.normalized_track,
                identity_status=event.identity_status,
            )
        )
        identity_counts[event.identity_status.value] += 1

    if not facts:
        coverage = TimelineCoverage(
            events_included=0,
            excluded_by_override=excluded_by_override,
            events_outside_periods=0,
            identity_status_counts=identity_counts,
        )
        return TimelineReport(
            schema_version=TIMELINE_SCHEMA_VERSION,
            algorithm_version=TIMELINE_ALGORITHM_VERSION,
            lifecycle_rule_version=LIFECYCLE_RULE_VERSION,
            anchor_utc=None,
            period_days=period_days,
            period_count=period_count,
            context_id=context_id,
            coverage=coverage,
            periods=(),
            lifecycle=(),
            lifecycle_truncated=False,
            caveats=(TimelineCaveat.NO_EVENTS,),
            insights=(),
        )

    anchor = max(fact.timestamp_utc for fact in facts)
    bounds = _period_bounds(anchor, period_days, period_count)
    grouped: list[list[_Fact]] = [[] for _ in range(period_count)]
    events_outside_periods = 0
    for fact in facts:
        matched = False
        for index, (start, end, end_exclusive) in enumerate(bounds):
            if _in_window(fact.timestamp_utc, start, end, end_exclusive):
                grouped[index].append(fact)
                matched = True
                break
        if not matched:
            events_outside_periods += 1

    periods: list[TimelinePeriod] = []
    period_stats: list[_PeriodStats] = []
    for index, period_facts in enumerate(grouped):
        start, end, end_exclusive = bounds[index]
        stats = _collect_period(period_facts)
        period_stats.append(stats)
        periods.append(
            _build_period(
                index=index,
                start=start,
                end=end,
                end_exclusive=end_exclusive,
                stats=stats,
                artist_limit=artist_limit,
                track_limit=track_limit,
            )
        )

    # Accumulate raw display names and presence only from events inside periods.
    artist_raw: dict[str, Counter[str]] = {}
    track_raw: dict[tuple[str, str], Counter[str]] = {}
    artist_presence: dict[str, dict[int, int]] = {}
    track_presence: dict[tuple[str, str], dict[int, int]] = {}
    for index, stats in enumerate(period_stats):
        for normalized_artist, entry in stats.artists.items():
            artist_raw.setdefault(normalized_artist, Counter()).update(entry.raw_names)
            artist_presence.setdefault(normalized_artist, {})[index] = entry.plays
        for track_key, entry in stats.tracks.items():
            track_raw.setdefault(track_key, Counter()).update(entry.raw_names)
            track_presence.setdefault(track_key, {})[index] = entry.plays

    lifecycle_candidates: list[LifecycleSignal] = []
    for normalized_artist, presence in artist_presence.items():
        lifecycle_candidates.append(
            _lifecycle_signal(
                entity_type=SignalEntityType.ARTIST,
                artist=_display_name(artist_raw[normalized_artist]),
                track=None,
                normalized_artist=normalized_artist,
                normalized_track=None,
                presence=presence,
                period_count=period_count,
            )
        )
    for (normalized_artist, normalized_track), presence in track_presence.items():
        lifecycle_candidates.append(
            _lifecycle_signal(
                entity_type=SignalEntityType.TRACK,
                artist=_display_name(artist_raw[normalized_artist]),
                track=_display_name(track_raw[(normalized_artist, normalized_track)]),
                normalized_artist=normalized_artist,
                normalized_track=normalized_track,
                presence=presence,
                period_count=period_count,
            )
        )
    lifecycle_candidates.sort(
        key=lambda signal: (
            -signal.periods_present,
            -signal.total_plays,
            signal.entity_type.value,
            signal.normalized_artist,
            signal.normalized_track or "",
        )
    )
    lifecycle_truncated = len(lifecycle_candidates) > lifecycle_limit
    lifecycle = tuple(lifecycle_candidates[:lifecycle_limit])

    coverage = TimelineCoverage(
        events_included=len(facts),
        excluded_by_override=excluded_by_override,
        events_outside_periods=events_outside_periods,
        identity_status_counts=identity_counts,
    )
    caveats = _caveats(
        events_included=len(facts),
        periods=periods,
        lifecycle_truncated=lifecycle_truncated,
        identity_counts=identity_counts,
        events_outside_periods=events_outside_periods,
    )
    insights = _insights(
        periods=periods,
        lifecycle=lifecycle,
        lifecycle_truncated=lifecycle_truncated,
        caveats=caveats,
    )
    return TimelineReport(
        schema_version=TIMELINE_SCHEMA_VERSION,
        algorithm_version=TIMELINE_ALGORITHM_VERSION,
        lifecycle_rule_version=LIFECYCLE_RULE_VERSION,
        anchor_utc=anchor,
        period_days=period_days,
        period_count=period_count,
        context_id=context_id,
        coverage=coverage,
        periods=tuple(periods),
        lifecycle=lifecycle,
        lifecycle_truncated=lifecycle_truncated,
        caveats=caveats,
        insights=insights,
    )


def _collect_period(facts: Sequence[_Fact]) -> _PeriodStats:
    days: set[object] = set()
    artists: dict[str, _EntityStats] = {}
    tracks: dict[tuple[str, str], _EntityStats] = {}
    for fact in facts:
        days.add(fact.timestamp_utc.date())
        artist_entry = artists.get(fact.normalized_artist)
        if artist_entry is None:
            artist_entry = _EntityStats()
            artists[fact.normalized_artist] = artist_entry
        artist_entry.add(fact.timestamp_utc, fact.raw_artist)
        track_key = (fact.normalized_artist, fact.normalized_track)
        track_entry = tracks.get(track_key)
        if track_entry is None:
            track_entry = _EntityStats()
            tracks[track_key] = track_entry
        track_entry.add(fact.timestamp_utc, fact.raw_track)
    return _PeriodStats(
        event_count=len(facts),
        active_days=len(days),
        artists=artists,
        tracks=tracks,
    )


def _build_period(
    *,
    index: int,
    start: datetime,
    end: datetime,
    end_exclusive: bool,
    stats: _PeriodStats,
    artist_limit: int,
    track_limit: int,
) -> TimelinePeriod:
    event_count = stats.event_count
    artist_signals: list[TimelineSignal] = []
    if event_count > 0:
        ordered_artists = sorted(
            stats.artists.items(),
            key=lambda item: (-item[1].plays, -len(item[1].days), item[0]),
        )
        for normalized_artist, entry in ordered_artists[:artist_limit]:
            artist_signals.append(
                TimelineSignal(
                    entity_type=SignalEntityType.ARTIST,
                    artist=entry.display_name(),
                    normalized_artist=normalized_artist,
                    plays=entry.plays,
                    distinct_days=len(entry.days),
                    share=entry.plays / event_count,
                    method=TIMELINE_SIGNAL_METHOD,
                    algorithm_version=TIMELINE_ALGORITHM_VERSION,
                )
            )

    track_signals: list[TimelineSignal] = []
    if event_count > 0:
        ordered_tracks = sorted(
            stats.tracks.items(),
            key=lambda item: (-item[1].plays, -len(item[1].days), item[0][0], item[0][1]),
        )
        for (normalized_artist, normalized_track), entry in ordered_tracks[:track_limit]:
            track_signals.append(
                TimelineSignal(
                    entity_type=SignalEntityType.TRACK,
                    artist=stats.artists[normalized_artist].display_name(),
                    track=entry.display_name(),
                    normalized_artist=normalized_artist,
                    normalized_track=normalized_track,
                    plays=entry.plays,
                    distinct_days=len(entry.days),
                    share=entry.plays / event_count,
                    method=TIMELINE_SIGNAL_METHOD,
                    algorithm_version=TIMELINE_ALGORITHM_VERSION,
                )
            )

    return TimelinePeriod(
        index=index,
        name=f"period_{index}",
        start_utc=start,
        end_utc=end,
        end_exclusive=end_exclusive,
        event_count=event_count,
        active_days=stats.active_days,
        total_unique_artists=len(stats.artists),
        total_unique_tracks=len(stats.tracks),
        artists_truncated=len(stats.artists) > artist_limit,
        tracks_truncated=len(stats.tracks) > track_limit,
        artist_signals=tuple(artist_signals),
        track_signals=tuple(track_signals),
    )


def _lifecycle_label(
    presence: dict[int, int], period_count: int, periods_present: int
) -> LifecycleStatus:
    latest_present = presence.get(0, 0) > 0
    if latest_present:
        if presence.get(1, 0) == 0:
            return LifecycleStatus.EMERGING
        threshold = max(2, (period_count + 1) // 2)
        if periods_present >= threshold:
            return LifecycleStatus.LONG_RUNNING
        return LifecycleStatus.RECURRING
    if periods_present == 1:
        return LifecycleStatus.TEMPORARY
    return LifecycleStatus.DORMANT


def _lifecycle_signal(
    *,
    entity_type: SignalEntityType,
    artist: str,
    track: str | None,
    normalized_artist: str,
    normalized_track: str | None,
    presence: dict[int, int],
    period_count: int,
) -> LifecycleSignal:
    periods_present = len(presence)
    total_plays = sum(presence.values())
    latest_period_plays = presence.get(0, 0)
    return LifecycleSignal(
        entity_type=entity_type,
        artist=artist,
        track=track,
        normalized_artist=normalized_artist,
        normalized_track=normalized_track,
        label=_lifecycle_label(presence, period_count, periods_present),
        periods_present=periods_present,
        latest_period_plays=latest_period_plays,
        total_plays=total_plays,
        first_period_index=max(presence),
        last_period_index=min(presence),
        rule_version=LIFECYCLE_RULE_VERSION,
        method=LIFECYCLE_METHOD,
    )


def _caveats(
    *,
    events_included: int,
    periods: Sequence[TimelinePeriod],
    lifecycle_truncated: bool,
    identity_counts: dict[str, int],
    events_outside_periods: int,
) -> tuple[TimelineCaveat, ...]:
    caveats: list[TimelineCaveat] = []
    if events_included == 0:
        caveats.append(TimelineCaveat.NO_EVENTS)
    else:
        non_empty_periods = sum(1 for period in periods if period.event_count > 0)
        if non_empty_periods < 2:
            caveats.append(TimelineCaveat.SPARSE_PERIODS)
    if any(period.artists_truncated or period.tracks_truncated for period in periods):
        caveats.append(TimelineCaveat.TRUNCATED_PERIOD_SIGNALS)
    if lifecycle_truncated:
        caveats.append(TimelineCaveat.TRUNCATED_LIFECYCLE)
    ambiguous = identity_counts.get(IdentityStatus.AMBIGUOUS.value, 0)
    unresolved = identity_counts.get(IdentityStatus.UNRESOLVED.value, 0)
    if ambiguous + unresolved > 0:
        caveats.append(TimelineCaveat.IDENTITY_UNCERTAINTY)
    if events_outside_periods > 0:
        caveats.append(TimelineCaveat.OUTSIDE_PERIODS)
    return tuple(caveats)


def _insights(
    *,
    periods: Sequence[TimelinePeriod],
    lifecycle: Sequence[LifecycleSignal],
    lifecycle_truncated: bool,
    caveats: tuple[TimelineCaveat, ...],
) -> tuple[TimelineInsight, ...]:
    sparse = TimelineCaveat.SPARSE_PERIODS in caveats
    return (
        _lifecycle_summary_insight(lifecycle, lifecycle_truncated, sparse),
        _period_shift_insight(periods),
        _recurring_artists_insight(lifecycle, lifecycle_truncated, sparse),
    )


def _lifecycle_summary_insight(
    lifecycle: Sequence[LifecycleSignal],
    lifecycle_truncated: bool,
    sparse: bool,
) -> TimelineInsight:
    counts: Counter[str] = Counter(signal.label.value for signal in lifecycle)
    ordered_labels = [status.value for status in LifecycleStatus]
    counts_text = ", ".join(f"{label}={counts.get(label, 0)}" for label in ordered_labels)
    persistent = [
        signal
        for signal in lifecycle
        if signal.label in (LifecycleStatus.LONG_RUNNING, LifecycleStatus.RECURRING)
    ]
    description = (
        f"Lifecycle labels over {len(lifecycle)} observable entity signal(s): {counts_text}. "
        "Labels describe listening presence across anchored periods, not inner states."
    )
    if persistent:
        top = persistent[0]
        description += (
            f" Top recurring/long-running signal is {top.artist}"
            + (f" - {top.track}" if top.track is not None else "")
            + f" ({top.label.value}, {top.periods_present} period(s), "
            f"{top.total_plays} play(s))."
        )
    else:
        description += " No recurring or long-running signal met the presence rule."
    if lifecycle_truncated:
        description += " The lifecycle list was truncated to the configured limit."
    return TimelineInsight(
        kind=TimelineInsightKind.LIFECYCLE_SUMMARY,
        title="Lifecycle summary",
        description=description,
        evidence_refs=("lifecycle", "coverage.events_included"),
        caveats=(TimelineCaveat.SPARSE_PERIODS,) if sparse else (),
    )


def _period_shift_insight(periods: Sequence[TimelinePeriod]) -> TimelineInsight:
    recent = periods[0]
    previous = periods[1] if len(periods) > 1 else None
    caveats: list[TimelineCaveat] = []
    evidence_refs: list[str] = ["period_0.event_count"]
    recent_top = recent.artist_signals[0] if recent.artist_signals else None
    previous_top = (
        previous.artist_signals[0] if previous is not None and previous.artist_signals else None
    )

    if previous is None:
        caveats.append(TimelineCaveat.SPARSE_PERIODS)
        description = (
            f"Only one anchored period is configured; period_0 has {recent.event_count} "
            "event(s) and no previous period is available for comparison."
        )
    else:
        evidence_refs.append("period_1.event_count")
        if previous.event_count == 0:
            caveats.append(TimelineCaveat.SPARSE_PERIODS)
        delta = recent.event_count - previous.event_count
        description = (
            f"Period_0 has {recent.event_count} event(s) versus {previous.event_count} "
            f"in period_1 (change of {delta:+d} event(s))."
        )

    if recent_top is not None:
        evidence_refs.append("period_0.top_artist")
        description += (
            f" Top artist in period_0 is {recent_top.artist} ({recent_top.plays} play(s))."
        )
    if previous_top is not None:
        evidence_refs.append("period_1.top_artist")
        description += (
            f" Top artist in period_1 is {previous_top.artist} ({previous_top.plays} play(s))."
        )
    elif previous is not None and previous.event_count > 0:
        description += " Period_1 has no comparable top artist."

    return TimelineInsight(
        kind=TimelineInsightKind.PERIOD_SHIFT,
        title="Recent period shift",
        description=description,
        evidence_refs=tuple(evidence_refs),
        caveats=tuple(caveats),
    )


def _recurring_artists_insight(
    lifecycle: Sequence[LifecycleSignal],
    lifecycle_truncated: bool,
    sparse: bool,
) -> TimelineInsight:
    recurring = [
        signal
        for signal in lifecycle
        if signal.entity_type is SignalEntityType.ARTIST
        and signal.label in (LifecycleStatus.LONG_RUNNING, LifecycleStatus.RECURRING)
    ]
    evidence_refs: list[str] = ["lifecycle"]
    if not recurring:
        description = (
            "No artist met the recurring or long-running presence rule across the "
            "configured anchored periods."
        )
    else:
        names = ", ".join(
            f"{signal.artist} ({signal.label.value}, {signal.periods_present} period(s))"
            for signal in recurring[:5]
        )
        description = f"{len(recurring)} recurring/long-running artist(s): {names}."
        if lifecycle_truncated:
            description += " The lifecycle list was truncated to the configured limit."
        evidence_refs.extend(
            f"lifecycle.artist:{signal.normalized_artist}" for signal in recurring[:5]
        )
    return TimelineInsight(
        kind=TimelineInsightKind.RECURRING_ARTISTS,
        title="Recurring artists",
        description=description,
        evidence_refs=tuple(evidence_refs),
        caveats=(TimelineCaveat.SPARSE_PERIODS,) if sparse else (),
    )
