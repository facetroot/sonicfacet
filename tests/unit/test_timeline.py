import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from sonicfacet.analytics import build_timeline
from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import (
    OverrideDirection,
    OverrideTarget,
    UserOverride,
)
from sonicfacet.domain.profile import SignalEntityType
from sonicfacet.domain.timeline import (
    LIFECYCLE_RULE_VERSION,
    TIMELINE_ALGORITHM_VERSION,
    TIMELINE_SCHEMA_VERSION,
    LifecycleStatus,
    TimelineCaveat,
    TimelineInsightKind,
)

ANCHOR = datetime(2026, 6, 30, 12, 0, tzinfo=UTC)


def _event(
    timestamp: datetime,
    artist: str = "Artist A",
    track: str = "Track A",
    *,
    identity_status: IdentityStatus = IdentityStatus.RESOLVED,
    suffix: str = "",
) -> ListeningEvent:
    key = hashlib.sha256(f"{artist}|{track}|{timestamp.isoformat()}|{suffix}".encode()).hexdigest()
    return ListeningEvent(
        idempotency_key=key,
        source="synthetic",
        adapter_version="test-v1",
        raw_timestamp=timestamp.isoformat(),
        timestamp_utc=timestamp,
        raw_artist=artist,
        raw_track=track,
        normalized_artist=artist.casefold(),
        normalized_track=track.casefold(),
        identity_status=identity_status,
    )


class _ScopedOverride(UserOverride):
    context_id: int | None = None


def _override(
    override_id: int,
    artist: str,
    *,
    target_type: OverrideTarget = OverrideTarget.ARTIST,
    track: str | None = None,
    context_id: int | None = None,
    scope_start_utc: datetime | None = None,
    scope_end_utc: datetime | None = None,
    retracted: bool = False,
    direction: OverrideDirection = OverrideDirection.EXCLUSION,
) -> _ScopedOverride:
    return _ScopedOverride(
        override_id=override_id,
        target_type=target_type,
        direction=direction,
        artist=artist,
        track=track,
        scope_start_utc=scope_start_utc,
        scope_end_utc=scope_end_utc,
        normalized_artist=artist.casefold(),
        normalized_track=track.casefold() if track is not None else None,
        created_at_utc=ANCHOR,
        retracted_at_utc=ANCHOR if retracted else None,
        context_id=context_id,
    )


