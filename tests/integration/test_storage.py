from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonicfacet.errors import MigrationError, StorageError
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    ImportIssueKind,
    import_file_to_store,
)
from sonicfacet.storage import ImportBatchInfo, SqliteStore, connect, migrate

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_migration_creates_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "store.db"
    with SqliteStore(db_path) as store:
        assert store.schema_version() == 4
        assert store.count_events() == 0
        assert store.count_import_batches() == 0
        assert store.count_profile_snapshots() == 0


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    connection = connect(tmp_path / "store.db")
    try:
        assert migrate(connection) == 4
        assert migrate(connection) == 4
    finally:
        connection.close()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    connection = connect(tmp_path / "store.db")
    try:
        broken = (
            (
                1,
                (
                    "CREATE TABLE first_table (id INTEGER PRIMARY KEY)",
                    "THIS IS NOT VALID SQL",
                ),
            ),
        )
        with pytest.raises(MigrationError):
            migrate(connection, broken)
        row = connection.execute("PRAGMA user_version").fetchone()
        assert row is not None and row[0] == 0
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'first_table'"
        ).fetchall()
        assert tables == []
    finally:
        connection.close()


def test_import_persists_batch_and_events(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    with SqliteStore(db_path) as store:
        persisted = import_file_to_store(
            FIXTURES / "synthetic_canonical.json", CanonicalJsonAdapter(), store
        )
        assert persisted.batch_id == 1
        assert persisted.result.report.accepted == 2
        assert store.count_events() == 2
        assert store.count_import_batches() == 1
        stored_report = store.get_import_report(1)
        assert stored_report == persisted.result.report


def test_reimport_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    adapter = CanonicalJsonAdapter()
    with SqliteStore(db_path) as store:
        first = import_file_to_store(FIXTURES / "synthetic_canonical.json", adapter, store)
        second = import_file_to_store(FIXTURES / "synthetic_canonical.json", adapter, store)

        assert first.result.report.accepted == 2
        assert second.result.report.accepted == 0
        assert second.result.report.rejected == 5
        assert second.result.report.duplicates == 3
        assert second.result.events == ()
        assert {issue.code for issue in second.result.report.issues} >= {"already_imported"}
        assert all(
            issue.kind is ImportIssueKind.DUPLICATE
            for issue in second.result.report.issues
            if issue.code == "already_imported"
        )
        assert store.count_events() == 2
        assert store.count_import_batches() == 2


def test_save_import_rejects_duplicate_primary_key(tmp_path: Path) -> None:
    with SqliteStore(tmp_path / "store.db") as store:
        first = import_file_to_store(
            FIXTURES / "synthetic_canonical.json", CanonicalJsonAdapter(), store
        )
        # Simulate a conflicting write: same events under a second batch.
        conflicting_batch = ImportBatchInfo(
            source="canonical_json",
            adapter_version="1",
            source_file_hash="0" * 64,
            imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        with pytest.raises(StorageError):
            store.save_import(
                batch=conflicting_batch,
                events=first.result.events,
                report=first.result.report,
            )
        assert store.count_events() == 2
        assert store.count_import_batches() == 1
