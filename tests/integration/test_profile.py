from datetime import UTC, datetime, timedelta
from pathlib import Path

from sonicfacet.analytics import build_profile
from sonicfacet.domain.events import ListeningEvent
from sonicfacet.domain.metadata import MetadataCoverage, MetadataDimension, MetadataSignal
from sonicfacet.domain.profile import (
    PROFILE_ALGORITHM_VERSION,
    TasteProfile,
)
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    import_file,
    import_file_to_store,
)
from sonicfacet.storage import SqliteStore

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _profile_events() -> tuple[ListeningEvent, ...]:
    result = import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter())
    return result.events


def test_profile_windows_anchor_to_latest_event() -> None:
    profile = build_profile(_profile_events())

    assert profile.schema_version == "4"
    assert profile.algorithm_version == PROFILE_ALGORITHM_VERSION
    assert profile.anchor_utc == datetime(2026, 6, 30, 12, 0, tzinfo=UTC)
    assert [window.name for window in profile.windows] == [
        "all_time",
        "90d",
        "previous_90d",
        "1y",
        "previous_1y",
    ]
    assert profile.window_days == {
        "all_time": 0,
        "90d": 90,
        "previous_90d": 90,
        "1y": 365,
        "previous_1y": 365,
    }
    windows = {window.name: window for window in profile.windows}

    all_time = windows["all_time"]
    assert all_time.event_count == 5
    assert all_time.total_unique_artists == 2
    assert all_time.total_unique_tracks == 4
    assert all_time.start_utc == datetime(2025, 1, 1, 10, 0, tzinfo=UTC)

    top_artist = all_time.artist_signals[0]
    assert top_artist.artist == "Alpha"
    assert top_artist.normalized_artist == "alpha"
    assert top_artist.evidence.plays == 4
    assert top_artist.evidence.distinct_days == 4
    assert top_artist.window == "all_time"
    assert top_artist.algorithm_version == PROFILE_ALGORITHM_VERSION

    top_track = all_time.track_signals[0]
    assert top_track.artist == "Alpha"
    assert top_track.track == "Recent Song"
    assert top_track.evidence.plays == 2
    assert top_track.evidence.distinct_days == 2

    recent = windows["90d"]
    assert recent.start_utc == datetime(2026, 4, 1, 12, 0, tzinfo=UTC)
    assert recent.event_count == 3
    assert recent.total_unique_tracks == 2
    assert recent.artist_signals[0].evidence.plays == 2

    year = windows["1y"]
    assert year.start_utc == datetime(2025, 6, 30, 12, 0, tzinfo=UTC)
    assert year.event_count == 4
    assert year.total_unique_tracks == 3

    previous_90d = windows["previous_90d"]
    assert previous_90d.end_exclusive is True
    assert previous_90d.start_utc == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert previous_90d.end_utc == recent.start_utc
    assert previous_90d.event_count == 1

    previous_1y = windows["previous_1y"]
    assert previous_1y.end_exclusive is True
    assert previous_1y.start_utc == datetime(2024, 6, 30, 12, 0, tzinfo=UTC)
    assert previous_1y.end_utc == year.start_utc
    assert previous_1y.event_count == 1

    assert all_time.end_exclusive is False
    assert all_time.active_days == 5
    assert all_time.plays_per_active_day == 1.0
    assert all_time.diversity.top_artist_share == 0.8
    assert all_time.diversity.top_5_artists_share == 1.0
    assert all_time.diversity.top_track_share == 0.4
    assert recent.diversity.top_artist_share is not None
    assert abs(recent.diversity.top_artist_share - 2 / 3) < 1e-9

    assert [entry.normalized_artist for entry in profile.recurrence_artists] == ["alpha", "beta"]
    alpha = profile.recurrence_artists[0]
    assert alpha.periods == ("all_time", "90d", "previous_90d", "1y", "previous_1y")
    assert alpha.plays == 4
    assert alpha.distinct_days == 4
    assert alpha.is_recurring is True
    assert alpha.method == "recurrence_across_windows_v1"
    assert alpha.algorithm_version == PROFILE_ALGORITHM_VERSION
    assert profile.recurrence_truncated is False


