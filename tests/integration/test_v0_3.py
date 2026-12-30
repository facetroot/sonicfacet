import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.cli import main
from sonicfacet.domain.discovery import DiscoveryMode
from sonicfacet.domain.feedback import (
    ContextDraft,
    FeedbackDraft,
    FeedbackKind,
    OverrideDirection,
    OverrideDraft,
    OverrideTarget,
)
from sonicfacet.domain.prospective import (
    DiscoveryExposureDraft,
    ProspectiveFeedbackDraft,
    ProspectiveFeedbackKind,
)
from sonicfacet.errors import StorageError
from sonicfacet.export import export_to_file, restore_from_file
from sonicfacet.feedback import (
    create_context,
    create_feedback,
    create_override,
)
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file_to_store
from sonicfacet.prospective import record_exposures, record_prospective_feedback
from sonicfacet.storage import SqliteStore

FIXTURES = Path(__file__).parent.parent / "fixtures"
T0 = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)


def _import_profile(store: SqliteStore) -> None:
    import_file_to_store(
        FIXTURES / "synthetic_profile.json",
        CanonicalJsonAdapter(),
        store,
        imported_at=T0,
    )


def test_contexts_and_feedback_are_explicit_declarations(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    with SqliteStore(db_path) as store:
        context = create_context(
            store,
            ContextDraft(name="Work", description="Focus sessions"),
            created_at=T0,
        )
        assert context.context_id == 1
        assert context.normalized_name == "work"
        with pytest.raises(StorageError):
            create_context(store, ContextDraft(name="work"), created_at=T0)

        feedback = create_feedback(
            store,
            FeedbackDraft(
                target_type=OverrideTarget.ARTIST,
                kind=FeedbackKind.NOTE_TAG,
                artist="Alpha",
                tags=("focus",),
                note="kept locally, never interpreted",
                context_id=context.context_id,
            ),
            created_at=T0,
        )
        assert feedback.feedback_id == 1
        assert feedback.context_id == context.context_id

        exclusion = create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Alpha",
                context_id=context.context_id,
            ),
            created_at=T0,
        )
        _import_profile(store)

        contexts = store.list_contexts()
        feedbacks = store.list_feedback()
        overrides = store.list_overrides()
        events = tuple(store.iter_events())

        default_profile = build_profile(
            events,
            overrides=overrides,
            feedback=feedbacks,
            contexts=contexts,
        )
        work_profile = build_profile(
            events,
            overrides=overrides,
            feedback=feedbacks,
            contexts=contexts,
            context_id=context.context_id,
        )

    assert default_profile.context_id is None
    assert default_profile.coverage.events_included == 5
    assert default_profile.overrides == ()
    assert default_profile.feedback == ()
    assert len(default_profile.contexts) == 1

    assert work_profile.context_id == context.context_id
    assert work_profile.coverage.events_included == 1
    assert work_profile.overrides == (exclusion,)
    assert work_profile.feedback == (feedback,)
    work_insights = build_insights(work_profile)
    assert any(insight.kind.value == "feedback_summary" for insight in work_insights.insights)
    assert all(
        insight.kind.value != "feedback_summary"
        for insight in build_insights(default_profile).insights
    )

    with SqliteStore(db_path) as store:
        retracted = store.retract_feedback(1, retracted_at=T0)
        assert retracted is not None and not retracted.is_active
        assert store.list_feedback() == ()
        assert len(store.list_feedback(include_retracted=True)) == 1


