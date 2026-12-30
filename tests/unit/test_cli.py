import pytest

from sonicfacet import __version__
from sonicfacet.cli import main


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_arguments_returns_success() -> None:
    assert main([]) == 0
