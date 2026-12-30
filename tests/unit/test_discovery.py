import json
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from sonicfacet.discovery.catalog import MAX_CATALOG_BYTES, load_catalog_file
from sonicfacet.domain.discovery import (
    DISCOVERY_ALGORITHM_VERSION,
    Candidate,
    CandidateCatalog,
    DiscoveryCaveat,
    DiscoveryMode,
    RecommendationEvidence,
)
from sonicfacet.errors import SourceFormatError

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _write(tmp_path: Path, payload: object) -> Path:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_candidate_cleans_names_and_metadata() -> None:
    candidate = Candidate(
        candidate_id="  c-1  ",
        artist="  Alpha  ",
        track=" Song ",
        album="   ",
        genres=(" Pop ", "pop", "Rock", "", "  "),
        styles=("Indie", "INDIE"),
    )

    assert candidate.candidate_id == "c-1"
    assert candidate.artist == "Alpha"
    assert candidate.track == "Song"
    assert candidate.album is None
    assert candidate.genres == ("Pop", "Rock")
    assert candidate.styles == ("Indie",)


def test_candidate_rejects_blank_required_fields() -> None:
    with pytest.raises(PydanticValidationError):
        Candidate(candidate_id="c-1", artist="   ", track="Song")
    with pytest.raises(PydanticValidationError):
        Candidate(candidate_id="c-1", artist="Alpha", track="")
    with pytest.raises(PydanticValidationError):
        Candidate(candidate_id="c-1", artist="Alpha", track="Song", popularity=101)


def test_catalog_rejects_duplicate_ids() -> None:
    candidate = Candidate(candidate_id="dup", artist="A", track="T")
    with pytest.raises(PydanticValidationError):
        CandidateCatalog(source="synthetic", license="CC0-1.0", candidates=(candidate, candidate))


def test_recommendation_evidence_defaults() -> None:
    evidence = RecommendationEvidence()

    assert evidence.ranking_score == 0
    assert evidence.shared_genres == ()
    assert evidence.already_heard_track is False
    assert DiscoveryMode.DISCOVER.value == "discover"
    assert DiscoveryCaveat.SIMILARITY_NO_GENRES.value == "similarity_no_genres"
    assert DISCOVERY_ALGORITHM_VERSION == "discovery-baseline-v1"


def test_load_catalog_file_valid() -> None:
    catalog = load_catalog_file(FIXTURES / "synthetic_catalog.json")

    assert catalog.schema_version == "1"
    assert catalog.source == "synthetic"
    assert catalog.license == "CC0-1.0"
    assert len(catalog.candidates) == 8
    assert catalog.candidates[0].genres == ("Pop", "Rock")


def test_load_catalog_file_rejects_invalid_inputs(tmp_path: Path) -> None:
    with pytest.raises(SourceFormatError):
        load_catalog_file(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(SourceFormatError):
        load_catalog_file(bad_json)

    non_object = _write(tmp_path, ["not", "an", "object"])
    with pytest.raises(SourceFormatError):
        load_catalog_file(non_object)

    wrong_version = _write(
        tmp_path,
        {"schema_version": 2, "source": "s", "license": "l", "candidates": []},
    )
    with pytest.raises(SourceFormatError):
        load_catalog_file(wrong_version)

    missing_license = _write(
        tmp_path,
        {"schema_version": 1, "source": "s", "candidates": []},
    )
    with pytest.raises(SourceFormatError):
        load_catalog_file(missing_license)

    duplicate_ids = _write(
        tmp_path,
        {
            "schema_version": 1,
            "source": "s",
            "license": "CC0-1.0",
            "candidates": [
                {"candidate_id": "c-1", "artist": "A", "track": "T"},
                {"candidate_id": "c-1", "artist": "B", "track": "U"},
            ],
        },
    )
    with pytest.raises(SourceFormatError):
        load_catalog_file(duplicate_ids)


def test_load_catalog_file_error_messages_are_value_free(tmp_path: Path) -> None:
    secret = "private-candidate-value"
    path = _write(
        tmp_path,
        {
            "schema_version": 1,
            "source": "s",
            "license": "CC0-1.0",
            "candidates": [
                {"candidate_id": "c-1", "artist": secret, "track": "T", "release_year": 99}
            ],
        },
    )
    with pytest.raises(SourceFormatError) as excinfo:
        load_catalog_file(path)

    assert secret not in str(excinfo.value)
    assert "release_year" in str(excinfo.value)


def test_load_catalog_file_rejects_oversized_file(tmp_path: Path) -> None:
    path = _write(tmp_path, {"schema_version": 1, "source": "s", "license": "l", "candidates": []})
    with pytest.raises(SourceFormatError):
        load_catalog_file(path, max_bytes=8)
    assert MAX_CATALOG_BYTES == 64 * 1024 * 1024


def test_load_catalog_file_rejects_non_utf8(tmp_path: Path) -> None:
    path = tmp_path / "latin1.json"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(SourceFormatError):
        load_catalog_file(path)