def test_export_restore_v3_preserves_contexts_feedback_and_prospective_state(
    tmp_path: Path,
) -> None:
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"
    export_path = tmp_path / "export-v3.json"
    with SqliteStore(source_db) as store:
        _import_profile(store)
        context = create_context(store, ContextDraft(name="Work"), created_at=T0)
        feedback = create_feedback(
            store,
            FeedbackDraft(
                target_type=OverrideTarget.TRACK,
                kind=FeedbackKind.REVISIT,
                artist="Alpha",
                track="Recent Song",
                tags=("later",),
                context_id=context.context_id,
            ),
            created_at=T0,
        )
        create_override(
            store,
            OverrideDraft(
                target_type=OverrideTarget.ARTIST,
                direction=OverrideDirection.EXCLUSION,
                artist="Alpha",
                context_id=context.context_id,
            ),
            created_at=T0,
        )
        exposure = record_exposures(
            store,
            [
                DiscoveryExposureDraft(
                    candidate_id="c-001",
                    artist="Alpha",
                    track="Recent Song",
                    mode=DiscoveryMode.DISCOVER,
                    rank=1,
                    algorithm_version="discovery-baseline-v1",
                    catalog_source="synthetic",
                    catalog_license="CC0-1.0",
                    profile_algorithm_version="profile-baseline-v4",
                    shown_at_utc=T0,
                )
            ],
        )[0]
        prospective = record_prospective_feedback(
            store,
            ProspectiveFeedbackDraft(
                exposure_id=exposure.exposure_id,
                kind=ProspectiveFeedbackKind.RELEVANT,
                note="explicit local response",
                context_id=context.context_id,
            ),
            created_at=T0,
        )
        profile = build_profile(
            store.iter_events(),
            overrides=store.list_overrides(),
            feedback=store.list_feedback(),
            contexts=store.list_contexts(),
            context_id=context.context_id,
            metadata_records=store.list_metadata_records(),
        )
        store.save_profile_snapshot(profile, created_at=T0)

        export_to_file(store, export_path, exported_at=T0)
        assert feedback.feedback_id == 1
        assert prospective.feedback_id == 1

    with SqliteStore(target_db) as target:
        report = restore_from_file(target, export_path)
        assert report.contexts_restored == 1
        assert report.feedback_restored == 1
        assert report.discovery_exposures_restored == 1
        assert report.prospective_feedback_restored == 1
        assert report.overrides_restored == 1
        assert report.profile_snapshots_restored == 1

        second = restore_from_file(target, export_path)
        assert second.contexts_restored == 0
        assert second.contexts_skipped == 1
        assert second.feedback_restored == 0
        assert second.feedback_skipped == 1
        assert second.discovery_exposures_restored == 0
        assert second.discovery_exposures_skipped == 1
        assert second.prospective_feedback_restored == 0
        assert second.prospective_feedback_skipped == 1

    with SqliteStore(source_db) as source, SqliteStore(target_db) as target:
        assert target.list_contexts(include_retracted=True) == source.list_contexts(
            include_retracted=True
        )
        assert target.list_feedback(include_retracted=True) == source.list_feedback(
            include_retracted=True
        )
        assert target.list_overrides(include_retracted=True) == source.list_overrides(
            include_retracted=True
        )
        assert target.list_discovery_exposures() == source.list_discovery_exposures()
        assert target.list_prospective_feedback(
            include_retracted=True
        ) == source.list_prospective_feedback(include_retracted=True)
        assert target.list_profile_snapshots() == source.list_profile_snapshots()
        restored_profile = build_profile(
            target.iter_events(),
            overrides=target.list_overrides(),
            feedback=target.list_feedback(),
            contexts=target.list_contexts(),
            context_id=target.list_contexts()[0].context_id,
            metadata_records=target.list_metadata_records(),
        )
        original_profile = build_profile(
            source.iter_events(),
            overrides=source.list_overrides(),
            feedback=source.list_feedback(),
            contexts=source.list_contexts(),
            context_id=source.list_contexts()[0].context_id,
            metadata_records=source.list_metadata_records(),
        )
        assert restored_profile == original_profile


def test_v0_3_cli_timeline_context_feedback_prospective_and_regress(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "store.db"
    assert (
        main(
            [
                "import",
                str(FIXTURES / "synthetic_profile.json"),
                "--source",
                "canonical_json",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["context", "add", "--name", "Work", "--db", str(db_path), "--json"]) == 0
    context_payload = json.loads(capsys.readouterr().out)
    assert context_payload["normalized_name"] == "work"

    assert (
        main(
            [
                "feedback",
                "add",
                "--target",
                "artist",
                "--kind",
                "note_tag",
                "--artist",
                "Alpha",
                "--tag",
                "focus",
                "--note",
                "private note",
                "--context",
                "Work",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    feedback_payload = json.loads(capsys.readouterr().out)
    assert feedback_payload["context_id"] == 1

    assert (
        main(
            [
                "override",
                "add",
                "--target",
                "artist",
                "--direction",
                "exclusion",
                "--artist",
                "Alpha",
                "--context",
                "Work",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["profile", "--db", str(db_path), "--json"]) == 0
    default_profile = json.loads(capsys.readouterr().out)["profile"]
    assert default_profile["coverage"]["events_included"] == 5
    assert default_profile["feedback"] == []

    assert main(["profile", "--context", "Work", "--db", str(db_path), "--json"]) == 0
    work_profile = json.loads(capsys.readouterr().out)["profile"]
    assert work_profile["coverage"]["events_included"] == 1
    assert len(work_profile["feedback"]) == 1
    assert work_profile["context_id"] == 1

    assert main(["timeline", "--periods", "4", "--days", "90", "--db", str(db_path), "--json"]) == 0
    timeline = json.loads(capsys.readouterr().out)
    assert len(timeline["periods"]) == 4
    assert timeline["lifecycle"]

    catalog = str(FIXTURES / "synthetic_catalog.json")
    assert (
        main(
            [
                "discover",
                catalog,
                "--limit",
                "2",
                "--record-exposure",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    discovery = json.loads(capsys.readouterr().out)
    assert len(discovery["exposure_ids"]) == 2
    exposure_id = discovery["exposure_ids"][0]

    assert (
        main(
            [
                "prospective",
                "feedback",
                "add",
                "--exposure-id",
                str(exposure_id),
                "--kind",
                "relevant",
                "--context",
                "Work",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    prospective_payload = json.loads(capsys.readouterr().out)
    assert prospective_payload["kind"] == "relevant"

    assert main(["prospective", "report", "--db", str(db_path), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["exposures_total"] == 2
    assert report["responded_exposures"] == 1
    assert report["kind_counts"] == {"relevant": 1}

    assert main(["regress", "--before", str(db_path), "--after", str(db_path), "--json"]) == 0
    regression = json.loads(capsys.readouterr().out)
    assert regression["changed"] is False
    assert regression["overrides_preserved"] is True

    assert main(["export", str(tmp_path / "v3.json"), "--db", str(db_path), "--json"]) == 0
    export_summary = json.loads(capsys.readouterr().out)
    assert export_summary["schema_version"] == "3"
    assert export_summary["contexts"] == 1
    assert export_summary["user_feedback"] == 1
    assert export_summary["discovery_exposures"] == 2
    assert export_summary["prospective_feedback"] == 1
