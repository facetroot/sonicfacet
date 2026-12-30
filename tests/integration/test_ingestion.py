from pathlib import Path

import pytest

from sonicfacet.domain.events import IdentityStatus
from sonicfacet.errors import SourceFormatError
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    ImportIssueKind,
    LastfmCsvAdapter,
    import_file,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_canonical_json_import_report() -> None:
    result = import_file(FIXTURES / "synthetic_canonical.json", CanonicalJsonAdapter())
    report = result.report

    assert report.source == "canonical_json"
    assert report.total_rows == 8
    assert report.accepted == 2
    assert report.rejected == 5
    assert report.duplicates == 1
    assert report.identity_status_counts == {"resolved": 1, "ambiguous": 0, "unresolved": 1}
    assert [issue.code for issue in report.issues] == [
        "duplicate_event",
        "sentinel_timestamp",
        "naive_timestamp",
        "invalid_mbid",
        "validation_error",
        "malformed_row",
    ]
    assert [issue.kind for issue in report.issues] == [
        ImportIssueKind.DUPLICATE,
        ImportIssueKind.REJECTED,
        ImportIssueKind.REJECTED,
        ImportIssueKind.REJECTED,
        ImportIssueKind.REJECTED,
        ImportIssueKind.REJECTED,
    ]
    assert all("Fixture" not in issue.message for issue in report.issues)


def test_canonical_json_issue_order_is_deterministic() -> None:
    adapter = CanonicalJsonAdapter()
    first = import_file(FIXTURES / "synthetic_canonical.json", adapter)
    second = import_file(FIXTURES / "synthetic_canonical.json", adapter)

    assert first.model_dump_json() == second.model_dump_json()


def test_canonical_json_normalizes_events() -> None:
    result = import_file(FIXTURES / "synthetic_canonical.json", CanonicalJsonAdapter())
    event = result.events[0]

    assert event.raw_artist == "Fixture Artist"
    assert event.normalized_artist == "fixture artist"
    assert event.timestamp_utc.isoformat() == "2026-01-01T10:00:00+00:00"
    assert event.track_mbid == "33333333-3333-4333-8333-333333333333"
    assert event.identity_status is IdentityStatus.RESOLVED
    assert result.events[1].identity_status is IdentityStatus.UNRESOLVED


def test_generic_csv_import_report() -> None:
    result = import_file(FIXTURES / "synthetic_generic.csv", GenericCsvAdapter())
    report = result.report

    assert report.source == "generic_csv"
    assert report.total_rows == 5
    assert report.accepted == 2
    assert report.rejected == 2
    assert report.duplicates == 1
    assert [issue.code for issue in report.issues] == [
        "duplicate_event",
        "sentinel_timestamp",
        "missing_field",
    ]
    assert result.events[0].timestamp_utc.isoformat() == "2026-02-01T13:00:00+00:00"
    assert result.events[0].source_event_id == "evt-1"


def test_identity_resolution_flags_mbid_conflicts() -> None:
    result = import_file(FIXTURES / "synthetic_identity.json", CanonicalJsonAdapter())
    report = result.report

    assert report.accepted == 6
    assert report.rejected == 0
    assert report.duplicates == 0
    assert report.identity_status_counts == {"resolved": 1, "ambiguous": 4, "unresolved": 1}
    assert report.mbid_coverage == {"artist_mbid": 5, "album_mbid": 1, "track_mbid": 5}

    reasons = {
        (event.raw_artist, event.raw_track): event.identity_reason for event in result.events
    }
    assert reasons[("Case Artist", "Song One")] == "conflicting_track_mbids"
    assert reasons[("CASE ARTIST", "song one")] == "conflicting_track_mbids"
    assert reasons[("Artist Variant", "Song Two")] == "conflicting_artist_mbids"
    assert reasons[("Artist  Variant", "Other")] == "conflicting_artist_mbids"
    assert reasons[("Solo Artist", "Song Three")] == "track_mbid_present"
    assert reasons[("No Id Artist", "Song Four")] == "missing_track_mbid"


def test_normalization_groups_name_variants() -> None:
    result = import_file(FIXTURES / "synthetic_identity.json", CanonicalJsonAdapter())
    first, second = result.events[0], result.events[1]

    assert first.normalized_artist == second.normalized_artist == "case artist"
    assert first.normalized_track == second.normalized_track == "song one"
    third, fourth = result.events[2], result.events[3]
    assert third.normalized_artist == fourth.normalized_artist == "artist variant"


