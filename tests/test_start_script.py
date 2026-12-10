import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/start.sh"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="bash is not installed")


def run(*args, env=None):
    return subprocess.run([BASH, str(SCRIPT), *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=env, timeout=30)


def test_start_script_is_executable_and_parses():
    assert os.access(SCRIPT, os.X_OK)
    assert subprocess.run([BASH, "-n", str(SCRIPT)]).returncode == 0


def test_help_lists_the_options():
    result = run("--help")
    assert result.returncode == 0
    for option in ("--offline", "--no-start", "--no-browser", "--port", "--check"):
        assert option in result.stdout


@pytest.mark.parametrize("args", [("--bogus",), ("--port",), ("--port", "abc"), ("--port", "70000")])
def test_rejects_bad_options_before_doing_anything(args):
    result = run(*args)
    assert result.returncode == 2
    assert "[1/4]" not in result.stdout


def test_missing_uv_stops_with_install_instructions(tmp_path):
    # Only dirname is on PATH, so uv can't be found and nothing is installed.
    (tmp_path / "dirname").symlink_to(shutil.which("dirname"))
    result = run("--no-start", env={"PATH": str(tmp_path), "HOME": str(tmp_path)})
    assert result.returncode == 1
    assert "uv is not installed" in result.stderr
    assert "https://astral.sh/uv/install.sh" in result.stderr
