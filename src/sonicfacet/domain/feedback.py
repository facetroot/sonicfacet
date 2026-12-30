"""Explicit user corrections (overrides) kept separate from inferred signals."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Self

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
    context_id: int | None = Field(default=None, ge=1)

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


class ContextDraft(BaseModel):
    """Validated input for creating an explicit user context."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class UserContext(ContextDraft):
    """Persisted explicit context with identity normalization and lifecycle fields."""

    context_id: int = Field(ge=1)
    normalized_name: str = Field(min_length=1)
    created_at_utc: datetime
    retracted_at_utc: datetime | None = None

    @field_validator("created_at_utc", "retracted_at_utc")
    @classmethod
    def _require_aware_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("context timestamps must be timezone-aware")
        return value.astimezone(UTC)

    @property
    def is_active(self) -> bool:
        return self.retracted_at_utc is None


class FeedbackKind(StrEnum):
    PREFERENCE_SHIFT = "preference_shift"
    REVISIT = "revisit"
    AVOID = "avoid"
    NOTE_TAG = "note_tag"


class FeedbackDraft(BaseModel):
    """Validated input for creating structured user feedback."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    target_type: OverrideTarget
    kind: FeedbackKind
    artist: str = Field(min_length=1)
    track: str | None = None
    tags: tuple[str, ...] = ()
    note: str | None = Field(default=None, max_length=500)
    context_id: int | None = Field(default=None, ge=1)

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

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in value:
            tag = raw.strip()
            if not tag:
                raise ValueError("tags must not be blank")
            key = tag.casefold()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(tag)
        return tuple(cleaned)

    @field_validator("note", mode="before")
    @classmethod
    def _strip_note(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def _validate_target(self) -> Self:
        if self.target_type is OverrideTarget.TRACK and self.track is None:
            raise ValueError("track is required for track feedback")
        if self.target_type is OverrideTarget.ARTIST and self.track is not None:
            raise ValueError("track must be omitted for artist feedback")
        return self

    @model_validator(mode="after")
    def _validate_note_tag(self) -> Self:
        if self.kind is FeedbackKind.NOTE_TAG and not self.tags and self.note is None:
            raise ValueError("note_tag feedback requires at least one tag or a note")
        return self


class UserFeedback(FeedbackDraft):
    """Persisted structured feedback with identity normalization and lifecycle fields."""

    feedback_id: int = Field(ge=1)
    normalized_artist: str = Field(min_length=1)
    normalized_track: str | None = None
    created_at_utc: datetime
    retracted_at_utc: datetime | None = None

    @field_validator("created_at_utc", "retracted_at_utc")
    @classmethod
    def _require_aware_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("feedback timestamps must be timezone-aware")
        return value.astimezone(UTC)

    @property
    def is_active(self) -> bool:
        return self.retracted_at_utc is None
