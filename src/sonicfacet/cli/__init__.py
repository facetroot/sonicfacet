"""Command-line adapter over the SonicFacet Core SDK."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from sonicfacet import __version__
from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.config import default_database_path
from sonicfacet.domain.insights import InsightReport
from sonicfacet.domain.profile import ProfileSnapshot
from sonicfacet.errors import (
    MigrationError,
    SourceFormatError,
    StorageError,
    ValidationError,
)
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    ImportReport,
    LastfmCsvAdapter,
    import_file_to_store,
)
from sonicfacet.ingestion.base import SourceAdapter
from sonicfacet.storage import SqliteStore

SOURCE_ADAPTERS: dict[str, Callable[[], SourceAdapter]] = {
    "canonical_json": CanonicalJsonAdapter,
    "generic_csv": GenericCsvAdapter,
    "lastfm_csv": LastfmCsvAdapter,
}
MAX_DISPLAYED_ISSUES = 20
MAX_DISPLAYED_SIGNALS = 10


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI parser."""
    parser = argparse.ArgumentParser(
        prog="sonicfacet",
        description="Local-first engine for understanding musical taste.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")

    import_parser = subparsers.add_parser(
        "import",
        help="import listening events from a file into the local store",
    )
    import_parser.add_argument("file", type=Path)
    import_parser.add_argument(
        "--source",
        required=True,
        choices=sorted(SOURCE_ADAPTERS),
    )
    import_parser.add_argument("--db", type=Path, default=None)
    import_parser.add_argument("--json", action="store_true", dest="json_output")

    profile_parser = subparsers.add_parser(
        "profile",
        help="derive and persist the current baseline taste profile",
    )
    profile_parser.add_argument("--db", type=Path, default=None)
    profile_parser.add_argument("--json", action="store_true", dest="json_output")

    insights_parser = subparsers.add_parser(
        "insights",
        help="derive deterministic evidence-based insights from stored events",
    )
    insights_parser.add_argument("--db", type=Path, default=None)
    insights_parser.add_argument("--json", action="store_true", dest="json_output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code (ADR 0004)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "import":
        return _run_import(args)
    if args.command == "profile":
        return _run_profile(args)
    if args.command == "insights":
        return _run_insights(args)
    return 0


def _run_import(args: argparse.Namespace) -> int:
    adapter_factory: Callable[[], SourceAdapter] = SOURCE_ADAPTERS[args.source]
    adapter = adapter_factory()
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            persisted = import_file_to_store(args.file, adapter, store)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except SourceFormatError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    report = persisted.result.report
    if args.json_output:
        payload = {"batch_id": persisted.batch_id, "report": report.model_dump(mode="json")}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_report(persisted.batch_id, report)
    return 0


def _run_profile(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            profile = build_profile(store.iter_events())
            snapshot = store.save_profile_snapshot(profile)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        print(json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_profile(snapshot)
    return 0


def _run_insights(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            profile = build_profile(store.iter_events())
        report = build_insights(profile)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_insights(report)
    return 0


def _print_insights(report: InsightReport) -> None:
    print(f"insights: {len(report.insights)} ({report.algorithm_version})")
    print(f"events: {report.coverage.events_included}")
    if report.anchor_utc is not None:
        print(f"anchor: {report.anchor_utc.isoformat()}")
    for insight in report.insights:
        print(f"- [{insight.kind.value}] {insight.title}")
        print(f"  {insight.description}")
        print(f"  evidence: {', '.join(insight.evidence_refs)}")
        if insight.caveats:
            caveats = ", ".join(caveat.value for caveat in insight.caveats)
            print(f"  caveats: {caveats}")


def _print_profile(snapshot: ProfileSnapshot) -> None:
    profile = snapshot.profile
    print(f"snapshot: {snapshot.snapshot_id} ({profile.algorithm_version})")
    print(f"events: {profile.coverage.events_included}")
    if profile.anchor_utc is not None:
        print(f"anchor: {profile.anchor_utc.isoformat()}")
    counts = ", ".join(
        f"{status}={count}" for status, count in profile.coverage.identity_status_counts.items()
    )
    print(f"identity: {counts}")
    coverage = ", ".join(
        f"{name}={count}" for name, count in profile.coverage.mbid_coverage.items()
    )
    print(f"mbid coverage: {coverage}")
    for window in profile.windows:
        print(
            f"window {window.name}: events={window.event_count}, "
            f"artists={window.total_unique_artists}, tracks={window.total_unique_tracks}"
        )
        for signal in window.artist_signals[:MAX_DISPLAYED_SIGNALS]:
            evidence = signal.evidence
            print(
                f"  artist: {signal.artist} plays={evidence.plays} "
                f"days={evidence.distinct_days} last={evidence.last_played_utc.isoformat()}"
            )
        for signal in window.track_signals[:MAX_DISPLAYED_SIGNALS]:
            evidence = signal.evidence
            print(
                f"  track: {signal.artist} - {signal.track} plays={evidence.plays} "
                f"days={evidence.distinct_days} last={evidence.last_played_utc.isoformat()}"
            )
        remaining = max(len(window.artist_signals) - MAX_DISPLAYED_SIGNALS, 0) + max(
            len(window.track_signals) - MAX_DISPLAYED_SIGNALS, 0
        )
        if remaining > 0:
            print(f"  ... and {remaining} more signals")
    print(f"limitations: {', '.join(profile.coverage.limitations)}")


def _print_report(batch_id: int, report: ImportReport) -> None:
    print(f"batch: {batch_id}")
    print(f"source: {report.source} (adapter {report.adapter_version})")
    print(f"rows: {report.total_rows}")
    print(f"accepted: {report.accepted}")
    print(f"rejected: {report.rejected}")
    print(f"duplicates: {report.duplicates}")
    counts = ", ".join(
        f"{status}={count}" for status, count in report.identity_status_counts.items()
    )
    print(f"identity: {counts}")
    coverage = ", ".join(
        f"{name}={count}/{report.accepted}" for name, count in report.mbid_coverage.items()
    )
    print(f"mbid coverage: {coverage}")
    if not report.issues:
        return
    print("issues:")
    for issue in report.issues[:MAX_DISPLAYED_ISSUES]:
        print(f"  row {issue.row_number}: {issue.kind} [{issue.code}] {issue.message}")
    remaining = len(report.issues) - MAX_DISPLAYED_ISSUES
    if remaining > 0:
        print(f"  ... and {remaining} more issues")
