"""Exercise browser-independent relay state decisions with Node's built-in test runner."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_relay_progress_states():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is optional; run tests/test_relay.cjs when available")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, "--test", str(root / "tests/test_relay.cjs")],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
