"""Command-line adapter over the SonicFacet Core SDK."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError as PydanticValidationError

from sonicfacet import __version__
from sonicfacet.analytics import build_insights, build_profile, build_timeline
from sonicfacet.config import default_database_path
from sonicfacet.discovery import discover, find_similar, load_catalog_file
from sonicfacet.domain.discovery import DiscoveryResult
from sonicfacet.domain.feedback import (
    ContextDraft,
    FeedbackDraft,
    OverrideDraft,
    UserContext,
    UserFeedback,
    UserOverride,
)
from sonicfacet.domain.insights import InsightReport
from sonicfacet.domain.profile import ProfileSnapshot, TasteProfile
from sonicfacet.domain.prospective import (
    DiscoveryExposureDraft,
    ProspectiveFeedbackDraft,
    ProspectiveReport,
)
from sonicfacet.domain.timeline import TimelineReport
from sonicfacet.errors import (
    MigrationError,
    SourceFormatError,
    StorageError,
    ValidationError,
)
from sonicfacet.evaluation import (
    EvaluationReport,
    ProfileRegressionReport,
    build_prospective_report,
    compare_profiles,
    evaluate_discovery,
    load_evaluation_labels_file,
)
from sonicfacet.export import RestoreReport, export_to_file, restore_from_file
from sonicfacet.feedback import (
    create_context,
    create_feedback,
    create_override,
)
from sonicfacet.identity import normalize_name
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    ImportReport,
    LastfmCsvAdapter,
    import_file_to_store,
)
from sonicfacet.ingestion.base import SourceAdapter
from sonicfacet.metadata import load_manual_metadata_file, resolve_seed_genres
from sonicfacet.prospective import record_exposures, record_prospective_feedback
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
    profile_parser.add_argument("--context", default=None)
    profile_parser.add_argument("--db", type=Path, default=None)
    profile_parser.add_argument("--json", action="store_true", dest="json_output")

    insights_parser = subparsers.add_parser(
        "insights",
        help="derive deterministic evidence-based insights from stored events",
    )
    insights_parser.add_argument("--context", default=None)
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
    add_parser.add_argument("--context", default=None)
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
    discover_parser.add_argument("--context", default=None)
    discover_parser.add_argument(
        "--record-exposure",
        action="store_true",
        dest="record_exposure",
    )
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
    similar_parser.add_argument("--context", default=None)
    similar_parser.add_argument(
        "--record-exposure",
        action="store_true",
        dest="record_exposure",
    )
    similar_parser.add_argument("--db", type=Path, default=None)
    similar_parser.add_argument("--json", action="store_true", dest="json_output")

    evaluate_parser = subparsers.add_parser(
        "evaluate",
        help="compare discovery ranking with a popularity baseline using labels",
    )
    evaluate_parser.add_argument("catalog", type=Path)
    evaluate_parser.add_argument("--labels", type=Path, required=True)
    evaluate_parser.add_argument("--k", type=int, default=10)
    evaluate_parser.add_argument("--context", default=None)
    evaluate_parser.add_argument("--db", type=Path, default=None)
    evaluate_parser.add_argument("--json", action="store_true", dest="json_output")

    timeline_parser = subparsers.add_parser(
        "timeline",
        help="derive an anchored timeline with observable lifecycle labels",
    )
    timeline_parser.add_argument("--days", type=int, default=90)
    timeline_parser.add_argument("--periods", type=int, default=8)
    timeline_parser.add_argument("--context", default=None)
    timeline_parser.add_argument("--db", type=Path, default=None)
    timeline_parser.add_argument("--json", action="store_true", dest="json_output")

    context_parser = subparsers.add_parser(
        "context",
        help="manage explicit user contexts for declarations",
    )
    context_sub = context_parser.add_subparsers(dest="context_command")
    context_add = context_sub.add_parser("add", help="create a context")
    context_add.add_argument("--name", required=True)
    context_add.add_argument("--description", default=None)
    context_add.add_argument("--db", type=Path, default=None)
    context_add.add_argument("--json", action="store_true", dest="json_output")
    context_list = context_sub.add_parser("list", help="list contexts")
    context_list.add_argument("--all", action="store_true", dest="include_retracted")
    context_list.add_argument("--db", type=Path, default=None)
    context_list.add_argument("--json", action="store_true", dest="json_output")
    context_remove = context_sub.add_parser("remove", help="retract a context")
    context_remove.add_argument("context_id", type=int)
    context_remove.add_argument("--db", type=Path, default=None)
    context_remove.add_argument("--json", action="store_true", dest="json_output")

    feedback_parser = subparsers.add_parser(
        "feedback",
        help="manage structured explicit feedback declarations",
    )
    feedback_sub = feedback_parser.add_subparsers(dest="feedback_command")
    feedback_add = feedback_sub.add_parser("add", help="record structured feedback")
    feedback_add.add_argument("--target", choices=["artist", "track"], required=True)
    feedback_add.add_argument(
        "--kind",
        choices=["preference_shift", "revisit", "avoid", "note_tag"],
        required=True,
    )
    feedback_add.add_argument("--artist", required=True)
    feedback_add.add_argument("--track", default=None)
    feedback_add.add_argument("--tag", action="append", default=[])
    feedback_add.add_argument("--note", default=None)
    feedback_add.add_argument("--context", default=None)
    feedback_add.add_argument("--db", type=Path, default=None)
    feedback_add.add_argument("--json", action="store_true", dest="json_output")
    feedback_list = feedback_sub.add_parser("list", help="list feedback declarations")
    feedback_list.add_argument("--all", action="store_true", dest="include_retracted")
    feedback_list.add_argument("--db", type=Path, default=None)
    feedback_list.add_argument("--json", action="store_true", dest="json_output")
    feedback_remove = feedback_sub.add_parser("remove", help="retract feedback")
    feedback_remove.add_argument("feedback_id", type=int)
    feedback_remove.add_argument("--db", type=Path, default=None)
    feedback_remove.add_argument("--json", action="store_true", dest="json_output")

    prospective_parser = subparsers.add_parser(
        "prospective",
        help="inspect opt-in local discovery feedback and prospective reports",
    )
    prospective_sub = prospective_parser.add_subparsers(dest="prospective_command")
    prospective_feedback = prospective_sub.add_parser(
        "feedback",
        help="manage feedback on recorded discovery exposures",
    )
    pf_sub = prospective_feedback.add_subparsers(dest="prospective_feedback_command")
    pf_add = pf_sub.add_parser("add", help="add explicit feedback for an exposure")
    pf_add.add_argument("--exposure-id", type=int, required=True)
    pf_add.add_argument(
        "--kind",
        choices=["relevant", "not_relevant", "later", "note"],
        required=True,
    )
    pf_add.add_argument("--note", default=None)
    pf_add.add_argument("--context", default=None)
    pf_add.add_argument("--db", type=Path, default=None)
    pf_add.add_argument("--json", action="store_true", dest="json_output")
    pf_list = pf_sub.add_parser("list", help="list exposure feedback")
    pf_list.add_argument("--all", action="store_true", dest="include_retracted")
    pf_list.add_argument("--db", type=Path, default=None)
    pf_list.add_argument("--json", action="store_true", dest="json_output")
    pf_remove = pf_sub.add_parser("remove", help="retract exposure feedback")
    pf_remove.add_argument("feedback_id", type=int)
    pf_remove.add_argument("--db", type=Path, default=None)
    pf_remove.add_argument("--json", action="store_true", dest="json_output")
    prospective_report = prospective_sub.add_parser(
        "report",
        help="summarize explicit local prospective feedback",
    )
    prospective_report.add_argument("--db", type=Path, default=None)
    prospective_report.add_argument("--json", action="store_true", dest="json_output")

    regress_parser = subparsers.add_parser(
        "regress",
        help="compare two local stores and report profile changes",
    )
    regress_parser.add_argument("--before", type=Path, required=True)
    regress_parser.add_argument("--after", type=Path, required=True)
    regress_parser.add_argument("--json", action="store_true", dest="json_output")

    serve_parser = subparsers.add_parser(
        "serve",
        help="run the local REST API (requires the optional api dependencies)",
    )
    serve_parser.add_argument("--db", type=Path, default=None)
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--allow-non-local", action="store_true")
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
    if args.command == "timeline":
        return _run_timeline(args)
    if args.command == "context":
        if args.context_command == "add":
            return _run_context_add(args)
        if args.context_command == "list":
            return _run_context_list(args)
        if args.command == "context" and args.context_command == "remove":
            return _run_context_remove(args)
        parser.print_help()
        return 0
    if args.command == "feedback":
        if args.feedback_command == "add":
            return _run_feedback_add(args)
        if args.feedback_command == "list":
            return _run_feedback_list(args)
        if args.feedback_command == "remove":
            return _run_feedback_remove(args)
        parser.print_help()
        return 0
    if args.command == "prospective":
        return _run_prospective(args, parser)
    if args.command == "regress":
        return _run_regress(args)
    if args.command == "serve":
        return _run_serve(args)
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


def _resolve_context_id(store: SqliteStore, context_name: str | None) -> int | None:
    if context_name is None:
        return None
    context = store.get_context_by_normalized_name(normalize_name(context_name))
    if context is None:
        raise ValidationError("context not found")
    return context.context_id


def _build_profile_from_store(
    store: SqliteStore,
    *,
    context_id: int | None = None,
) -> TasteProfile:
    return build_profile(
        store.iter_events(),
        overrides=store.list_overrides(),
        feedback=store.list_feedback(),
        contexts=store.list_contexts(),
        context_id=context_id,
        metadata_records=store.list_metadata_records(),
    )


def _run_profile(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            profile = _build_profile_from_store(store, context_id=context_id)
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
            context_id = _resolve_context_id(store, args.context)
            profile = _build_profile_from_store(store, context_id=context_id)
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
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            try:
                draft = OverrideDraft(
                    target_type=args.target,
                    direction=args.direction,
                    artist=args.artist,
                    track=args.track,
                    scope_start_utc=args.start,
                    scope_end_utc=args.end,
                    context_id=context_id,
                )
            except PydanticValidationError as exc:
                print(
                    f"error: invalid override input: {_summarize_validation_error(exc)}",
                    file=sys.stderr,
                )
                return 2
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
    context = f" context={override.context_id}" if override.context_id is not None else ""
    return (
        f"{override.direction.value} {override.target_type.value} '{target}' "
        f"scope={scope}{context} active={str(override.is_active).lower()}"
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
        "contexts": len(bundle.contexts),
        "user_feedback": len(bundle.user_feedback),
        "discovery_exposures": len(bundle.discovery_exposures),
        "prospective_feedback": len(bundle.prospective_feedback),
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
        print(f"contexts: {summary['contexts']}")
        print(f"user_feedback: {summary['user_feedback']}")
        print(f"discovery_exposures: {summary['discovery_exposures']}")
        print(f"prospective_feedback: {summary['prospective_feedback']}")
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
    print(f"contexts: restored={report.contexts_restored}, skipped={report.contexts_skipped}")
    print(f"user_feedback: restored={report.feedback_restored}, skipped={report.feedback_skipped}")
    print(
        "discovery_exposures: "
        f"restored={report.discovery_exposures_restored}, "
        f"skipped={report.discovery_exposures_skipped}"
    )
    print(
        "prospective_feedback: "
        f"restored={report.prospective_feedback_restored}, "
        f"skipped={report.prospective_feedback_skipped}"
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
    exposure_ids: list[int] | None = None
    try:
        catalog = load_catalog_file(args.catalog)
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            profile = _build_profile_from_store(store, context_id=context_id)
            result = discover(
                profile,
                catalog,
                metadata_signals=profile.metadata_signals,
                limit=args.limit,
            )
            if args.record_exposure:
                now = datetime.now(UTC)
                drafts = [
                    DiscoveryExposureDraft(
                        candidate_id=recommendation.candidate.candidate_id,
                        artist=recommendation.candidate.artist,
                        track=recommendation.candidate.track,
                        mode=result.mode,
                        rank=recommendation.rank,
                        algorithm_version=result.algorithm_version,
                        catalog_source=result.catalog_source,
                        catalog_license=result.catalog_license,
                        profile_algorithm_version=result.profile_algorithm_version,
                        shown_at_utc=now,
                    )
                    for recommendation in result.recommendations
                ]
                exposures = record_exposures(store, drafts)
                exposure_ids = [exposure.exposure_id for exposure in exposures]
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
    _print_discovery_result(result, args.json_output, exposure_ids=exposure_ids)
    return 0


def _run_similar(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    exposure_ids: list[int] | None = None
    try:
        catalog = load_catalog_file(args.catalog)
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            metadata_records = store.list_metadata_records()
            profile = _build_profile_from_store(store, context_id=context_id)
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
            if args.record_exposure:
                now = datetime.now(UTC)
                drafts = [
                    DiscoveryExposureDraft(
                        candidate_id=recommendation.candidate.candidate_id,
                        artist=recommendation.candidate.artist,
                        track=recommendation.candidate.track,
                        mode=result.mode,
                        rank=recommendation.rank,
                        algorithm_version=result.algorithm_version,
                        catalog_source=result.catalog_source,
                        catalog_license=result.catalog_license,
                        profile_algorithm_version=result.profile_algorithm_version,
                        shown_at_utc=now,
                    )
                    for recommendation in result.recommendations
                ]
                exposures = record_exposures(store, drafts)
                exposure_ids = [exposure.exposure_id for exposure in exposures]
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
    _print_discovery_result(result, args.json_output, exposure_ids=exposure_ids)
    return 0


def _run_evaluate(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        catalog = load_catalog_file(args.catalog)
        labels = load_evaluation_labels_file(args.labels)
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            profile = _build_profile_from_store(store, context_id=context_id)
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


def _print_discovery_result(
    result: DiscoveryResult,
    json_output: bool,
    *,
    exposure_ids: Sequence[int] | None = None,
) -> None:
    if json_output:
        payload = result.model_dump(mode="json")
        if exposure_ids is not None:
            payload["exposure_ids"] = list(exposure_ids)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"mode: {result.mode.value} ({result.algorithm_version})")
    print(f"catalog: {result.catalog_source} (license: {result.catalog_license})")
    print(f"candidates: {result.catalog_size}, excluded: {result.excluded_candidates}")
    if result.caveats:
        print(f"caveats: {', '.join(caveat.value for caveat in result.caveats)}")
    print(f"recommendations: {len(result.recommendations)}")
    if exposure_ids is not None:
        print(f"exposures: {', '.join(str(exposure_id) for exposure_id in exposure_ids)}")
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


def _run_timeline(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            report = build_timeline(
                store.iter_events(),
                period_days=args.days,
                period_count=args.periods,
                overrides=store.list_overrides(),
                context_id=context_id,
            )
    except (ValidationError, ValueError) as exc:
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
        _print_timeline(report)
    return 0


def _print_timeline(report: TimelineReport) -> None:
    print(f"timeline: {report.algorithm_version} ({report.period_days}d x {report.period_count})")
    print(
        f"events: {report.coverage.events_included} "
        f"(outside periods: {report.coverage.events_outside_periods})"
    )
    if report.anchor_utc is not None:
        print(f"anchor: {report.anchor_utc.isoformat()}")
    if report.context_id is not None:
        print(f"context: {report.context_id}")
    if report.caveats:
        print(f"caveats: {', '.join(caveat.value for caveat in report.caveats)}")
    for period in report.periods:
        start = period.start_utc.isoformat() if period.start_utc is not None else "open"
        end = period.end_utc.isoformat() if period.end_utc is not None else "open"
        print(
            f"{period.name}: events={period.event_count}, active_days={period.active_days}, "
            f"artists={period.total_unique_artists}, tracks={period.total_unique_tracks} "
            f"({start}..{end}{')' if period.end_exclusive else ']'})"
        )
        for signal in period.artist_signals[:MAX_DISPLAYED_SIGNALS]:
            print(f"  artist: {signal.artist} plays={signal.plays} days={signal.distinct_days}")
        for signal in period.track_signals[:MAX_DISPLAYED_SIGNALS]:
            print(
                f"  track: {signal.artist} - {signal.track} plays={signal.plays} "
                f"days={signal.distinct_days}"
            )
    print(f"lifecycle signals: {len(report.lifecycle)}")
    for lifecycle_signal in report.lifecycle[:MAX_DISPLAYED_SIGNALS]:
        target = (
            lifecycle_signal.artist
            if lifecycle_signal.track is None
            else f"{lifecycle_signal.artist} - {lifecycle_signal.track}"
        )
        print(
            f"  [{lifecycle_signal.label.value}] {target}: "
            f"periods={lifecycle_signal.periods_present}, "
            f"total_plays={lifecycle_signal.total_plays}, "
            f"latest_plays={lifecycle_signal.latest_period_plays}"
        )
    for insight in report.insights:
        print(f"- [{insight.kind.value}] {insight.title}")
        print(f"  {insight.description}")


def _run_context_add(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        draft = ContextDraft(name=args.name, description=args.description)
    except PydanticValidationError as exc:
        print(f"error: invalid context input: {_summarize_validation_error(exc)}", file=sys.stderr)
        return 2
    try:
        with SqliteStore(db_path) as store:
            context = create_context(store, draft)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    _print_context_output(context, args.json_output)
    return 0


def _run_context_list(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            contexts = store.list_contexts(include_retracted=args.include_retracted)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json_output:
        print(json.dumps([item.model_dump(mode="json") for item in contexts], indent=2))
    else:
        print(f"contexts: {len(contexts)}")
        for context in contexts:
            print(f"- {context.context_id}: {_format_context(context)}")
    return 0


def _run_context_remove(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context = store.retract_context(args.context_id)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if context is None:
        print(f"error: context {args.context_id} not found", file=sys.stderr)
        return 2
    if args.json_output:
        print(json.dumps(context.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"retracted context {context.context_id}")
    return 0


def _print_context_output(context: UserContext, json_output: bool) -> None:
    if json_output:
        print(json.dumps(context.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"context {context.context_id}: {_format_context(context)}")


def _format_context(context: UserContext) -> str:
    text = f"'{context.name}' active={str(context.is_active).lower()}"
    if context.description:
        text += f" description={context.description!r}"
    return text


def _run_feedback_add(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            try:
                draft = FeedbackDraft(
                    target_type=args.target,
                    kind=args.kind,
                    artist=args.artist,
                    track=args.track,
                    tags=tuple(args.tag),
                    note=args.note,
                    context_id=context_id,
                )
            except PydanticValidationError as exc:
                print(
                    f"error: invalid feedback input: {_summarize_validation_error(exc)}",
                    file=sys.stderr,
                )
                return 2
            feedback = create_feedback(store, draft)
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
        print(json.dumps(feedback.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"feedback {feedback.feedback_id}: {_format_feedback(feedback)}")
    return 0


def _run_feedback_list(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            feedback = store.list_feedback(include_retracted=args.include_retracted)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json_output:
        print(json.dumps([item.model_dump(mode="json") for item in feedback], indent=2))
    else:
        print(f"feedback: {len(feedback)}")
        for item in feedback:
            print(f"- {item.feedback_id}: {_format_feedback(item)}")
    return 0


def _run_feedback_remove(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            feedback = store.retract_feedback(args.feedback_id)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if feedback is None:
        print(f"error: feedback {args.feedback_id} not found", file=sys.stderr)
        return 2
    if args.json_output:
        print(json.dumps(feedback.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"retracted feedback {feedback.feedback_id}")
    return 0


def _format_feedback(item: UserFeedback) -> str:
    target = item.artist
    if item.track is not None:
        target = f"{item.artist} - {item.track}"
    tags = f" tags={','.join(item.tags)}" if item.tags else ""
    context = f" context={item.context_id}" if item.context_id is not None else ""
    note = " note=<stored locally>" if item.note is not None else ""
    return (
        f"{item.kind.value} {item.target_type.value} '{target}'{tags}{context}{note} "
        f"active={str(item.is_active).lower()}"
    )


def _run_prospective(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.prospective_command == "feedback":
        if args.prospective_feedback_command == "add":
            return _run_prospective_feedback_add(args)
        if args.prospective_feedback_command == "list":
            return _run_prospective_feedback_list(args)
        if args.prospective_feedback_command == "remove":
            return _run_prospective_feedback_remove(args)
    if args.prospective_command == "report":
        return _run_prospective_report(args)
    parser.print_help()
    return 0


def _run_prospective_feedback_add(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            context_id = _resolve_context_id(store, args.context)
            exposure_ids = {item.exposure_id for item in store.list_discovery_exposures()}
            if args.exposure_id not in exposure_ids:
                raise ValidationError("exposure not found")
            try:
                draft = ProspectiveFeedbackDraft(
                    exposure_id=args.exposure_id,
                    kind=args.kind,
                    note=args.note,
                    context_id=context_id,
                )
            except PydanticValidationError as exc:
                print(
                    f"error: invalid prospective feedback: {_summarize_validation_error(exc)}",
                    file=sys.stderr,
                )
                return 2
            feedback = record_prospective_feedback(store, draft)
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
        print(json.dumps(feedback.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(
            f"prospective feedback {feedback.feedback_id}: exposure={feedback.exposure_id} "
            f"kind={feedback.kind.value}"
        )
    return 0


def _run_prospective_feedback_list(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            feedback = store.list_prospective_feedback(include_retracted=args.include_retracted)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json_output:
        print(json.dumps([item.model_dump(mode="json") for item in feedback], indent=2))
    else:
        print(f"prospective feedback: {len(feedback)}")
        for item in feedback:
            print(
                f"- {item.feedback_id}: exposure={item.exposure_id} kind={item.kind.value} "
                f"active={str(item.is_active).lower()}"
            )
    return 0


def _run_prospective_feedback_remove(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            feedback = store.retract_prospective_feedback(args.feedback_id)
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if feedback is None:
        print(f"error: prospective feedback {args.feedback_id} not found", file=sys.stderr)
        return 2
    if args.json_output:
        print(json.dumps(feedback.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(f"retracted prospective feedback {feedback.feedback_id}")
    return 0


def _run_prospective_report(args: argparse.Namespace) -> int:
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        with SqliteStore(db_path) as store:
            report = build_prospective_report(
                store.list_discovery_exposures(),
                store.list_prospective_feedback(include_retracted=True),
            )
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
        _print_prospective_report(report)
    return 0


def _print_prospective_report(report: ProspectiveReport) -> None:
    print(f"prospective report: {report.algorithm_version}")
    print(
        f"exposures: {report.exposures_total}, responded: {report.responded_exposures}, "
        f"response_rate={report.response_rate:.3f}"
    )
    print(
        f"feedback: total={report.feedback_total}, active={report.active_feedback_total}, "
        f"kinds={report.kind_counts}, relevant_share={report.relevant_share}"
    )
    if report.limitations:
        print(f"limitations: {', '.join(report.limitations)}")


def _run_regress(args: argparse.Namespace) -> int:
    try:
        with SqliteStore(args.before) as before_store:
            before = _build_profile_from_store(before_store)
        with SqliteStore(args.after) as after_store:
            after = _build_profile_from_store(after_store)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (MigrationError, StorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = compare_profiles(before, after)
    if args.json_output:
        print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print_regression(report)
    return 0


def _print_regression(report: ProfileRegressionReport) -> None:
    print(f"regression report: {report.algorithm_version}")
    print(
        f"changed={str(report.changed).lower()}, schema_changed={report.schema_changed}, "
        f"algorithm_changed={report.algorithm_changed}, "
        f"overrides_preserved={report.overrides_preserved}"
    )
    print(
        f"events_delta={report.events_delta:+d}, "
        f"excluded_by_override_delta={report.excluded_by_override_delta:+d}, "
        f"metadata_signals_changed={report.metadata_signals_changed}"
    )
    for explanation in report.explanations:
        print(f"- {explanation}")


def _print_profile(snapshot: ProfileSnapshot) -> None:
    profile = snapshot.profile
    print(f"snapshot: {snapshot.snapshot_id} ({profile.algorithm_version})")
    print(f"events: {profile.coverage.events_included}")
    print(f"excluded by override: {profile.coverage.excluded_by_override}")
    print(f"overrides: {len(profile.overrides)}")
    for override in profile.overrides:
        print(f"  override {override.override_id}: {_format_override(override)}")
    print(f"feedback: {len(profile.feedback)}")
    for item in profile.feedback:
        print(f"  feedback {item.feedback_id}: {_format_feedback(item)}")
    print(f"contexts: {len(profile.contexts)}")
    if profile.context_id is not None:
        print(f"selected context: {profile.context_id}")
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


def _run_serve(args: argparse.Namespace) -> int:
    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if args.host not in loopback_hosts and not args.allow_non_local:
        print(
            "error: refusing non-loopback host without --allow-non-local",
            file=sys.stderr,
        )
        return 2
    token = os.environ.get("SONICFACET_API_TOKEN") or None
    if args.host not in loopback_hosts and token is None:
        print(
            "error: non-loopback host requires SONICFACET_API_TOKEN",
            file=sys.stderr,
        )
        return 2
    try:
        import uvicorn
    except ImportError:
        print(
            "error: API dependencies are not installed; use the optional api extra",
            file=sys.stderr,
        )
        return 1
    try:
        from sonicfacet.api import create_app
    except ImportError as exc:
        print(f"error: API dependencies are not available: {exc}", file=sys.stderr)
        return 1
    db_path: Path = args.db if args.db is not None else default_database_path()
    try:
        app = create_app(db_path, token=token)
        uvicorn.run(app, host=args.host, port=args.port)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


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