def test_profile_coverage_and_limitations() -> None:
    profile = build_profile(_profile_events())

    assert profile.coverage.events_included == 5
    assert profile.coverage.identity_status_counts == {
        "resolved": 1,
        "ambiguous": 0,
        "unresolved": 4,
    }
    assert profile.coverage.mbid_coverage == {
        "artist_mbid": 0,
        "album_mbid": 0,
        "track_mbid": 1,
    }
    assert profile.coverage.source_counts == {"canonical_json": 5}
    assert "style" in profile.coverage.unsupported_dimensions
    assert "plays_are_not_endorsement" in profile.coverage.limitations
    assert "previous_windows_are_half_open" in profile.coverage.limitations


def test_profile_limits_and_truncation() -> None:
    profile = build_profile(_profile_events(), artist_limit=1, track_limit=1)
    all_time = profile.windows[0]

    assert all_time.total_unique_artists == 2
    assert all_time.total_unique_tracks == 4
    assert len(all_time.artist_signals) == 1
    assert len(all_time.track_signals) == 1
    assert all_time.artists_truncated is True
    assert all_time.tracks_truncated is True


def test_empty_profile_is_deterministic() -> None:
    profile = build_profile([])

    assert profile.anchor_utc is None
    assert profile.coverage.events_included == 0
    assert all(window.event_count == 0 for window in profile.windows)
    assert all(window.start_utc is None and window.end_utc is None for window in profile.windows)
    assert all(
        window.artist_signals == () and window.track_signals == () for window in profile.windows
    )
    assert all(window.active_days == 0 for window in profile.windows)
    assert all(window.plays_per_active_day is None for window in profile.windows)
    assert all(window.diversity.top_artist_share is None for window in profile.windows)
    assert profile.recurrence_artists == ()
    assert profile.recurrence_truncated is False
    assert profile.metadata_coverage == MetadataCoverage()
    assert profile.metadata_signals == ()


def _events_from_timestamps(
    tmp_path: Path, rows: list[tuple[datetime, str, str]]
) -> list[ListeningEvent]:
    payload = ", ".join(
        f'{{"timestamp": "{timestamp.isoformat()}", "artist": "{artist}", "track": "{track}"}}'
        for timestamp, artist, track in rows
    )
    source = tmp_path / "events.json"
    source.write_text(
        f'{{"schema_version": 1, "events": [{payload}]}}',
        encoding="utf-8",
    )
    return list(import_file(source, CanonicalJsonAdapter()).events)


def test_previous_windows_are_half_open_and_recurrence_filters(tmp_path: Path) -> None:
    anchor = datetime(2026, 6, 30, 12, 0, tzinfo=UTC)
    events = _events_from_timestamps(
        tmp_path,
        [
            (anchor, "Alpha", "Anchor Song"),
            (anchor - timedelta(days=90), "Alpha", "Boundary Recent"),
            (anchor - timedelta(days=180), "Beta", "Boundary Previous"),
            (anchor - timedelta(days=365), "Gamma", "Year Boundary"),
            (anchor - timedelta(days=730), "Delta", "Previous Year Boundary"),
        ],
    )
    profile = build_profile(events)
    windows = {window.name: window for window in profile.windows}

    assert windows["all_time"].event_count == 5
    assert windows["90d"].event_count == 2
    assert windows["previous_90d"].event_count == 1
    assert windows["1y"].event_count == 4
    assert windows["previous_1y"].event_count == 1
    assert windows["previous_90d"].artist_signals[0].artist == "Beta"
    assert windows["previous_1y"].artist_signals[0].artist == "Delta"

    assert windows["all_time"].active_days == 5
    assert windows["all_time"].plays_per_active_day == 1.0
    assert windows["all_time"].diversity.top_artist_share == 0.4
    assert windows["all_time"].diversity.top_5_artists_share == 1.0
    assert windows["all_time"].diversity.top_track_share == 0.2

    recurring = {entry.normalized_artist: entry for entry in profile.recurrence_artists}
    assert set(recurring) == {"alpha", "beta"}
    assert recurring["alpha"].periods == ("all_time", "90d", "1y")
    assert recurring["beta"].periods == ("all_time", "previous_90d", "1y")


