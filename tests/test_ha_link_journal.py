"""Evaluate outage evidence without HA, credentials, radio or a real clock."""

import os
import shutil
import subprocess
from pathlib import Path


def test_ha_outage_snapshots_callbacks_duration_and_rollover(tmp_path):
    root = Path(__file__).resolve().parents[1]
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required for outage journal checks"
    binary = tmp_path / "ha-link-journal"
    subprocess.run(
        [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
         "-I", str(root / "include"), str(root / "tests/native/ha_link_journal.cpp"),
         "-o", str(binary)],
        check=True, capture_output=True, text=True,
    )
    result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    assert result.stdout == "journal_episodes=10000 device_transport=none\n"
