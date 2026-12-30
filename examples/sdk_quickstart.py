"""Run the v0.1 Core SDK flow with synthetic fixture data only.

Usage (from the repository root):

    uv run python examples/sdk_quickstart.py
"""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.domain.feedback import OverrideDirection, OverrideDraft, OverrideTarget
from sonicfacet.export import export_to_file, restore_from_file
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file_to_store
from sonicfacet.storage import SqliteStore

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_demo.json"


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="sonicfacet-example-") as temp_dir:
        workdir = Path(temp_dir)
        source_db = workdir / "source.db"
        target_db = workdir / "target.db"
        export_path = workdir / "private-export.json"

        with SqliteStore(source_db) as store:
            imported = import_file_to_store(
                FIXTURE,
                CanonicalJsonAdapter(),
                store,
                imported_at=datetime(2026, 7, 1, 12, 0, tzinfo=UTC),
            )
            report = imported.result.report
            print(
                f"import: accepted={report.accepted}, duplicates={report.duplicates}, "
                f"rejected={report.rejected}"
            )

            create_override(
                store,
                OverrideDraft(
                    target_type=OverrideTarget.ARTIST,
                    direction=OverrideDirection.EXCLUSION,
                    artist="Second Demo Artist",
                ),
                created_at=datetime(2026, 7, 1, 12, 5, tzinfo=UTC),
            )

            profile = build_profile(store.iter_events(), overrides=store.list_overrides())
            snapshot = store.save_profile_snapshot(
                profile,
                created_at=datetime(2026, 7, 1, 12, 10, tzinfo=UTC),
            )
            print(
                f"profile: snapshot={snapshot.snapshot_id}, "
                f"algorithm={profile.algorithm_version}, "
                f"events_included={profile.coverage.events_included}, "
                f"excluded_by_override={profile.coverage.excluded_by_override}"
            )

            insights = build_insights(profile)
            print(f"insights: {len(insights.insights)} ({insights.algorithm_version})")
            for insight in insights.insights:
                print(f"- {insight.kind.value}: {insight.title}")

            export_to_file(
                store,
                export_path,
                exported_at=datetime(2026, 7, 1, 12, 15, tzinfo=UTC),
            )

        with SqliteStore(target_db) as target:
            restored = restore_from_file(target, export_path)
            print(
                f"restore: events={restored.events_restored}, "
                f"overrides={restored.overrides_restored}, "
                f"profile_snapshots={restored.profile_snapshots_restored}"
            )


if __name__ == "__main__":
    main()
