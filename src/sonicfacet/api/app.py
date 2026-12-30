"""Local REST API adapter over the SonicFacet Core SDK."""

from __future__ import annotations

import hmac
import json
import tempfile
from collections.abc import Sequence
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from sonicfacet import __version__
from sonicfacet.analytics import build_insights, build_profile, build_timeline
from sonicfacet.api.models import (
    ContextCreateRequest,
    FeedbackCreateRequest,
    OverrideCreateRequest,
    ProspectiveFeedbackCreateRequest,
)
from sonicfacet.config import default_database_path
from sonicfacet.discovery import discover, find_similar, load_catalog_file
from sonicfacet.discovery.catalog import MAX_CATALOG_BYTES
from sonicfacet.domain.discovery import DiscoveryResult
from sonicfacet.domain.feedback import (
    ContextDraft,
    FeedbackDraft,
    OverrideDraft,
    UserContext,
    UserFeedback,
    UserOverride,
)
from sonicfacet.domain.insights import INSIGHTS_ALGORITHM_VERSION, InsightReport
from sonicfacet.domain.profile import (
    PROFILE_ALGORITHM_VERSION,
    PROFILE_SCHEMA_VERSION,
    TasteProfile,
)
from sonicfacet.domain.prospective import (
    DiscoveryExposureDraft,
    ProspectiveFeedback,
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
from sonicfacet.evaluation.harness import MAX_LABELS_BYTES
from sonicfacet.export import (
    EXPORT_SCHEMA_VERSION,
    SUPPORTED_EXPORT_SCHEMA_VERSIONS,
    ExportBundle,
    RestoreReport,
    build_export,
    restore_from_file,
)
from sonicfacet.feedback import create_context, create_feedback, create_override
from sonicfacet.identity import normalize_name
from sonicfacet.ingestion import (
    CanonicalJsonAdapter,
    GenericCsvAdapter,
    LastfmCsvAdapter,
    import_file_to_store,
)
from sonicfacet.ingestion.base import SourceAdapter
from sonicfacet.ingestion.service import MAX_INPUT_BYTES
from sonicfacet.metadata import load_manual_metadata_file, resolve_seed_genres
from sonicfacet.metadata.manual_json import MAX_METADATA_BYTES
from sonicfacet.prospective import record_prospective_feedback
from sonicfacet.storage import SqliteStore

SOURCE_ADAPTERS: dict[str, type[SourceAdapter]] = {
    "canonical_json": CanonicalJsonAdapter,
    "generic_csv": GenericCsvAdapter,
    "lastfm_csv": LastfmCsvAdapter,
}
MAX_EXPORT_UPLOAD_BYTES = 512 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024


class PayloadTooLargeError(Exception):
    """Raised when an uploaded payload exceeds the configured endpoint bound."""


def _error_response(status_code: int, error_type: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"type": error_type, "message": message}},
    )


def _summarize_errors(errors: Sequence[Any]) -> str:
    parts: list[str] = []
    for error in errors:
        if not isinstance(error, dict):
            continue
        raw_loc = error.get("loc", ())
        if isinstance(raw_loc, (list, tuple)):
            location = ".".join(str(part) for part in raw_loc)
        else:
            location = str(raw_loc)
        location = location or "request"
        error_type = str(error.get("type", "validation_error"))
        parts.append(f"{location}: {error_type}")
    return "; ".join(parts) or "invalid request"


async def _save_upload(
    upload: UploadFile,
    target: Path,
    *,
    max_bytes: int,
) -> Path:
    total = 0
    try:
        with target.open("wb") as handle:
            while True:
                chunk = await upload.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PayloadTooLargeError("upload exceeds the maximum supported size")
                handle.write(chunk)
    except OSError as exc:
        raise ValidationError("cannot store uploaded file") from exc
    return target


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


def _record_exposures(
    store: SqliteStore,
    result: DiscoveryResult,
    *,
    record_exposure: bool,
) -> list[int]:
    if not record_exposure:
        return []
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
    exposures = store.insert_discovery_exposures(drafts)
    return [exposure.exposure_id for exposure in exposures]


