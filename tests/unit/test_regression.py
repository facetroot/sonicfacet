from __future__ import annotations

from datetime import UTC, datetime

from sonicfacet.domain.feedback import OverrideDirection, OverrideTarget, UserOverride
from sonicfacet.domain.profile import (
    PROFILE_ALGORITHM_VERSION,
    PROFILE_SCHEMA_VERSION,
    EvidenceSummary,
    PreferenceSignal,
    ProfileCoverage,
    SignalEntityType,
    TasteProfile,
    WindowProfile,
)
from sonicfacet.evaluation import (
    ProfileRegressionReport,
    RegressionWindowChange,
    compare_profiles,
)

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def _window(name: str = "recent", events: int = 5, top_artist: str = "Artist A") -> WindowProfile:
    signals: tuple[PreferenceSignal, ...]
    if events > 0:
        signals = (
            PreferenceSignal(
                entity_type=SignalEntityType.ARTIST,
                artist=top_artist,
                normalized_artist=top_artist.casefold(),
                window=name,
                evidence=EvidenceSummary(
                    plays=events,
                    distinct_days=1,
                    first_played_utc=NOW,
                    last_played_utc=NOW,
                ),
            ),
        )
    else:
        signals = ()
    return WindowProfile(
        name=name,
        start_utc=NOW,
        end_utc=NOW,
        event_count=events,
        total_unique_artists=1 if events else 0,
        total_unique_tracks=1 if events else 0,
        artists_truncated=False,
        tracks_truncated=False,
        artist_signals=signals,
        track_signals=(),
    )


def _override(
    override_id: int,
    *,
    retracted: bool = False,
    artist: str = "Artist A",
    target_type: OverrideTarget = OverrideTarget.ARTIST,
) -> UserOverride:
    return UserOverride(
        override_id=override_id,
        target_type=target_type,
        direction=OverrideDirection.EXCLUSION,
        artist=artist,
        track="Track A" if target_type is OverrideTarget.TRACK else None,
        normalized_artist=artist.casefold(),
        normalized_track="track a" if target_type is OverrideTarget.TRACK else None,
        created_at_utc=NOW,
        retracted_at_utc=NOW if retracted else None,
    )


def _profile(
    *,
    schema_version: str = PROFILE_SCHEMA_VERSION,
    algorithm_version: str = PROFILE_ALGORITHM_VERSION,
    events: int = 5,
    excluded: int = 0,
    windows: tuple[WindowProfile, ...] | None = None,
    overrides: tuple[UserOverride, ...] = (),
) -> TasteProfile:
    return TasteProfile(
        schema_version=schema_version,
        algorithm_version=algorithm_version,
        window_days={"recent": 7},
        anchor_utc=NOW,
        artist_limit=10,
        track_limit=10,
        windows=windows if windows is not None else (_window(events=events),),
        coverage=ProfileCoverage(
            events_included=events,
            excluded_by_override=excluded,
            identity_status_counts={},
            mbid_coverage={},
            source_counts={},
        ),
        overrides=overrides,
    )


def test_unchanged_profiles_report_no_change() -> None:
    before = _profile()
    after = _profile()
    report = compare_profiles(before, after)
    assert isinstance(report, ProfileRegressionReport)
    assert report.changed is False
    assert report.schema_changed is False
    assert report.algorithm_changed is False
    assert report.events_delta == 0
    assert report.excluded_by_override_delta == 0
    assert report.metadata_signals_changed is False
    assert report.overrides_preserved is True
    assert report.windows == (
        RegressionWindowChange(
            window="recent",
            before_events=5,
            after_events=5,
            before_top_artist="Artist A",
            after_top_artist="Artist A",
            changed=False,
        ),
    )
    assert report.explanations == ("no profile changes detected",)


def test_changed_events_and_top_artist() -> None:
    before = _profile(events=5, excluded=0)
    after = _profile(
        events=8,
        excluded=2,
        windows=(_window(events=8, top_artist="Artist B"),),
    )
    report = compare_profiles(before, after)
    assert report.changed is True
    assert report.events_delta == 3
    assert report.excluded_by_override_delta == 2
    assert report.windows[0].changed is True
    assert report.windows[0].before_top_artist == "Artist A"
    assert report.windows[0].after_top_artist == "Artist B"
    joined = " | ".join(report.explanations)
    assert "events changed by +3" in joined
    assert "excluded_by_override changed by +2" in joined
    assert "window recent changed" in joined


def test_new_and_missing_windows_are_deterministic() -> None:
    before = _profile(windows=(_window("recent"), _window("all_time", top_artist="Artist A")))
    after = _profile(windows=(_window("recent"), _window("monthly", top_artist="Artist C")))
    report = compare_profiles(before, after)
    assert tuple(change.window for change in report.windows) == (
        "recent",
        "all_time",
        "monthly",
    )
    missing = report.windows[1]
    assert missing.before_events == 5
    assert missing.after_events == 0
    assert missing.after_top_artist is None
    assert missing.changed is True
    added = report.windows[2]
    assert added.before_events == 0
    assert added.before_top_artist is None
    assert added.after_events == 5
    assert added.changed is True


def test_corrections_preserved_when_recomputed() -> None:
    override = _override(1)
    before = _profile(overrides=(override,))
    after = _profile(events=7, overrides=(override, _override(2, artist="Artist B")))
    report = compare_profiles(before, after)
    assert report.overrides_preserved is True
    assert "overrides not preserved" not in report.explanations


def test_missing_override_reported() -> None:
    before = _profile(overrides=(_override(1),))
    after = _profile()
    report = compare_profiles(before, after)
    assert report.changed is True
    assert report.overrides_preserved is False
    assert "overrides not preserved" in report.explanations


def test_retracted_override_does_not_count_as_preserved() -> None:
    before = _profile(overrides=(_override(1),))
    after = _profile(overrides=(_override(1, retracted=True),))
    report = compare_profiles(before, after)
    assert report.overrides_preserved is False


def test_algorithm_and_schema_version_changes_reported() -> None:
    before = _profile()
    after = _profile(schema_version="5", algorithm_version="profile-baseline-v5")
    report = compare_profiles(before, after)
    assert report.changed is True
    assert report.schema_changed is True
    assert report.algorithm_changed is True
    assert f"schema changed from {PROFILE_SCHEMA_VERSION} to 5" in report.explanations
    assert (
        f"algorithm changed from {PROFILE_ALGORITHM_VERSION} to profile-baseline-v5"
        in report.explanations
    )