def test_recurrence_limit_and_truncation() -> None:
    limited = build_profile(_profile_events(), recurrence_limit=1)
    assert len(limited.recurrence_artists) == 1
    assert limited.recurrence_artists[0].normalized_artist == "alpha"
    assert limited.recurrence_truncated is True

    none = build_profile(_profile_events(), recurrence_limit=0)
    assert none.recurrence_artists == ()
    assert none.recurrence_truncated is True


def test_same_day_repetition_metrics(tmp_path: Path) -> None:
    timestamp = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    events = _events_from_timestamps(
        tmp_path,
        [
            (timestamp, "Solo", "Same Song"),
            (timestamp + timedelta(hours=2), "Solo", "Same Song"),
        ],
    )
    profile = build_profile(events)
    all_time = profile.windows[0]
    assert all_time.event_count == 2
    assert all_time.active_days == 1
    assert all_time.plays_per_active_day == 2.0
    assert all_time.diversity.top_artist_share == 1.0
    assert all_time.diversity.top_track_share == 1.0


def test_profile_accepts_and_defaults_metadata() -> None:
    default_profile = build_profile(_profile_events())
    assert default_profile.metadata_coverage == MetadataCoverage()
    assert default_profile.metadata_signals == ()

    coverage = MetadataCoverage(records_total=1, events_with_metadata=1, source_counts={"mb": 1})
    signal = MetadataSignal(
        dimension=MetadataDimension.GENRE,
        value="Rock",
        play_count=1,
        artist_count=1,
        sources=("mb",),
    )
    enriched = build_profile(
        _profile_events(), metadata_coverage=coverage, metadata_signals=(signal,)
    )
    assert enriched.metadata_coverage == coverage
    assert enriched.metadata_signals == (signal,)


def test_old_v2_profile_json_still_validates() -> None:
    current = build_profile(_profile_events())
    legacy = current.model_dump(mode="json")
    legacy["schema_version"] = "2"
    legacy.pop("metadata_coverage")
    legacy.pop("metadata_signals")
    legacy.pop("recurrence_limit")
    legacy.pop("recurrence_artists")
    legacy.pop("recurrence_truncated")
    legacy["coverage"]["limitations"] = [
        item
        for item in legacy["coverage"]["limitations"]
        if item != "previous_windows_are_half_open"
    ]
    for window in legacy["windows"]:
        window.pop("end_exclusive")
        window.pop("active_days")
        window.pop("plays_per_active_day")
        window.pop("diversity")

    restored = TasteProfile.model_validate(legacy)
    assert restored.schema_version == "2"
    assert restored.metadata_coverage == MetadataCoverage()
    assert restored.metadata_signals == ()
    assert restored.recurrence_limit == 50
    assert restored.recurrence_artists == ()
    assert restored.recurrence_truncated is False
    assert all(window.end_exclusive is False for window in restored.windows)
    assert all(window.active_days == 0 for window in restored.windows)
    assert all(window.diversity.top_artist_share is None for window in restored.windows)


def test_profile_is_deterministic() -> None:
    first = build_profile(_profile_events())
    second = build_profile(_profile_events())
    assert first.model_dump_json() == second.model_dump_json()


def test_store_iterates_events_and_persists_snapshots(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    adapter = CanonicalJsonAdapter()
    with SqliteStore(db_path) as store:
        imported = import_file_to_store(FIXTURES / "synthetic_profile.json", adapter, store)
        events = list(store.iter_events())
        assert tuple(events) == imported.result.events

        profile = build_profile(store.iter_events())
        snapshot = store.save_profile_snapshot(profile, created_at=datetime(2026, 7, 1, tzinfo=UTC))
        assert snapshot.snapshot_id == 1
        assert store.count_profile_snapshots() == 1

        latest = store.latest_profile_snapshot()
        assert latest == snapshot
        assert latest is not None
        assert latest.profile.model_dump_json() == profile.model_dump_json()

        second = store.save_profile_snapshot(profile)
        assert second.snapshot_id == 2
        latest_again = store.latest_profile_snapshot()
        assert latest_again is not None and latest_again.snapshot_id == 2
