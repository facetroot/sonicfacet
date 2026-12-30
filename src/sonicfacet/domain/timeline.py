"""Anchored timeline and observable lifecycle signal models (v0.3).

Timeline periods are anchored to the newest included event and derived on
demand. Lifecycle labels are explicit presence/count rules over those periods;
they describe observable listening patterns, not inner states or causes.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.profile import SignalEntityType

TIMELINE_SCHEMA_VERSION = "1"
TIMELINE_ALGORITHM_VERSION = "timeline-baseline-v1"
LIFECYCLE_RULE_VERSION = "lifecycle-presence-v1"
TIMELINE_SIGNAL_METHOD = "timeline_evidence_v1"
LIFECYCLE_METHOD = "lifecycle_presence_v1"


class LifecycleStatus(StrEnum):
    """Observable presence label derived from explicit period rules."""

    EMERGING = "emerging"
    RECURRING = "recurring"
    LONG_RUNNING = "long_running"
    TEMPORARY = "temporary"
    DORMANT = "dormant"


class TimelineSignal(BaseModel):
    """Traceable evidence summary for an artist or track within one period."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_type: SignalEntityType
    artist: str
    track: str | None = None
    normalized_artist: str
    normalized_track: str | None = None
    plays: int = Field(ge=1)
    distinct_days: int = Field(ge=1)
    share: float = Field(ge=0, le=1)
    method: str = TIMELINE_SIGNAL_METHOD
    algorithm_version: str = TIMELINE_ALGORITHM_VERSION


class TimelinePeriod(BaseModel):
    """One anchored period slice of the timeline.

    Period 0 includes both endpoints (``start_utc <= timestamp <= end_utc``).
    Older periods are half-open (``start_utc <= timestamp < end_utc``) so
    boundary events are counted exactly once.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int = Field(ge=0)
    name: str
    start_utc: datetime | None
    end_utc: datetime | None
    end_exclusive: bool
    event_count: int = Field(ge=0)
    active_days: int = Field(ge=0)
    total_unique_artists: int = Field(ge=0)
    total_unique_tracks: int = Field(ge=0)
    artists_truncated: bool
    tracks_truncated: bool
    artist_signals: tuple[TimelineSignal, ...]
    track_signals: tuple[TimelineSignal, ...]


class LifecycleSignal(BaseModel):
    """Observable lifecycle label for one artist or track across periods.

    ``first_period_index`` is the oldest period where the entity is present
    (largest index); ``last_period_index`` is the newest (smallest index).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_type: SignalEntityType
    artist: str
    track: str | None = None
    normalized_artist: str
    normalized_track: str | None = None
    label: LifecycleStatus
    periods_present: int = Field(ge=1)
    latest_period_plays: int = Field(ge=0)
    total_plays: int = Field(ge=1)
    first_period_index: int = Field(ge=0)
    last_period_index: int = Field(ge=0)
    rule_version: str = LIFECYCLE_RULE_VERSION
    method: str = LIFECYCLE_METHOD


class TimelineCaveat(StrEnum):
    NO_EVENTS = "no_events"
    SPARSE_PERIODS = "sparse_periods"
    TRUNCATED_PERIOD_SIGNALS = "truncated_period_signals"
    TRUNCATED_LIFECYCLE = "truncated_lifecycle"
    IDENTITY_UNCERTAINTY = "identity_uncertainty"
    OUTSIDE_PERIODS = "events_outside_periods"


class TimelineInsightKind(StrEnum):
    LIFECYCLE_SUMMARY = "lifecycle_summary"
    PERIOD_SHIFT = "period_shift"
    RECURRING_ARTISTS = "recurring_artists"


class TimelineInsight(BaseModel):
    """One deterministic timeline observation with evidence and caveats."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: TimelineInsightKind
    title: str
    description: str
    evidence_refs: tuple[str, ...]
    caveats: tuple[TimelineCaveat, ...]


class TimelineCoverage(BaseModel):
    """Coverage and known limitations of a derived timeline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    events_included: int = Field(ge=0)
    excluded_by_override: int = Field(ge=0)
    events_outside_periods: int = Field(ge=0)
    identity_status_counts: dict[str, int] = Field(default_factory=dict)


class TimelineReport(BaseModel):
    """Versioned, deterministic anchored timeline with lifecycle labels."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = TIMELINE_SCHEMA_VERSION
    algorithm_version: str = TIMELINE_ALGORITHM_VERSION
    lifecycle_rule_version: str = LIFECYCLE_RULE_VERSION
    anchor_utc: datetime | None
    period_days: int = Field(ge=1)
    period_count: int = Field(ge=1)
    context_id: int | None = None
    coverage: TimelineCoverage
    periods: tuple[TimelinePeriod, ...]
    lifecycle: tuple[LifecycleSignal, ...]
    lifecycle_truncated: bool = False
    caveats: tuple[TimelineCaveat, ...] = ()
    insights: tuple[TimelineInsight, ...] = ()
