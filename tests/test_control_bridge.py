"""Native adapter tests with a typed fake transport, no application packets."""

import shutil
import subprocess
from pathlib import Path

import pytest

CASES = (
    "locked",
    "owner_disabled",
    "policy_revocation",
    "policy_dispatch_recheck",
    "start",
    "same_id",
    "identity",
    "late_callback",
    "disconnect",
    "no_ack",
    "write_timeout",
    "cancel",
    "enqueue_failure",
    "no_frame",
    "read_timeout",
    "restart",
)


@pytest.fixture(scope="module")
def bridge_binary(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    path = tmp_path_factory.mktemp("control-bridge") / "bridge"
    result = subprocess.run(
        [
            shutil.which("c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "include"),
            str(root / "tests/native/control_bridge.cpp"),
            "-o",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return path


@pytest.mark.parametrize("case", CASES)
def test_native_bridge(bridge_binary, case):
    result = subprocess.run(
        [str(bridge_binary), case], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "passed " + case


def test_exported_bridge_matches_sources():
    root = Path(__file__).resolve().parents[1]
    for stem in ("control_bridge", "charge_transaction"):
        original = (
            (root / f"include/inateck_wallbox/{stem}.hpp")
            .read_text()
            .replace('"ble_write_gate.hpp"', '"ble_write_gate.h"')
            .replace('"charge_transaction.hpp"', '"charge_transaction.h"')
        )
        assert (
            root / f"components/inateck_wallbox_receiver/{stem}.h"
        ).read_text() == original
