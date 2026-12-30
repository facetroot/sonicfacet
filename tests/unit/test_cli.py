import json
from pathlib import Path

import pytest

from sonicfacet import __version__
from sonicfacet.cli import main
from sonicfacet.storage import SqliteStore

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_arguments_returns_success() -> None:
    assert main([]) == 0


def test_import_command_persists_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "store.db"
    code = main(
        [
            "import",
            str(FIXTURES / "synthetic_canonical.json"),
            "--source",
            "canonical_json",
            "--db",
            str(db_path),
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "accepted: 2" in output
    assert "rejected: 5" in output
    assert "duplicates: 1" in output

    with SqliteStore(db_path) as store:
        assert store.count_events() == 2
        assert store.count_import_batches() == 1


def test_import_command_json_output_and_reimport(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "store.db"
    args = [
        "import",
        str(FIXTURES / "synthetic_canonical.json"),
        "--source",
        "canonical_json",
        "--db",
        str(db_path),
        "--json",
    ]
    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["batch_id"] == 1
    assert first["report"]["accepted"] == 2

    assert main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["batch_id"] == 2
    assert second["report"]["accepted"] == 0
    assert second["report"]["duplicates"] == 3


def test_import_missing_source_file_returns_exit_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        [
            "import",
            str(tmp_path / "missing.json"),
            "--source",
            "canonical_json",
            "--db",
            str(tmp_path / "store.db"),
        ]
    )
    assert code == 3
    assert "error:" in capsys.readouterr().err


def test_profile_command_persists_snapshot_and_prints_summary(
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

    assert main(["profile", "--db", str(db_path)]) == 0
    output = capsys.readouterr().out
    assert "snapshot: 1" in output
    assert "window all_time: events=5" in output
    assert "artist: Alpha" in output
    assert "limitations:" in output

    with SqliteStore(db_path) as store:
        assert store.count_profile_snapshots() == 1
        latest = store.latest_profile_snapshot()
        assert latest is not None
        assert latest.profile.windows[0].event_count == 5


def test_profile_command_json_output_and_multiple_snapshots(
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
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["profile", "--db", str(db_path), "--json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["snapshot_id"] == 1
    assert first["profile"]["algorithm_version"] == "profile-baseline-v4"
    assert [w["name"] for w in first["profile"]["windows"]] == [
        "all_time",
        "90d",
        "previous_90d",
        "1y",
        "previous_1y",
    ]

    assert main(["profile", "--db", str(db_path), "--json"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["snapshot_id"] == 2


def test_profile_empty_store_succeeds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["profile", "--db", str(tmp_path / "empty.db"), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"]["coverage"]["events_included"] == 0


def test_insights_command_json_and_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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

    assert main(["insights", "--db", str(db_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["algorithm_version"] == "insights-baseline-v3"
    assert [insight["kind"] for insight in payload["insights"]] == [
        "coverage_summary",
        "top_artist_share",
        "top_track_repeat",
        "recent_activity_comparison",
        "repetition_pattern",
        "diversity_summary",
        "period_comparison",
        "artist_recurrence",
    ]
    assert payload["coverage"]["events_included"] == 5

    assert main(["insights", "--db", str(db_path)]) == 0
    output = capsys.readouterr().out
    assert "insights: 8 (insights-baseline-v3)" in output
    assert "- [coverage_summary] Data coverage" in output
    assert "evidence:" in output
    assert "caveats: identity_uncertainty" in output


def test_insights_empty_store_succeeds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["insights", "--db", str(tmp_path / "empty.db"), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["insights"][0]["kind"] == "coverage_summary"
    assert payload["insights"][0]["caveats"] == ["no_events"]


def test_override_cli_add_list_remove_and_profile_effect(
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
                "Beta",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )
    assert "override 1: exclusion artist 'Beta'" in capsys.readouterr().out

    assert main(["override", "list", "--db", str(db_path), "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == 1
    assert listed[0]["direction"] == "exclusion"
    assert listed[0]["normalized_artist"] == "beta"

    assert main(["profile", "--db", str(db_path), "--json"]) == 0
    profile_payload = json.loads(capsys.readouterr().out)["profile"]
    assert profile_payload["coverage"]["events_included"] == 4
    assert profile_payload["coverage"]["excluded_by_override"] == 1
    assert len(profile_payload["overrides"]) == 1

    assert main(["profile", "--db", str(db_path)]) == 0
    output = capsys.readouterr().out
    assert "excluded by override: 1" in output
    assert "overrides: 1" in output

    assert main(["override", "remove", "1", "--db", str(db_path)]) == 0
    assert "retracted override 1" in capsys.readouterr().out
    assert main(["override", "list", "--db", str(db_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert main(["override", "list", "--db", str(db_path), "--all", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 1

    assert main(["override", "remove", "999", "--db", str(db_path)]) == 2
    assert "not found" in capsys.readouterr().err


def test_override_cli_rejects_invalid_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "store.db"
    code = main(
        [
            "override",
            "add",
            "--target",
            "track",
            "--direction",
            "exclusion",
            "--artist",
            "Alpha",
            "--db",
            str(db_path),
        ]
    )
    assert code == 2
    assert "error:" in capsys.readouterr().err

    code = main(
        [
            "override",
            "add",
            "--target",
            "artist",
            "--direction",
            "affinity",
            "--artist",
            "Alpha",
            "--start",
            "2026-02-01T00:00:00Z",
            "--end",
            "2026-01-01T00:00:00Z",
            "--db",
            str(db_path),
        ]
    )
    assert code == 2
    assert "error:" in capsys.readouterr().err


def test_export_and_restore_cli_roundtrip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"
    export_path = tmp_path / "export.json"
    assert (
        main(
            [
                "import",
                str(FIXTURES / "synthetic_profile.json"),
                "--source",
                "canonical_json",
                "--db",
                str(source_db),
            ]
        )
        == 0
    )
    capsys.readouterr()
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
                "Beta",
                "--db",
                str(source_db),
            ]
        )
        == 0
    )
    assert main(["profile", "--db", str(source_db)]) == 0
    capsys.readouterr()

    assert main(["export", str(export_path), "--db", str(source_db), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["schema_version"] == "3"
    assert summary["events"] == 5
    assert summary["overrides"] == 1
    assert summary["profile_snapshots"] == 1
    assert summary["metadata_records"] == 0

    assert main(["restore", str(export_path), "--db", str(target_db), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["events_restored"] == 5
    assert report["overrides_restored"] == 1
    assert report["profile_snapshots_restored"] == 1

    assert main(["restore", str(export_path), "--db", str(target_db)]) == 0
    output = capsys.readouterr().out
    assert "events: restored=0, skipped=5" in output
    assert "profile_snapshots: restored=0, skipped=1" in output
    assert "metadata_records: restored=0, skipped=0" in output


def test_enrich_discover_similar_and_evaluate_cli(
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

    enrich_args = [
        "enrich",
        str(FIXTURES / "synthetic_metadata.json"),
        "--source",
        "manual_json",
        "--db",
        str(db_path),
        "--json",
    ]
    assert main(enrich_args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["accepted"] == 6
    assert first["rejected"] == 0
    assert first["duplicates"] == 0

    assert main(enrich_args) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["accepted"] == 0
    assert second["duplicates"] == 6

    assert main(["profile", "--db", str(db_path), "--json"]) == 0
    profile = json.loads(capsys.readouterr().out)["profile"]
    assert profile["metadata_coverage"]["records_total"] == 6
    assert profile["metadata_coverage"]["events_with_metadata"] > 0
    assert profile["metadata_signals"]

    catalog = str(FIXTURES / "synthetic_catalog.json")
    assert main(["discover", catalog, "--limit", "3", "--db", str(db_path), "--json"]) == 0
    discovery = json.loads(capsys.readouterr().out)
    assert discovery["mode"] == "discover"
    assert discovery["algorithm_version"] == "discovery-baseline-v1"
    assert discovery["catalog_source"] == "synthetic"
    assert discovery["catalog_license"] == "CC0-1.0"
    assert len(discovery["recommendations"]) == 3
    assert discovery["recommendations"][0]["candidate"]["candidate_id"] == "c-001"

    assert (
        main(
            [
                "similar",
                catalog,
                "--artist",
                "Alpha",
                "--track",
                "Recent Song",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    similar = json.loads(capsys.readouterr().out)
    assert similar["mode"] == "similar"
    assert similar["algorithm_version"] == "similarity-baseline-v1"
    assert all(rec["candidate"]["candidate_id"] != "c-001" for rec in similar["recommendations"])
    assert "similarity_no_genres" not in similar["caveats"]

    assert (
        main(
            [
                "evaluate",
                catalog,
                "--labels",
                str(FIXTURES / "synthetic_evaluation_labels.json"),
                "--k",
                "3",
                "--db",
                str(db_path),
                "--json",
            ]
        )
        == 0
    )
    evaluation = json.loads(capsys.readouterr().out)
    assert evaluation["k"] == 3
    assert evaluation["relevant_count"] == 3
    assert evaluation["proposed_algorithm_version"] == "discovery-baseline-v1"
    assert evaluation["baseline_algorithm_version"] == "popularity-baseline-v1"
    assert evaluation["proposed"]["precision_at_k"] >= 0
    assert evaluation["popularity_baseline"]["precision_at_k"] >= 0


def test_enrich_cli_invalid_file_returns_exit_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad_metadata.json"
    bad.write_text("{not json", encoding="utf-8")
    code = main(
        [
            "enrich",
            str(bad),
            "--source",
            "manual_json",
            "--db",
            str(tmp_path / "store.db"),
        ]
    )
    assert code == 3
    assert "error:" in capsys.readouterr().err


def test_restore_cli_invalid_file_returns_exit_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    code = main(["restore", str(bad), "--db", str(tmp_path / "store.db")])
    assert code == 3
    assert "error:" in capsys.readouterr().err


def test_serve_cli_rejects_non_loopback_without_opt_in_and_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("SONICFACET_API_TOKEN", raising=False)
    assert main(["serve", "--host", "0.0.0.0"]) == 2
    assert "allow-non-local" in capsys.readouterr().err

    assert main(["serve", "--host", "0.0.0.0", "--allow-non-local"]) == 2
    assert "SONICFACET_API_TOKEN" in capsys.readouterr().err


def test_import_invalid_json_returns_exit_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "bad.json"
    source.write_text("{not json", encoding="utf-8")
    code = main(
        [
            "import",
            str(source),
            "--source",
            "canonical_json",
            "--db",
            str(tmp_path / "store.db"),
        ]
    )
    assert code == 3
    assert "error:" in capsys.readouterr().err