def test_lastfm_csv_import_report() -> None:
    result = import_file(FIXTURES / "synthetic_lastfm.csv", LastfmCsvAdapter())
    report = result.report

    assert report.source == "lastfm_csv"
    assert report.adapter_version == "1"
    assert report.total_rows == 8
    assert report.accepted == 3
    assert report.rejected == 4
    assert report.duplicates == 1
    assert report.identity_status_counts == {"resolved": 1, "ambiguous": 0, "unresolved": 2}
    assert [issue.code for issue in report.issues] == [
        "duplicate_event",
        "sentinel_timestamp",
        "invalid_timestamp",
        "invalid_mbid",
        "missing_field",
    ]
    assert [issue.row_number for issue in report.issues] == [4, 5, 6, 7, 8]


def test_lastfm_csv_preserves_raw_uts_and_ignores_utc_time() -> None:
    result = import_file(FIXTURES / "synthetic_lastfm.csv", LastfmCsvAdapter())
    first = result.events[0]

    assert first.raw_timestamp == "1767261600"
    assert first.timestamp_utc.isoformat() == "2026-01-01T10:00:00+00:00"
    assert first.raw_artist == "Fixture Artist"
    assert first.track_mbid == "33333333-3333-4333-8333-333333333333"
    assert first.identity_status is IdentityStatus.RESOLVED

    no_ids = result.events[2]
    assert no_ids.raw_album is None
    assert no_ids.artist_mbid is None
    assert no_ids.album_mbid is None
    assert no_ids.track_mbid is None
    assert no_ids.identity_status is IdentityStatus.UNRESOLVED


def test_lastfm_csv_requires_expected_header(tmp_path: Path) -> None:
    source = tmp_path / "export.csv"
    source.write_text("uts,artist,track\n", encoding="utf-8")
    with pytest.raises(SourceFormatError):
        import_file(source, LastfmCsvAdapter())


def test_repeated_plays_at_different_timestamps_are_preserved(tmp_path: Path) -> None:
    source = tmp_path / "events.json"
    source.write_text(
        '{"schema_version": 1, "events": ['
        '{"timestamp": "2026-01-01T10:00:00Z", "artist": "A", "track": "T"},'
        '{"timestamp": "2026-01-01T10:01:00Z", "artist": "A", "track": "T"}'
        "]}",
        encoding="utf-8",
    )
    result = import_file(source, CanonicalJsonAdapter())
    assert result.report.accepted == 2
    assert result.events[0].idempotency_key != result.events[1].idempotency_key


def test_same_second_distinct_tracks_are_preserved(tmp_path: Path) -> None:
    source = tmp_path / "events.json"
    source.write_text(
        '{"schema_version": 1, "events": ['
        '{"timestamp": "2026-01-01T10:00:00Z", "artist": "A", "track": "T1"},'
        '{"timestamp": "2026-01-01T10:00:00Z", "artist": "A", "track": "T2"}'
        "]}",
        encoding="utf-8",
    )
    result = import_file(source, CanonicalJsonAdapter())
    assert result.report.accepted == 2
    assert result.report.duplicates == 0


def test_missing_file_raises_source_format_error(tmp_path: Path) -> None:
    with pytest.raises(SourceFormatError):
        import_file(tmp_path / "missing.csv", GenericCsvAdapter())


def test_invalid_json_raises_source_format_error(tmp_path: Path) -> None:
    source = tmp_path / "bad.json"
    source.write_text("{not json", encoding="utf-8")
    with pytest.raises(SourceFormatError):
        import_file(source, CanonicalJsonAdapter())


def test_unsupported_schema_version_raises_source_format_error(tmp_path: Path) -> None:
    source = tmp_path / "events.json"
    source.write_text('{"schema_version": 2, "events": []}', encoding="utf-8")
    with pytest.raises(SourceFormatError):
        import_file(source, CanonicalJsonAdapter())


def test_csv_missing_required_column_raises_source_format_error(tmp_path: Path) -> None:
    source = tmp_path / "events.csv"
    source.write_text("timestamp,artist\n2026-01-01T10:00:00Z,A\n", encoding="utf-8")
    with pytest.raises(SourceFormatError):
        import_file(source, GenericCsvAdapter())


def test_row_limit_is_enforced(tmp_path: Path) -> None:
    source = tmp_path / "events.json"
    source.write_text(
        '{"schema_version": 1, "events": ['
        '{"timestamp": "2026-01-01T10:00:00Z", "artist": "A", "track": "T1"},'
        '{"timestamp": "2026-01-01T10:01:00Z", "artist": "A", "track": "T2"}'
        "]}",
        encoding="utf-8",
    )
    with pytest.raises(SourceFormatError):
        import_file(source, CanonicalJsonAdapter(), max_rows=1)


def test_file_size_limit_is_enforced(tmp_path: Path) -> None:
    source = tmp_path / "events.json"
    source.write_text('{"schema_version": 1, "events": []}', encoding="utf-8")
    with pytest.raises(SourceFormatError):
        import_file(source, CanonicalJsonAdapter(), max_bytes=1)
