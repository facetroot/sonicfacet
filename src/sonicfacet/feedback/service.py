"""Application service for explicit user overrides, contexts and feedback."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from sonicfacet.domain.feedback import (
    ContextDraft,
    FeedbackDraft,
    OverrideDraft,
    UserContext,
    UserFeedback,
    UserOverride,
)
from sonicfacet.identity.normalization import normalize_name
from sonicfacet.storage.base import OverrideStore


class ContextStore(Protocol):
    """Port for persisting explicit user contexts."""

    def insert_context(
        self,
        draft: ContextDraft,
        *,
        normalized_name: str,
        created_at: datetime,
    ) -> UserContext: ...


class FeedbackStore(Protocol):
    """Port for persisting structured user feedback."""

    def insert_feedback(
        self,
        draft: FeedbackDraft,
        *,
        normalized_artist: str,
        normalized_track: str | None,
        created_at: datetime,
    ) -> UserFeedback: ...


def _utc_timestamp(created_at: datetime | None) -> datetime:
    timestamp = created_at if created_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    return timestamp.astimezone(UTC)


def create_override(
    store: OverrideStore,
    draft: OverrideDraft,
    *,
    created_at: datetime | None = None,
) -> UserOverride:
    """Normalize and persist a validated override draft."""
    timestamp = _utc_timestamp(created_at)
    normalized_artist = normalize_name(draft.artist)
    normalized_track = normalize_name(draft.track) if draft.track is not None else None
    return store.insert_override(
        draft,
        normalized_artist=normalized_artist,
        normalized_track=normalized_track,
        created_at=timestamp,
    )


def create_context(
    store: ContextStore,
    draft: ContextDraft,
    *,
    created_at: datetime | None = None,
) -> UserContext:
    """Normalize and persist a validated context draft."""
    timestamp = _utc_timestamp(created_at)
    normalized_name = normalize_name(draft.name)
    return store.insert_context(
        draft,
        normalized_name=normalized_name,
        created_at=timestamp,
    )


def create_feedback(
    store: FeedbackStore,
    draft: FeedbackDraft,
    *,
    created_at: datetime | None = None,
) -> UserFeedback:
    """Normalize and persist a validated structured feedback draft."""
    timestamp = _utc_timestamp(created_at)
    normalized_artist = normalize_name(draft.artist)
    normalized_track = normalize_name(draft.track) if draft.track is not None else None
    return store.insert_feedback(
        draft,
        normalized_artist=normalized_artist,
        normalized_track=normalized_track,
        created_at=timestamp,
    )
