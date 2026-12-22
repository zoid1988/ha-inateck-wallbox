"""Actual normalized evidence cache and command guard, no account or radio."""

import shutil
import subprocess
from pathlib import Path

import pytest

CASES = (
    "ready",
    "missing_identity",
    "denied_permission",
    "read_only_descriptor",
    "metadata_replacement",
    "zero_metadata_tail",
    "malformed_metadata_tail",
    "bad_metadata",
    "unknown_descriptor",
    "bad_offers",
    "subset",
    "fractional_limit",
    "alarm",
    "bad_alarms",
    "stale",
    "generation",
    "future_and_wrap",
    "dispatch_recheck",
)


@pytest.fixture(scope="module")
def native_evidence(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("preflight-evidence") / "evidence"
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
            str(root / "tests/native/preflight_evidence.cpp"),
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
def test_real_preflight_cache_and_guard(native_evidence, case):
    result = subprocess.run(
        [str(native_evidence), case], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "passed " + case


def test_exported_evidence_matches_source():
    root = Path(__file__).resolve().parents[1]
    source = (root / "include/inateck_wallbox/preflight_evidence.hpp").read_text()
    assert (
        root / "components/inateck_wallbox_receiver/preflight_evidence.h"
    ).read_text() == source.replace(
        '"charge_transaction.hpp"', '"charge_transaction.h"'
    )
