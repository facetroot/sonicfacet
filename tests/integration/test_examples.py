import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent


def test_sdk_quickstart_example_runs() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples" / "sdk_quickstart.py")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "import: accepted=6, duplicates=1, rejected=1" in result.stdout
    assert "profile: snapshot=1, algorithm=profile-baseline-v2" in result.stdout
    assert "restore: events=6, overrides=1, profile_snapshots=1" in result.stdout
