"""Every example has to run: a script that fails is a bad first impression."""
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "examples").glob("*.py"))
# This one reads standard input, so it prints nothing when there is nothing to read.
READS_STDIN = {"arabizi_lines.py"}


@pytest.mark.parametrize("script", EXAMPLES, ids=lambda path: path.name)
def test_example_runs(script, tmp_path):
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, input="", cwd=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    if script.name not in READS_STDIN:
        assert result.stdout.strip(), "the example printed nothing"
