from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sonicfacet import __version__
from sonicfacet.api import create_app
from sonicfacet.domain.insights import INSIGHTS_ALGORITHM_VERSION
from sonicfacet.domain.profile import PROFILE_ALGORITHM_VERSION, PROFILE_SCHEMA_VERSION
from sonicfacet.domain.prospective import REGRESSION_ALGORITHM_VERSION
from sonicfacet.export import EXPORT_SCHEMA_VERSION

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _client(tmp_path: Path, *, token: str | None = None) -> TestClient:
    return TestClient(create_app(tmp_path / "api.db", token=token))


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _import_profile(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/v1/imports",
        files={
            "file": (
                "synthetic_profile.json",
                _fixture("synthetic_profile.json"),
                "application/json",
            )
        },
        data={"source": "canonical_json"},
    )
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def _enrich_metadata(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/v1/metadata/enrich",
        files={
            "file": (
                "synthetic_metadata.json",
                _fixture("synthetic_metadata.json"),
                "application/json",
            )
        },
        data={"source": "manual_json"},
    )
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def _create_context(client: TestClient, name: str = "Work") -> dict[str, Any]:
    response = client.post("/api/v1/contexts", json={"name": name})
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def test_health_and_version(tmp_path: Path) -> None:
    client = _client(tmp_path)
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": __version__}

    version = client.get("/api/v1/version")
    assert version.status_code == 200
    assert version.json() == {
        "version": __version__,
        "profile_schema_version": PROFILE_SCHEMA_VERSION,
        "profile_algorithm_version": PROFILE_ALGORITHM_VERSION,
        "insights_algorithm_version": INSIGHTS_ALGORITHM_VERSION,
        "export_schema_version": EXPORT_SCHEMA_VERSION,
    }


