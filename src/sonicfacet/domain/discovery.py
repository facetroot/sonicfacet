"""Discovery, similarity and evaluation contract models.

Candidate catalogs are permitted local data with explicit provenance. Discovery
results are deterministic, explainable and tied to actual profile evidence.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sonicfacet.domain.profile import PROFILE_ALGORITHM_VERSION

CANDIDATE_CATALOG_SCHEMA_VERSION = "1"
DISCOVERY_SCHEMA_VERSION = "1"
DISCOVERY_ALGORITHM_VERSION = "discovery-baseline-v1"
SIMILARITY_ALGORITHM_VERSION = "similarity-baseline-v1"
EVALUATION_SCHEMA_VERSION = "1"
EVALUATION_ALGORITHM_VERSION = "evaluation-baseline-v1"
POPULARITY_BASELINE_VERSION = "popularity-baseline-v1"


class DiscoveryMode(StrEnum):
    DISCOVER = "discover"
    SIMILAR = "similar"


class DiscoveryCaveat(StrEnum):
    NO_EVENTS = "no_events"
    TRUNCATED_PROFILE_SIGNALS = "truncated_profile_signals"
    METADATA_MISSING = "metadata_missing"
    NO_CANDIDATES_MATCHED = "no_candidates_matched"
    IDENTITY_UNCERTAINTY = "identity_uncertainty"
    SIMILARITY_NO_GENRES = "similarity_no_genres"


def _strip_required(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("value must not be blank")
    return stripped


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class Candidate(BaseModel):
    """Normalized catalog candidate with optional metadata; no audio or fetching."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    artist: str
    track: str
    album: str | None = None
    artist_mbid: str | None = None
    track_mbid: str | None = None
    genres: tuple[str, ...] = ()
    styles: tuple[str, ...] = ()
    release_year: int | None = Field(default=None, ge=1000, le=9999)
    popularity: float | None = Field(default=None, ge=0, le=100)

    @field_validator("candidate_id", "artist", "track")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        return _strip_required(value)

    @field_validator("album", "artist_mbid", "track_mbid")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        return _strip_optional(value)

    @field_validator("genres", "styles", mode="before")
    @classmethod
    def _clean_values(cls, values: object) -> tuple[str, ...]:
        if values is None:
            return ()
        if isinstance(values, str):
            values = (values,)
        if not isinstance(values, (list, tuple)):
            raise ValueError("metadata values must be a sequence of strings")
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in values:
            if not isinstance(item, str):
                raise ValueError("metadata values must be strings")
            stripped = item.strip()
            if not stripped:
                continue
            key = stripped.casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(stripped)
        return tuple(cleaned)


class CandidateCatalog(BaseModel):
    """Local permitted candidate catalog with source and license provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = CANDIDATE_CATALOG_SCHEMA_VERSION
    source: str
    license: str
    candidates: tuple[Candidate, ...]

    @field_validator("source", "license")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        return _strip_required(value)

    @model_validator(mode="after")
    def _validate_unique_candidate_ids(self) -> CandidateCatalog:
        seen: set[str] = set()
        for candidate in self.candidates:
            if candidate.candidate_id in seen:
                raise ValueError("duplicate candidate_id in catalog")
            seen.add(candidate.candidate_id)
        return self


class RecommendationEvidence(BaseModel):
    """Transparent evidence counts and flags backing one recommendation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artist_plays: int = Field(default=0, ge=0)
    track_plays: int = Field(default=0, ge=0)
    genre_overlap_plays: int = Field(default=0, ge=0)
    shared_genres: tuple[str, ...] = ()
    shared_styles: tuple[str, ...] = ()
    same_artist: bool = False
    popularity: float | None = Field(default=None, ge=0, le=100)
    already_heard_artist: bool = False
    already_heard_track: bool = False
    ranking_score: int = Field(default=0, ge=0)


class Recommendation(BaseModel):
    """One ranked candidate with its evidence and deterministic explanation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rank: int = Field(ge=1)
    candidate: Candidate
    evidence: RecommendationEvidence
    explanation: str
    evidence_refs: tuple[str, ...]
    caveats: tuple[DiscoveryCaveat, ...] = ()

    @field_validator("explanation")
    @classmethod
    def _strip_explanation(cls, value: str) -> str:
        return _strip_required(value)


class DiscoveryResult(BaseModel):
    """Versioned discovery or similarity result over one candidate catalog."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = DISCOVERY_SCHEMA_VERSION
    algorithm_version: str = DISCOVERY_ALGORITHM_VERSION
    mode: DiscoveryMode = DiscoveryMode.DISCOVER
    profile_algorithm_version: str = PROFILE_ALGORITHM_VERSION
    catalog_source: str
    catalog_license: str
    catalog_size: int = Field(ge=0)
    excluded_candidates: int = Field(default=0, ge=0)
    recommendations: tuple[Recommendation, ...]
    caveats: tuple[DiscoveryCaveat, ...] = ()
