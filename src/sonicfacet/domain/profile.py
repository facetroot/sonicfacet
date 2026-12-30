"""Conceptual taste profile models for the v0.1 deterministic baseline.

Signals here are evidence summaries, not calibrated affinity scores. Numeric
weights and confidence scales remain unapproved.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.feedback import UserContext, UserFeedback, UserOverride
from sonicfacet.domain.metadata import MetadataCoverage, MetadataSignal

PROFILE_SCHEMA_VERSION = "4"
PROFILE_ALGORITHM_VERSION = "profile-baseline-v4"
SIGNAL_METHOD = "evidence_counts_v1"
RECURRENCE_METHOD = "recurrence_across_windows_v1"
DEFAULT_RECURRENCE_LIMIT = 50

UNSUPPORTED_DIMENSIONS = (
    "style",
    "sound",
    "vocal_traits",
    "musical_structure",
    "subjective_emotional_expression",
    "exploration_preference",
)

PROFILE_LIMITATIONS = (
    "plays_are_not_endorsement",
    "day_boundaries_use_utc",
    "windows_anchor_to_latest_event",
    "previous_windows_are_half_open",
    "unsupported_dimensions_are_unknown",
    "identity_conflicts_kept_ambiguous",
    "confidence_not_calibrated",
)


class SignalEntityType(StrEnum):
    ARTIST = "artist"
    TRACK = "track"


class EvidenceSummary(BaseModel):
    """Simple observation counts backing one signal; no weighted score."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    plays: int = Field(ge=1)
    distinct_days: int = Field(ge=1)
    first_played_utc: datetime
    last_played_utc: datetime


class PreferenceSignal(BaseModel):
    """Traceable evidence summary for an artist or track within one window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_type: SignalEntityType
    artist: str
    track: str | None = None
    normalized_artist: str
    normalized_track: str | None = None
    window: str
    method: str = SIGNAL_METHOD
    algorithm_version: str = PROFILE_ALGORITHM_VERSION
    evidence: EvidenceSummary


class DiversitySummary(BaseModel):
    """Evidence-only concentration shares for one window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    top_artist_share: float | None = Field(default=None, ge=0, le=1)
    top_5_artists_share: float | None = Field(default=None, ge=0, le=1)
    top_track_share: float | None = Field(default=None, ge=0, le=1)


class WindowProfile(BaseModel):
    """Profile slice for one time window, anchored to the newest event.

    Normal windows include both endpoints. Previous windows are half-open:
    ``start_utc <= timestamp < end_utc`` (``end_exclusive=True``).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    start_utc: datetime | None
    end_utc: datetime | None
    end_exclusive: bool = False
    event_count: int = Field(ge=0)
    total_unique_artists: int = Field(ge=0)
    total_unique_tracks: int = Field(ge=0)
    artists_truncated: bool
    tracks_truncated: bool
    artist_signals: tuple[PreferenceSignal, ...]
    track_signals: tuple[PreferenceSignal, ...]
    active_days: int = Field(default=0, ge=0)
    plays_per_active_day: float | None = Field(default=None, ge=0)
    diversity: DiversitySummary = Field(default_factory=DiversitySummary)


class ArtistRecurrence(BaseModel):
    """Artist presence across recent evidence windows."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artist: str
    normalized_artist: str
    periods: tuple[str, ...]
    is_recurring: bool
    plays: int = Field(ge=1)
    distinct_days: int = Field(ge=1)
    first_played_utc: datetime
    last_played_utc: datetime
    method: str = RECURRENCE_METHOD
    algorithm_version: str = PROFILE_ALGORITHM_VERSION


class ProfileCoverage(BaseModel):
    """Coverage and known limitations of the derived profile."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    events_included: int = Field(ge=0)
    excluded_by_override: int = Field(default=0, ge=0)
    identity_status_counts: dict[str, int]
    mbid_coverage: dict[str, int]
    source_counts: dict[str, int]
    unsupported_dimensions: tuple[str, ...] = UNSUPPORTED_DIMENSIONS
    limitations: tuple[str, ...] = PROFILE_LIMITATIONS


class TasteProfile(BaseModel):
    """Versioned, deterministic baseline profile over a listening history."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = PROFILE_SCHEMA_VERSION
    algorithm_version: str = PROFILE_ALGORITHM_VERSION
    window_days: dict[str, int]
    anchor_utc: datetime | None
    artist_limit: int = Field(ge=0)
    track_limit: int = Field(ge=0)
    windows: tuple[WindowProfile, ...]
    coverage: ProfileCoverage
    overrides: tuple[UserOverride, ...] = ()
    feedback: tuple[UserFeedback, ...] = ()
    contexts: tuple[UserContext, ...] = ()
    context_id: int | None = Field(default=None, ge=1)
    metadata_coverage: MetadataCoverage = Field(default_factory=MetadataCoverage)
    metadata_signals: tuple[MetadataSignal, ...] = ()
    recurrence_limit: int = Field(default=DEFAULT_RECURRENCE_LIMIT, ge=0)
    recurrence_artists: tuple[ArtistRecurrence, ...] = ()
    recurrence_truncated: bool = False


class ProfileSnapshot(BaseModel):
    """Persisted profile snapshot with storage metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: int = Field(ge=1)
    created_at: datetime
    profile: TasteProfile
