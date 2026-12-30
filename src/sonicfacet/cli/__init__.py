"""Command-line adapter over the SonicFacet Core SDK."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError as PydanticValidationError

from sonicfacet import __version__
from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.config import default_database_path
from sonicfacet.discovery import discover, find_similar, load_catalog_file
from sonicfacet.domain.discovery import DiscoveryResult
from sonicfacet.domain.feedback import OverrideDraft, UserOverride
from sonicfacet.domain.insights import InsightReport
from sonicfacet.domain.profile import ProfileSnapshot
from sonicfacet.errors import (
    MigrationError,
    SourceFormatError,
    StorageError,
    ValidationError,
)
from sonicfacet.evaluation import (
    EvaluationReport,
    evaluate_discovery,
    load_evaluation_labels_file,
)
from sonicfacet.export import RestoreReport, export_to_file, restore_from_file
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    ImportReport,
    LastfmCsvAdapter,
    import_file_to_store,
)
from sonicfacet.ingestion.base import SourceAdapter
from sonicfacet.metadata import load_manual_metadata_file, resolve_seed_genres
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

    override_parser = subparsers.add_parser(
        "override",
        help="manage explicit user overrides (affinity or exclusion)",
    )
    override_sub = override_parser.add_subparsers(dest="override_command")

    add_parser = override_sub.add_parser("add", help="record an explicit override")
    add_parser.add_argument("--target", choices=["artist", "track"], required=True)
    add_parser.add_argument("--direction", choices=["affinity", "exclusion"], required=True)
    add_parser.add_argument("--artist", required=True)
    add_parser.add_argument("--track", default=None)
    add_parser.add_argument("--start", default=None)
    add_parser.add_argument("--end", default=None)
    add_parser.add_argument("--db", type=Path, default=None)
    add_parser.add_argument("--json", action="store_true", dest="json_output")

    list_parser = override_sub.add_parser("list", help="list stored overrides")
    list_parser.add_argument("--db", type=Path, default=None)
    list_parser.add_argument("--all", action="store_true", dest="include_retracted")
    list_parser.add_argument("--json", action="store_true", dest="json_output")

    remove_parser = override_sub.add_parser("remove", help="retract an override by id")
    remove_parser.add_argument("override_id", type=int)
    remove_parser.add_argument("--db", type=Path, default=None)
    remove_parser.add_argument("--json", action="store_true", dest="json_output")

    export_parser = subparsers.add_parser(
        "export",
        help="write a complete private JSON export of the local store",
    )
    export_parser.add_argument("path", type=Path)
    export_parser.add_argument("--db", type=Path, default=None)
    export_parser.add_argument("--json", action="store_true", dest="json_output")

    restore_parser = subparsers.add_parser(
        "restore",
        help="restore a private export JSON file idempotently",
    )
    restore_parser.add_argument("path", type=Path)
    restore_parser.add_argument("--db", type=Path, default=None)
    restore_parser.add_argument("--json", action="store_true", dest="json_output")

    enrich_parser = subparsers.add_parser(
        "enrich",
        help="import explicit local metadata enrichment records",
    )
    enrich_parser.add_argument("file", type=Path)
    enrich_parser.add_argument("--source", required=True, choices=["manual_json"])
    enrich_parser.add_argument("--db", type=Path, default=None)
    enrich_parser.add_argument("--json", action="store_true", dest="json_output")

    discover_parser = subparsers.add_parser(
        "discover",
        help="rank permitted catalog candidates using transparent evidence",
    )
    discover_parser.add_argument("catalog", type=Path)
    discover_parser.add_argument("--limit", type=int, default=20)
    discover_parser.add_argument("--db", type=Path, default=None)
    discover_parser.add_argument("--json", action="store_true", dest="json_output")

    similar_parser = subparsers.add_parser(
        "similar",
        help="find catalog candidates similar to an explicit seed track",
    )
    similar_parser.add_argument("catalog", type=Path)
    similar_parser.add_argument("--artist", required=True)
    similar_parser.add_argument("--track", required=True)
    similar_parser.add_argument("--limit", type=int, default=20)
    similar_parser.add_argument("--db", type=Path, default=None)
    similar_parser.add_argument("--json", action="store_true", dest="json_output")

    evaluate_parser = subparsers.add_parser(
        "evaluate",
        help="compare discovery ranking with a popularity baseline using labels",
    )
    evaluate_parser.add_argument("catalog", type=Path)
    evaluate_parser.add_argument("--labels", type=Path, required=True)
    evaluate_parser.add_argument("--k", type=int, default=10)
    evaluate_parser.add_argument("--db", type=Path, default=None)
    evaluate_parser.add_argument("--json", action="store_true", dest="json_output")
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
    if args.command == "override":
        if args.override_command == "add":
            return _run_override_add(args)
        if args.override_command == "list":
            return _run_override_list(args)
        if args.override_command == "remove":
            return _run_override_remove(args)
        parser.print_help()
        return 0
    if args.command == "export":
        return _run_export(args)
    if args.command == "restore":
        return _run_restore(args)
    if args.command == "enrich":
        return _run_enrich(args)
    if args.command == "discover":
        return _run_discover(args)
    if args.command == "similar":
        return _run_similar(args)
    if args.command == "evaluate":
        return _run_evaluate(args)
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
            profile = build_profile(
                store.iter_events(),
                overrides=store.list_overrides(),
                metadata_records=store.list_metadata_records(),
            )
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
            profile = build_profile(
                store.iter_events(),
                overrides=store.list_overrides(),
                metadata_records=store.list_metadata_records(),
            )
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


def _run_override_add(args: argparse.Namespace) -> int:
    try:
        draft = OverrideDraft(
            target_type=args.target,
            direction=args.direction,
            artist=args.artist,
            track=args.track,
            scope_start_utc=args.start,
            scope_end_utc=args.end,
        )
    except PydanticValidationError as exc:
        print(f"error: invalid override input: {_summarize_validation_error(exc)}", file=sys.stderr)
        return 2

    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            override = create_override(store, draft)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        print(json.dumps(override.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"override {override.override_id}: {_format_override(override)}")
    return 0


def _run_override_list(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            overrides = store.list_overrides(include_retracted=args.include_retracted)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        payload = [override.model_dump(mode="json") for override in overrides]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"overrides: {len(overrides)}")
        for override in overrides:
            print(f"- {override.override_id}: {_format_override(override)}")
    return 0


def _run_override_remove(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            override = store.retract_override(args.override_id)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if override is None:
        print(f"error: override {args.override_id} not found", file=sys.stderr)
        return 2

    if args.json_output:
        print(json.dumps(override.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"retracted override {override.override_id}")
    return 0


def _format_override(override: UserOverride) -> str:
    target = override.artist
    if override.track is not None:
        target = f"{override.artist} - {override.track}"
    scope = "all_time"
    if override.scope_start_utc is not None or override.scope_end_utc is not None:
        start = override.scope_start_utc.isoformat() if override.scope_start_utc else "open"
        end = override.scope_end_utc.isoformat() if override.scope_end_utc else "open"
        scope = f"{start}..{end}"
    return (
        f"{override.direction.value} {override.target_type.value} '{target}' "
        f"scope={scope} active={str(override.is_active).lower()}"
    )


def _summarize_validation_error(exc: PydanticValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "override"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)


def _run_export(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            bundle = export_to_file(store, args.path)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    summary = {
        "path": str(args.path),
        "schema_version": bundle.schema_version,
        "exported_at_utc": bundle.exported_at_utc.isoformat(),
        "import_batches": len(bundle.import_batches),
        "events": len(bundle.events),
        "overrides": len(bundle.overrides),
        "profile_snapshots": len(bundle.profile_snapshots),
        "metadata_records": len(bundle.metadata_records),
    }
    if args.json_output:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"exported: {summary['path']}")
        print(f"schema: {summary['schema_version']}")
        print(f"import_batches: {summary['import_batches']}")
        print(f"events: {summary['events']}")
        print(f"overrides: {summary['overrides']}")
        print(f"profile_snapshots: {summary['profile_snapshots']}")
        print(f"metadata_records: {summary['metadata_records']}")
    return 0


def _run_restore(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            report = restore_from_file(store, args.path)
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

    if args.json_output:
        print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_restore_report(report)
    return 0


def _print_restore_report(report: RestoreReport) -> None:
    print(
        "import_batches: "
        f"restored={report.import_batches_restored}, "
        f"skipped={report.import_batches_skipped}"
    )
    print(f"events: restored={report.events_restored}, skipped={report.events_skipped}")
    print(f"overrides: restored={report.overrides_restored}, skipped={report.overrides_skipped}")
    print(
        "profile_snapshots: "
        f"restored={report.profile_snapshots_restored}, "
        f"skipped={report.profile_snapshots_skipped}"
    )
    print(
        "metadata_records: "
        f"restored={report.metadata_records_restored}, "
        f"skipped={report.metadata_records_skipped}"
    )


def _run_enrich(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        loaded = load_manual_metadata_file(args.file)
        with SqliteStore(db_path) as store:
            inserted = store.insert_metadata_records(loaded.records)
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

    report = loaded.report
    duplicates = report.duplicates + (len(loaded.records) - len(inserted))
    summary = {
        "source": report.source,
        "total_records": report.total_records,
        "accepted": len(inserted),
        "rejected": report.rejected,
        "duplicates": duplicates,
        "issues": [issue.model_dump(mode="json") for issue in report.issues],
    }
    if args.json_output:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"source: {summary['source']}")
        print(f"records: {summary['total_records']}")
        print(f"accepted: {summary['accepted']}")
        print(f"rejected: {summary['rejected']}")
        print(f"duplicates: {summary['duplicates']}")
        if report.issues:
            print("issues:")
            for issue in report.issues[:MAX_DISPLAYED_ISSUES]:
                print(f"  row {issue.row_number}: [{issue.code}] {issue.message}")
    return 0


def _run_discover(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        catalog = load_catalog_file(args.catalog)
        with SqliteStore(db_path) as store:
            profile = build_profile(
                store.iter_events(),
                overrides=store.list_overrides(),
                metadata_records=store.list_metadata_records(),
            )
        result = discover(
            profile,
            catalog,
            metadata_signals=profile.metadata_signals,
            limit=args.limit,
        )
    except (ValidationError, ValueError) as exc:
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
    _print_discovery_result(result, args.json_output)
    return 0


def _run_similar(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        catalog = load_catalog_file(args.catalog)
        with SqliteStore(db_path) as store:
            metadata_records = store.list_metadata_records()
            profile = build_profile(
                store.iter_events(),
                overrides=store.list_overrides(),
                metadata_records=metadata_records,
            )
            seed_genres = resolve_seed_genres(
                metadata_records,
                artist=args.artist,
                track=args.track,
            )
        result = find_similar(
            profile,
            catalog,
            seed_artist=args.artist,
            seed_track=args.track,
            seed_genres=seed_genres,
            metadata_signals=profile.metadata_signals,
            limit=args.limit,
        )
    except (ValidationError, ValueError) as exc:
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
    _print_discovery_result(result, args.json_output)
    return 0


def _run_evaluate(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        catalog = load_catalog_file(args.catalog)
        labels = load_evaluation_labels_file(args.labels)
        with SqliteStore(db_path) as store:
            profile = build_profile(
                store.iter_events(),
                overrides=store.list_overrides(),
                metadata_records=store.list_metadata_records(),
            )
        report = evaluate_discovery(
            profile,
            catalog,
            labels,
            metadata_signals=profile.metadata_signals,
            k=args.k,
        )
    except (ValidationError, ValueError) as exc:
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
    if args.json_output:
        print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_evaluation(report)
    return 0


def _print_discovery_result(result: DiscoveryResult, json_output: bool) -> None:
    if json_output:
        print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return
    print(f"mode: {result.mode.value} ({result.algorithm_version})")
    print(f"catalog: {result.catalog_source} (license: {result.catalog_license})")
    print(f"candidates: {result.catalog_size}, excluded: {result.excluded_candidates}")
    if result.caveats:
        print(f"caveats: {', '.join(caveat.value for caveat in result.caveats)}")
    print(f"recommendations: {len(result.recommendations)}")
    for recommendation in result.recommendations:
        candidate = recommendation.candidate
        print(
            f"{recommendation.rank}. {candidate.artist} - {candidate.track} "
            f"[{candidate.candidate_id}]"
        )
        print(f"   {recommendation.explanation}")
        print(f"   score: {recommendation.evidence.ranking_score}")
        if recommendation.evidence_refs:
            print(f"   evidence: {', '.join(recommendation.evidence_refs)}")


def _print_evaluation(report: EvaluationReport) -> None:
    print(f"evaluation: {report.algorithm_version} (k={report.k})")
    print(
        f"catalog_size: {report.catalog_size}, relevant: {report.relevant_count}, "
        f"proposed: {report.proposed_algorithm_version}, "
        f"baseline: {report.baseline_algorithm_version}"
    )
    for label, metrics in (
        ("proposed", report.proposed),
        ("popularity_baseline", report.popularity_baseline),
    ):
        print(
            f"{label}: precision@{report.k}={metrics.precision_at_k:.3f}, "
            f"recall@{report.k}={metrics.recall_at_k:.3f}, "
            f"ndcg@{report.k}={metrics.ndcg_at_k:.3f}, "
            f"artists={metrics.distinct_artists_at_k}, "
            f"genres={metrics.distinct_genres_at_k}, "
            f"novel_share={metrics.novel_share_at_k:.3f}"
        )
    if report.limitations:
        print(f"limitations: {', '.join(report.limitations)}")


def _print_profile(snapshot: ProfileSnapshot) -> None:
    profile = snapshot.profile
    print(f"snapshot: {snapshot.snapshot_id} ({profile.algorithm_version})")
    print(f"events: {profile.coverage.events_included}")
    print(f"excluded by override: {profile.coverage.excluded_by_override}")
    print(f"overrides: {len(profile.overrides)}")
    for override in profile.overrides:
        print(f"  override {override.override_id}: {_format_override(override)}")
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
    metadata = profile.metadata_coverage
    print(
        "metadata: "
        f"records={metadata.records_total}, with={metadata.events_with_metadata}, "
        f"without={metadata.events_without_metadata}, "
        f"skipped_ambiguous={metadata.events_skipped_ambiguous}, "
        f"signals={len(profile.metadata_signals)}"
    )
    print(
        f"recurrence: artists={len(profile.recurrence_artists)}, "
        f"truncated={str(profile.recurrence_truncated).lower()}"
    )
    for window in profile.windows:
        ppad = (
            f"{window.plays_per_active_day:.2f}"
            if window.plays_per_active_day is not None
            else "n/a"
        )
        print(
            f"window {window.name}: events={window.event_count}, "
            f"artists={window.total_unique_artists}, tracks={window.total_unique_tracks}, "
            f"active_days={window.active_days}, plays_per_active_day={ppad}"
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