def test_bearer_token_authentication(tmp_path: Path) -> None:
    client = _client(tmp_path, token="secret-token")

    missing = client.get("/api/v1/health")
    assert missing.status_code == 401
    assert missing.json() == {
        "error": {"type": "unauthorized", "message": "authentication required"}
    }

    wrong = client.get("/api/v1/version", headers={"Authorization": "Bearer wrong"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["type"] == "unauthorized"

    malformed = client.get("/api/v1/health", headers={"Authorization": "secret-token"})
    assert malformed.status_code == 401

    ok = client.get("/api/v1/health", headers={"Authorization": "Bearer secret-token"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "ok"


def test_import_and_duplicate_report(tmp_path: Path) -> None:
    client = _client(tmp_path)
    first = _import_profile(client)
    assert first["batch_id"] == 1
    assert first["report"]["source"] == "canonical_json"
    assert first["report"]["accepted"] == 5
    assert first["report"]["rejected"] == 0

    second = _import_profile(client)
    assert second["batch_id"] == 2
    assert second["report"]["accepted"] == 0
    assert second["report"]["duplicates"] == 5

    bad_source = client.post(
        "/api/v1/imports",
        files={"file": ("x.json", b"{}", "application/json")},
        data={"source": "unknown_source"},
    )
    assert bad_source.status_code == 422
    assert bad_source.json()["error"]["type"] == "validation_error"

    bad_file = client.post(
        "/api/v1/imports",
        files={"file": ("bad.json", b"not-json", "application/json")},
        data={"source": "canonical_json"},
    )
    assert bad_file.status_code == 422
    assert bad_file.json()["error"]["type"] == "source_format_error"


def test_metadata_enrich(tmp_path: Path) -> None:
    client = _client(tmp_path)
    first = _enrich_metadata(client)
    assert first["source"] == "manual"
    assert first["total_records"] == 6
    assert first["accepted"] == 6
    assert first["rejected"] == 0
    assert first["duplicates"] == 0
    assert first["issues"] == []

    second = _enrich_metadata(client)
    assert second["accepted"] == 0
    assert second["duplicates"] == 6

    bad_source = client.post(
        "/api/v1/metadata/enrich",
        files={
            "file": (
                "synthetic_metadata.json",
                _fixture("synthetic_metadata.json"),
                "application/json",
            )
        },
        data={"source": "other"},
    )
    assert bad_source.status_code == 422
    assert bad_source.json()["error"]["type"] == "validation_error"

    bad_file = client.post(
        "/api/v1/metadata/enrich",
        files={"file": ("bad.json", b"not-json", "application/json")},
        data={"source": "manual_json"},
    )
    assert bad_file.status_code == 422
    assert bad_file.json()["error"]["type"] == "source_format_error"


def test_profile_insights_timeline_and_context_selector(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _import_profile(client)
    context = _create_context(client, "Work")

    override = client.post(
        "/api/v1/overrides",
        json={
            "target_type": "artist",
            "direction": "exclusion",
            "artist": "Alpha",
            "context": "work",
        },
    )
    assert override.status_code == 200, override.text
    assert override.json()["context_id"] == context["context_id"]

    profile = client.get("/api/v1/profile")
    assert profile.status_code == 200
    assert profile.json()["context_id"] is None
    assert profile.json()["coverage"]["events_included"] == 5

    work_profile = client.get("/api/v1/profile", params={"context": "WORK"})
    assert work_profile.status_code == 200
    assert work_profile.json()["context_id"] == context["context_id"]
    assert work_profile.json()["coverage"]["events_included"] == 1
    assert len(work_profile.json()["overrides"]) == 1

    unknown = client.get("/api/v1/profile", params={"context": "missing"})
    assert unknown.status_code == 422
    assert unknown.json() == {"error": {"type": "validation_error", "message": "context not found"}}

    insights = client.get("/api/v1/insights")
    assert insights.status_code == 200
    assert insights.json()["algorithm_version"] == INSIGHTS_ALGORITHM_VERSION
    work_insights = client.get("/api/v1/insights", params={"context": "Work"})
    assert work_insights.status_code == 200

    timeline = client.get("/api/v1/timeline")
    assert timeline.status_code == 200
    assert timeline.json()["period_days"] == 90
    assert timeline.json()["period_count"] == 8

    work_timeline = client.get(
        "/api/v1/timeline", params={"context": "Work", "days": 30, "periods": 4}
    )
    assert work_timeline.status_code == 200
    assert work_timeline.json()["period_days"] == 30
    assert work_timeline.json()["period_count"] == 4

    bad_timeline = client.get("/api/v1/timeline", params={"days": 0})
    assert bad_timeline.status_code == 422
    assert bad_timeline.json()["error"]["type"] == "validation_error"


def test_contexts_overrides_and_feedback_crud(tmp_path: Path) -> None:
    client = _client(tmp_path)

    assert client.get("/api/v1/contexts").json() == []
    work = _create_context(client, "Work")
    assert work["normalized_name"] == "work"
    assert work["retracted_at_utc"] is None

    duplicate = client.post("/api/v1/contexts", json={"name": " work "})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["type"] == "conflict"

    rest = _create_context(client, "Rest")
    assert len(client.get("/api/v1/contexts").json()) == 2

    retracted_context = client.delete(f"/api/v1/contexts/{work['context_id']}")
    assert retracted_context.status_code == 200
    assert retracted_context.json()["retracted_at_utc"] is not None
    assert len(client.get("/api/v1/contexts").json()) == 1
    assert len(client.get("/api/v1/contexts", params={"all": "true"}).json()) == 2
    assert client.delete("/api/v1/contexts/999").status_code == 404

    override = client.post(
        "/api/v1/overrides",
        json={
            "target_type": "artist",
            "direction": "exclusion",
            "artist": "Beta",
        },
    )
    assert override.status_code == 200, override.text
    assert override.json()["override_id"] == 1

    track_override = client.post(
        "/api/v1/overrides",
        json={
            "target_type": "track",
            "direction": "affinity",
            "artist": "Gamma",
            "track": "Favorite Song",
            "scope_start_utc": "2026-01-01T00:00:00Z",
            "context": "rest",
        },
    )
    assert track_override.status_code == 200, track_override.text
    assert track_override.json()["context_id"] == rest["context_id"]

    invalid_override = client.post(
        "/api/v1/overrides",
        json={"target_type": "track", "direction": "affinity", "artist": "Gamma"},
    )
    assert invalid_override.status_code == 422
    assert invalid_override.json()["error"]["type"] == "validation_error"

    unknown_context_override = client.post(
        "/api/v1/overrides",
        json={
            "target_type": "artist",
            "direction": "exclusion",
            "artist": "Beta",
            "context": "nope",
        },
    )
    assert unknown_context_override.status_code == 422
    assert unknown_context_override.json()["error"]["message"] == "context not found"

    assert len(client.get("/api/v1/overrides").json()) == 2
    deleted_override = client.delete("/api/v1/overrides/1")
    assert deleted_override.status_code == 200
    assert deleted_override.json()["retracted_at_utc"] is not None
    assert len(client.get("/api/v1/overrides").json()) == 1
    assert len(client.get("/api/v1/overrides", params={"all": "true"}).json()) == 2
    assert client.delete("/api/v1/overrides/999").status_code == 404

    feedback = client.post(
        "/api/v1/feedback",
        json={
            "target_type": "artist",
            "kind": "note_tag",
            "artist": "Alpha",
            "tags": ["focus", "Focus"],
            "note": "kept local",
            "context": "Rest",
        },
    )
    assert feedback.status_code == 200, feedback.text
    assert feedback.json()["feedback_id"] == 1
    assert feedback.json()["tags"] == ["focus"]
    assert feedback.json()["context_id"] == rest["context_id"]

    revisit = client.post(
        "/api/v1/feedback",
        json={
            "target_type": "artist",
            "kind": "revisit",
            "artist": "Alpha",
        },
    )
    assert revisit.status_code == 200, revisit.text

    invalid_feedback = client.post(
        "/api/v1/feedback",
        json={"target_type": "artist", "kind": "note_tag", "artist": "Alpha"},
    )
    assert invalid_feedback.status_code == 422
    assert invalid_feedback.json()["error"]["type"] == "validation_error"

    assert len(client.get("/api/v1/feedback").json()) == 2
    deleted_feedback = client.delete("/api/v1/feedback/1")
    assert deleted_feedback.status_code == 200
    assert deleted_feedback.json()["retracted_at_utc"] is not None
    assert len(client.get("/api/v1/feedback").json()) == 1
    assert len(client.get("/api/v1/feedback", params={"all": "true"}).json()) == 2
    assert client.delete("/api/v1/feedback/999").status_code == 404


def test_discovery_and_prospective_feedback(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _import_profile(client)
    _enrich_metadata(client)
    _create_context(client, "Work")

    discover = client.post(
        "/api/v1/discovery/discover",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            )
        },
        data={"limit": "2", "context": "Work", "record_exposure": "true"},
    )
    assert discover.status_code == 200, discover.text
    discover_body = discover.json()
    recommendations = discover_body["result"]["recommendations"]
    assert len(recommendations) == 2
    exposure_ids = discover_body["exposure_ids"]
    assert len(exposure_ids) == 2
    assert all(isinstance(item, int) for item in exposure_ids)

    no_exposure = client.post(
        "/api/v1/discovery/discover",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            )
        },
        data={"limit": "1"},
    )
    assert no_exposure.status_code == 200
    assert no_exposure.json()["exposure_ids"] == []

    bad_limit = client.post(
        "/api/v1/discovery/discover",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            )
        },
        data={"limit": "0"},
    )
    assert bad_limit.status_code == 422
    assert bad_limit.json()["error"]["type"] == "validation_error"

    similar = client.post(
        "/api/v1/discovery/similar",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            )
        },
        data={
            "artist": "Alpha",
            "track": "Recent Song",
            "limit": "3",
            "record_exposure": "true",
        },
    )
    assert similar.status_code == 200, similar.text
    similar_body = similar.json()
    assert len(similar_body["result"]["recommendations"]) == 3
    assert len(similar_body["exposure_ids"]) == 3

    evaluate = client.post(
        "/api/v1/discovery/evaluate",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            ),
            "labels": (
                "synthetic_evaluation_labels.json",
                _fixture("synthetic_evaluation_labels.json"),
                "application/json",
            ),
        },
        data={"k": "3", "context": "Work"},
    )
    assert evaluate.status_code == 200, evaluate.text
    assert evaluate.json()["k"] == 3
    assert "proposed" in evaluate.json()
    assert "popularity_baseline" in evaluate.json()

    assert client.get("/api/v1/prospective/feedback").json() == []
    feedback = client.post(
        "/api/v1/prospective/feedback",
        json={
            "exposure_id": exposure_ids[0],
            "kind": "relevant",
            "note": "useful",
            "context": "Work",
        },
    )
    assert feedback.status_code == 200, feedback.text
    feedback_body = feedback.json()
    assert feedback_body["exposure_id"] == exposure_ids[0]
    assert feedback_body["kind"] == "relevant"
    assert feedback_body["context_id"] is not None

    missing_exposure = client.post(
        "/api/v1/prospective/feedback",
        json={"exposure_id": 9999, "kind": "relevant"},
    )
    assert missing_exposure.status_code == 422
    assert missing_exposure.json() == {
        "error": {"type": "validation_error", "message": "exposure not found"}
    }

    assert len(client.get("/api/v1/prospective/feedback").json()) == 1
    report = client.get("/api/v1/prospective/report")
    assert report.status_code == 200
    assert report.json()["exposures_total"] == 5
    assert report.json()["feedback_total"] == 1
    assert report.json()["responded_exposures"] == 1

    retracted = client.delete(f"/api/v1/prospective/feedback/{feedback_body['feedback_id']}")
    assert retracted.status_code == 200
    assert retracted.json()["retracted_at_utc"] is not None
    assert client.get("/api/v1/prospective/feedback").json() == []
    assert len(client.get("/api/v1/prospective/feedback", params={"all": "true"}).json()) == 1
    assert client.delete("/api/v1/prospective/feedback/999").status_code == 404


