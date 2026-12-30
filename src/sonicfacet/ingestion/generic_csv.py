"""Adapter for a minimal generic CSV listening-history format.

Required columns: timestamp (ISO 8601 with timezone), artist, track.
Optional columns: album, artist_mbid, album_mbid, track_mbid, source_event_id.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from sonicfacet.errors import SourceFormatError
from sonicfacet.ingestion.base import RawRecord, RawRowError

REQUIRED_COLUMNS = ("timestamp", "artist", "track")
OPTIONAL_COLUMNS = (
    "album",
    "artist_mbid",
    "album_mbid",
    "track_mbid",
    "source_event_id",
)
ALLOWED_COLUMNS = frozenset(REQUIRED_COLUMNS + OPTIONAL_COLUMNS)


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class GenericCsvAdapter:
    """Read a simple CSV export with explicit, documented column names."""

    def __init__(self) -> None:
        self._source_name = "generic_csv"
        self._adapter_version = "1"

    @property
    def source_name(self) -> str:
        return self._source_name

    @property
    def adapter_version(self) -> str:
        return self._adapter_version

    def iter_records(self, path: Path) -> Iterator[RawRecord | RawRowError]:
        try:
            handle = path.open(newline="", encoding="utf-8")
        except OSError as exc:
            raise SourceFormatError(f"cannot read CSV file: {exc}") from exc

        try:
            with handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    raise SourceFormatError("CSV file is empty or has no header")
                headers = [header.strip() for header in reader.fieldnames]
                if len(set(headers)) != len(headers):
                    raise SourceFormatError("CSV header contains duplicate columns")
                unknown = set(headers) - ALLOWED_COLUMNS
                if unknown:
                    raise SourceFormatError("CSV header contains unsupported columns")
                missing = set(REQUIRED_COLUMNS) - set(headers)
                if missing:
                    raise SourceFormatError("CSV header is missing required columns")

                reader.fieldnames = headers
                for row_number, row in enumerate(reader, start=2):
                    if None in row:
                        yield RawRowError(
                            row_number, "malformed_row", "row has more fields than the header"
                        )
                        continue
                    missing_fields = [
                        name for name in REQUIRED_COLUMNS if not (row.get(name) or "").strip()
                    ]
                    if missing_fields:
                        yield RawRowError(row_number, "missing_field", "missing required field(s)")
                        continue
                    yield RawRecord(
                        row_number=row_number,
                        timestamp=(row["timestamp"] or "").strip(),
                        artist=row["artist"] or "",
                        track=row["track"] or "",
                        album=_clean_optional(row.get("album")),
                        artist_mbid=_clean_optional(row.get("artist_mbid")),
                        album_mbid=_clean_optional(row.get("album_mbid")),
                        track_mbid=_clean_optional(row.get("track_mbid")),
                        source_event_id=_clean_optional(row.get("source_event_id")),
                    )
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            raise SourceFormatError(f"cannot read CSV file: {exc}") from exc
