"""Metadata enrichment models with explicit provenance.

Metadata is optional, opt-in input. Missing metadata remains unknown, and every
value must carry its source and license/terms reference.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

METADATA_SCHEMA_VERSION = "1"
METADATA_AGGREGATION_METHOD = "metadata_aggregation_v1"
METADATA_ALGORITHM_VERSION = "profile-metadata-v1"


class MetadataEntityType(StrEnum):
    ARTIST = "artist"
    TRACK = "track"


class MetadataMatchStatus(StrEnum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"


class MetadataDimension(StrEnum):
    GENRE = "genre"
    STYLE = "style"
    RELEASE_YEAR = "release_year"


def _require_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(UTC)


class MetadataRecordDraft(BaseModel):
    """Validated metadata record before storage assigns an id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_type: MetadataEntityType
    artist: str = Field(min_length=1)
    track: str | None = None
    artist_mbid: str | None = None
    track_mbid: str | None = None
    genres: tuple[str, ...] = ()
    styles: tuple[str, ...] = ()
    release_year: int | None = Field(default=None, ge=1000, le=9999)
    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    retrieved_at_utc: datetime
    provenance_note: str | None = None
    match_status: MetadataMatchStatus = MetadataMatchStatus.MATCHED
    match_reason: str | None = None

    @field_validator("artist", "source", "license")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("value must not be blank")
        return stripped

    @field_validator("track")
    @classmethod
    def _strip_optional_track(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("artist_mbid", "track_mbid", "provenance_note", "match_reason")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("genres", "styles")
    @classmethod
    def _clean_values(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            stripped = value.strip()
            if not stripped:
                continue
            key = stripped.casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(stripped)
        return tuple(cleaned)

    @field_validator("retrieved_at_utc")
    @classmethod
    def _aware_retrieved_at(cls, value: datetime) -> datetime:
        return _require_aware_utc(value)

    @model_validator(mode="after")
    def _validate_target(self) -> MetadataRecordDraft:
        if self.entity_type is MetadataEntityType.TRACK and self.track is None:
            raise ValueError("track is required for track metadata")
        if self.entity_type is MetadataEntityType.ARTIST and self.track is not None:
            raise ValueError("track must be omitted for artist metadata")
        return self


class MetadataRecord(MetadataRecordDraft):
    """Persisted metadata record with normalized matching names and storage id."""

    metadata_id: int = Field(ge=1)
    normalized_artist: str = Field(min_length=1)
    normalized_track: str | None = None


class MetadataIssue(BaseModel):
    """Value-free metadata import issue safe to print, log and export."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    row_number: int = Field(ge=1)
    code: str
    message: str


class MetadataImportReport(BaseModel):
    """Structured result of one metadata file import."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    total_records: int = Field(ge=0)
    accepted: int = Field(ge=0)
    rejected: int = Field(ge=0)
    duplicates: int = Field(ge=0)
    issues: tuple[MetadataIssue, ...] = ()


class MetadataImportResult(BaseModel):
    """Validated metadata drafts plus the structured import report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    records: tuple[MetadataRecordDraft, ...]
    report: MetadataImportReport


class MetadataCoverage(BaseModel):
    """Coverage summary for optional metadata enrichment in a profile."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    records_total: int = Field(default=0, ge=0)
    events_with_metadata: int = Field(default=0, ge=0)
    events_without_metadata: int = Field(default=0, ge=0)
    events_skipped_ambiguous: int = Field(default=0, ge=0)
    source_counts: dict[str, int] = Field(default_factory=dict)


class MetadataSignal(BaseModel):
    """Traceable metadata aggregation over matched listening events."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dimension: MetadataDimension
    value: str
    play_count: int = Field(ge=1)
    artist_count: int = Field(ge=1)
    sources: tuple[str, ...]
    method: str = METADATA_AGGREGATION_METHOD
    algorithm_version: str = METADATA_ALGORITHM_VERSION
