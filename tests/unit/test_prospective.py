from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError as PydanticValidationError

from sonicfacet.domain.discovery import DiscoveryMode
from sonicfacet.domain.prospective import (
    PROSPECTIVE_ALGORITHM_VERSION,
    PROSPECTIVE_LIMITATIONS,
    PROSPECTIVE_SCHEMA_VERSION,
    DiscoveryExposure,
    ProspectiveFeedback,
    ProspectiveFeedbackKind,
)
from sonicfacet.errors import ValidationError
from sonicfacet.evaluation import build_prospective_report

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def _exposure(exposure_id: int = 1, rank: int = 1) -> DiscoveryExposure:
    return DiscoveryExposure(
        exposure_id=exposure_id,
        candidate_id=f"cand-{exposure_id}",
        artist="Artist A",
        track="Track A",
        mode=DiscoveryMode.DISCOVER,
        rank=rank,
        algorithm_version="discovery-baseline-v1",
        catalog_source="synthetic",
        catalog_license="CC0-1.0",
        profile_algorithm_version="profile-baseline-v4",
        shown_at_utc=NOW,
    )


def _feedback(
    feedback_id: int,
    exposure_id: int = 1,
    kind: ProspectiveFeedbackKind = ProspectiveFeedbackKind.RELEVANT,
    *,
    retracted: bool = False,
) -> ProspectiveFeedback:
    return ProspectiveFeedback(
        feedback_id=feedback_id,
        exposure_id=exposure_id,
        kind=kind,
        created_at_utc=NOW,
        retracted_at_utc=NOW + timedelta(hours=1) if retracted else None,
    )


def test_empty_report() -> None:
    report = build_prospective_report([], [])
    assert report.schema_version == PROSPECTIVE_SCHEMA_VERSION
    assert report.algorithm_version == PROSPECTIVE_ALGORITHM_VERSION
    assert report.exposures_total == 0
    assert report.responded_exposures == 0
    assert report.response_rate == 0.0
    assert report.feedback_total == 0
    assert report.active_feedback_total == 0
    assert report.kind_counts == {}
    assert report.relevant_share is None
    assert report.limitations == PROSPECTIVE_LIMITATIONS


def test_report_counts_rate_share() -> None:
    exposures = [_exposure(1), _exposure(2), _exposure(3)]
    feedback = [
        _feedback(1, 1, ProspectiveFeedbackKind.RELEVANT),
        _feedback(2, 1, ProspectiveFeedbackKind.NOTE),
        _feedback(3, 2, ProspectiveFeedbackKind.NOT_RELEVANT),
        _feedback(4, 2, ProspectiveFeedbackKind.LATER),
    ]
    report = build_prospective_report(exposures, feedback)
    assert report.exposures_total == 3
    assert report.responded_exposures == 2
    assert report.response_rate == pytest.approx(2 / 3)
    assert report.feedback_total == 4
    assert report.active_feedback_total == 4
    assert report.kind_counts == {"later": 1, "note": 1, "not_relevant": 1, "relevant": 1}
    assert report.relevant_share == pytest.approx(0.5)
    assert tuple(report.kind_counts) == tuple(sorted(report.kind_counts))


def test_retracted_feedback_ignored_for_active_metrics() -> None:
    exposures = [_exposure(1), _exposure(2)]
    feedback = [
        _feedback(1, 1, ProspectiveFeedbackKind.RELEVANT),
        _feedback(2, 2, ProspectiveFeedbackKind.NOT_RELEVANT, retracted=True),
    ]
    report = build_prospective_report(exposures, feedback)
    assert report.feedback_total == 2
    assert report.active_feedback_total == 1
    assert report.responded_exposures == 1
    assert report.response_rate == pytest.approx(0.5)
    assert report.kind_counts == {"relevant": 1}
    assert report.relevant_share == pytest.approx(1.0)


def test_relevant_share_none_without_relevance_labels() -> None:
    exposures = [_exposure(1)]
    feedback = [
        _feedback(1, 1, ProspectiveFeedbackKind.LATER),
        _feedback(2, 1, ProspectiveFeedbackKind.NOTE),
    ]
    report = build_prospective_report(exposures, feedback)
    assert report.relevant_share is None


def test_unknown_exposure_raises_value_free_validation_error() -> None:
    exposures = [_exposure(1)]
    feedback = [_feedback(9, 9, ProspectiveFeedbackKind.RELEVANT)]
    with pytest.raises(ValidationError) as exc:
        build_prospective_report(exposures, feedback)
    assert "9" not in str(exc.value)
    assert "cand-9" not in str(exc.value)


def test_model_validation_trims_and_requires_utc() -> None:
    exposure = DiscoveryExposure(
        exposure_id=1,
        candidate_id="  cand-1  ",
        artist="  Artist  ",
        track=" Track ",
        mode=DiscoveryMode.SIMILAR,
        rank=2,
        algorithm_version=" discovery-baseline-v1 ",
        catalog_source=" synthetic ",
        catalog_license=" CC0-1.0 ",
        profile_algorithm_version=" profile-baseline-v4 ",
        shown_at_utc=NOW,
    )
    assert exposure.candidate_id == "cand-1"
    assert exposure.artist == "Artist"
    assert exposure.track == "Track"

    feedback = ProspectiveFeedback(
        feedback_id=1,
        exposure_id=1,
        kind=ProspectiveFeedbackKind.NOTE,
        note="   ",
        created_at_utc=NOW,
    )
    assert feedback.note is None
    assert feedback.is_active

    with pytest.raises(PydanticValidationError):
        DiscoveryExposure(
            exposure_id=1,
            candidate_id="cand-1",
            artist="Artist",
            track="Track",
            mode=DiscoveryMode.DISCOVER,
            rank=1,
            algorithm_version="v1",
            catalog_source="synthetic",
            catalog_license="CC0-1.0",
            profile_algorithm_version="v3",
            shown_at_utc=datetime(2026, 12, 30, 12, 0),
        )

    with pytest.raises(PydanticValidationError):
        ProspectiveFeedback(
            feedback_id=1,
            exposure_id=1,
            kind=ProspectiveFeedbackKind.NOTE,
            note="x" * 501,
            created_at_utc=NOW,
        )
