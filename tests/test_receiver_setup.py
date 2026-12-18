"""Synthetic credential handoff and real C++ record validation; no devices."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from inateck_wallbox.codec import KeyMaterial, KeyRing
from inateck_wallbox.receiver_setup import (
    ReceiverSetupError,
    network_material,
    normalize_mac,
    validate_reply,
)

MAC = "000000000001"
TX = "ab" * 16
KEY = KeyMaterial(bytes(range(16)), bytes(range(16, 32)))
WIRE = "10" + KEY.key.hex() + KEY.iv.hex()


@pytest.fixture(scope="module")
def native_credentials(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("credentials") / "credentials"
    subprocess.run(
        [
            shutil.which("c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(root / "components/inateck_wallbox_receiver"),
            str(root / "tests/native/receiver_credentials.cpp"),
            "-o",
            str(binary),
        ],
        check=True,
        capture_output=True,
    )
    return binary


def run(binary, commands):
    result = subprocess.run(
        [str(binary)],
        input="\n".join(commands) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    return [row.split() for row in result.stdout.splitlines()]


def command(op="install", material=WIRE, target=MAC, transaction=TX, failure=0, busy=0):
    return f"{op} {transaction} {target} {material or '-'} {failure} {busy}"


def test_exact_network_slots_only_and_no_repr_leak():
    keys = KeyRing({0: KEY, 16: KEY, 23: KEY})
    assert network_material(keys) == WIRE + "17" + KEY.key.hex() + KEY.iv.hex()
    export = keys.export_network_material()
    export.clear()
    assert network_material(keys).startswith(WIRE)
    assert KEY.key.hex() not in repr(keys)
    with pytest.raises(ReceiverSetupError, match="receiver_material"):
        network_material(KeyRing({0: KEY}))


def test_cxx_atomic_store_restore_and_erase(native_credentials):
    rows = run(
        native_credentials,
        [
            command(),
            "reboot",
            command("inspect", ""),
            command(material="17" + WIRE[2:], failure=1),
            command("erase", ""),
            "reboot",
            command("inspect", ""),
        ],
    )
    assert rows[0][:4] == ["stored", "1", "16", "1"]
    assert rows[1][1:] == rows[0][1:]
    assert rows[2][0] == "storage_error" and rows[2][1:] == rows[0][1:]
    assert rows[3] == ["erased", "0", "16", "2", "0"]
    assert rows[4] == ["inspected", "0", "16", "2", "0"]


@pytest.mark.parametrize(
    "override,reason",
    [
        ({"target": "000000000002"}, "target_mismatch"),
        ({"transaction": "bad"}, "invalid_request"),
        ({"busy": 1}, "busy"),
        ({"material": WIRE + WIRE}, "invalid_material"),
        ({"material": "0f" + WIRE[2:]}, "invalid_material"),
        ({"material": "18" + WIRE[2:]}, "invalid_material"),
        ({"material": WIRE[:-1]}, "invalid_material"),
        ({"material": WIRE[:-1] + "z"}, "invalid_material"),
        ({"material": WIRE * 9}, "invalid_material"),
        ({"op": "pair"}, "invalid_request"),
        ({"op": "erase"}, "invalid_request"),
        ({"op": "inspect"}, "invalid_request"),
    ],
)
def test_bad_handoff_never_alters_any_active_byte(native_credentials, override, reason):
    rows = run(native_credentials, [command(), command(**override)])
    assert rows[1][0] == reason
    assert rows[0][1:] == rows[1][1:]


def test_every_network_slot_survives_cxx_record_validation(native_credentials):
    material = network_material(KeyRing({i: KEY for i in range(16, 24)}))
    rows = run(
        native_credentials,
        [command(material=material), "reboot", command("inspect", "")],
    )
    assert rows[0][:4] == ["stored", "255", "16", "1"]
    assert rows[0][1:] == rows[1][1:]


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "0" * 12,
        "f" * 12,
        "00::::0000000001",
        "000000000001/",
        "secret-error-text",
    ],
)
def test_bad_identity_is_redacted(value):
    with pytest.raises(ReceiverSetupError, match="^receiver_identity$"):
        normalize_mac(value)


def test_reply_requires_exact_transaction_target_and_result():
    reply = {
        "schema": 1,
        "request_id": TX,
        "target_mac": MAC,
        "result": "stored",
        "configured": True,
    }
    assert validate_reply(reply, TX, MAC, "install")
    assert normalize_mac("00:00:00:00:00:01") == MAC
    for field, value in [
        ("schema", True),
        ("request_id", "old"),
        ("target_mac", "000000000002"),
        ("configured", 1),
        ("result", {}),
        ("result", "private-raw-error"),
    ]:
        with pytest.raises(ReceiverSetupError):
            validate_reply({**reply, field: value}, TX, MAC, "install")
    assert KEY.key.hex() not in json.dumps(reply)
