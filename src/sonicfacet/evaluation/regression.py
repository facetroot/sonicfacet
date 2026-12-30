"""Deterministic regression checks comparing two taste profiles."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.feedback import UserOverride
from sonicfacet.domain.profile import TasteProfile, WindowProfile
from sonicfacet.domain.prospective import (
    REGRESSION_ALGORITHM_VERSION,
    REGRESSION_SCHEMA_VERSION,
)


class RegressionWindowChange(BaseModel):
    """Before/after summary for one named profile window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    window: str
    before_events: int = Field(ge=0)
    after_events: int = Field(ge=0)
    before_top_artist: str | None = None
    after_top_artist: str | None = None
    changed: bool


class ProfileRegressionReport(BaseModel):
    """Reproducible comparison report between two profile snapshots."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = REGRESSION_SCHEMA_VERSION
    algorithm_version: str = REGRESSION_ALGORITHM_VERSION
    changed: bool
    schema_changed: bool
    algorithm_changed: bool
    events_delta: int
    excluded_by_override_delta: int
    windows: tuple[RegressionWindowChange, ...]
    metadata_signals_changed: bool
    overrides_preserved: bool
    explanations: tuple[str, ...]


def _top_artist(window: WindowProfile) -> str | None:
    if not window.artist_signals:
        return None
    return window.artist_signals[0].artist


def _iso_utc(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.astimezone(UTC).isoformat()


def _override_key(override: UserOverride) -> tuple[Any, ...]:
    return (
        override.target_type.value,
        override.direction.value,
        override.normalized_artist,
        override.normalized_track or "",
        _iso_utc(override.scope_start_utc),
        _iso_utc(override.scope_end_utc),
        getattr(override, "context_id", None),
    )


def _window_change(
    name: str,
    before: WindowProfile | None,
    after: WindowProfile | None,
) -> RegressionWindowChange:
    before_events = before.event_count if before is not None else 0
    after_events = after.event_count if after is not None else 0
    before_top = _top_artist(before) if before is not None else None
    after_top = _top_artist(after) if after is not None else None
    changed = (
        before_events != after_events
        or before_top != after_top
        or (before is None) != (after is None)
    )
    return RegressionWindowChange(
        window=name,
        before_events=before_events,
        after_events=after_events,
        before_top_artist=before_top,
        after_top_artist=after_top,
        changed=changed,
    )


def compare_profiles(before: TasteProfile, after: TasteProfile) -> ProfileRegressionReport:
    """Compare two profiles and report deterministic, explainable changes."""
    schema_changed = before.schema_version != after.schema_version
    algorithm_changed = before.algorithm_version != after.algorithm_version
    events_delta = after.coverage.events_included - before.coverage.events_included
    excluded_delta = after.coverage.excluded_by_override - before.coverage.excluded_by_override
    metadata_signals_changed = before.metadata_signals != after.metadata_signals

    before_windows = {window.name: window for window in before.windows}
    after_windows = {window.name: window for window in after.windows}
    window_names: list[str] = [window.name for window in before.windows]
    seen = set(window_names)
    for window in after.windows:
        if window.name not in seen:
            seen.add(window.name)
            window_names.append(window.name)
    window_changes = tuple(
        _window_change(name, before_windows.get(name), after_windows.get(name))
        for name in window_names
    )

    before_keys = {_override_key(override) for override in before.overrides if override.is_active}
    after_keys = {_override_key(override) for override in after.overrides if override.is_active}
    overrides_preserved = before_keys.issubset(after_keys)

    changed = before.model_dump() != after.model_dump()

    explanations: list[str] = []
    if schema_changed:
        explanations.append(
            f"schema changed from {before.schema_version} to {after.schema_version}"
        )
    if algorithm_changed:
        explanations.append(
            f"algorithm changed from {before.algorithm_version} to {after.algorithm_version}"
        )
    if events_delta != 0:
        explanations.append(f"events changed by {events_delta:+d}")
    if excluded_delta != 0:
        explanations.append(f"excluded_by_override changed by {excluded_delta:+d}")
    for change in window_changes:
        if change.changed:
            explanations.append(
                f"window {change.window} changed: events {change.before_events} -> "
                f"{change.after_events}, top artist {change.before_top_artist or 'none'} -> "
                f"{change.after_top_artist or 'none'}"
            )
    if metadata_signals_changed:
        explanations.append("metadata signals changed")
    if not overrides_preserved:
        explanations.append("overrides not preserved")
    if not explanations:
        explanations.append("no profile changes detected" if not changed else "profile changed")

    return ProfileRegressionReport(
        changed=changed,
        schema_changed=schema_changed,
        algorithm_changed=algorithm_changed,
        events_delta=events_delta,
        excluded_by_override_delta=excluded_delta,
        windows=window_changes,
        metadata_signals_changed=metadata_signals_changed,
        overrides_preserved=overrides_preserved,
        explanations=tuple(explanations),
    )
