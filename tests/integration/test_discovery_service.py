import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonicfacet.analytics import build_profile
from sonicfacet.discovery import discover, find_similar, load_catalog_file
from sonicfacet.domain.discovery import (
    DISCOVERY_ALGORITHM_VERSION,
    EVALUATION_ALGORITHM_VERSION,
    POPULARITY_BASELINE_VERSION,
    SIMILARITY_ALGORITHM_VERSION,
    Candidate,
    CandidateCatalog,
    DiscoveryCaveat,
    DiscoveryMode,
)
from sonicfacet.domain.feedback import OverrideDirection, OverrideTarget, UserOverride
from sonicfacet.domain.metadata import MetadataDimension, MetadataSignal
from sonicfacet.domain.profile import TasteProfile
from sonicfacet.errors import SourceFormatError, ValidationError
from sonicfacet.evaluation import (
    EVALUATION_LIMITATIONS,
    evaluate_discovery,
    load_evaluation_labels_file,
)
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _profile() -> TasteProfile:
    result = import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter())
    return build_profile(result.events)


def _catalog() -> CandidateCatalog:
    return load_catalog_file(FIXTURES / "synthetic_catalog.json")


def _metadata_signals() -> tuple[MetadataSignal, ...]:
    return (
        MetadataSignal(
            dimension=MetadataDimension.GENRE,
            value="Pop",
            play_count=3,
            artist_count=1,
            sources=("synthetic",),
        ),
        MetadataSignal(
            dimension=MetadataDimension.STYLE,
            value="Indie",
            play_count=1,
            artist_count=1,
            sources=("synthetic",),
        ),
    )


def _exclusion(
    override_id: int,
    *,
    target_type: OverrideTarget,
    artist: str,
    track: str | None = None,
) -> UserOverride:
    return UserOverride(
        override_id=override_id,
        target_type=target_type,
        direction=OverrideDirection.EXCLUSION,
        artist=artist,
        track=track,
        normalized_artist=artist.casefold(),
        normalized_track=track.casefold() if track is not None else None,
        created_at_utc=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _profile_with_overrides(overrides: tuple[UserOverride, ...]) -> TasteProfile:
    result = import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter())
    return build_profile(result.events, overrides=overrides)


def test_discover_ranks_candidates_from_profile_and_metadata() -> None:
    profile = _profile()
    catalog = _catalog()

    result = discover(profile, catalog, metadata_signals=_metadata_signals())

    assert result.schema_version == "1"
    assert result.algorithm_version == DISCOVERY_ALGORITHM_VERSION
    assert result.mode is DiscoveryMode.DISCOVER
    assert result.profile_algorithm_version == profile.algorithm_version
    assert result.catalog_source == "synthetic"
    assert result.catalog_license == "CC0-1.0"
    assert result.catalog_size == 8
    assert result.excluded_candidates == 0
    assert [rec.candidate.candidate_id for rec in result.recommendations] == [
        "c-001",
        "c-002",
        "c-003",
        "c-007",
        "c-004",
        "c-008",
        "c-005",
        "c-006",
    ]
    assert [rec.rank for rec in result.recommendations] == list(range(1, 9))

    top = result.recommendations[0]
    assert top.candidate.artist == "Alpha"
    assert top.evidence.artist_plays == 4
    assert top.evidence.track_plays == 2
    assert top.evidence.genre_overlap_plays == 3
    assert top.evidence.shared_genres == ("Pop",)
    assert top.evidence.shared_styles == ("Indie",)
    assert top.evidence.already_heard_artist is True
    assert top.evidence.already_heard_track is True
    assert top.evidence.ranking_score == 13
    assert "artist 'Alpha' has 4 all-time play(s)" in top.explanation
    assert "track 'Recent Song' has 2 all-time play(s)" in top.explanation
    assert "shares genres: Pop" in top.explanation
    assert "shares styles: Indie" in top.explanation
    assert top.evidence_refs == (
        "all_time.track:alpha/recent song",
        "all_time.artist:alpha",
        "metadata.genre:pop",
        "metadata.style:indie",
        "candidate:c-001",
    )

    second = result.recommendations[1]
    assert second.candidate.candidate_id == "c-002"
    assert second.evidence.artist_plays == 4
    assert second.evidence.track_plays == 0
    assert second.evidence.ranking_score == 7
    assert second.evidence.already_heard_artist is True
    assert second.evidence.already_heard_track is False

    last = result.recommendations[-1]
    assert last.candidate.candidate_id == "c-006"
    assert last.evidence.ranking_score == 0
    assert "no matched listening evidence" in last.explanation
    assert last.evidence_refs == ("candidate:c-006",)
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED not in result.caveats


