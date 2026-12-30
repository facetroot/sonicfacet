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
