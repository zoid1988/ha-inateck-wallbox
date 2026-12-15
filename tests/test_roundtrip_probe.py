"""Exercise the shared probe without an ESP, account or real clock."""

import os
import shutil
import subprocess
from pathlib import Path


def test_roundtrip_nonce_deadline_replay_freshness_and_rollover(tmp_path):
    root = Path(__file__).resolve().parents[1]
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required for round-trip checks"
    binary = tmp_path / "roundtrip-probe"
    subprocess.run(
        [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
         "-I", str(root / "include"), str(root / "tests/native/roundtrip_probe.cpp"),
         "-o", str(binary)],
        check=True, capture_output=True, text=True,
    )
    result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    assert result.stdout == "roundtrips=10000 device_transport=none\n"
