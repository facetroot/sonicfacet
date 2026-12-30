"""Application service for explicit user overrides."""

from __future__ import annotations

from datetime import UTC, datetime

from sonicfacet.domain.feedback import OverrideDraft, UserOverride
from sonicfacet.identity.normalization import normalize_name
from sonicfacet.storage.base import OverrideStore


def create_override(
    store: OverrideStore,
    draft: OverrideDraft,
    *,
    created_at: datetime | None = None,
) -> UserOverride:
    """Normalize and persist a validated override draft."""
    timestamp = created_at if created_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    normalized_artist = normalize_name(draft.artist)
    normalized_track = normalize_name(draft.track) if draft.track is not None else None
    return store.insert_override(
        draft,
        normalized_artist=normalized_artist,
        normalized_track=normalized_track,
        created_at=timestamp.astimezone(UTC),
    )
