"""Adapter for Last.fm recent-tracks CSV exports.

Expected columns: uts, utc_time, artist, artist_mbid, album, album_mbid,
track, track_mbid. ``uts`` (epoch seconds, UTC) is the source of truth and is
preserved as the raw timestamp; ``utc_time`` is minute-truncated display text
and is ignored for event semantics.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.errors import SourceFormatError
from sonicfacet.ingestion.base import RawRecord, RawRowError

EXPECTED_COLUMNS = (
    "uts",
    "utc_time",
    "artist",
    "artist_mbid",
    "album",
    "album_mbid",
    "track",
    "track_mbid",
)
ALLOWED_COLUMNS = frozenset(EXPECTED_COLUMNS)
MIN_VALID_UTS = 2


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class LastfmCsvAdapter:
    """Read a Last.fm recent-tracks CSV export."""

    def __init__(self) -> None:
        self._source_name = "lastfm_csv"
        self._adapter_version = "1"

    @property
    def source_name(self) -> str:
        return self._source_name

    @property
    def adapter_version(self) -> str:
        return self._adapter_version

    def iter_records(self, path: Path) -> Iterator[RawRecord | RawRowError]:
        try:
            handle = path.open(newline="", encoding="utf-8-sig")
        except OSError as exc:
            raise SourceFormatError(f"cannot read Last.fm CSV file: {exc}") from exc

        try:
            with handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    raise SourceFormatError("Last.fm CSV file is empty or has no header")
                headers = [header.strip() for header in reader.fieldnames]
                if len(set(headers)) != len(headers):
                    raise SourceFormatError("Last.fm CSV header contains duplicate columns")
                if set(headers) - ALLOWED_COLUMNS:
                    raise SourceFormatError("Last.fm CSV header contains unsupported columns")
                missing = set(EXPECTED_COLUMNS) - set(headers)
                if missing:
                    raise SourceFormatError("Last.fm CSV header is missing required columns")

                reader.fieldnames = headers
                for row_number, row in enumerate(reader, start=2):
                    if None in row:
                        yield RawRowError(
                            row_number, "malformed_row", "row has more fields than the header"
                        )
                        continue

                    uts_text = (row.get("uts") or "").strip()
                    artist = row.get("artist") or ""
                    track = row.get("track") or ""
                    if not uts_text:
                        yield RawRowError(row_number, "invalid_timestamp", "missing uts value")
                        continue
                    if not artist.strip() or not track.strip():
                        yield RawRowError(
                            row_number, "missing_field", "artist and track are required"
                        )
                        continue

                    try:
                        uts_value = int(uts_text)
                    except ValueError:
                        yield RawRowError(
                            row_number, "invalid_timestamp", "uts must be an integer epoch"
                        )
                        continue
                    if uts_value < MIN_VALID_UTS:
                        yield RawRowError(
                            row_number, "sentinel_timestamp", "uts value is an invalid sentinel"
                        )
                        continue
                    try:
                        played_at = datetime.fromtimestamp(uts_value, tz=UTC)
                    except (OverflowError, OSError, ValueError):
                        yield RawRowError(
                            row_number, "invalid_timestamp", "uts value is out of range"
                        )
                        continue

                    yield RawRecord(
                        row_number=row_number,
                        timestamp=played_at.isoformat(),
                        artist=artist,
                        track=track,
                        album=_clean_optional(row.get("album")),
                        artist_mbid=_clean_optional(row.get("artist_mbid")),
                        album_mbid=_clean_optional(row.get("album_mbid")),
                        track_mbid=_clean_optional(row.get("track_mbid")),
                        raw_timestamp=uts_text,
                    )
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            raise SourceFormatError(f"cannot read Last.fm CSV file: {exc}") from exc
