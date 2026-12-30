import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from sonicfacet.analytics.metadata import compute_metadata
from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.metadata import (
    MetadataDimension,
    MetadataEntityType,
    MetadataMatchStatus,
    MetadataRecord,
    MetadataRecordDraft,
)
from sonicfacet.errors import SourceFormatError
from sonicfacet.metadata import manual_json
from sonicfacet.metadata.manual_json import load_manual_metadata_file
from sonicfacet.metadata.service import (
    make_metadata_record,
    metadata_dedupe_key,
    resolve_seed_genres,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"
RETRIEVED_AT = "2026-07-01T12:00:00Z"


def _event(
    *,
    artist: str = "Alpha",
    track: str = "Recent Song",
    normalized_artist: str | None = None,
    normalized_track: str | None = None,
    artist_mbid: str | None = None,
    track_mbid: str | None = None,
    identity_status: IdentityStatus = IdentityStatus.RESOLVED,
    source: str = "lastfm",
) -> ListeningEvent:
    return ListeningEvent(
        idempotency_key="a" * 64,
        source=source,
        adapter_version="1",
        raw_timestamp=RETRIEVED_AT,
        timestamp_utc=datetime.fromisoformat(RETRIEVED_AT),
        raw_artist=artist,
        raw_track=track,
        normalized_artist=normalized_artist or artist.strip().casefold(),
        normalized_track=normalized_track or track.strip().casefold(),
        artist_mbid=artist_mbid,
        track_mbid=track_mbid,
        identity_status=identity_status,
    )


def _draft(**overrides: Any) -> MetadataRecordDraft:
    data: dict[str, Any] = {
        "entity_type": MetadataEntityType.TRACK,
        "artist": "Alpha",
        "track": "Recent Song",
        "genres": ["Synthpop"],
        "styles": ["Dream Pop"],
        "release_year": 2026,
        "source": "manual",
        "license": "CC0-1.0",
        "retrieved_at_utc": RETRIEVED_AT,
        "provenance_note": "Synthetic",
    }
    data.update(overrides)
    return MetadataRecordDraft.model_validate(data)


def _record(metadata_id: int, **overrides: Any) -> MetadataRecord:
    return make_metadata_record(_draft(**overrides), metadata_id)


def _write_json(path: Path, payload: Any) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _root_payload(records: list[Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "source": "manual",
        "license": "CC0-1.0",
        "retrieved_at": RETRIEVED_AT,
        "provenance_note": "Synthetic root note",
        "records": records,
    }


def test_load_fixture_counts_and_report() -> None:
    result = load_manual_metadata_file(FIXTURES / "synthetic_metadata.json")
    assert result.report.source == "manual"
    assert result.report.total_records == 6
    assert result.report.accepted == 6
    assert result.report.rejected == 0
    assert result.report.duplicates == 0
    assert result.report.issues == ()
    assert len(result.records) == 6
    for draft in result.records:
        assert draft.source == "manual"
        assert draft.license == "CC0-1.0"
        assert draft.retrieved_at_utc.isoformat() == "2026-07-01T12:00:00+00:00"
        assert draft.provenance_note == "Synthetic metadata fixture authored for tests."


def test_load_duplicate_within_file(tmp_path: Path) -> None:
    record = {"entity_type": "artist", "artist": "Alpha", "genres": ["Ambient"]}
    path = _write_json(tmp_path / "dupes.json", _root_payload([record, record]))
    result = load_manual_metadata_file(path)
    assert result.report.total_records == 2
    assert result.report.accepted == 1
    assert result.report.rejected == 0
    assert result.report.duplicates == 1
    assert len(result.records) == 1
    assert [(issue.row_number, issue.code) for issue in result.report.issues] == [
        (2, "duplicate_record")
    ]
    assert "Alpha" not in result.report.issues[0].message


def test_load_invalid_record_message_is_value_free(tmp_path: Path) -> None:
    records = [
        {"entity_type": "track", "artist": "Secret Artist", "genres": ["Ambient"]},
        {"entity_type": "artist", "artist": "   "},
        {"entity_type": "artist", "artist": "Alpha", "unexpected": "Secret Value"},
        "not-an-object",
        {"entity_type": "artist", "artist": "Alpha", "genres": ["Ambient"]},
    ]
    path = _write_json(tmp_path / "invalid.json", _root_payload(records))
    result = load_manual_metadata_file(path)
    assert result.report.total_records == 5
    assert result.report.accepted == 1
    assert result.report.rejected == 4
    assert result.report.duplicates == 0
    assert [issue.row_number for issue in result.report.issues] == [1, 2, 3, 4]
    assert all(issue.code == "validation_error" for issue in result.report.issues)
    for issue in result.report.issues:
        assert "Secret" not in issue.message
        assert "Alpha" not in issue.message


def test_load_rejects_schema_and_root_problems(tmp_path: Path) -> None:
    valid_record = {"entity_type": "artist", "artist": "Alpha"}
    cases: list[tuple[str, Any]] = [
        ("schema_number", {**_root_payload([valid_record]), "schema_version": 2}),
        ("schema_bool", {**_root_payload([valid_record]), "schema_version": True}),
        ("schema_string", {**_root_payload([valid_record]), "schema_version": "1"}),
        ("missing_license", {k: v for k, v in _root_payload([]).items() if k != "license"}),
        (
            "blank_source",
            {**_root_payload([valid_record]), "source": "   "},
        ),
        (
            "blank_license",
            {**_root_payload([valid_record]), "license": "  "},
        ),
        (
            "naive_retrieved_at",
            {**_root_payload([valid_record]), "retrieved_at": "2026-07-01T12:00:00"},
        ),
        (
            "bad_retrieved_at",
            {**_root_payload([valid_record]), "retrieved_at": "not-a-timestamp"},
        ),
        (
            "root_not_object",
            ["not", "an", "object"],
        ),
        (
            "extra_root_field",
            {**_root_payload([valid_record]), "surprise": "value"},
        ),
        (
            "records_not_list",
            {**_root_payload([]), "records": {"entity_type": "artist"}},
        ),
        (
            "provenance_not_string",
            {**_root_payload([valid_record]), "provenance_note": 42},
        ),
    ]
    for name, payload in cases:
        path = _write_json(tmp_path / f"{name}.json", payload)
        with pytest.raises(SourceFormatError):
            load_manual_metadata_file(path)


def test_load_rejects_bad_json_and_missing_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(SourceFormatError):
        load_manual_metadata_file(bad)

    with pytest.raises(SourceFormatError):
        load_manual_metadata_file(tmp_path / "missing.json")


def test_load_enforces_size_and_count_bounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = {"entity_type": "artist", "artist": "Alpha"}
    path = _write_json(tmp_path / "bounded.json", _root_payload([record, record]))

    monkeypatch.setattr(manual_json, "MAX_METADATA_BYTES", 10)
    with pytest.raises(SourceFormatError):
        load_manual_metadata_file(path)

    monkeypatch.setattr(manual_json, "MAX_METADATA_BYTES", 1024 * 1024)
    monkeypatch.setattr(manual_json, "MAX_METADATA_RECORDS", 1)
    with pytest.raises(SourceFormatError):
        load_manual_metadata_file(path)


def test_make_metadata_record_normalizes_names() -> None:
    draft = _draft(artist="  ALPHA  ", track="  Recent   Song ")
    record = make_metadata_record(draft, 7)
    assert record.metadata_id == 7
    assert record.artist == "ALPHA"
    assert record.track == "Recent   Song"
    assert record.normalized_artist == "alpha"
    assert record.normalized_track == "recent song"


def test_metadata_dedupe_key_is_deterministic_and_normalized() -> None:
    first = _draft(genres=["Synthpop", "Pop"], styles=["Dream Pop"])
    second = _draft(
        artist=" alpha ",
        track="RECENT SONG",
        genres=["pop", "synthpop"],
        styles=["dream  pop"],
        provenance_note="synthetic",
    )
    assert metadata_dedupe_key(first) == metadata_dedupe_key(second)
    assert metadata_dedupe_key(first) == metadata_dedupe_key(make_metadata_record(first, 1))
    assert metadata_dedupe_key(first) != metadata_dedupe_key(_draft(release_year=2025))
    assert metadata_dedupe_key(_draft(match_status=MetadataMatchStatus.AMBIGUOUS)) != (
        metadata_dedupe_key(first)
    )


def test_resolve_seed_genres_prefers_track_then_artist() -> None:
    records = [
        _record(
            1,
            entity_type=MetadataEntityType.ARTIST,
            track=None,
            genres=["Ambient", "Electronic"],
        ),
        _record(2, genres=["Synthpop", "Ambient"]),
        _record(3, genres=["pop"]),
        _record(
            4,
            genres=["Noise"],
            match_status=MetadataMatchStatus.AMBIGUOUS,
        ),
    ]
    assert resolve_seed_genres(records, artist=" alpha ", track="RECENT SONG") == (
        "Ambient",
        "pop",
        "Synthpop",
    )
    assert resolve_seed_genres(records, artist="Alpha", track="Unknown") == (
        "Ambient",
        "Electronic",
    )
    assert resolve_seed_genres(records, artist="Nobody", track="Nothing") == ()


def test_compute_metadata_fixture_coverage_and_signals() -> None:
    result = load_manual_metadata_file(FIXTURES / "synthetic_metadata.json")
    records = tuple(
        make_metadata_record(draft, index) for index, draft in enumerate(result.records, start=1)
    )
    events = [
        _event(artist="Alpha", track="Recent Song"),
        _event(artist="Alpha", track="Recent Song", source="spotify"),
        _event(artist="Alpha", track="Old Song"),
        _event(
            artist="Beta",
            track="Anchor Song",
            track_mbid="33333333-3333-4333-8333-333333333333",
        ),
        _event(artist="Beta", track="Anchor Song"),
        _event(
            artist="Gamma",
            track="Unknown Song",
            identity_status=IdentityStatus.AMBIGUOUS,
        ),
        _event(artist="Delta", track="No Metadata"),
    ]
    coverage, signals = compute_metadata(events, records)
    assert coverage.records_total == 6
    assert coverage.events_with_metadata == 5
    assert coverage.events_without_metadata == 1
    assert coverage.events_skipped_ambiguous == 1
    assert coverage.source_counts == {"manual": 6}

    by_key = {(signal.dimension, signal.value): signal for signal in signals}
    genre = by_key[(MetadataDimension.GENRE, "Synthpop")]
    assert genre.play_count == 2
    assert genre.artist_count == 1
    assert genre.sources == ("manual",)
    assert by_key[(MetadataDimension.STYLE, "Dream Pop")].play_count == 2
    assert by_key[(MetadataDimension.RELEASE_YEAR, "2026")].play_count == 2
    assert by_key[(MetadataDimension.GENRE, "Ambient")].play_count == 4
    assert by_key[(MetadataDimension.GENRE, "Rock")].play_count == 2
    assert by_key[(MetadataDimension.RELEASE_YEAR, "2001")].play_count == 1
    assert (MetadataDimension.GENRE, "Noise") not in by_key
    assert [(s.play_count, s.artist_count, s.dimension.value, s.value) for s in signals] == sorted(
        ((s.play_count, s.artist_count, s.dimension.value, s.value) for s in signals),
        key=lambda item: (-item[0], -item[1], item[2], item[3]),
    )


def test_compute_metadata_mbid_matching_fails_closed() -> None:
    records = (
        _record(
            1,
            entity_type=MetadataEntityType.ARTIST,
            track=None,
            artist_mbid="artist-a",
            genres=["Artist Genre"],
        ),
        _record(2, track_mbid="track-a", genres=["Track Genre"]),
        _record(
            3,
            artist_mbid="artist-b",
            track_mbid="track-b",
            genres=["Combined Genre"],
        ),
    )
    events = [
        _event(artist="Alpha", track="Recent Song"),
        _event(artist="Alpha", track="Recent Song", artist_mbid="artist-x"),
        _event(artist="Alpha", track="Recent Song", artist_mbid="artist-a", track_mbid="other"),
        _event(
            artist="Alpha",
            track="Recent Song",
            artist_mbid="artist-a",
            track_mbid="track-a",
        ),
        _event(
            artist="Alpha",
            track="Recent Song",
            artist_mbid="artist-x",
            track_mbid="track-b",
        ),
        _event(
            artist="Alpha",
            track="Recent Song",
            artist_mbid="artist-b",
            track_mbid="track-b",
        ),
    ]
    coverage, signals = compute_metadata(events, records)
    assert coverage.events_with_metadata == 3
    assert coverage.events_without_metadata == 3
    by_key = {(signal.dimension, signal.value): signal for signal in signals}
    assert by_key[(MetadataDimension.GENRE, "Artist Genre")].play_count == 2
    assert by_key[(MetadataDimension.GENRE, "Track Genre")].play_count == 1
    assert by_key[(MetadataDimension.GENRE, "Combined Genre")].play_count == 1


def test_compute_metadata_unions_records_case_insensitively_and_tracks_sources() -> None:
    records = (
        _record(
            2,
            genres=["Rock", "rock"],
            styles=["Alternative"],
            release_year=None,
            source="second",
        ),
        _record(
            1,
            genres=["rock", "Electronic"],
            styles=["alternative"],
            release_year=2020,
            source="first",
            license="CC-BY-4.0",
        ),
        _record(
            3,
            genres=[],
            styles=[],
            release_year=None,
            match_reason="no values",
            source="empty",
        ),
    )
    events = [
        _event(artist="Alpha", track="Recent Song"),
        _event(artist="Alpha", track="Recent Song", normalized_artist="alpha"),
    ]
    coverage, signals = compute_metadata(events, records)
    assert coverage.records_total == 3
    assert coverage.events_with_metadata == 2
    assert coverage.events_without_metadata == 0
    assert coverage.source_counts == {"empty": 1, "first": 1, "second": 1}
    assert [(s.dimension, s.value, s.play_count) for s in signals] == [
        (MetadataDimension.GENRE, "Electronic", 2),
        (MetadataDimension.GENRE, "rock", 2),
        (MetadataDimension.RELEASE_YEAR, "2020", 2),
        (MetadataDimension.STYLE, "alternative", 2),
    ]
    genres = {signal.value: signal for signal in signals if signal.dimension.value == "genre"}
    assert genres["rock"].sources == ("first", "second")
    assert genres["Electronic"].sources == ("first",)


def test_compute_metadata_matched_record_without_values_counts_as_without() -> None:
    records = (_record(1, genres=[], styles=[], release_year=None),)
    events = [_event(artist="Alpha", track="Recent Song")]
    coverage, signals = compute_metadata(events, records)
    assert coverage.events_with_metadata == 0
    assert coverage.events_without_metadata == 1
    assert signals == ()
