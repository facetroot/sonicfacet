"""Conceptual taste profile models for the v0.1 deterministic baseline.

Signals here are evidence summaries, not calibrated affinity scores. Numeric
weights and confidence scales remain unapproved.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.feedback import UserOverride

PROFILE_SCHEMA_VERSION = "2"
PROFILE_ALGORITHM_VERSION = "profile-baseline-v2"
SIGNAL_METHOD = "evidence_counts_v1"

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


class WindowProfile(BaseModel):
    """Profile slice for one time window, anchored to the newest event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    start_utc: datetime | None
    end_utc: datetime | None
    event_count: int = Field(ge=0)
    total_unique_artists: int = Field(ge=0)
    total_unique_tracks: int = Field(ge=0)
    artists_truncated: bool
    tracks_truncated: bool
    artist_signals: tuple[PreferenceSignal, ...]
    track_signals: tuple[PreferenceSignal, ...]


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


class ProfileSnapshot(BaseModel):
    """Persisted profile snapshot with storage metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: int = Field(ge=1)
    created_at: datetime
    profile: TasteProfile
