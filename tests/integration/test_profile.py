from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.analytics import build_profile
from sonicfacet.domain.events import ListeningEvent
from sonicfacet.domain.profile import PROFILE_ALGORITHM_VERSION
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

    assert profile.schema_version == "1"
    assert profile.algorithm_version == PROFILE_ALGORITHM_VERSION
    assert profile.anchor_utc == datetime(2026, 6, 30, 12, 0, tzinfo=UTC)
    assert [window.name for window in profile.windows] == ["all_time", "90d", "1y"]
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
