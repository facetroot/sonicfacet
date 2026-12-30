"""Adapter for SonicFacet's canonical JSON event format (schema version 1)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from sonicfacet.errors import SourceFormatError
from sonicfacet.ingestion.base import RawRecord, RawRowError

SCHEMA_VERSION = 1


class _CanonicalEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp: str
    artist: str
    track: str
    album: str | None = None
    artist_mbid: str | None = None
    album_mbid: str | None = None
    track_mbid: str | None = None
    source_event_id: str | None = None


class CanonicalJsonAdapter:
    """Read the project's canonical JSON envelope.

    Expected shape::

        {"schema_version": 1, "events": [{"timestamp": "...", "artist": "...", "track": "..."}]}
    """

    def __init__(self) -> None:
        self._source_name = "canonical_json"
        self._adapter_version = "1"

    @property
    def source_name(self) -> str:
        return self._source_name

    @property
    def adapter_version(self) -> str:
        return self._adapter_version

    def iter_records(self, path: Path) -> Iterator[RawRecord | RawRowError]:
        try:
            with path.open(encoding="utf-8") as handle:
                payload: Any = json.load(handle)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SourceFormatError(f"cannot read canonical JSON: {exc}") from exc

        if not isinstance(payload, dict):
            raise SourceFormatError("canonical JSON root must be an object")
        if payload.get("schema_version") != SCHEMA_VERSION:
            raise SourceFormatError("unsupported canonical JSON schema_version")
        events = payload.get("events")
        if not isinstance(events, list):
            raise SourceFormatError("canonical JSON 'events' must be a list")

        for index, item in enumerate(events, start=1):
            if not isinstance(item, dict):
                yield RawRowError(index, "malformed_row", "event entry must be an object")
                continue
            try:
                parsed = _CanonicalEvent.model_validate(item)
            except ValidationError as exc:
                yield RawRowError(index, "validation_error", _summarize_validation_error(exc))
                continue
            yield RawRecord(
                row_number=index,
                timestamp=parsed.timestamp,
                artist=parsed.artist,
                track=parsed.track,
                album=parsed.album,
                artist_mbid=parsed.artist_mbid,
                album_mbid=parsed.album_mbid,
                track_mbid=parsed.track_mbid,
                source_event_id=parsed.source_event_id,
            )


def _summarize_validation_error(exc: ValidationError) -> str:
    """Return a compact, value-free summary safe for reports and logs."""
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "event"
        parts.append(f"{location}: {error['type']}")
    return "; ".join(parts)
