"""Request body models for the local SonicFacet REST API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.feedback import FeedbackKind, OverrideDirection, OverrideTarget
from sonicfacet.domain.prospective import ProspectiveFeedbackKind


class _RequestModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class OverrideCreateRequest(_RequestModel):
    """Request body for creating an explicit user override."""

    target_type: OverrideTarget
    direction: OverrideDirection
    artist: str
    track: str | None = None
    scope_start_utc: datetime | None = None
    scope_end_utc: datetime | None = None
    context: str | None = None


class ContextCreateRequest(_RequestModel):
    """Request body for creating an explicit user context."""

    name: str
    description: str | None = None


class FeedbackCreateRequest(_RequestModel):
    """Request body for creating structured user feedback."""

    target_type: OverrideTarget
    kind: FeedbackKind
    artist: str
    track: str | None = None
    tags: list[str] = Field(default_factory=list)
    note: str | None = None
    context: str | None = None


class ProspectiveFeedbackCreateRequest(_RequestModel):
    """Request body for adding explicit feedback to a recorded exposure."""

    exposure_id: int = Field(ge=1)
    kind: ProspectiveFeedbackKind
    note: str | None = None
    context: str | None = None