def test_export_restore_roundtrip_and_idempotency(tmp_path: Path) -> None:
    source = _client(tmp_path / "source")
    _import_profile(source)
    _enrich_metadata(source)
    _create_context(source, "Work")
    source.post(
        "/api/v1/overrides",
        json={
            "target_type": "artist",
            "direction": "exclusion",
            "artist": "Beta",
            "context": "Work",
        },
    )
    discover = source.post(
        "/api/v1/discovery/discover",
        files={
            "catalog": (
                "synthetic_catalog.json",
                _fixture("synthetic_catalog.json"),
                "application/json",
            )
        },
        data={"limit": "2", "record_exposure": "true"},
    )
    assert discover.status_code == 200
    exposure_id = discover.json()["exposure_ids"][0]
    source.post(
        "/api/v1/prospective/feedback",
        json={"exposure_id": exposure_id, "kind": "relevant"},
    )

    exported = source.get("/api/v1/export")
    assert exported.status_code == 200
    bundle = exported.json()
    assert bundle["schema_version"] == EXPORT_SCHEMA_VERSION
    assert len(bundle["events"]) == 5
    assert len(bundle["overrides"]) == 1
    assert len(bundle["metadata_records"]) == 6
    assert len(bundle["contexts"]) == 1
    assert len(bundle["discovery_exposures"]) == 2
    assert len(bundle["prospective_feedback"]) == 1
    export_bytes = json.dumps(bundle).encode("utf-8")

    target = _client(tmp_path / "target")
    restored = target.post(
        "/api/v1/restore",
        files={"file": ("export.json", export_bytes, "application/json")},
    )
    assert restored.status_code == 200, restored.text
    first_report = restored.json()
    assert first_report["import_batches_restored"] == 1
    assert first_report["events_restored"] == 5
    assert first_report["metadata_records_restored"] == 6
    assert first_report["contexts_restored"] == 1
    assert first_report["overrides_restored"] == 1
    assert first_report["discovery_exposures_restored"] == 2
    assert first_report["prospective_feedback_restored"] == 1

    restored_again = target.post(
        "/api/v1/restore",
        files={"file": ("export.json", export_bytes, "application/json")},
    )
    assert restored_again.status_code == 200
    second_report = restored_again.json()
    restored_fields = [key for key in second_report if key.endswith("_restored")]
    assert all(second_report[key] == 0 for key in restored_fields)
    assert second_report["events_skipped"] == 5
    assert second_report["import_batches_skipped"] == 1

    reexported = target.get("/api/v1/export").json()
    assert len(reexported["events"]) == len(bundle["events"])
    assert len(reexported["overrides"]) == len(bundle["overrides"])
    assert len(reexported["metadata_records"]) == len(bundle["metadata_records"])
    assert len(reexported["contexts"]) == len(bundle["contexts"])
    assert len(reexported["discovery_exposures"]) == len(bundle["discovery_exposures"])
    assert len(reexported["prospective_feedback"]) == len(bundle["prospective_feedback"])

    bad_restore = target.post(
        "/api/v1/restore",
        files={"file": ("bad.json", b"{}", "application/json")},
    )
    assert bad_restore.status_code == 422
    assert bad_restore.json()["error"]["type"] == "source_format_error"


