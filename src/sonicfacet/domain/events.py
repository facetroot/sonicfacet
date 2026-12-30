"""Minimum normalized listening event schema (ADR 0002).

Raw source values are preserved verbatim. Normalized names are stored only as
matching aids and never replace the raw values. Missing information remains
unknown rather than being filled by inference.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class IdentityStatus(StrEnum):
    """Resolution state of the entity identifiers on an event."""

    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"


class ListeningEvent(BaseModel):
    """A normalized listening observation with provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    idempotency_key: str = Field(min_length=64, max_length=64)
    source: str = Field(min_length=1)
    adapter_version: str = Field(min_length=1)
    source_event_id: str | None = None

    raw_timestamp: str = Field(min_length=1)
    timestamp_utc: datetime

    raw_artist: str = Field(min_length=1)
    raw_track: str = Field(min_length=1)
    raw_album: str | None = None
    normalized_artist: str = Field(min_length=1)
    normalized_track: str = Field(min_length=1)
    normalized_album: str | None = None

    artist_mbid: str | None = None
    album_mbid: str | None = None
    track_mbid: str | None = None

    identity_status: IdentityStatus = IdentityStatus.UNRESOLVED
    identity_reason: str | None = None
