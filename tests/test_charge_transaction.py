"""Compile the transport-free transaction coordinator; use no crypto or I/O."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

CASES = (
    "disabled",
    "owner_defaults",
    "policy_revoke_prepared",
    "policy_revoke_sent",
    "policy_ceiling_change",
    "same_policy_keeps_intent",
    "guard",
    "generation",
    "already",
    "ceiling",
    "limits",
    "busy",
    "lease",
    "recheck",
    "ack_only",
    "start",
    "no_power",
    "no_ack",
    "rejected",
    "correlation",
    "stop",
    "stop_stability",
    "duplicate_query",
    "current",
    "write_timeout",
    "write_failed",
    "cancel",
    "disconnect",
    "zero_and_rollover",
    "after_success",
    "all_levels",
    "cancel_prepared",
    "restart_no_replay",
    "partial_feedback",
    "interleavings",
    "spurious_completion",
    "cancel_competing_click",
    "explicit_parameters",
    "boundaries",
)


@pytest.fixture(scope="module")
def native_transaction(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("charge-transaction") / "transaction"
    compiler = os.environ.get("CXX") or shutil.which("c++")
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
            str(root / "tests/native/charge_transaction.cpp"),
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
def test_transaction_lifecycle(native_transaction, case):
    result = subprocess.run(
        [str(native_transaction), case], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "passed " + case
