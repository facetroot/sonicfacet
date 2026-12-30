"""Opt-in local prospective feedback models for discovery results.

Exposure and feedback records are explicit local declarations. They are never
collected in the background, sent over the network, or inferred from listens.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sonicfacet.domain.discovery import DiscoveryMode

PROSPECTIVE_SCHEMA_VERSION = "1"
PROSPECTIVE_ALGORITHM_VERSION = "prospective-evaluation-v1"
REGRESSION_SCHEMA_VERSION = "1"
REGRESSION_ALGORITHM_VERSION = "regression-check-v1"

PROSPECTIVE_LIMITATIONS = (
    "local_opt_in_feedback_only",
    "small_samples_are_not_statistical_proof",
    "explicit_labels_never_inferred_from_listens",
)


class ProspectiveFeedbackKind(StrEnum):
    RELEVANT = "relevant"
    NOT_RELEVANT = "not_relevant"
    LATER = "later"
    NOTE = "note"


def _strip_required(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("value must not be blank")
    return stripped


def _strip_note(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _require_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(UTC)


def _require_optional_aware_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return _require_aware_utc(value)


class DiscoveryExposureDraft(BaseModel):
    """Validated input describing one locally shown discovery candidate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    artist: str
    track: str
    mode: DiscoveryMode
    rank: int = Field(ge=1)
    algorithm_version: str
    catalog_source: str
    catalog_license: str
    profile_algorithm_version: str
    shown_at_utc: datetime

    @field_validator(
        "candidate_id",
        "artist",
        "track",
        "algorithm_version",
        "catalog_source",
        "catalog_license",
        "profile_algorithm_version",
    )
    @classmethod
    def _strip_required(cls, value: str) -> str:
        return _strip_required(value)

    @field_validator("shown_at_utc")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)


class DiscoveryExposure(DiscoveryExposureDraft):
    """Persisted exposure record with identity and provenance."""

    exposure_id: int = Field(ge=1)


class ProspectiveFeedbackDraft(BaseModel):
    """Validated explicit feedback on one recorded exposure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exposure_id: int = Field(ge=1)
    kind: ProspectiveFeedbackKind
    note: str | None = Field(default=None, max_length=500)
    context_id: int | None = Field(default=None, ge=1)

    @field_validator("note")
    @classmethod
    def _strip_note(cls, value: str | None) -> str | None:
        return _strip_note(value)


class ProspectiveFeedback(ProspectiveFeedbackDraft):
    """Persisted prospective feedback record with lifecycle metadata."""

    feedback_id: int = Field(ge=1)
    created_at_utc: datetime
    retracted_at_utc: datetime | None = None

    @field_validator("created_at_utc")
    @classmethod
    def _require_created_utc(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)

    @field_validator("retracted_at_utc")
    @classmethod
    def _require_retracted_utc(cls, value: datetime | None) -> datetime | None:
        return _require_optional_aware_utc(value)

    @property
    def is_active(self) -> bool:
        return self.retracted_at_utc is None


class ProspectiveReport(BaseModel):
    """Deterministic report over local explicit exposure feedback."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = PROSPECTIVE_SCHEMA_VERSION
    algorithm_version: str = PROSPECTIVE_ALGORITHM_VERSION
    exposures_total: int = Field(ge=0)
    responded_exposures: int = Field(ge=0)
    response_rate: float = Field(ge=0, le=1)
    feedback_total: int = Field(ge=0)
    active_feedback_total: int = Field(ge=0)
    kind_counts: dict[str, int] = Field(default_factory=dict)
    relevant_share: float | None = Field(default=None, ge=0, le=1)
    limitations: tuple[str, ...] = PROSPECTIVE_LIMITATIONS
