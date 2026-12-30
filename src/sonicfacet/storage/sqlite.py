"""SQLite implementation of the event store with transactional migrations."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import (
    OverrideDirection,
    OverrideDraft,
    OverrideTarget,
    UserOverride,
)
from sonicfacet.domain.metadata import (
    MetadataEntityType,
    MetadataMatchStatus,
    MetadataRecord,
    MetadataRecordDraft,
)
from sonicfacet.domain.profile import ProfileSnapshot, TasteProfile
from sonicfacet.errors import MigrationError, StorageError
from sonicfacet.identity.normalization import normalize_name
from sonicfacet.ingestion.service import ImportReport
from sonicfacet.storage.base import ImportBatchInfo, StoredImportBatch
from sonicfacet.storage.migrations import MIGRATIONS

if TYPE_CHECKING:
    from sonicfacet.export.models import ExportBundle, RestoreReport

MigrationList = Sequence[tuple[int, Sequence[str]]]

_OVERRIDE_COLUMNS = """
    id, target_type, direction, artist, track,
    normalized_artist, normalized_track,
    scope_start_utc, scope_end_utc, created_at_utc, retracted_at_utc
"""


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
                _insert_event_row(self._connection, batch_id, event)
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

    def list_import_batches(self) -> tuple[StoredImportBatch, ...]:
        try:
            rows = self._connection.execute(
                """
                SELECT id, source, adapter_version, source_file_hash,
                       imported_at, report_json
                FROM import_batch
                ORDER BY id ASC
                """
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read import batches: {exc}") from exc
        try:
            return tuple(
                StoredImportBatch(
                    batch_id=int(row["id"]),
                    source=str(row["source"]),
                    adapter_version=str(row["adapter_version"]),
                    source_file_hash=str(row["source_file_hash"]),
                    imported_at=datetime.fromisoformat(str(row["imported_at"])),
                    report=ImportReport.model_validate_json(str(row["report_json"])),
                )
                for row in rows
            )
        except (ValueError, TypeError) as exc:
            raise StorageError(f"invalid stored import batch: {exc}") from exc

    def iter_events_with_batch(self) -> Iterator[tuple[int, ListeningEvent]]:
        """Yield persisted events with their import batch id, in deterministic order."""
        try:
            rows = self._connection.execute(
                """
                SELECT import_batch_id, idempotency_key, source, adapter_version,
                       source_event_id, raw_timestamp, timestamp_utc,
                       raw_artist, raw_track, raw_album,
                       normalized_artist, normalized_track, normalized_album,
                       artist_mbid, album_mbid, track_mbid,
                       identity_status, identity_reason
                FROM listening_event
                ORDER BY timestamp_utc ASC, idempotency_key ASC
                """
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read events: {exc}") from exc

        for row in rows:
            try:
                yield int(row["import_batch_id"]), _row_to_event(row)
            except (ValueError, TypeError) as exc:
                raise StorageError(f"invalid stored event row: {exc}") from exc

    def iter_events(self) -> Iterator[ListeningEvent]:
        """Yield persisted events in deterministic chronological order."""
        for _, event in self.iter_events_with_batch():
            yield event

    def save_profile_snapshot(
        self,
        profile: TasteProfile,
        *,
        created_at: datetime | None = None,
    ) -> ProfileSnapshot:
        """Persist a versioned profile snapshot and return it with storage metadata."""
        timestamp = created_at if created_at is not None else datetime.now(UTC)
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")
        timestamp = timestamp.astimezone(UTC)
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            cursor = self._connection.execute(
                """
                INSERT INTO profile_snapshot (algorithm_version, created_at, profile_json)
                VALUES (?, ?, ?)
                """,
                (
                    profile.algorithm_version,
                    timestamp.isoformat(),
                    profile.model_dump_json(),
                ),
            )
            snapshot_id = cursor.lastrowid
            if snapshot_id is None:
                raise StorageError("failed to create profile snapshot record")
            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot persist profile snapshot: {exc}") from exc
        except StorageError:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        return ProfileSnapshot(
            snapshot_id=int(snapshot_id),
            created_at=timestamp,
            profile=profile,
        )

    def latest_profile_snapshot(self) -> ProfileSnapshot | None:
        try:
            row = self._connection.execute(
                """
                SELECT id, created_at, profile_json
                FROM profile_snapshot
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read profile snapshot: {exc}") from exc
        if row is None:
            return None
        try:
            return ProfileSnapshot(
                snapshot_id=int(row["id"]),
                created_at=datetime.fromisoformat(str(row["created_at"])),
                profile=TasteProfile.model_validate_json(str(row["profile_json"])),
            )
        except (ValueError, TypeError) as exc:
            raise StorageError(f"invalid stored profile snapshot: {exc}") from exc

    def list_profile_snapshots(self) -> tuple[ProfileSnapshot, ...]:
        try:
            rows = self._connection.execute(
                """
                SELECT id, created_at, profile_json
                FROM profile_snapshot
                ORDER BY id ASC
                """
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read profile snapshots: {exc}") from exc
        try:
            return tuple(_row_to_snapshot(row) for row in rows)
        except (ValueError, TypeError) as exc:
            raise StorageError(f"invalid stored profile snapshot: {exc}") from exc

    def count_profile_snapshots(self) -> int:
        try:
            row = self._connection.execute(
                "SELECT COUNT(*) AS total FROM profile_snapshot"
            ).fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot count profile snapshots: {exc}") from exc
        return int(row["total"]) if row is not None else 0

    def insert_override(
        self,
        draft: OverrideDraft,
        *,
        normalized_artist: str,
        normalized_track: str | None,
        created_at: datetime,
    ) -> UserOverride:
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            cursor = self._connection.execute(
                """
                INSERT INTO user_override (
                    target_type, direction, artist, track,
                    normalized_artist, normalized_track,
                    scope_start_utc, scope_end_utc, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft.target_type.value,
                    draft.direction.value,
                    draft.artist,
                    draft.track,
                    normalized_artist,
                    normalized_track,
                    draft.scope_start_utc.isoformat()
                    if draft.scope_start_utc is not None
                    else None,
                    draft.scope_end_utc.isoformat() if draft.scope_end_utc is not None else None,
                    created_at.isoformat(),
                ),
            )
            override_id = cursor.lastrowid
            if override_id is None:
                raise StorageError("failed to create override record")
            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot persist override: {exc}") from exc
        except StorageError:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        return UserOverride(
            override_id=int(override_id),
            target_type=draft.target_type,
            direction=draft.direction,
            artist=draft.artist,
            track=draft.track,
            normalized_artist=normalized_artist,
            normalized_track=normalized_track,
            scope_start_utc=draft.scope_start_utc,
            scope_end_utc=draft.scope_end_utc,
            created_at_utc=created_at,
            retracted_at_utc=None,
        )

    def list_overrides(self, *, include_retracted: bool = False) -> tuple[UserOverride, ...]:
        query = """
            SELECT id, target_type, direction, artist, track,
                   normalized_artist, normalized_track,
                   scope_start_utc, scope_end_utc, created_at_utc, retracted_at_utc
            FROM user_override
        """
        if not include_retracted:
            query += " WHERE retracted_at_utc IS NULL"
        query += " ORDER BY id ASC"
        try:
            rows = self._connection.execute(query).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read overrides: {exc}") from exc
        try:
            return tuple(_row_to_override(row) for row in rows)
        except (ValueError, TypeError) as exc:
            raise StorageError(f"invalid stored override row: {exc}") from exc

    def retract_override(
        self,
        override_id: int,
        *,
        retracted_at: datetime | None = None,
    ) -> UserOverride | None:
        timestamp = retracted_at if retracted_at is not None else datetime.now(UTC)
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("retracted_at must be timezone-aware")
        timestamp = timestamp.astimezone(UTC)
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            row = self._connection.execute(
                """
                SELECT id, target_type, direction, artist, track,
                       normalized_artist, normalized_track,
                       scope_start_utc, scope_end_utc, created_at_utc, retracted_at_utc
                FROM user_override WHERE id = ?
                """,
                (override_id,),
            ).fetchone()
            if row is None:
                self._connection.execute("ROLLBACK")
                return None
            existing = _row_to_override(row)
            if existing.retracted_at_utc is not None:
                self._connection.execute("COMMIT")
                return existing
            self._connection.execute(
                "UPDATE user_override SET retracted_at_utc = ? WHERE id = ?",
                (timestamp.isoformat(), override_id),
            )
            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot retract override: {exc}") from exc
        except (ValueError, TypeError) as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"invalid stored override row: {exc}") from exc
        return existing.model_copy(update={"retracted_at_utc": timestamp})

    def insert_metadata_records(
        self,
        records: Sequence[MetadataRecordDraft],
    ) -> tuple[MetadataRecord, ...]:
        """Insert metadata drafts, skipping exact duplicates atomically."""
        inserted: list[MetadataRecord] = []
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            existing_keys = _existing_metadata_keys(self._connection)
            for draft in records:
                key = _metadata_draft_key(draft)
                if key in existing_keys:
                    continue
                cursor = self._connection.execute(
                    """
                    INSERT INTO metadata_record (
                        entity_type, artist, track, normalized_artist, normalized_track,
                        artist_mbid, track_mbid, genres_json, styles_json, release_year,
                        source, license, retrieved_at_utc, provenance_note,
                        match_status, match_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    _metadata_insert_values(
                        draft,
                        normalize_name(draft.artist),
                        normalize_name(draft.track) if draft.track else None,
                    ),
                )
                metadata_id = cursor.lastrowid
                if metadata_id is None:
                    raise StorageError("failed to create metadata record")
                existing_keys.add(key)
                inserted.append(
                    MetadataRecord(
                        **draft.model_dump(),
                        metadata_id=int(metadata_id),
                        normalized_artist=normalize_name(draft.artist),
                        normalized_track=(
                            normalize_name(draft.track) if draft.track is not None else None
                        ),
                    )
                )
            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot persist metadata records: {exc}") from exc
        except (StorageError, ValueError, TypeError):
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        return tuple(inserted)

    def list_metadata_records(self) -> tuple[MetadataRecord, ...]:
        try:
            rows = self._connection.execute(
                """
                SELECT id, entity_type, artist, track, normalized_artist, normalized_track,
                       artist_mbid, track_mbid, genres_json, styles_json, release_year,
                       source, license, retrieved_at_utc, provenance_note,
                       match_status, match_reason
                FROM metadata_record
                ORDER BY id ASC
                """
            ).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot read metadata records: {exc}") from exc
        try:
            return tuple(_row_to_metadata_record(row) for row in rows)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise StorageError(f"invalid stored metadata record: {exc}") from exc

    def count_metadata_records(self) -> int:
        try:
            row = self._connection.execute(
                "SELECT COUNT(*) AS total FROM metadata_record"
            ).fetchone()
        except sqlite3.Error as exc:
            raise StorageError(f"cannot count metadata records: {exc}") from exc
        return int(row["total"]) if row is not None else 0

    def restore_export(self, bundle: ExportBundle) -> RestoreReport:
        """Restore an export bundle atomically and idempotently."""
        from sonicfacet.export.models import RestoreReport

        batches_restored = batches_skipped = 0
        events_restored = events_skipped = 0
        overrides_restored = overrides_skipped = 0
        snapshots_restored = snapshots_skipped = 0
        metadata_restored = metadata_skipped = 0
        try:
            self._connection.execute("BEGIN IMMEDIATE")

            existing_batches: dict[tuple[str, str, str, str, str], int] = {}
            for row in self._connection.execute(
                """
                SELECT id, source, adapter_version, source_file_hash,
                       imported_at, report_json
                FROM import_batch
                """
            ).fetchall():
                batch_key = (
                    str(row["source"]),
                    str(row["adapter_version"]),
                    str(row["source_file_hash"]),
                    _utc_iso(datetime.fromisoformat(str(row["imported_at"]))),
                    str(row["report_json"]),
                )
                existing_batches[batch_key] = int(row["id"])

            batch_map: dict[int, int] = {}
            for exported_batch in bundle.import_batches:
                report_json = exported_batch.report.model_dump_json()
                batch_key = (
                    exported_batch.source,
                    exported_batch.adapter_version,
                    exported_batch.source_file_hash,
                    _utc_iso(exported_batch.imported_at_utc),
                    report_json,
                )
                existing_batch_id = existing_batches.get(batch_key)
                if existing_batch_id is not None:
                    batch_map[exported_batch.source_batch_id] = existing_batch_id
                    batches_skipped += 1
                    continue
                cursor = self._connection.execute(
                    """
                    INSERT INTO import_batch
                        (source, adapter_version, source_file_hash, imported_at, report_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        exported_batch.source,
                        exported_batch.adapter_version,
                        exported_batch.source_file_hash,
                        _utc_iso(exported_batch.imported_at_utc),
                        report_json,
                    ),
                )
                new_batch_id = cursor.lastrowid
                if new_batch_id is None:
                    raise StorageError("failed to restore import batch record")
                existing_batches[batch_key] = int(new_batch_id)
                batch_map[exported_batch.source_batch_id] = int(new_batch_id)
                batches_restored += 1

            existing_event_keys = {
                str(row["idempotency_key"])
                for row in self._connection.execute(
                    "SELECT idempotency_key FROM listening_event"
                ).fetchall()
            }
            for exported_event in bundle.events:
                event = exported_event.event
                if event.idempotency_key in existing_event_keys:
                    events_skipped += 1
                    continue
                target_batch_id = batch_map.get(exported_event.import_batch_id)
                if target_batch_id is None:
                    raise StorageError(
                        "export event references an import batch missing from the bundle"
                    )
                _insert_event_row(self._connection, target_batch_id, event)
                existing_event_keys.add(event.idempotency_key)
                events_restored += 1

            existing_overrides: dict[tuple[str, ...], int] = {}
            for row in self._connection.execute(
                f"SELECT {_OVERRIDE_COLUMNS} FROM user_override"
            ).fetchall():
                existing_overrides[_override_key(_row_to_override(row))] = int(row["id"])

            override_id_map: dict[int, int] = {}
            for override in bundle.overrides:
                key = _override_key(override)
                existing_override_id = existing_overrides.get(key)
                if existing_override_id is not None:
                    override_id_map[override.override_id] = existing_override_id
                    overrides_skipped += 1
                    continue
                cursor = self._connection.execute(
                    """
                    INSERT INTO user_override (
                        target_type, direction, artist, track,
                        normalized_artist, normalized_track,
                        scope_start_utc, scope_end_utc,
                        created_at_utc, retracted_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        override.target_type.value,
                        override.direction.value,
                        override.artist,
                        override.track,
                        override.normalized_artist,
                        override.normalized_track,
                        _utc_iso(override.scope_start_utc)
                        if override.scope_start_utc is not None
                        else None,
                        _utc_iso(override.scope_end_utc)
                        if override.scope_end_utc is not None
                        else None,
                        _utc_iso(override.created_at_utc),
                        _utc_iso(override.retracted_at_utc)
                        if override.retracted_at_utc is not None
                        else None,
                    ),
                )
                new_override_id = cursor.lastrowid
                if new_override_id is None:
                    raise StorageError("failed to restore override record")
                existing_overrides[key] = int(new_override_id)
                override_id_map[override.override_id] = int(new_override_id)
                overrides_restored += 1

            existing_snapshots: set[tuple[str, str, str]] = set()
            for row in self._connection.execute(
                "SELECT algorithm_version, created_at, profile_json FROM profile_snapshot"
            ).fetchall():
                existing_snapshots.add(
                    (
                        str(row["algorithm_version"]),
                        _utc_iso(datetime.fromisoformat(str(row["created_at"]))),
                        str(row["profile_json"]),
                    )
                )
            for exported_snapshot in bundle.profile_snapshots:
                profile = _remap_profile_overrides(
                    exported_snapshot.profile,
                    override_id_map,
                )
                profile_json = profile.model_dump_json()
                snapshot_key = (
                    profile.algorithm_version,
                    _utc_iso(exported_snapshot.created_at_utc),
                    profile_json,
                )
                if snapshot_key in existing_snapshots:
                    snapshots_skipped += 1
                    continue
                self._connection.execute(
                    """
                    INSERT INTO profile_snapshot (algorithm_version, created_at, profile_json)
                    VALUES (?, ?, ?)
                    """,
                    (
                        profile.algorithm_version,
                        _utc_iso(exported_snapshot.created_at_utc),
                        profile_json,
                    ),
                )
                existing_snapshots.add(snapshot_key)
                snapshots_restored += 1

            existing_metadata_keys = _existing_metadata_keys(self._connection)
            for record in bundle.metadata_records:
                metadata_key = _metadata_record_key(record)
                if metadata_key in existing_metadata_keys:
                    metadata_skipped += 1
                    continue
                self._connection.execute(
                    """
                    INSERT INTO metadata_record (
                        entity_type, artist, track, normalized_artist, normalized_track,
                        artist_mbid, track_mbid, genres_json, styles_json, release_year,
                        source, license, retrieved_at_utc, provenance_note,
                        match_status, match_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    _metadata_insert_values(
                        record,
                        record.normalized_artist,
                        record.normalized_track,
                    ),
                )
                existing_metadata_keys.add(metadata_key)
                metadata_restored += 1

            self._connection.execute("COMMIT")
        except sqlite3.Error as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"cannot restore export: {exc}") from exc
        except StorageError:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        except (ValueError, TypeError) as exc:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise StorageError(f"invalid export data: {exc}") from exc

        return RestoreReport(
            import_batches_restored=batches_restored,
            import_batches_skipped=batches_skipped,
            events_restored=events_restored,
            events_skipped=events_skipped,
            overrides_restored=overrides_restored,
            overrides_skipped=overrides_skipped,
            profile_snapshots_restored=snapshots_restored,
            profile_snapshots_skipped=snapshots_skipped,
            metadata_records_restored=metadata_restored,
            metadata_records_skipped=metadata_skipped,
        )


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(UTC).isoformat()


def _insert_event_row(
    connection: sqlite3.Connection,
    batch_id: int,
    event: ListeningEvent,
) -> None:
    connection.execute(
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
            _utc_iso(event.timestamp_utc),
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


def _row_to_event(row: sqlite3.Row) -> ListeningEvent:
    return ListeningEvent(
        idempotency_key=str(row["idempotency_key"]),
        source=str(row["source"]),
        adapter_version=str(row["adapter_version"]),
        source_event_id=row["source_event_id"],
        raw_timestamp=str(row["raw_timestamp"]),
        timestamp_utc=datetime.fromisoformat(str(row["timestamp_utc"])),
        raw_artist=str(row["raw_artist"]),
        raw_track=str(row["raw_track"]),
        raw_album=row["raw_album"],
        normalized_artist=str(row["normalized_artist"]),
        normalized_track=str(row["normalized_track"]),
        normalized_album=row["normalized_album"],
        artist_mbid=row["artist_mbid"],
        album_mbid=row["album_mbid"],
        track_mbid=row["track_mbid"],
        identity_status=IdentityStatus(str(row["identity_status"])),
        identity_reason=row["identity_reason"],
    )


def _row_to_snapshot(row: sqlite3.Row) -> ProfileSnapshot:
    return ProfileSnapshot(
        snapshot_id=int(row["id"]),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        profile=TasteProfile.model_validate_json(str(row["profile_json"])),
    )


def _override_key(override: UserOverride) -> tuple[str, ...]:
    return (
        override.target_type.value,
        override.direction.value,
        override.artist,
        override.track or "",
        override.normalized_artist,
        override.normalized_track or "",
        _utc_iso(override.scope_start_utc) if override.scope_start_utc is not None else "",
        _utc_iso(override.scope_end_utc) if override.scope_end_utc is not None else "",
        _utc_iso(override.created_at_utc),
        _utc_iso(override.retracted_at_utc) if override.retracted_at_utc is not None else "",
    )


def _remap_profile_overrides(
    profile: TasteProfile,
    override_id_map: dict[int, int],
) -> TasteProfile:
    if not profile.overrides:
        return profile
    remapped: list[UserOverride] = []
    for override in profile.overrides:
        mapped_id = override_id_map.get(override.override_id)
        if mapped_id is None:
            raise StorageError("profile snapshot references an override missing from the export")
        remapped.append(override.model_copy(update={"override_id": mapped_id}))
    return profile.model_copy(update={"overrides": tuple(remapped)})


def _metadata_insert_values(
    record: MetadataRecordDraft | MetadataRecord,
    normalized_artist: str,
    normalized_track: str | None,
) -> tuple[object, ...]:
    return (
        record.entity_type.value,
        record.artist,
        record.track,
        normalized_artist,
        normalized_track,
        record.artist_mbid,
        record.track_mbid,
        json.dumps(list(record.genres), ensure_ascii=False),
        json.dumps(list(record.styles), ensure_ascii=False),
        record.release_year,
        record.source,
        record.license,
        _utc_iso(record.retrieved_at_utc),
        record.provenance_note,
        record.match_status.value,
        record.match_reason,
    )


def _metadata_draft_key(draft: MetadataRecordDraft) -> tuple[object, ...]:
    return (
        draft.entity_type.value,
        normalize_name(draft.artist),
        normalize_name(draft.track) if draft.track is not None else None,
        draft.artist_mbid,
        draft.track_mbid,
        tuple(draft.genres),
        tuple(draft.styles),
        draft.release_year,
        draft.source,
        draft.license,
        _utc_iso(draft.retrieved_at_utc),
        draft.provenance_note,
        draft.match_status.value,
        draft.match_reason,
    )


def _metadata_record_key(record: MetadataRecord) -> tuple[object, ...]:
    return (
        record.entity_type.value,
        record.normalized_artist,
        record.normalized_track,
        record.artist_mbid,
        record.track_mbid,
        tuple(record.genres),
        tuple(record.styles),
        record.release_year,
        record.source,
        record.license,
        _utc_iso(record.retrieved_at_utc),
        record.provenance_note,
        record.match_status.value,
        record.match_reason,
    )


def _existing_metadata_keys(connection: sqlite3.Connection) -> set[tuple[object, ...]]:
    rows = connection.execute(
        """
        SELECT id, entity_type, artist, track, normalized_artist, normalized_track,
               artist_mbid, track_mbid, genres_json, styles_json, release_year,
               source, license, retrieved_at_utc, provenance_note,
               match_status, match_reason
        FROM metadata_record
        """
    ).fetchall()
    keys: set[tuple[object, ...]] = set()
    for row in rows:
        record = _row_to_metadata_record(row)
        keys.add(_metadata_record_key(record))
    return keys


def _row_to_metadata_record(row: sqlite3.Row) -> MetadataRecord:
    genres = json.loads(str(row["genres_json"]))
    styles = json.loads(str(row["styles_json"]))
    if not isinstance(genres, list) or not isinstance(styles, list):
        raise ValueError("stored metadata values must be lists")
    return MetadataRecord(
        metadata_id=int(row["id"]),
        entity_type=MetadataEntityType(str(row["entity_type"])),
        artist=str(row["artist"]),
        track=row["track"],
        normalized_artist=str(row["normalized_artist"]),
        normalized_track=row["normalized_track"],
        artist_mbid=row["artist_mbid"],
        track_mbid=row["track_mbid"],
        genres=tuple(str(value) for value in genres),
        styles=tuple(str(value) for value in styles),
        release_year=int(row["release_year"]) if row["release_year"] is not None else None,
        source=str(row["source"]),
        license=str(row["license"]),
        retrieved_at_utc=datetime.fromisoformat(str(row["retrieved_at_utc"])),
        provenance_note=row["provenance_note"],
        match_status=MetadataMatchStatus(str(row["match_status"])),
        match_reason=row["match_reason"],
    )


def _row_to_override(row: sqlite3.Row) -> UserOverride:
    scope_start = row["scope_start_utc"]
    scope_end = row["scope_end_utc"]
    retracted = row["retracted_at_utc"]
    return UserOverride(
        override_id=int(row["id"]),
        target_type=OverrideTarget(str(row["target_type"])),
        direction=OverrideDirection(str(row["direction"])),
        artist=str(row["artist"]),
        track=row["track"],
        normalized_artist=str(row["normalized_artist"]),
        normalized_track=row["normalized_track"],
        scope_start_utc=datetime.fromisoformat(str(scope_start)) if scope_start else None,
        scope_end_utc=datetime.fromisoformat(str(scope_end)) if scope_end else None,
        created_at_utc=datetime.fromisoformat(str(row["created_at_utc"])),
        retracted_at_utc=datetime.fromisoformat(str(retracted)) if retracted else None,
    )
