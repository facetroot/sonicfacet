from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.domain.feedback import OverrideDirection, OverrideDraft, OverrideTarget
from sonicfacet.domain.insights import InsightKind
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file
from sonicfacet.storage import SqliteStore

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _events() -> tuple[object, ...]:
    return import_file(FIXTURES / "synthetic_profile.json", CanonicalJsonAdapter()).events


def test_override_draft_validation() -> None:
    with pytest.raises(PydanticValidationError):
        OverrideDraft(
            target_type=OverrideTarget.TRACK,
            direction=OverrideDirection.EXCLUSION,
            artist="Alpha",
        )
    with pytest.raises(PydanticValidationError):
        OverrideDraft(
            target_type=OverrideTarget.ARTIST,
            direction=OverrideDirection.AFFINITY,
            artist="Alpha",
            track="Song",
        )
    with pytest.raises(PydanticValidationError):
        OverrideDraft(
            target_type=OverrideTarget.ARTIST,
            direction=OverrideDirection.AFFINITY,
            artist="Alpha",
            scope_start_utc="2026-01-01T00:00:00",  # type: ignore[arg-type]
        )
    with pytest.raises(PydanticValidationError):
        OverrideDraft(
            target_type=OverrideTarget.ARTIST,
            direction=OverrideDirection.AFFINITY,
            artist="Alpha",
            scope_start_utc=datetime(2026, 2, 1, tzinfo=UTC),
            scope_end_utc=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_override_store_lifecycle(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        affinity = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.AFFINITY,
                artist="  Solo Artist ",
            ),
            created_at=datetime(2026, 7, 1, tzinfo=UTC),
        )
        assert affinity.override_id == 1
        assert affinity.artist == "Solo Artist"
        assert affinity.normalized_artist == "solo artist"
        assert affinity.is_active

        exclusion = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.TRACK,
                direction=OverrideDirection.EXCLUSION,
                artist="Alpha",
                track="Old Song",
                scope_start_utc=datetime(2025, 1, 1, tzinfo=UTC),
                scope_end_utc=datetime(2025, 12, 31, 23, 59, tzinfo=UTC),
            ),
            created_at=datetime(2026, 7, 2, tzinfo=UTC),
        )
        assert exclusion.override_id == 2
        assert exclusion.normalized_track == "old song"
        assert len(store.list_overrides()) == 2

        retracted = store.retract_override(1, retracted_at=datetime(2026, 7, 3, tzinfo=UTC))
        assert retracted is not None
        assert retracted.retracted_at_utc == datetime(2026, 7, 3, tzinfo=UTC)
        assert [o.override_id for o in store.list_overrides()] == [2]
        assert len(store.list_overrides(include_retracted=True)) == 2
        assert store.retract_override(999) is None
        assert store.retract_override(1) == retracted


def test_profile_applies_scoped_exclusion_and_records_overrides(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        override = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Alpha",
                scope_start_utc=datetime(2025, 1, 1, tzinfo=UTC),
                scope_end_utc=datetime(2025, 12, 31, 23, 59, tzinfo=UTC),
            ),
        )
        profile = build_profile(_events(), overrides=(override,))  # type: ignore[arg-type]

    assert profile.schema_version == "4"
    assert profile.coverage.events_included == 4
    assert profile.coverage.excluded_by_override == 1
    assert profile.overrides == (override,)
    assert profile.windows[0].event_count == 4


def test_profile_records_affinity_without_fabricating_evidence(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        affinity = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.AFFINITY,
                artist="Gamma",
            ),
        )
        profile = build_profile(_events(), overrides=(affinity,))  # type: ignore[arg-type]

    assert profile.coverage.events_included == 5
    assert profile.coverage.excluded_by_override == 0
    assert profile.overrides == (affinity,)
    assert all(
        signal.normalized_artist != "gamma"
        for window in profile.windows
        for signal in window.artist_signals
    )


def test_retracted_override_is_not_applied(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        override = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Beta",
            ),
        )
        retracted = store.retract_override(override.override_id)
        assert retracted is not None
        profile = build_profile(_events(), overrides=(retracted,))  # type: ignore[arg-type]

    assert profile.coverage.events_included == 5
    assert profile.coverage.excluded_by_override == 0
    assert profile.overrides == ()


def test_insights_reflect_exclusion(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        exclusion = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Alpha",
            ),
        )
        profile = build_profile(_events(), overrides=(exclusion,))  # type: ignore[arg-type]
        report = build_insights(profile)

    assert profile.coverage.events_included == 1
    assert profile.coverage.excluded_by_override == 4
    by_kind = {insight.kind: insight for insight in report.insights}
    top_artist = by_kind[InsightKind.TOP_ARTIST_SHARE]
    assert "Beta" in top_artist.description
    assert "Alpha" not in top_artist.description
