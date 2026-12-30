"""SQLite implementation of the event store with transactional migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import (
    OverrideDirection,
    OverrideDraft,
    OverrideTarget,
    UserOverride,
)
from sonicfacet.domain.profile import ProfileSnapshot, TasteProfile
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

    def iter_events(self) -> Iterator[ListeningEvent]:
        """Yield persisted events in deterministic chronological order."""
        try:
            rows = self._connection.execute(
                """
                SELECT idempotency_key, source, adapter_version, source_event_id,
                       raw_timestamp, timestamp_utc, raw_artist, raw_track, raw_album,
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
                status = IdentityStatus(str(row["identity_status"]))
                yield ListeningEvent(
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
                    identity_status=status,
                    identity_reason=row["identity_reason"],
                )
            except (ValueError, TypeError) as exc:
                raise StorageError(f"invalid stored event row: {exc}") from exc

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
