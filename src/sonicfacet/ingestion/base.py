"""Shared types and port for listening-history source adapters."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class RawRecord:
    """A source row with raw values, before validation and normalization."""

    row_number: int
    timestamp: str
    artist: str
    track: str
    album: str | None = None
    artist_mbid: str | None = None
    album_mbid: str | None = None
    track_mbid: str | None = None
    source_event_id: str | None = None
    raw_timestamp: str | None = None


@dataclass(frozen=True)
class RawRowError:
    """A row that the adapter could not read structurally."""

    row_number: int
    code: str
    message: str


class SourceAdapter(Protocol):
    """Port for file-based listening-history sources."""

    @property
    def source_name(self) -> str: ...

    @property
    def adapter_version(self) -> str: ...

    def iter_records(self, path: Path) -> Iterator[RawRecord | RawRowError]: ...
