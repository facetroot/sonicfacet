"""Deterministic, evidence-based insight models.

Insights describe observable patterns in a derived profile. They never claim
unsupported acoustic or emotional properties and never assign calibrated scores.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from sonicfacet.domain.profile import ProfileCoverage

INSIGHTS_SCHEMA_VERSION = "3"
INSIGHTS_ALGORITHM_VERSION = "insights-baseline-v3"


class InsightKind(StrEnum):
    COVERAGE_SUMMARY = "coverage_summary"
    TOP_ARTIST_SHARE = "top_artist_share"
    TOP_TRACK_REPEAT = "top_track_repeat"
    RECENT_ACTIVITY_COMPARISON = "recent_activity_comparison"
    PERIOD_COMPARISON = "period_comparison"
    ARTIST_RECURRENCE = "artist_recurrence"
    DIVERSITY_SUMMARY = "diversity_summary"
    REPETITION_PATTERN = "repetition_pattern"
    FEEDBACK_SUMMARY = "feedback_summary"


class InsightCaveat(StrEnum):
    NO_EVENTS = "no_events"
    SINGLE_EVENT_EVIDENCE = "single_event_evidence"
    SINGLE_PLAY_EVIDENCE = "single_play_evidence"
    IDENTITY_UNCERTAINTY = "identity_uncertainty"
    ALL_TIME_TOP_NOT_IN_RECENT_TOP = "all_time_top_not_in_recent_top"
    RECENT_TOP_SIGNALS_TRUNCATED = "recent_top_signals_truncated"
    PREVIOUS_WINDOW_EMPTY = "previous_window_empty"
    PREVIOUS_WINDOW_SPARSE = "previous_window_sparse"
    NO_RECURRING_ARTISTS = "no_recurring_artists"
    NO_DIVERSITY_SIGNAL = "no_diversity_signal"


class Insight(BaseModel):
    """One deterministic observation with evidence references and caveats."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: InsightKind
    title: str
    description: str
    windows: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    caveats: tuple[InsightCaveat, ...]


class InsightReport(BaseModel):
    """Versioned insight set tied to a profile algorithm and coverage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = INSIGHTS_SCHEMA_VERSION
    algorithm_version: str = INSIGHTS_ALGORITHM_VERSION
    profile_algorithm_version: str
    anchor_utc: datetime | None
    coverage: ProfileCoverage
    insights: tuple[Insight, ...]
