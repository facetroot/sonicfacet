"""Deterministic idempotency keys for normalized listening events (ADR 0002)."""

from __future__ import annotations

import hashlib
import json


def compute_idempotency_key(
    *,
    source: str,
    source_event_id: str | None,
    raw_timestamp: str,
    raw_artist: str,
    raw_track: str,
    raw_album: str | None,
    artist_mbid: str | None,
    album_mbid: str | None,
    track_mbid: str | None,
) -> str:
    """Return a stable SHA-256 key from source, timestamp and stable event fields."""
    payload = [
        source,
        source_event_id,
        raw_timestamp,
        raw_artist,
        raw_track,
        raw_album,
        artist_mbid,
        album_mbid,
        track_mbid,
    ]
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