def test_discover_without_metadata_signals_flags_metadata_missing() -> None:
    profile = _profile()
    result = discover(profile, _catalog())

    assert DiscoveryCaveat.METADATA_MISSING in result.caveats
    top = result.recommendations[0]
    assert top.evidence.genre_overlap_plays == 0
    assert top.evidence.ranking_score == 10
    assert top.evidence.shared_genres == ()


def test_discover_limit_and_determinism() -> None:
    profile = _profile()
    catalog = _catalog()

    first = discover(profile, catalog, metadata_signals=_metadata_signals(), limit=3)
    second = discover(profile, catalog, metadata_signals=_metadata_signals(), limit=3)

    assert first == second
    assert len(first.recommendations) == 3
    assert [rec.rank for rec in first.recommendations] == [1, 2, 3]
    with pytest.raises(ValueError):
        discover(profile, catalog, limit=0)


def test_discover_hard_excludes_artist_and_track_overrides() -> None:
    artist_override = _exclusion(1, target_type=OverrideTarget.ARTIST, artist="Gamma")
    profile = _profile_with_overrides((artist_override,))

    result = discover(
        profile,
        _catalog(),
        metadata_signals=_metadata_signals(),
        limit=20,
    )

    assert result.excluded_candidates == 2
    ids = [rec.candidate.candidate_id for rec in result.recommendations]
    assert "c-004" not in ids
    assert "c-005" not in ids
    assert ids[0] == "c-001"

    track_override = _exclusion(
        2, target_type=OverrideTarget.TRACK, artist="Beta", track="Anchor Song"
    )
    profile = _profile_with_overrides((track_override,))
    result = discover(profile, _catalog(), metadata_signals=_metadata_signals())
    ids = [rec.candidate.candidate_id for rec in result.recommendations]
    assert result.excluded_candidates == 1
    assert "c-003" not in ids


def test_discover_hard_exclusion_ignores_override_scope() -> None:
    override = UserOverride(
        override_id=1,
        target_type=OverrideTarget.ARTIST,
        direction=OverrideDirection.EXCLUSION,
        artist="Gamma",
        scope_start_utc=datetime(2020, 1, 1, tzinfo=UTC),
        scope_end_utc=datetime(2020, 1, 2, tzinfo=UTC),
        normalized_artist="gamma",
        created_at_utc=datetime(2026, 1, 1, tzinfo=UTC),
    )
    profile = _profile_with_overrides((override,))
    result = discover(profile, _catalog(), metadata_signals=_metadata_signals())
    assert result.excluded_candidates == 2


def test_discover_caveats_on_empty_profile() -> None:
    profile = build_profile([])
    result = discover(profile, _catalog())

    assert DiscoveryCaveat.NO_EVENTS in result.caveats
    assert DiscoveryCaveat.METADATA_MISSING in result.caveats
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED in result.caveats
    # Deterministic canonical caveat ordering.
    ordered = [
        DiscoveryCaveat.NO_EVENTS,
        DiscoveryCaveat.TRUNCATED_PROFILE_SIGNALS,
        DiscoveryCaveat.METADATA_MISSING,
        DiscoveryCaveat.IDENTITY_UNCERTAINTY,
        DiscoveryCaveat.SIMILARITY_NO_GENRES,
        DiscoveryCaveat.NO_CANDIDATES_MATCHED,
    ]
    assert list(result.caveats) == [c for c in ordered if c in result.caveats]


def test_discover_empty_catalog_and_all_excluded() -> None:
    profile = _profile()
    empty = CandidateCatalog(source="synthetic", license="CC0-1.0", candidates=())
    result = discover(profile, empty, metadata_signals=_metadata_signals())
    assert result.recommendations == ()
    assert result.catalog_size == 0
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED in result.caveats

    exclusions = (
        _exclusion(1, target_type=OverrideTarget.ARTIST, artist="Alpha"),
        _exclusion(2, target_type=OverrideTarget.ARTIST, artist="Beta"),
        _exclusion(3, target_type=OverrideTarget.ARTIST, artist="Gamma"),
        _exclusion(4, target_type=OverrideTarget.ARTIST, artist="Delta"),
        _exclusion(5, target_type=OverrideTarget.ARTIST, artist="Epsilon"),
    )
    profile = _profile_with_overrides(exclusions)
    result = discover(profile, _catalog(), metadata_signals=_metadata_signals())
    assert result.excluded_candidates == 8
    assert result.recommendations == ()
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED in result.caveats


