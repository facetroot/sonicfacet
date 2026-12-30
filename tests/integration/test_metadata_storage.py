from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.domain.metadata import MetadataEntityType, MetadataRecordDraft
from sonicfacet.storage import SqliteStore


def _draft(artist: str = "Alpha", *, genres: tuple[str, ...] = ("pop",)) -> MetadataRecordDraft:
    return MetadataRecordDraft(
        entity_type=MetadataEntityType.ARTIST,
        artist=artist,
        genres=genres,
        styles=("synth-pop",),
        release_year=2010,
        source="manual",
        license="CC0-1.0",
        retrieved_at_utc=datetime(2026, 7, 1, 12, 0, tzinfo=UTC),
        provenance_note="test fixture",
    )


def test_store_persists_metadata_records_idempotently(tmp_path: Path) -> None:
    database = tmp_path / "store.db"
    draft = _draft("  Alpha ")
    with SqliteStore(database) as store:
        inserted = store.insert_metadata_records([draft])
        assert len(inserted) == 1
        record = inserted[0]
        assert record.metadata_id == 1
        assert record.artist == "Alpha"
        assert record.normalized_artist == "alpha"
        assert record.genres == ("pop",)
        assert record.styles == ("synth-pop",)
        assert record.release_year == 2010
        assert record.source == "manual"
        assert record.license == "CC0-1.0"

        assert store.insert_metadata_records([draft]) == ()
        assert store.count_metadata_records() == 1
        assert store.list_metadata_records() == inserted
