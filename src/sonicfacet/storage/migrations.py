"""Forward-only SQL migrations tracked by PRAGMA user_version (ADR 0004).

Each entry maps a target schema version to ordered SQL statements executed in
one transaction. Never edit an applied migration; add a new version instead.
"""

from __future__ import annotations

MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (
        1,
        (
            """
            CREATE TABLE import_batch (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                adapter_version TEXT NOT NULL,
                source_file_hash TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                report_json TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE listening_event (
                idempotency_key TEXT PRIMARY KEY,
                import_batch_id INTEGER NOT NULL REFERENCES import_batch(id),
                source TEXT NOT NULL,
                adapter_version TEXT NOT NULL,
                source_event_id TEXT,
                raw_timestamp TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                raw_artist TEXT NOT NULL,
                raw_track TEXT NOT NULL,
                raw_album TEXT,
                normalized_artist TEXT NOT NULL,
                normalized_track TEXT NOT NULL,
                normalized_album TEXT,
                artist_mbid TEXT,
                album_mbid TEXT,
                track_mbid TEXT,
                identity_status TEXT NOT NULL,
                identity_reason TEXT
            )
            """,
            """
            CREATE INDEX idx_listening_event_timestamp
                ON listening_event(timestamp_utc)
            """,
            """
            CREATE INDEX idx_listening_event_artist
                ON listening_event(normalized_artist)
            """,
            """
            CREATE INDEX idx_listening_event_track
                ON listening_event(normalized_artist, normalized_track)
            """,
        ),
    ),
    (
        2,
        (
            """
            CREATE TABLE profile_snapshot (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                algorithm_version TEXT NOT NULL,
                created_at TEXT NOT NULL,
                profile_json TEXT NOT NULL
            )
            """,
            """
            CREATE INDEX idx_profile_snapshot_created
                ON profile_snapshot(created_at)
            """,
        ),
    ),
    (
        3,
        (
            """
            CREATE TABLE user_override (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_type TEXT NOT NULL,
                direction TEXT NOT NULL,
                artist TEXT NOT NULL,
                track TEXT,
                normalized_artist TEXT NOT NULL,
                normalized_track TEXT,
                scope_start_utc TEXT,
                scope_end_utc TEXT,
                created_at_utc TEXT NOT NULL,
                retracted_at_utc TEXT
            )
            """,
            """
            CREATE INDEX idx_user_override_active
                ON user_override(retracted_at_utc)
            """,
        ),
    ),
    (
        4,
        (
            """
            CREATE TABLE metadata_record (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                artist TEXT NOT NULL,
                track TEXT,
                normalized_artist TEXT NOT NULL,
                normalized_track TEXT,
                artist_mbid TEXT,
                track_mbid TEXT,
                genres_json TEXT NOT NULL,
                styles_json TEXT NOT NULL,
                release_year INTEGER,
                source TEXT NOT NULL,
                license TEXT NOT NULL,
                retrieved_at_utc TEXT NOT NULL,
                provenance_note TEXT,
                match_status TEXT NOT NULL,
                match_reason TEXT
            )
            """,
            """
            CREATE INDEX idx_metadata_record_artist
                ON metadata_record(normalized_artist, normalized_track)
            """,
        ),
    ),
    (
        5,
        (
            """
            CREATE TABLE context (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                normalized_name TEXT NOT NULL UNIQUE,
                description TEXT,
                created_at_utc TEXT NOT NULL,
                retracted_at_utc TEXT
            )
            """,
            """
            ALTER TABLE user_override ADD COLUMN context_id INTEGER
            """,
            """
            CREATE TABLE user_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_type TEXT NOT NULL,
                kind TEXT NOT NULL,
                artist TEXT NOT NULL,
                track TEXT,
                normalized_artist TEXT NOT NULL,
                normalized_track TEXT,
                tags_json TEXT NOT NULL,
                note TEXT,
                context_id INTEGER,
                created_at_utc TEXT NOT NULL,
                retracted_at_utc TEXT
            )
            """,
            """
            CREATE INDEX idx_user_feedback_context
                ON user_feedback(context_id)
            """,
            """
            CREATE TABLE discovery_exposure (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id TEXT NOT NULL,
                artist TEXT NOT NULL,
                track TEXT NOT NULL,
                mode TEXT NOT NULL,
                rank INTEGER NOT NULL,
                algorithm_version TEXT NOT NULL,
                catalog_source TEXT NOT NULL,
                catalog_license TEXT NOT NULL,
                profile_algorithm_version TEXT NOT NULL,
                shown_at_utc TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE prospective_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exposure_id INTEGER NOT NULL REFERENCES discovery_exposure(id),
                kind TEXT NOT NULL,
                note TEXT,
                context_id INTEGER,
                created_at_utc TEXT NOT NULL,
                retracted_at_utc TEXT
            )
            """,
            """
            CREATE INDEX idx_prospective_feedback_exposure
                ON prospective_feedback(exposure_id)
            """,
        ),
    ),
)
