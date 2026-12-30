from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonicfacet.analytics import build_profile
from sonicfacet.domain.feedback import OverrideDirection, OverrideDraft, OverrideTarget
from sonicfacet.errors import SourceFormatError
from sonicfacet.export import build_export, export_to_file, restore_from_file
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    import_file_to_store,
)
from sonicfacet.metadata import load_manual_metadata_file
from sonicfacet.storage import SqliteStore

FIXTURES = Path(__file__).parent.parent / "fixtures"
EXPORTED_AT = datetime(2026, 7, 10, 12, 0, tzinfo=UTC)
CREATED_AT = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)


def _prepare_source(db_path: Path) -> None:
    with SqliteStore(db_path) as store:
        import_file_to_store(
            FIXTURES / "synthetic_profile.json",
            CanonicalJsonAdapter(),
            store,
            imported_at=datetime(2026, 6, 30, 13, 0, tzinfo=UTC),
        )
        import_file_to_store(
            FIXTURES / "synthetic_generic.csv",
            GenericCsvAdapter(),
            store,
            imported_at=datetime(2026, 6, 30, 14, 0, tzinfo=UTC),
        )
        create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Beta",
            ),
            created_at=datetime(2026, 7, 1, 10, 0, tzinfo=UTC),
        )
        affinity = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.TRACK,
                direction=OverrideDirection.AFFINITY,
                artist="Gamma",
                track="Favorite Song",
                scope_start_utc=datetime(2026, 1, 1, tzinfo=UTC),
            ),
            created_at=datetime(2026, 7, 1, 11, 0, tzinfo=UTC),
        )
        store.retract_override(affinity.override_id, retracted_at=datetime(2026, 7, 2, tzinfo=UTC))
        metadata = load_manual_metadata_file(FIXTURES / "synthetic_metadata.json")
        store.insert_metadata_records(metadata.records)
        profile = build_profile(
            store.iter_events(),
            overrides=store.list_overrides(),
            metadata_records=store.list_metadata_records(),
        )
        store.save_profile_snapshot(profile, created_at=CREATED_AT)


def test_export_bundle_contents(tmp_path: Path) -> None:
    db_path = tmp_path / "source.db"
    _prepare_source(db_path)
    with SqliteStore(db_path) as store:
        bundle = build_export(store, exported_at=EXPORTED_AT, application_version="0.1.0.dev0")

    assert bundle.schema_version == "3"
    assert bundle.exported_at_utc == EXPORTED_AT
    assert bundle.application_version == "0.1.0.dev0"
    assert len(bundle.import_batches) == 2
    assert len(bundle.events) == 7
    assert len(bundle.overrides) == 2
    assert len(bundle.profile_snapshots) == 1
    assert len(bundle.metadata_records) == 6
    assert sum(1 for override in bundle.overrides if override.retracted_at_utc is not None) == 1
    assert bundle.events[0].import_batch_id in {
        batch.source_batch_id for batch in bundle.import_batches
    }


def test_export_file_roundtrip_and_idempotent_restore(tmp_path: Path) -> None:
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"
    export_path = tmp_path / "private" / "export.json"
    _prepare_source(source_db)

    with SqliteStore(source_db) as source, SqliteStore(target_db) as target:
        export_to_file(source, export_path, exported_at=EXPORTED_AT)
        assert export_path.exists()
        assert export_path.stat().st_mode & 0o077 == 0

        report = restore_from_file(target, export_path)
        assert report.model_dump() == {
            "import_batches_restored": 2,
            "import_batches_skipped": 0,
            "events_restored": 7,
            "events_skipped": 0,
            "overrides_restored": 2,
            "overrides_skipped": 0,
            "profile_snapshots_restored": 1,
            "profile_snapshots_skipped": 0,
            "metadata_records_restored": 6,
            "metadata_records_skipped": 0,
            "contexts_restored": 0,
            "contexts_skipped": 0,
            "feedback_restored": 0,
            "feedback_skipped": 0,
            "discovery_exposures_restored": 0,
            "discovery_exposures_skipped": 0,
            "prospective_feedback_restored": 0,
            "prospective_feedback_skipped": 0,
        }
        assert list(target.iter_events()) == list(source.iter_events())
        assert target.list_import_batches() == source.list_import_batches()
        assert target.list_overrides(include_retracted=True) == source.list_overrides(
            include_retracted=True
        )
        assert target.list_profile_snapshots() == source.list_profile_snapshots()
        assert target.list_metadata_records() == source.list_metadata_records()
        assert build_profile(
            target.iter_events(),
            overrides=target.list_overrides(),
            metadata_records=target.list_metadata_records(),
        ) == build_profile(
            source.iter_events(),
            overrides=source.list_overrides(),
            metadata_records=source.list_metadata_records(),
        )

        second = restore_from_file(target, export_path)
        assert second.model_dump() == {
            "import_batches_restored": 0,
            "import_batches_skipped": 2,
            "events_restored": 0,
            "events_skipped": 7,
            "overrides_restored": 0,
            "overrides_skipped": 2,
            "profile_snapshots_restored": 0,
            "profile_snapshots_skipped": 1,
            "metadata_records_restored": 0,
            "metadata_records_skipped": 6,
            "contexts_restored": 0,
            "contexts_skipped": 0,
            "feedback_restored": 0,
            "feedback_skipped": 0,
            "discovery_exposures_restored": 0,
            "discovery_exposures_skipped": 0,
            "prospective_feedback_restored": 0,
            "prospective_feedback_skipped": 0,
        }
        assert target.count_events() == 7
        assert target.count_profile_snapshots() == 1
        assert target.count_metadata_records() == 6


