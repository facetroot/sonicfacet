"""Explicit user corrections (overrides) kept separate from inferred signals."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class OverrideTarget(StrEnum):
    ARTIST = "artist"
    TRACK = "track"


class OverrideDirection(StrEnum):
    AFFINITY = "affinity"
    EXCLUSION = "exclusion"


class OverrideDraft(BaseModel):
    """Validated input for creating a user override."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    target_type: OverrideTarget
    direction: OverrideDirection
    artist: str = Field(min_length=1)
    track: str | None = None
    scope_start_utc: datetime | None = None
    scope_end_utc: datetime | None = None

    @field_validator("artist")
    @classmethod
    def _strip_artist(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("artist must not be blank")
        return stripped

    @field_validator("track")
    @classmethod
    def _strip_track(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("scope_start_utc", "scope_end_utc")
    @classmethod
    def _require_aware_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("scope timestamps must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_target_and_scope(self) -> Self:
        if self.target_type is OverrideTarget.TRACK and self.track is None:
            raise ValueError("track is required for track overrides")
        if self.target_type is OverrideTarget.ARTIST and self.track is not None:
            raise ValueError("track must be omitted for artist overrides")
        if (
            self.scope_start_utc is not None
            and self.scope_end_utc is not None
            and self.scope_start_utc > self.scope_end_utc
        ):
            raise ValueError("scope_start_utc must not be after scope_end_utc")
        return self


class UserOverride(OverrideDraft):
    """Persisted explicit correction with identity normalization and lifecycle fields."""

    override_id: int = Field(ge=1)
    normalized_artist: str = Field(min_length=1)
    normalized_track: str | None = None
    created_at_utc: datetime
    retracted_at_utc: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.retracted_at_utc is None
