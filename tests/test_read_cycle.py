"""Bound the receiver's actual poll scheduling; no device or account I/O."""

import shutil
import subprocess
from pathlib import Path

import pytest

CASES = (
    "startup",
    "bounded_pair",
    "alternating_extras",
    "lost_reply",
    "reconnect",
    "expired_window",
    "sequence_ranges",
    "rollover",
)


@pytest.fixture(scope="module")
def native_read_cycle(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("read-cycle") / "read-cycle"
    compiler = shutil.which("c++")
    assert compiler, "A C++17 compiler is required"
    result = subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "include"),
            str(root / "tests/native/read_cycle.cpp"),
            "-o",
            str(binary),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return binary


@pytest.mark.parametrize("case", CASES)
def test_actual_read_cycle(native_read_cycle, case):
    result = subprocess.run(
        [str(native_read_cycle), case], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "passed " + case


def test_exported_cycle_matches_source():
    root = Path(__file__).resolve().parents[1]
    assert (root / "components/inateck_wallbox_receiver/read_cycle.h").read_bytes() == (
        root / "include/inateck_wallbox/read_cycle.hpp"
    ).read_bytes()
