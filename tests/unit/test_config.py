from pathlib import Path

import pytest

from sonicfacet.config import default_data_dir, default_database_path


def test_default_paths_use_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("HOME", "/home/tester")

    assert default_data_dir() == Path("/home/tester/.local/share/sonicfacet")
    assert default_database_path() == Path("/home/tester/.local/share/sonicfacet/sonicfacet.db")


def test_default_paths_respect_xdg_data_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    assert default_data_dir() == tmp_path / "sonicfacet"
    assert default_database_path() == tmp_path / "sonicfacet" / "sonicfacet.db"
