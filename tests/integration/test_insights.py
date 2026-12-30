from pathlib import Path

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.domain.insights import InsightCaveat, InsightKind
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_insights_from_profile_fixture() -> None:
    result = import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter())
    report = build_insights(build_profile(result.events))

    assert report.algorithm_version == "insights-baseline-v2"
    assert report.profile_algorithm_version == "profile-baseline-v3"
    assert [insight.kind for insight in report.insights] == [
        InsightKind.COVERAGE_SUMMARY,
        InsightKind.TOP_ARTIST_SHARE,
        InsightKind.TOP_TRACK_REPEAT,
        InsightKind.RECENT_ACTIVITY_COMPARISON,
        InsightKind.REPETITION_PATTERN,
        InsightKind.DIVERSITY_SUMMARY,
        InsightKind.PERIOD_COMPARISON,
        InsightKind.ARTIST_RECURRENCE,
    ]

    (
        coverage,
        top_artist,
        top_track,
        recent,
        repetition,
        diversity,
        period,
        recurrence,
    ) = report.insights
    assert coverage.caveats == (InsightCaveat.IDENTITY_UNCERTAINTY,)
    assert "5 listening event(s)" in coverage.description

    assert "Alpha" in top_artist.description
    assert "80.0%" in top_artist.description
    assert top_artist.caveats == ()

    assert "Recent Song" in top_track.description
    assert "2 play(s)" in top_track.description
    assert "2 distinct UTC day(s)" in top_track.description
    assert top_track.caveats == ()

    assert recent.title == "Recent top artist matches all-time top artist"
    assert recent.caveats == ()
    assert "all_time.artist:alpha" in recent.evidence_refs

    assert "5 event(s)" in repetition.description
    assert "5 active UTC day(s)" in repetition.description
    assert "1.00 play(s) per active day" in repetition.description
    assert repetition.evidence_refs == (
        "all_time.event_count",
        "all_time.active_days",
        "all_time.plays_per_active_day",
    )
    assert repetition.caveats == ()

    assert "2 unique artist(s)" in diversity.description
    assert "4 unique track(s)" in diversity.description
    assert "80.0%" in diversity.description
    assert diversity.caveats == ()

    assert "3 event(s)" in period.description
    assert "1 in the previous 90-day window" in period.description
    assert InsightCaveat.PREVIOUS_WINDOW_SPARSE in period.caveats
    assert InsightCaveat.SINGLE_EVENT_EVIDENCE not in period.caveats
    assert "90d.event_count" in period.evidence_refs
    assert "previous_90d.event_count" in period.evidence_refs

    assert "Alpha" in recurrence.description
    assert "2 recurring artist(s)" in recurrence.description
    assert recurrence.caveats == ()
    assert "profile.recurrence_artists" in recurrence.evidence_refs


def test_insights_on_empty_profile() -> None:
    report = build_insights(build_profile([]))

    assert len(report.insights) == 1
    insight = report.insights[0]
    assert insight.kind is InsightKind.COVERAGE_SUMMARY
    assert InsightCaveat.NO_EVENTS in insight.caveats
    assert report.anchor_utc is None


def test_insights_label_weak_single_event_evidence(tmp_path: Path) -> None:
    source = tmp_path / "single.json"
    source.write_text(
        '{"schema_version": 1, "events": ['
        '{"timestamp": "2026-01-01T10:00:00Z", "artist": "Solo", "track": "Only"}'
        "]}",
        encoding="utf-8",
    )
    result = import_file(source, CanonicalJsonAdapter())
    report = build_insights(build_profile(result.events))
    by_kind = {insight.kind: insight for insight in report.insights}

    assert InsightCaveat.SINGLE_EVENT_EVIDENCE in by_kind[InsightKind.COVERAGE_SUMMARY].caveats
    assert InsightCaveat.SINGLE_EVENT_EVIDENCE in by_kind[InsightKind.TOP_ARTIST_SHARE].caveats
    assert InsightCaveat.SINGLE_PLAY_EVIDENCE in by_kind[InsightKind.TOP_TRACK_REPEAT].caveats
    assert (
        InsightCaveat.SINGLE_EVENT_EVIDENCE
        in by_kind[InsightKind.RECENT_ACTIVITY_COMPARISON].caveats
    )
    assert InsightCaveat.SINGLE_EVENT_EVIDENCE in by_kind[InsightKind.PERIOD_COMPARISON].caveats
    assert InsightCaveat.PREVIOUS_WINDOW_EMPTY in by_kind[InsightKind.PERIOD_COMPARISON].caveats
    assert "Solo" in by_kind[InsightKind.ARTIST_RECURRENCE].description
    assert by_kind[InsightKind.ARTIST_RECURRENCE].caveats == ()
    assert InsightCaveat.SINGLE_EVENT_EVIDENCE in by_kind[InsightKind.REPETITION_PATTERN].caveats
    assert by_kind[InsightKind.DIVERSITY_SUMMARY].caveats == ()


def test_insights_flag_recent_shift_and_outdated_top_artist(tmp_path: Path) -> None:
    source = tmp_path / "shift.json"
    source.write_text(
        '{"schema_version": 1, "events": ['
        '{"timestamp": "2025-01-01T10:00:00Z", "artist": "Old", "track": "Old Song"},'
        '{"timestamp": "2025-01-02T10:00:00Z", "artist": "Old", "track": "Old Song"},'
        '{"timestamp": "2025-01-03T10:00:00Z", "artist": "Old", "track": "Old Song"},'
        '{"timestamp": "2026-06-30T10:00:00Z", "artist": "New", "track": "New Song"}'
        "]}",
        encoding="utf-8",
    )
    result = import_file(source, CanonicalJsonAdapter())
    report = build_insights(build_profile(result.events))
    comparison = next(
        insight
        for insight in report.insights
        if insight.kind is InsightKind.RECENT_ACTIVITY_COMPARISON
    )

    assert comparison.title == "Recent top artist differs from all-time top artist"
    assert "New" in comparison.description
    assert "Old" in comparison.description
    assert InsightCaveat.ALL_TIME_TOP_NOT_IN_RECENT_TOP in comparison.caveats
    assert InsightCaveat.SINGLE_EVENT_EVIDENCE in comparison.caveats
    assert InsightCaveat.RECENT_TOP_SIGNALS_TRUNCATED not in comparison.caveats
    recurrence = next(
        insight for insight in report.insights if insight.kind is InsightKind.ARTIST_RECURRENCE
    )
    assert "New" in recurrence.description
    assert "Old" not in recurrence.description
    assert recurrence.caveats == ()