def test_discover_no_candidates_matched_when_all_scores_zero() -> None:
    profile = build_profile(
        import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter()).events[:0]
    )
    only_unknown = CandidateCatalog(
        source="synthetic",
        license="CC0-1.0",
        candidates=(Candidate(candidate_id="c-x", artist="Nobody", track="Nothing"),),
    )
    result = discover(profile, only_unknown)
    assert result.recommendations[0].evidence.ranking_score == 0
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED in result.caveats


def test_find_similar_from_catalog_seed_candidate() -> None:
    profile = _profile()
    catalog = _catalog()

    result = find_similar(
        profile,
        catalog,
        seed_artist="Alpha",
        seed_track="Recent Song",
    )

    assert result.algorithm_version == SIMILARITY_ALGORITHM_VERSION
    assert result.mode is DiscoveryMode.SIMILAR
    assert result.catalog_size == 8
    assert [rec.candidate.candidate_id for rec in result.recommendations] == [
        "c-008",
        "c-003",
        "c-002",
        "c-007",
        "c-004",
    ]
    ids = [rec.candidate.candidate_id for rec in result.recommendations]
    assert "c-001" not in ids

    top = result.recommendations[0]
    assert top.evidence.shared_genres == ("Pop", "Rock")
    assert top.evidence.shared_styles == ("Indie",)
    assert top.evidence.same_artist is False
    assert top.evidence.ranking_score == 5
    assert top.evidence.artist_plays == 0
    assert top.evidence.already_heard_track is False
    assert "shares genres: Pop, Rock" in top.explanation
    assert "shares styles: Indie" in top.explanation
    assert "candidate:c-008" in top.evidence_refs

    same_artist = next(
        rec for rec in result.recommendations if rec.candidate.candidate_id == "c-002"
    )
    assert same_artist.evidence.same_artist is True
    assert same_artist.evidence.artist_plays == 4
    assert same_artist.evidence.already_heard_artist is True
    assert same_artist.evidence.ranking_score == 3
    assert "same artist as seed" in same_artist.explanation
    assert "all_time.artist:alpha" in same_artist.evidence_refs


def test_find_similar_with_explicit_seed_genres() -> None:
    profile = _profile()
    result = find_similar(
        profile,
        _catalog(),
        seed_artist="Nobody",
        seed_track="Nothing",
        seed_genres=("electronic",),
    )

    assert [rec.candidate.candidate_id for rec in result.recommendations] == [
        "c-004",
        "c-005",
    ]
    assert all(rec.evidence.shared_genres == ("Electronic",) for rec in result.recommendations)
    assert DiscoveryCaveat.SIMILARITY_NO_GENRES not in result.caveats


def test_find_similar_without_seed_dimensions_reports_caveat_and_counts_exclusions() -> None:
    override = _exclusion(1, target_type=OverrideTarget.ARTIST, artist="Gamma")
    profile = _profile_with_overrides((override,))

    result = find_similar(
        profile,
        _catalog(),
        seed_artist="Unknown",
        seed_track="Nothing",
    )

    assert result.recommendations == ()
    assert result.excluded_candidates == 2
    assert DiscoveryCaveat.SIMILARITY_NO_GENRES in result.caveats
    assert DiscoveryCaveat.NO_CANDIDATES_MATCHED in result.caveats
    assert DiscoveryCaveat.METADATA_MISSING in result.caveats


def test_find_similar_hard_excludes_overrides_and_validates_input() -> None:
    override = _exclusion(1, target_type=OverrideTarget.TRACK, artist="Epsilon", track="Echoes")
    profile = _profile_with_overrides((override,))

    result = find_similar(profile, _catalog(), seed_artist="Alpha", seed_track="Recent Song")
    ids = [rec.candidate.candidate_id for rec in result.recommendations]
    assert "c-008" not in ids
    assert result.excluded_candidates == 1
    assert ids[0] == "c-003"

    with pytest.raises(ValueError):
        find_similar(profile, _catalog(), seed_artist="Alpha", seed_track="Recent Song", limit=0)
    with pytest.raises(ValueError):
        find_similar(profile, _catalog(), seed_artist="  ", seed_track="Recent Song")


def test_load_evaluation_labels_file_valid() -> None:
    labels = load_evaluation_labels_file(FIXTURES / "synthetic_evaluation_labels.json")
    assert labels == ("c-001", "c-003", "c-004")


