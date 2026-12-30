"""SQLite implementation of the event store with transactional migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path

from sonicfacet.domain.events import ListeningEvent
from sonicfacet.errors import MigrationError, StorageError
from sonicfacet.ingestion.service import ImportReport
from sonicfacet.storage.base import ImportBatchInfo
from sonicfacet.storage.migrations import MIGRATIONS

MigrationList = Sequence[tuple[int, Sequence[str]]]


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection configured for local, transactional use."""
    target = str(db_path)
    if target != ":memory:":
        Path(target).expanduser().parent.mkdir(parents=True, exist_ok=True)
    try:
        connection = sqlite3.connect(target, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
    except sqlite3.Error as exc:
        raise StorageError(f"cannot open local store: {exc}") from exc
    return connection


def migrate(
    connection: sqlite3.Connection,
    migrations: MigrationList = MIGRATIONS,
) -> int:
    """Apply pending migrations in order and return the resulting schema version."""
    try:
        row = connection.execute("PRAGMA user_version").fetchone()
        current_version = int(row[0]) if row is not None else 0
    except sqlite3.Error as exc:
        raise MigrationError(f"cannot read schema version: {exc}") from exc

    for version, statements in migrations:
        if version <= current_version:
            continue
        try:
            connection.execute("BEGIN IMMEDIATE")
            for statement in statements:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {int(version)}")
            connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise MigrationError(f"migration to schema version {version} failed: {exc}") from exc
        current_version = version
    return current_version


class SqliteStore:
    """Local SQLite store for listening events and import provenance."""

    def __init__(self, db_path: str | Path) -> None:
        self._connection = connect(db_path)
        try:
            migrate(self._connection)
        except Exception:
            self._connection.close()
            raise

    def __enter__(self) -> SqliteStore:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def close(self) -> None:
        self._connection.close()

    def existing_idempotency_keys(self) -> frozenset[str]:
        try:
            rows = self._connection.execute(
                "SELECT idempotency_key FROM listening_event"
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read existing events: {exc}") from exc
        return frozenset(str(row["idempotency_key"]) for row in rows)

    def save_import(
        self,
        batch: ImportBatchInfo,
        events: Sequence[ListeningEvent],
        report: ImportReport,
    ) -> int:
        """Persist an import batch and its new events atomically."""
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            cursor = self._connection.execute(
                """
                INSERT INTO import_batch
                    (source, adapter_version, source_file_hash, imported_at, report_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    batch.source,
                    batch.adapter_version,
                    batch.source_file_hash,
                    batch.imported_at.isoformat(),
                    report.model_dump_json(),
                ),
            )
            batch_id = cursor.lastrowid
            if batch_id is None:
                raise StorageError("failed to create import batch record")

            for event in events:
                self._connection.execute(
                    """
                    INSERT INTO listening_event (
                        idempotency_key, import_batch_id, source, adapter_version,
                        source_event_id, raw_timestamp, timestamp_utc,
                        raw_artist, raw_track, raw_album,
                        normalized_artist, normalized_track, normalized_album,
                        artist_mbid, album_mbid, track_mbid,
                        identity_status, identity_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.idempotency_key,
                        batch_id,
                        event.source,
                        event.adapter_version,
                        event.source_event_id,
                        event.raw_timestamp,
                        event.timestamp_utc.isoformat(),
                        event.raw_artist,
                        event.raw_track,
                        event.raw_album,
                        event.normalized_artist,
                        event.normalized_track,
                        event.normalized_album,
                        event.artist_mbid,
                        event.album_mbid,
                        event.track_mbid,
                        event.identity_status.value,
                        event.identity_reason,
                    ),
                )
            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot persist import: {exc}") from exc
        except StorageError:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        return batch_id

    def count_events(self) -> int:
        try:
            row = self._connection.execute(
                "SELECT COUNT(*) AS total FROM listening_event"
            ).fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot count events: {exc}") from exc
        return int(row["total"]) if row is not None else 0

    def count_import_batches(self) -> int:
        try:
            row = self._connection.execute("SELECT COUNT(*) AS total FROM import_batch").fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot count import batches: {exc}") from exc
        return int(row["total"]) if row is not None else 0

    def schema_version(self) -> int:
        row = self._connection.execute("PRAGMA user_version").fetchone()
        return int(row[0]) if row is not None else 0

    def get_import_report(self, batch_id: int) -> ImportReport:
        try:
            row = self._connection.execute(
                "SELECT report_json FROM import_batch WHERE id = ?", (batch_id,)
            ).fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read import report: {exc}") from exc
        if row is None:
            raise StorageError("import batch not found")
        return ImportReport.model_validate_json(str(row["report_json"]))