def _load_export_bundle(path: Path) -> ExportBundle:
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SourceFormatError("cannot read export file") from exc
    try:
        raw = json.loads(content)
    except json.JSONDecodeError as exc:
        raise SourceFormatError("export file is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise SourceFormatError("export root must be an object")
    schema_version = raw.get("schema_version")
    if (
        not isinstance(schema_version, str)
        or schema_version not in SUPPORTED_EXPORT_SCHEMA_VERSIONS
    ):
        raise SourceFormatError("unsupported export schema_version")
    try:
        return ExportBundle.model_validate(raw)
    except PydanticValidationError as exc:
        raise SourceFormatError(
            f"invalid export bundle: {_summarize_errors(exc.errors())}"
        ) from exc


def create_app(
    db_path: str | Path | None = None,
    *,
    token: str | None = None,
) -> FastAPI:
    """Create the local REST API application backed by one SQLite store path."""
    resolved_db_path = Path(db_path) if db_path is not None else default_database_path()

    app = FastAPI(title="SonicFacet API", version=__version__)

    def open_store() -> AbstractContextManager[SqliteStore]:
        return SqliteStore(resolved_db_path)

    @app.middleware("http")
    async def _require_bearer_token(request: Request, call_next: Any) -> Any:
        path = request.url.path
        if token is not None and (path == "/api/v1" or path.startswith("/api/v1/")):
            header = request.headers.get("authorization")
            if not _has_valid_token(header, token):
                return _error_response(401, "unauthorized", "authentication required")
        return await call_next(request)

    @app.exception_handler(ValidationError)
    async def _core_validation_handler(request: Request, exc: ValidationError) -> JSONResponse:
        return _error_response(422, "validation_error", str(exc) or "invalid input")

    @app.exception_handler(ValueError)
    async def _value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        if isinstance(exc, PydanticValidationError):
            message = _summarize_errors(exc.errors())
        else:
            message = str(exc) or "invalid value"
        return _error_response(422, "validation_error", message)

    @app.exception_handler(PydanticValidationError)
    async def _pydantic_validation_handler(
        request: Request, exc: PydanticValidationError
    ) -> JSONResponse:
        return _error_response(422, "validation_error", _summarize_errors(exc.errors()))

    @app.exception_handler(RequestValidationError)
    async def _request_validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(422, "validation_error", _summarize_errors(exc.errors()))

    @app.exception_handler(SourceFormatError)
    async def _source_format_handler(request: Request, exc: SourceFormatError) -> JSONResponse:
        return _error_response(422, "source_format_error", str(exc) or "invalid source file")

    @app.exception_handler(StorageError)
    async def _storage_handler(request: Request, exc: StorageError) -> JSONResponse:
        message = str(exc) or "storage error"
        if "already exists" in message:
            return _error_response(409, "conflict", message)
        return _error_response(503, "storage_error", message)

    @app.exception_handler(MigrationError)
    async def _migration_handler(request: Request, exc: MigrationError) -> JSONResponse:
        return _error_response(503, "migration_error", str(exc) or "migration failed")

    @app.exception_handler(PayloadTooLargeError)
    async def _payload_too_large_handler(
        request: Request, exc: PayloadTooLargeError
    ) -> JSONResponse:
        return _error_response(413, "payload_too_large", str(exc) or "payload too large")

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            return _error_response(404, "not_found", "resource not found")
        if exc.status_code == 401:
            return _error_response(401, "unauthorized", "authentication required")
        if exc.status_code == 413:
            return _error_response(413, "payload_too_large", "payload too large")
        if exc.status_code == 422:
            return _error_response(422, "validation_error", "invalid request")
        return _error_response(exc.status_code, "http_error", "request failed")

    router = APIRouter(prefix="/api/v1")

    @router.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @router.get("/version")
    def version() -> dict[str, str]:
        return {
            "version": __version__,
            "profile_schema_version": PROFILE_SCHEMA_VERSION,
            "profile_algorithm_version": PROFILE_ALGORITHM_VERSION,
            "insights_algorithm_version": INSIGHTS_ALGORITHM_VERSION,
            "export_schema_version": EXPORT_SCHEMA_VERSION,
        }

    @router.post("/imports")
    async def create_import(
        file: Annotated[UploadFile, File()],
        source: Annotated[str, Form()],
    ) -> dict[str, Any]:
        if source not in SOURCE_ADAPTERS:
            raise ValidationError("unsupported import source")
        adapter = SOURCE_ADAPTERS[source]()
        with tempfile.TemporaryDirectory() as tmp:
            upload_path = await _save_upload(
                file,
                Path(tmp) / "import-upload",
                max_bytes=MAX_INPUT_BYTES,
            )
            with open_store() as store:
                persisted = import_file_to_store(upload_path, adapter, store)
        return {
            "batch_id": persisted.batch_id,
            "report": persisted.result.report.model_dump(mode="json"),
        }

    @router.post("/metadata/enrich")
    async def enrich_metadata(
        file: Annotated[UploadFile, File()],
        source: Annotated[str, Form()] = "manual_json",
    ) -> dict[str, Any]:
        if source != "manual_json":
            raise ValidationError("unsupported metadata source")
        with tempfile.TemporaryDirectory() as tmp:
            upload_path = await _save_upload(
                file,
                Path(tmp) / "metadata-upload.json",
                max_bytes=MAX_METADATA_BYTES,
            )
            loaded = load_manual_metadata_file(upload_path)
            with open_store() as store:
                inserted = store.insert_metadata_records(loaded.records)
        report = loaded.report
        duplicates = report.duplicates + (len(loaded.records) - len(inserted))
        return {
            "source": report.source,
            "total_records": report.total_records,
            "accepted": len(inserted),
            "rejected": report.rejected,
            "duplicates": duplicates,
            "issues": [issue.model_dump(mode="json") for issue in report.issues],
        }

    @router.get("/profile")
    def get_profile(context: Annotated[str | None, Query()] = None) -> TasteProfile:
        with open_store() as store:
            context_id = _resolve_context_id(store, context)
            return _build_profile_from_store(store, context_id=context_id)

    @router.get("/insights")
    def get_insights(context: Annotated[str | None, Query()] = None) -> InsightReport:
        with open_store() as store:
            context_id = _resolve_context_id(store, context)
            profile = _build_profile_from_store(store, context_id=context_id)
        return build_insights(profile)

    @router.get("/timeline")
    def get_timeline(
        context: Annotated[str | None, Query()] = None,
        days: Annotated[int, Query()] = 90,
        periods: Annotated[int, Query()] = 8,
    ) -> TimelineReport:
        with open_store() as store:
            context_id = _resolve_context_id(store, context)
            return build_timeline(
                store.iter_events(),
                period_days=days,
                period_count=periods,
                overrides=store.list_overrides(),
                context_id=context_id,
            )

    @router.get("/overrides")
    def list_overrides(
        include_all: Annotated[bool, Query(alias="all")] = False,
    ) -> list[UserOverride]:
        with open_store() as store:
            return list(store.list_overrides(include_retracted=include_all))

    @router.post("/overrides")
    def add_override(body: OverrideCreateRequest) -> UserOverride:
        with open_store() as store:
            context_id = _resolve_context_id(store, body.context)
            draft = OverrideDraft(
                target_type=body.target_type,
                direction=body.direction,
                artist=body.artist,
                track=body.track,
                scope_start_utc=body.scope_start_utc,
                scope_end_utc=body.scope_end_utc,
                context_id=context_id,
            )
            return create_override(store, draft)

    @router.delete("/overrides/{override_id}")
    def delete_override(override_id: int) -> UserOverride:
        with open_store() as store:
            override = store.retract_override(override_id)
        if override is None:
            raise HTTPException(status_code=404, detail="not found")
        return override

    @router.get("/contexts")
    def list_contexts(
        include_all: Annotated[bool, Query(alias="all")] = False,
    ) -> list[UserContext]:
        with open_store() as store:
            return list(store.list_contexts(include_retracted=include_all))

    @router.post("/contexts")
    def add_context(body: ContextCreateRequest) -> UserContext:
        draft = ContextDraft(name=body.name, description=body.description)
        with open_store() as store:
            return create_context(store, draft)

    @router.delete("/contexts/{context_id}")
    def delete_context(context_id: int) -> UserContext:
        with open_store() as store:
            context = store.retract_context(context_id)
        if context is None:
            raise HTTPException(status_code=404, detail="not found")
        return context

    @router.get("/feedback")
    def list_feedback(
        include_all: Annotated[bool, Query(alias="all")] = False,
    ) -> list[UserFeedback]:
        with open_store() as store:
            return list(store.list_feedback(include_retracted=include_all))

    @router.post("/feedback")
    def add_feedback(body: FeedbackCreateRequest) -> UserFeedback:
        with open_store() as store:
            context_id = _resolve_context_id(store, body.context)
            draft = FeedbackDraft(
                target_type=body.target_type,
                kind=body.kind,
                artist=body.artist,
                track=body.track,
                tags=tuple(body.tags),
                note=body.note,
                context_id=context_id,
            )
            return create_feedback(store, draft)

    @router.delete("/feedback/{feedback_id}")
    def delete_feedback(feedback_id: int) -> UserFeedback:
        with open_store() as store:
            feedback = store.retract_feedback(feedback_id)
        if feedback is None:
            raise HTTPException(status_code=404, detail="not found")
        return feedback

    @router.post("/discovery/discover")
    async def discovery_discover(
        catalog: Annotated[UploadFile, File()],
        limit: Annotated[int, Form()] = 20,
        context: Annotated[str | None, Form()] = None,
        record_exposure: Annotated[bool, Form()] = False,
    ) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            catalog_path = await _save_upload(
                catalog,
                Path(tmp) / "catalog.json",
                max_bytes=MAX_CATALOG_BYTES,
            )
            loaded_catalog = load_catalog_file(catalog_path)
            with open_store() as store:
                context_id = _resolve_context_id(store, context)
                profile = _build_profile_from_store(store, context_id=context_id)
                result = discover(
                    profile,
                    loaded_catalog,
                    metadata_signals=profile.metadata_signals,
                    limit=limit,
                )
                exposure_ids = _record_exposures(
                    store,
                    result,
                    record_exposure=record_exposure,
                )
        return {"result": result.model_dump(mode="json"), "exposure_ids": exposure_ids}

    @router.post("/discovery/similar")
    async def discovery_similar(
        catalog: Annotated[UploadFile, File()],
        artist: Annotated[str, Form()],
        track: Annotated[str, Form()],
        limit: Annotated[int, Form()] = 20,
        context: Annotated[str | None, Form()] = None,
        record_exposure: Annotated[bool, Form()] = False,
    ) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            catalog_path = await _save_upload(
                catalog,
                Path(tmp) / "catalog.json",
                max_bytes=MAX_CATALOG_BYTES,
            )
            loaded_catalog = load_catalog_file(catalog_path)
            with open_store() as store:
                context_id = _resolve_context_id(store, context)
                metadata_records = store.list_metadata_records()
                profile = _build_profile_from_store(store, context_id=context_id)
                seed_genres = resolve_seed_genres(
                    metadata_records,
                    artist=artist,
                    track=track,
                )
                result = find_similar(
                    profile,
                    loaded_catalog,
                    seed_artist=artist,
                    seed_track=track,
                    seed_genres=seed_genres,
                    metadata_signals=profile.metadata_signals,
                    limit=limit,
                )
                exposure_ids = _record_exposures(
                    store,
                    result,
                    record_exposure=record_exposure,
                )
        return {"result": result.model_dump(mode="json"), "exposure_ids": exposure_ids}

    @router.post("/discovery/evaluate")
    async def discovery_evaluate(
        catalog: Annotated[UploadFile, File()],
        labels: Annotated[UploadFile, File()],
        k: Annotated[int, Form()] = 10,
        context: Annotated[str | None, Form()] = None,
    ) -> EvaluationReport:
        with tempfile.TemporaryDirectory() as tmp:
            catalog_path = await _save_upload(
                catalog,
                Path(tmp) / "catalog.json",
                max_bytes=MAX_CATALOG_BYTES,
            )
            labels_path = await _save_upload(
                labels,
                Path(tmp) / "labels.json",
                max_bytes=MAX_LABELS_BYTES,
            )
            loaded_catalog = load_catalog_file(catalog_path)
            relevant_ids = load_evaluation_labels_file(labels_path)
            with open_store() as store:
                context_id = _resolve_context_id(store, context)
                profile = _build_profile_from_store(store, context_id=context_id)
        return evaluate_discovery(
            profile,
            loaded_catalog,
            relevant_ids,
            metadata_signals=profile.metadata_signals,
            k=k,
        )

    @router.get("/prospective/feedback")
    def list_prospective_feedback(
        include_all: Annotated[bool, Query(alias="all")] = False,
    ) -> list[ProspectiveFeedback]:
        with open_store() as store:
            return list(store.list_prospective_feedback(include_retracted=include_all))

    @router.post("/prospective/feedback")
    def add_prospective_feedback(body: ProspectiveFeedbackCreateRequest) -> ProspectiveFeedback:
        with open_store() as store:
            context_id = _resolve_context_id(store, body.context)
            exposure_ids = {item.exposure_id for item in store.list_discovery_exposures()}
            if body.exposure_id not in exposure_ids:
                raise ValidationError("exposure not found")
            draft = ProspectiveFeedbackDraft(
                exposure_id=body.exposure_id,
                kind=body.kind,
                note=body.note,
                context_id=context_id,
            )
            return record_prospective_feedback(store, draft, created_at=datetime.now(UTC))

    @router.delete("/prospective/feedback/{feedback_id}")
    def delete_prospective_feedback(feedback_id: int) -> ProspectiveFeedback:
        with open_store() as store:
            feedback = store.retract_prospective_feedback(feedback_id)
        if feedback is None:
            raise HTTPException(status_code=404, detail="not found")
        return feedback

    @router.get("/prospective/report")
    def prospective_report() -> ProspectiveReport:
        with open_store() as store:
            return build_prospective_report(
                store.list_discovery_exposures(),
                store.list_prospective_feedback(include_retracted=True),
            )

    @router.get("/export")
    def export_store() -> ExportBundle:
        with open_store() as store:
            return build_export(store)

    @router.post("/restore")
    async def restore_store(file: Annotated[UploadFile, File()]) -> RestoreReport:
        with tempfile.TemporaryDirectory() as tmp:
            upload_path = await _save_upload(
                file,
                Path(tmp) / "restore-upload.json",
                max_bytes=MAX_EXPORT_UPLOAD_BYTES,
            )
            with open_store() as store:
                return restore_from_file(store, upload_path)

    @router.post("/regress")
    async def regress_profiles(
        before: Annotated[UploadFile, File()],
        after: Annotated[UploadFile, File()],
    ) -> ProfileRegressionReport:
        with tempfile.TemporaryDirectory() as tmp:
            before_path = await _save_upload(
                before,
                Path(tmp) / "before.json",
                max_bytes=MAX_EXPORT_UPLOAD_BYTES,
            )
            after_path = await _save_upload(
                after,
                Path(tmp) / "after.json",
                max_bytes=MAX_EXPORT_UPLOAD_BYTES,
            )
            before_bundle = _load_export_bundle(before_path)
            after_bundle = _load_export_bundle(after_path)
        before_profile = build_profile(
            [exported.event for exported in before_bundle.events],
            overrides=before_bundle.overrides,
            feedback=before_bundle.user_feedback,
            contexts=before_bundle.contexts,
            metadata_records=before_bundle.metadata_records,
        )
        after_profile = build_profile(
            [exported.event for exported in after_bundle.events],
            overrides=after_bundle.overrides,
            feedback=after_bundle.user_feedback,
            contexts=after_bundle.contexts,
            metadata_records=after_bundle.metadata_records,
        )
        return compare_profiles(before_profile, after_profile)

    app.include_router(router)
    return app


def _has_valid_token(header: str | None, expected: str) -> bool:
    if header is None:
        return False
    scheme, separator, credentials = header.partition(" ")
    if not separator or scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(credentials.strip(), expected)


app = create_app()