def test_empty_input_returns_no_events_report() -> None:
    report = build_timeline([], period_days=30, period_count=4)

    assert report.schema_version == TIMELINE_SCHEMA_VERSION
    assert report.algorithm_version == TIMELINE_ALGORITHM_VERSION
    assert report.lifecycle_rule_version == LIFECYCLE_RULE_VERSION
    assert report.anchor_utc is None
    assert report.period_days == 30
    assert report.period_count == 4
    assert report.periods == ()
    assert report.lifecycle == ()
    assert report.lifecycle_truncated is False
    assert report.coverage.events_included == 0
    assert report.coverage.excluded_by_override == 0
    assert report.coverage.events_outside_periods == 0
    assert report.caveats == (TimelineCaveat.NO_EVENTS,)
    assert report.insights == ()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"period_days": 0}, "period_days"),
        ({"period_days": -5}, "period_days"),
        ({"period_count": 0}, "period_count"),
        ({"period_count": -1}, "period_count"),
        ({"artist_limit": -1}, "limits"),
        ({"track_limit": -1}, "limits"),
        ({"lifecycle_limit": -1}, "limits"),
    ],
)
def test_validation_rejects_invalid_arguments(kwargs: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build_timeline([], **kwargs)


def test_periods_anchor_to_newest_event_and_respect_boundaries() -> None:
    events = [
        _event(ANCHOR, suffix="anchor"),
        _event(ANCHOR - timedelta(days=30), suffix="p0-start"),
        _event(ANCHOR - timedelta(days=30, seconds=1), suffix="p1-end"),
        _event(ANCHOR - timedelta(days=60), suffix="p1-start"),
        _event(ANCHOR - timedelta(days=90), suffix="p2-start"),
        _event(ANCHOR - timedelta(days=90, seconds=1), suffix="outside"),
    ]

    report = build_timeline(events, period_days=30, period_count=3)

    assert report.anchor_utc == ANCHOR
    assert report.coverage.events_included == 6
    assert report.coverage.events_outside_periods == 1
    assert report.coverage.excluded_by_override == 0
    assert TimelineCaveat.OUTSIDE_PERIODS in report.caveats
    assert [period.name for period in report.periods] == [
        "period_0",
        "period_1",
        "period_2",
    ]
    assert [period.end_exclusive for period in report.periods] == [False, True, True]
    assert [period.event_count for period in report.periods] == [2, 2, 1]
    assert report.periods[0].start_utc == ANCHOR - timedelta(days=30)
    assert report.periods[0].end_utc == ANCHOR
    assert report.periods[1].start_utc == ANCHOR - timedelta(days=60)
    assert report.periods[1].end_utc == ANCHOR - timedelta(days=30)
    assert report.periods[2].start_utc == ANCHOR - timedelta(days=90)
    assert report.periods[2].end_utc == ANCHOR - timedelta(days=60)


def test_period_stats_shares_and_signal_truncation() -> None:
    events = [
        _event(ANCHOR, "Alpha", "Song 1", suffix="1"),
        _event(ANCHOR - timedelta(days=1), "Alpha", "Song 1", suffix="2"),
        _event(ANCHOR - timedelta(days=2), "Alpha", "Song 2", suffix="3"),
        _event(ANCHOR - timedelta(days=3), "Beta", "Song 3", suffix="4"),
    ]

    report = build_timeline(
        events,
        period_days=30,
        period_count=2,
        artist_limit=1,
        track_limit=1,
    )

    period = report.periods[0]
    assert period.event_count == 4
    assert period.active_days == 4
    assert period.total_unique_artists == 2
    assert period.total_unique_tracks == 3
    assert period.artists_truncated is True
    assert period.tracks_truncated is True
    assert len(period.artist_signals) == 1
    assert len(period.track_signals) == 1

    artist_signal = period.artist_signals[0]
    assert artist_signal.entity_type is SignalEntityType.ARTIST
    assert artist_signal.artist == "Alpha"
    assert artist_signal.normalized_artist == "alpha"
    assert artist_signal.plays == 3
    assert artist_signal.distinct_days == 3
    assert artist_signal.share == pytest.approx(0.75)
    assert artist_signal.method == "timeline_evidence_v1"
    assert artist_signal.algorithm_version == TIMELINE_ALGORITHM_VERSION

    track_signal = period.track_signals[0]
    assert track_signal.entity_type is SignalEntityType.TRACK
    assert track_signal.artist == "Alpha"
    assert track_signal.track == "Song 1"
    assert track_signal.normalized_artist == "alpha"
    assert track_signal.normalized_track == "song 1"
    assert track_signal.plays == 2
    assert track_signal.distinct_days == 2
    assert track_signal.share == pytest.approx(0.5)

    assert report.periods[1].event_count == 0
    assert report.periods[1].artist_signals == ()
    assert TimelineCaveat.TRUNCATED_PERIOD_SIGNALS in report.caveats
    assert TimelineCaveat.SPARSE_PERIODS in report.caveats


def _lifecycle_events() -> list[ListeningEvent]:
    events: list[ListeningEvent] = []

    def add(artist: str, period_index: int) -> None:
        timestamp = ANCHOR - timedelta(days=period_index * 30, hours=period_index)
        events.append(_event(timestamp, artist, f"Song {artist}", suffix=f"{period_index}"))

    # Emerging: latest only. Recurring: latest and previous only (2 < threshold 4).
    # Long-running: latest four periods. Temporary: one older period only.
    # Dormant: two older periods only.
    add("Emerging", 0)
    add("Recurring", 0)
    add("Recurring", 1)
    for index in range(4):
        add("LongRunning", index)
    add("Temporary", 3)
    add("Dormant", 2)
    add("Dormant", 3)
    return events


def test_lifecycle_labels_and_fields() -> None:
    report = build_timeline(_lifecycle_events(), period_days=30, period_count=8)

    artist_signals = {
        signal.normalized_artist: signal
        for signal in report.lifecycle
        if signal.entity_type is SignalEntityType.ARTIST
    }
    assert artist_signals["emerging"].label is LifecycleStatus.EMERGING
    assert artist_signals["recurring"].label is LifecycleStatus.RECURRING
    assert artist_signals["longrunning"].label is LifecycleStatus.LONG_RUNNING
    assert artist_signals["temporary"].label is LifecycleStatus.TEMPORARY
    assert artist_signals["dormant"].label is LifecycleStatus.DORMANT

    long_running = artist_signals["longrunning"]
    assert long_running.periods_present == 4
    assert long_running.latest_period_plays == 1
    assert long_running.total_plays == 4
    assert long_running.first_period_index == 3
    assert long_running.last_period_index == 0
    assert long_running.rule_version == LIFECYCLE_RULE_VERSION
    assert long_running.method == "lifecycle_presence_v1"

    temporary = artist_signals["temporary"]
    assert temporary.periods_present == 1
    assert temporary.latest_period_plays == 0
    assert temporary.first_period_index == 3
    assert temporary.last_period_index == 3

    dormant = artist_signals["dormant"]
    assert dormant.periods_present == 2
    assert dormant.first_period_index == 3
    assert dormant.last_period_index == 2
    assert dormant.total_plays == 2

    assert any(signal.entity_type is SignalEntityType.TRACK for signal in report.lifecycle)
    assert report.lifecycle_truncated is False


def test_lifecycle_limit_truncates_and_sets_caveat() -> None:
    report = build_timeline(
        _lifecycle_events(),
        period_days=30,
        period_count=8,
        lifecycle_limit=1,
    )

    assert len(report.lifecycle) == 1
    assert report.lifecycle[0].normalized_artist == "longrunning"
    assert report.lifecycle_truncated is True
    assert TimelineCaveat.TRUNCATED_LIFECYCLE in report.caveats


def test_overrides_apply_context_scope_and_timestamp_scope() -> None:
    events = [
        _event(ANCHOR, "GlobalBlock", "Song 1", suffix="1"),
        _event(ANCHOR - timedelta(days=1), "ScopedBlock", "Song 2", suffix="2"),
        _event(ANCHOR - timedelta(days=2), "Kept", "Song 3", suffix="3"),
        _event(ANCHOR - timedelta(days=3), "Kept", "Song 4", suffix="4"),
    ]
    overrides = [
        _override(1, "GlobalBlock"),
        _override(2, "ScopedBlock", context_id=2),
        _override(3, "Kept", target_type=OverrideTarget.TRACK, track="Song 4", context_id=2),
        _override(4, "GlobalBlock", retracted=True),
        _override(5, "Kept", direction=OverrideDirection.AFFINITY, context_id=2),
    ]

    default_report = build_timeline(events, period_days=30, period_count=2, overrides=overrides)
    assert default_report.context_id is None
    assert default_report.coverage.events_included == 3
    assert default_report.coverage.excluded_by_override == 1

    context_report = build_timeline(
        events,
        period_days=30,
        period_count=2,
        overrides=overrides,
        context_id=2,
    )
    assert context_report.context_id == 2
    assert context_report.coverage.events_included == 1
    assert context_report.coverage.excluded_by_override == 3

    other_context = build_timeline(
        events,
        period_days=30,
        period_count=2,
        overrides=overrides,
        context_id=3,
    )
    assert other_context.coverage.events_included == 3
    assert other_context.coverage.excluded_by_override == 1

    scoped = [
        _override(
            10,
            "Kept",
            scope_start_utc=ANCHOR - timedelta(days=3, hours=1),
            scope_end_utc=ANCHOR - timedelta(days=2, hours=23),
        )
    ]
    scoped_report = build_timeline(events, period_days=30, period_count=2, overrides=scoped)
    assert scoped_report.coverage.events_included == 3
    assert scoped_report.coverage.excluded_by_override == 1


def test_caveats_identity_and_outside_order() -> None:
    events = [
        _event(ANCHOR, "Alpha", "Song 1", suffix="anchor"),
        _event(
            ANCHOR - timedelta(days=1),
            "Beta",
            "Song 2",
            identity_status=IdentityStatus.AMBIGUOUS,
            suffix="ambiguous",
        ),
        _event(
            ANCHOR - timedelta(days=31),
            "Delta",
            "Song 4",
            suffix="previous-period",
        ),
        _event(
            ANCHOR - timedelta(days=400),
            "Gamma",
            "Song 3",
            identity_status=IdentityStatus.UNRESOLVED,
            suffix="outside",
        ),
    ]

    report = build_timeline(events, period_days=30, period_count=2)

    assert report.coverage.events_included == 4
    assert report.coverage.events_outside_periods == 1
    assert report.coverage.identity_status_counts == {
        "resolved": 2,
        "ambiguous": 1,
        "unresolved": 1,
    }
    assert report.caveats == (
        TimelineCaveat.IDENTITY_UNCERTAINTY,
        TimelineCaveat.OUTSIDE_PERIODS,
    )


def test_insights_are_deterministic_and_evidence_backed() -> None:
    events = _lifecycle_events()
    report = build_timeline(events, period_days=30, period_count=8)

    assert [insight.kind for insight in report.insights] == [
        TimelineInsightKind.LIFECYCLE_SUMMARY,
        TimelineInsightKind.PERIOD_SHIFT,
        TimelineInsightKind.RECURRING_ARTISTS,
    ]
    shift = report.insights[1]
    assert "period_0.event_count" in shift.evidence_refs
    assert "period_1.event_count" in shift.evidence_refs
    assert "period_0.top_artist" in shift.evidence_refs
    assert shift.caveats == ()

    recurring = report.insights[2]
    assert "lifecycle.artist:longrunning" in recurring.evidence_refs
    assert "LongRunning" in recurring.description

    # Input order must not affect the derived report.
    reversed_report = build_timeline(list(reversed(events)), period_days=30, period_count=8)
    assert reversed_report == report


def test_period_shift_marks_sparse_when_previous_period_empty() -> None:
    events = [_event(ANCHOR, "Alpha", "Song 1", suffix="1")]

    report = build_timeline(events, period_days=30, period_count=2)

    assert report.periods[0].event_count == 1
    assert report.periods[1].event_count == 0
    assert TimelineCaveat.SPARSE_PERIODS in report.caveats
    shift = report.insights[1]
    assert shift.kind is TimelineInsightKind.PERIOD_SHIFT
    assert TimelineCaveat.SPARSE_PERIODS in shift.caveats

    lifecycle_summary = report.insights[0]
    assert "emerging=2" in lifecycle_summary.description
    recurring = report.insights[2]
    assert recurring.kind is TimelineInsightKind.RECURRING_ARTISTS
    assert "No artist" in recurring.description
    assert TimelineCaveat.SPARSE_PERIODS in recurring.caveats