def test_load_evaluation_labels_file_rejects_invalid(tmp_path: Path) -> None:
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(tmp_path / "missing.json")

    def write(name: str, payload: object) -> Path:
        path = tmp_path / name
        path.write_text(
            json.dumps(payload) if not isinstance(payload, str) else payload, encoding="utf-8"
        )
        return path

    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(write("bad.json", "{oops"))
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(write("list.json", ["c-1"]))
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(
            write("version.json", {"schema_version": 2, "relevant_candidate_ids": []})
        )
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(
            write("notlist.json", {"schema_version": 1, "relevant_candidate_ids": "c-1"})
        )
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(
            write("blank.json", {"schema_version": 1, "relevant_candidate_ids": ["c-1", "  "]})
        )
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(
            write(
                "duplicate.json",
                {"schema_version": 1, "relevant_candidate_ids": ["c-1", "c-1"]},
            )
        )
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(
            write("nonstr.json", {"schema_version": 1, "relevant_candidate_ids": [1]})
        )

    oversized = write("oversized.json", {"schema_version": 1, "relevant_candidate_ids": []})
    with pytest.raises(SourceFormatError):
        load_evaluation_labels_file(oversized, max_bytes=4)

    empty = write("empty.json", {"schema_version": 1, "relevant_candidate_ids": []})
    assert load_evaluation_labels_file(empty) == ()


def test_evaluate_discovery_compares_proposed_and_popularity_baseline() -> None:
    profile = _profile()
    catalog = _catalog()
    labels = load_evaluation_labels_file(FIXTURES / "synthetic_evaluation_labels.json")

    report = evaluate_discovery(
        profile,
        catalog,
        labels,
        metadata_signals=_metadata_signals(),
        k=3,
    )

    assert report.schema_version == "1"
    assert report.algorithm_version == EVALUATION_ALGORITHM_VERSION
    assert report.baseline_algorithm_version == POPULARITY_BASELINE_VERSION
    assert report.proposed_algorithm_version == DISCOVERY_ALGORITHM_VERSION
    assert report.k == 3
    assert report.catalog_size == 8
    assert report.relevant_count == 3
    assert report.limitations == EVALUATION_LIMITATIONS
    assert "labels_must_be_explicit_and_consented" in report.limitations

    proposed = report.proposed
    assert proposed.precision_at_k == pytest.approx(2 / 3)
    assert proposed.recall_at_k == pytest.approx(2 / 3)
    idcg = 1.0 + 1.0 / math.log2(3) + 0.5
    assert proposed.ndcg_at_k == pytest.approx(1.5 / idcg)
    assert proposed.distinct_artists_at_k == 2
    assert proposed.distinct_genres_at_k == 2
    assert proposed.novel_share_at_k == pytest.approx(1 / 3)

    baseline = report.popularity_baseline
    assert baseline.precision_at_k == pytest.approx(1.0)
    assert baseline.recall_at_k == pytest.approx(1.0)
    assert baseline.ndcg_at_k == pytest.approx(1.0)
    assert baseline.distinct_artists_at_k == 3
    assert baseline.distinct_genres_at_k == 3
    assert baseline.novel_share_at_k == pytest.approx(1 / 3)


def test_evaluate_discovery_validation_and_empty_labels() -> None:
    profile = _profile()
    catalog = _catalog()

    with pytest.raises(ValueError):
        evaluate_discovery(profile, catalog, [], k=0)
    with pytest.raises(ValidationError):
        evaluate_discovery(profile, catalog, ["missing-id"])

    report = evaluate_discovery(profile, catalog, [], metadata_signals=_metadata_signals())
    assert report.relevant_count == 0
    assert report.proposed.precision_at_k == 0.0
    assert report.proposed.recall_at_k == 0.0
    assert report.proposed.ndcg_at_k == 0.0
    assert report.popularity_baseline.ndcg_at_k == 0.0
    assert report.k == 10

    empty_catalog = CandidateCatalog(source="synthetic", license="CC0-1.0", candidates=())
    empty_report = evaluate_discovery(
        profile, empty_catalog, [], metadata_signals=_metadata_signals()
    )
    assert empty_report.proposed.novel_share_at_k == 0.0
    assert empty_report.catalog_size == 0


def test_evaluate_discovery_unknown_label_message_is_value_free() -> None:
    secret = "secret-candidate-id"
    with pytest.raises(ValidationError) as excinfo:
        evaluate_discovery(_profile(), _catalog(), [secret])
    assert secret not in str(excinfo.value)
