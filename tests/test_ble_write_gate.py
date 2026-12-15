"""Exercise the shared C++ arbiter without a BLE stack, account or device."""

import os
import shutil
import subprocess
from pathlib import Path


def test_ble_write_ownership_timeouts_reconnect_and_rollover(tmp_path):
    root = Path(__file__).resolve().parents[1]
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required for BLE arbitration checks"
    binary = tmp_path / "ble-write-gate"
    subprocess.run(
        [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
         "-I", str(root / "include"), str(root / "tests/native/ble_write_gate.cpp"),
         "-o", str(binary)],
        check=True, capture_output=True, text=True,
    )
    result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    assert result.stdout == "gate_interleavings=10000 device_transport=none\n"