def test_restore_into_non_empty_store_remaps_ids(tmp_path: Path) -> None:
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"
    export_path = tmp_path / "export.json"
    _prepare_source(source_db)

    with SqliteStore(target_db) as target:
        local_source = tmp_path / "local.json"
        local_source.write_text(
            '{"schema_version": 1, "events": ['
            '{"timestamp": "2026-08-01T10:00:00Z", "artist": "Local", "track": "Local Song"}'
            "]}",
            encoding="utf-8",
        )
        import_file_to_store(local_source, CanonicalJsonAdapter(), target)
        create_override(
            target,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.AFFINITY,
                artist="Local Artist",
            ),
            created_at=datetime(2026, 8, 1, 11, 0, tzinfo=UTC),
        )

    with SqliteStore(source_db) as source, SqliteStore(target_db) as target:
        export_to_file(source, export_path, exported_at=EXPORTED_AT)
        report = restore_from_file(target, export_path)

        assert report.events_restored == 7
        assert report.events_skipped == 0
        assert report.overrides_restored == 2
        assert report.overrides_skipped == 0
        assert target.count_events() == 8
        assert len(target.list_overrides()) == 2  # 1 local affinity + 1 restored exclusion

        restored_exclusion = next(
            override for override in target.list_overrides() if override.artist == "Beta"
        )
        restored_snapshots = target.list_profile_snapshots()
        assert len(restored_snapshots) == 1
        snapshot_overrides = restored_snapshots[0].profile.overrides
        assert len(snapshot_overrides) == 1
        assert snapshot_overrides[0].override_id == restored_exclusion.override_id

        assert report.metadata_records_restored == 6
        assert report.metadata_records_skipped == 0
        second = restore_from_file(target, export_path)
        assert second.events_restored == 0
        assert second.events_skipped == 7
        assert second.overrides_restored == 0
        assert second.overrides_skipped == 2
        assert second.profile_snapshots_restored == 0
        assert second.profile_snapshots_skipped == 1
        assert second.metadata_records_restored == 0
        assert second.metadata_records_skipped == 6


def test_restore_rejects_invalid_export_files(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    with SqliteStore(db_path) as store:
        with pytest.raises(SourceFormatError):
            restore_from_file(store, tmp_path / "missing.json")

        invalid_json = tmp_path / "bad.json"
        invalid_json.write_text("{not json", encoding="utf-8")
        with pytest.raises(SourceFormatError):
            restore_from_file(store, invalid_json)

        bad_schema = tmp_path / "schema.json"
        bad_schema.write_text('{"schema_version": "99"}', encoding="utf-8")
        with pytest.raises(SourceFormatError):
            restore_from_file(store, bad_schema)

        malformed = tmp_path / "malformed.json"
        malformed.write_text('{"schema_version": "1"}', encoding="utf-8")
        with pytest.raises(SourceFormatError):
            restore_from_file(store, malformed)

        assert store.count_events() == 0
        assert store.count_import_batches() == 0


def test_restore_accepts_legacy_schema_v1_export(tmp_path: Path) -> None:
    export_path = tmp_path / "legacy.json"
    export_path.write_text(
        '{"schema_version": "1", "exported_at_utc": "2026-07-10T12:00:00Z", '
        '"application_version": "0.1.0rc1", "import_batches": [], "events": [], '
        '"overrides": [], "profile_snapshots": []}',
        encoding="utf-8",
    )
    with SqliteStore(tmp_path / "store.db") as store:
        report = restore_from_file(store, export_path)
        assert report.model_dump() == {
            "import_batches_restored": 0,
            "import_batches_skipped": 0,
            "events_restored": 0,
            "events_skipped": 0,
            "overrides_restored": 0,
            "overrides_skipped": 0,
            "profile_snapshots_restored": 0,
            "profile_snapshots_skipped": 0,
            "metadata_records_restored": 0,
            "metadata_records_skipped": 0,
            "contexts_restored": 0,
            "contexts_skipped": 0,
            "feedback_restored": 0,
            "feedback_skipped": 0,
            "discovery_exposures_restored": 0,
            "discovery_exposures_skipped": 0,
            "prospective_feedback_restored": 0,
            "prospective_feedback_skipped": 0,
        }