def test_regress_compares_before_and_after_exports(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _import_profile(client)
    before = client.get("/api/v1/export").content

    override = client.post(
        "/api/v1/overrides",
        json={"target_type": "artist", "direction": "exclusion", "artist": "Alpha"},
    )
    assert override.status_code == 200
    after = client.get("/api/v1/export").content

    response = client.post(
        "/api/v1/regress",
        files={
            "before": ("before.json", before, "application/json"),
            "after": ("after.json", after, "application/json"),
        },
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["algorithm_version"] == REGRESSION_ALGORITHM_VERSION
    assert report["changed"] is True
    assert report["events_delta"] == -4

    not_object = client.post(
        "/api/v1/regress",
        files={
            "before": ("before.json", b"[]", "application/json"),
            "after": ("after.json", after, "application/json"),
        },
    )
    assert not_object.status_code == 422
    assert not_object.json()["error"]["type"] == "source_format_error"

    unsupported = client.post(
        "/api/v1/regress",
        files={
            "before": ("before.json", b'{"schema_version": "999"}', "application/json"),
            "after": ("after.json", after, "application/json"),
        },
    )
    assert unsupported.status_code == 422
    assert unsupported.json()["error"]["type"] == "source_format_error"

    sentinel = "SENSITIVE-SENTINEL-VALUE"
    invalid_bundle = json.dumps(
        {
            "schema_version": "3",
            "exported_at_utc": sentinel,
            "application_version": sentinel,
            "import_batches": [],
            "events": [],
            "overrides": [],
            "profile_snapshots": [],
        }
    ).encode("utf-8")
    invalid = client.post(
        "/api/v1/regress",
        files={
            "before": ("before.json", invalid_bundle, "application/json"),
            "after": ("after.json", after, "application/json"),
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["type"] == "source_format_error"
    assert sentinel not in invalid.text


def test_request_validation_errors_are_value_free(tmp_path: Path) -> None:
    client = _client(tmp_path)

    extra = client.post(
        "/api/v1/contexts",
        json={"name": "Work", "unexpected": "SENSITIVE-EXTRA-VALUE"},
    )
    assert extra.status_code == 422
    assert extra.json()["error"]["type"] == "validation_error"
    assert "SENSITIVE-EXTRA-VALUE" not in extra.text
    assert "body.unexpected" in extra.json()["error"]["message"]

    missing = client.post("/api/v1/contexts", json={})
    assert missing.status_code == 422
    assert missing.json()["error"]["type"] == "validation_error"
    assert "body.name" in missing.json()["error"]["message"]

    invalid_override = client.post(
        "/api/v1/overrides",
        json={
            "target_type": "artist",
            "direction": "exclusion",
            "artist": "Alpha",
            "track": "SENSITIVE-TRACK-VALUE",
        },
    )
    assert invalid_override.status_code == 422
    assert invalid_override.json()["error"]["type"] == "validation_error"
    assert "SENSITIVE-TRACK-VALUE" not in invalid_override.text

    invalid_kind = client.post(
        "/api/v1/feedback",
        json={
            "target_type": "artist",
            "kind": "SENSITIVE-KIND-VALUE",
            "artist": "Alpha",
        },
    )
    assert invalid_kind.status_code == 422
    assert invalid_kind.json()["error"]["type"] == "validation_error"
    assert "SENSITIVE-KIND-VALUE" not in invalid_kind.text

    unknown_route = client.get("/api/v1/does-not-exist")
    assert unknown_route.status_code == 404
    assert unknown_route.json()["error"]["type"] == "not_found"


def test_oversized_upload_returns_413(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sonicfacet.api.app as api_app

    monkeypatch.setattr(api_app, "MAX_INPUT_BYTES", 16)
    client = TestClient(api_app.create_app(tmp_path / "api.db"))
    response = client.post(
        "/api/v1/imports",
        files={
            "file": (
                "synthetic_profile.json",
                _fixture("synthetic_profile.json"),
                "application/json",
            )
        },
        data={"source": "canonical_json"},
    )
    assert response.status_code == 413
    assert response.json() == {
        "error": {
            "type": "payload_too_large",
            "message": "upload exceeds the maximum supported size",
        }
    }
