"""Python AES oracle and synthetic frames through the actual portable C++ receiver."""

import math
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from inateck_wallbox.codec import (
    KeyMaterial,
    KeyRing,
    decode_packet,
    derive_keys,
    encode_packet,
)
from inateck_wallbox.measurements import charge_measurements

KEY, IV = bytes(range(16)), bytes(range(16, 32))
KEYS = KeyRing({0: KeyMaterial(KEY, IV), 16: KeyMaterial(KEY, IV)})


@pytest.fixture(scope="module")
def native_receiver(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("receiver") / "receiver"
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler
    result = subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "components/inateck_wallbox_receiver"),
            str(root / "tests/native/receiver_protocol.cpp"),
            "-o",
            str(binary),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return binary


def run(binary, commands):
    result = subprocess.run(
        [str(binary)],
        check=False,
        input="\n".join(commands) + "\n",
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    return [line.split() for line in result.stdout.splitlines()]


def setup():
    return [f"K 0 {KEY.hex()} {IV.hex()}", f"K 16 {KEY.hex()} {IV.hex()}", "C 1"]


def feed(frame, now):
    if len(frame) >= 25 and frame[8] in (0, 16):
        key, iv = derive_keys(KEY, IV, int.from_bytes(frame[6:8], "big"))
        cipher = frame[10 if frame[2] & 4 else 9 :]
        if len(cipher) % 16 == 0:
            decrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
            plain = decrypt.update(cipher) + decrypt.finalize()
            return f"A {now} {frame.hex()} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"
    return f"A {now} {frame.hex() or '-'} - - - -"


def packet(payload, **kwargs):
    return encode_packet(
        0x56, payload, sequence=224, nonce=123, keys=KEYS, key_id=0, **kwargs
    )


def measure(wh=30, seconds=60, state=4, layout=14, power=1800):
    value = (
        bytes([state | (128 if layout == 22 else 0)])
        + seconds.to_bytes(3, "big")
        + power.to_bytes(2, "big")
    )
    words = [2300, 1000] if layout == 14 else [2300, 2310, 2290, 1000, 123, 456]
    return value + b"".join(v.to_bytes(2, "big") for v in words) + wh.to_bytes(4, "big")


def measurement(value, state=4):
    return packet(
        b"\xc3\0" + bytes([state]) + b"\xc3\x02" + bytes([len(value)]) + value
    )


def snapshot(row):
    assert row[0] == "S"
    return {
        "accepted": int(row[1]),
        "rejected": int(row[2]),
        "missing": int(row[3]),
        "problem": bool(int(row[4])),
        "total_wh": int(row[5]),
        "values": list(map(float, row[6:])),
    }


def evidence(row):
    assert row[0] == "E"
    fields = (
        "product",
        "work",
        "permission",
        "alarm",
        "charge_access",
        "current_access",
        "offers",
        "limit",
    )
    return {
        "missing": int(row[1]),
        "stale": int(row[2]),
        "unsupported": int(row[3]),
        **{
            key: tuple(map(int, row[4 + i * 4 : 8 + i * 4]))
            for i, key in enumerate(fields)
        },
    }


def fixed_query(action, opcode, now=100, sequence=28, slot=0):
    nonce = 321
    key, iv = derive_keys(KEY, IV, nonce)
    plain = bytes([opcode]) + b"\x0f" * 15
    encrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    cipher = encrypt.update(plain) + encrypt.finalize()
    return f"{action} {now} {slot} {sequence} {nonce} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"


def metadata_query(now=100, sequence=28, slot=0):
    return fixed_query("M", 0x54, now, sequence, slot)


def info_query(now=100, sequence=28, slot=0):
    return fixed_query("I", 0x10, now, sequence, slot)


def info_payload(product=0x500021, network=1):
    return (
        b"\0"
        + product.to_bytes(4, "big")
        + b"\x12\x34\x56\x78"
        + bytes(range(1, 10))
        + bytes([network])
    )


def info_reply(payload=None, sequence=28, **kwargs):
    return encode_packet(
        0x11,
        info_payload() if payload is None else payload,
        sequence=sequence,
        nonce=73,
        keys=KEYS,
        key_id=0,
        **kwargs,
    )


@pytest.mark.parametrize("network", [0, 1, 128, 255])
def test_correlated_info_supplies_product_but_never_permission(
    native_receiver, network
):
    rows = run(
        native_receiver,
        setup()
        + [
            info_query(),
            feed(info_reply(info_payload(network=network)), 101),
            "E 101",
            "S 101",
            "H 101",
        ],
    )
    query = decode_packet(bytes.fromhex(rows[0][1]), KEYS)
    assert query.command == 0x10 and query.payload == b"" and query.sequence == 28
    assert rows[1] == ["A", "7"]
    cache = evidence(rows[2])
    assert cache["product"] == (0x500021, 101, 1, 1)
    assert cache["permission"][3] == 0 and cache["missing"] == 255 & ~1
    assert all(math.isnan(value) for value in snapshot(rows[3])["values"])
    assert rows[4] == ["H", "0", "0", "0"]


@pytest.mark.parametrize("product", [0, 0x500022, 0xFFFFFFFF])
def test_other_reported_product_is_not_coerced_to_supported_family(
    native_receiver, product
):
    rows = run(
        native_receiver,
        setup() + [info_query(), feed(info_reply(info_payload(product)), 101), "E 101"],
    )
    cache = evidence(rows[-1])
    assert cache["product"] == (product, 101, 1, 1)
    assert cache["unsupported"] & 1 and cache["permission"][3] == 0


@pytest.mark.parametrize(
    "payload",
    [info_payload()[:n] for n in range(19)]
    + [info_payload() + b"\0", b"\x01" + info_payload()[1:]],
)
def test_info_requires_the_complete_successful_observed_layout(
    native_receiver, payload
):
    rows = run(
        native_receiver,
        setup() + [info_query(), feed(info_reply(payload), 101), "E 101"],
    )
    assert rows[-2] == ["A", "1"] and evidence(rows[-1])["missing"] == 255


@pytest.mark.parametrize(
    "mode",
    ["unsolicited", "wrong_sequence", "late", "duplicate", "reconnect", "abandoned"],
)
def test_uncorrelated_info_cannot_supply_or_refresh_identity(native_receiver, mode):
    commands = setup()
    if mode != "unsolicited":
        commands += [info_query()]
    if mode == "duplicate":
        commands += [feed(info_reply(), 101)]
    if mode == "reconnect":
        commands += ["C 0", "C 1"]
    if mode == "abandoned":
        commands += ["X 28"]
    when = 2601 if mode == "late" else 200
    commands += [
        feed(info_reply(sequence=29 if mode == "wrong_sequence" else 28), when),
        f"E {when}",
    ]
    rows = run(native_receiver, commands)
    assert rows[-2] == ["A", "3"]
    cache = evidence(rows[-1])
    if mode == "duplicate":
        assert cache["product"][1] == 101
    else:
        assert cache["missing"] == 255


@pytest.mark.parametrize("now", [0, 100, 0xFFFFFF00])
def test_info_deadline_and_identity_expiry_at_rollover(native_receiver, now):
    rows = run(
        native_receiver,
        setup()
        + [
            info_query(now),
            feed(info_reply(), (now + 2500) & 0xFFFFFFFF),
            f"E {(now + 7501) & 0xFFFFFFFF}",
        ],
    )
    assert rows[1] == ["A", "7"] and evidence(rows[2])["stale"] == 1


@pytest.mark.parametrize("sequence", [0, 3, 4, 27, 32, 224, 255])
def test_info_read_rejects_nonreserved_sequences(native_receiver, sequence):
    assert run(native_receiver, setup() + [info_query(sequence=sequence)]) == [
        ["I", "-"]
    ]


def test_metadata_cannot_satisfy_info_and_info_cannot_satisfy_metadata(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [
            info_query(),
            feed(metadata_reply(), 101),
            feed(info_reply(), 102),
            metadata_query(103, 29),
            feed(info_reply(sequence=29), 104),
            feed(metadata_reply(sequence=29), 105),
            "E 105",
        ],
    )
    assert rows[1:3] == [["A", "3"], ["A", "7"]]
    assert rows[4:6] == [["A", "3"], ["A", "6"]]
    cache = evidence(rows[-1])
    assert cache["product"] == (0x500021, 102, 1, 1) and cache["permission"][3] == 0


def test_info_does_not_refresh_old_measurements_or_reply_age(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [
            feed(measurement(measure()), 0),
            info_query(59000),
            feed(info_reply(), 59001),
            "S 60001",
            "H 60001",
        ],
    )
    assert rows[-3] == ["A", "7"]
    assert all(math.isnan(value) for value in snapshot(rows[-2])["values"])
    assert rows[-1] == ["H", "1", "0", "60001"]


def metadata_reply(payload=b"\0\xc2\x0f\xa0\xc2\x0a\xa1", sequence=28, **kwargs):
    return encode_packet(
        0x55, payload, sequence=sequence, nonce=73, keys=KEYS, key_id=0, **kwargs
    )


def telemetry_query(now=100, sequence=0):
    nonce = 321
    key, iv = derive_keys(KEY, IV, nonce)
    plain = b"\x52\xc3\0\xc3\x02\xc2\x0a\x2a\xc3\x10\xc3\x0a" + b"\x04" * 4
    encrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    cipher = encrypt.update(plain) + encrypt.finalize()
    return f"R {now} 0 {sequence} {nonce} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"


def test_metadata_timeout_does_not_hold_the_next_telemetry_request(native_receiver):
    telemetry = encode_packet(
        0x53, b"\0\xc3\0\x01", sequence=0, nonce=73, keys=KEYS, key_id=0
    )
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(),
            telemetry_query(2601),
            feed(metadata_reply(), 2602),
            feed(telemetry, 2603),
            "E 2603",
        ],
    )
    assert rows[1][0] == "R" and rows[1][1] != "-"
    assert rows[2:4] == [["A", "3"], ["A", "0"]]
    cache = evidence(rows[-1])
    assert cache["work"] == (1, 2603, 1, 1) and cache["missing"] & (16 | 32) == 16 | 32


def test_pending_telemetry_cannot_be_replaced_or_satisfied_by_metadata(native_receiver):
    telemetry = encode_packet(
        0x53, b"\0\xc3\0\x01", sequence=0, nonce=73, keys=KEYS, key_id=0
    )
    rows = run(
        native_receiver,
        setup()
        + [
            telemetry_query(),
            metadata_query(101),
            feed(metadata_reply(sequence=0), 102),
            feed(telemetry, 103),
            "E 103",
        ],
    )
    assert rows[1:4] == [["M", "-"], ["A", "3"], ["A", "0"]]
    assert evidence(rows[-1])["missing"] == 255 & ~2


def test_metadata_query_and_reply_supply_access_only(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [metadata_query(), feed(metadata_reply(), 101), "E 101", "S 101", "H 101"],
    )
    query = decode_packet(bytes.fromhex(rows[0][1]), KEYS)
    assert query.command == 0x54 and query.payload == b"" and query.sequence == 28
    assert rows[1] == ["A", "6"]
    cache, readings = evidence(rows[2]), snapshot(rows[3])
    assert cache["charge_access"] == (1, 101, 1, 1)
    assert cache["current_access"] == (1, 101, 1, 1)
    assert cache["missing"] == 255 & ~(16 | 32)
    assert all(math.isnan(value) for value in readings["values"])
    assert rows[-1] == ["H", "0", "0", "0"]


@pytest.mark.parametrize("sequence", [0, 3, 4, 27, 32, 224, 255])
def test_metadata_query_rejects_nonreserved_sequences(native_receiver, sequence):
    assert run(native_receiver, setup() + [metadata_query(sequence=sequence)]) == [
        ["M", "-"]
    ]


@pytest.mark.parametrize(
    "mode",
    ["unsolicited", "wrong_sequence", "late", "duplicate", "reconnect", "abandoned"],
)
def test_unrelated_metadata_cannot_supply_or_refresh_access(native_receiver, mode):
    commands = setup()
    if mode != "unsolicited":
        commands += [metadata_query()]
    if mode == "duplicate":
        commands += [feed(metadata_reply(), 101)]
    if mode == "reconnect":
        commands += ["C 0", "C 1"]
    if mode == "abandoned":
        commands += ["X 28"]
    when = 2601 if mode == "late" else 200
    seq = 29 if mode == "wrong_sequence" else 28
    commands += [feed(metadata_reply(sequence=seq), when), f"E {when}"]
    rows = run(native_receiver, commands)
    assert rows[-2] == ["A", "3"]
    cache = evidence(rows[-1])
    if mode == "duplicate":
        assert cache["charge_access"][1] == 101
    else:
        assert cache["missing"] == 255


@pytest.mark.parametrize("now", [0, 100, 0xFFFFFF00])
def test_metadata_deadline_and_rollover(native_receiver, now):
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(now),
            feed(metadata_reply(), (now + 2500) & 0xFFFFFFFF),
            f"E {(now + 7501) & 0xFFFFFFFF}",
        ],
    )
    assert rows[1] == ["A", "6"]
    assert evidence(rows[2])["stale"] == 16 | 32


@pytest.mark.parametrize(
    "payload", [b"", b"\x01", b"\0\xc2", b"\0\xc2\x0f", b"\0\xc2\x0f\xa0\xc2\x0f\xa0"]
)
def test_bad_metadata_revokes_access_atomically(native_receiver, payload):
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(),
            feed(metadata_reply(), 101),
            metadata_query(102, 29),
            feed(metadata_reply(payload, 29), 103),
            "E 103",
        ],
    )
    assert rows[-2] == ["A", "1"]
    assert evidence(rows[-1])["missing"] == 255


def test_metadata_replacement_revokes_omitted_access(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(),
            feed(metadata_reply(), 101),
            metadata_query(102, 29),
            feed(metadata_reply(b"\0\xc2\x0f\x80", 29), 103),
            "E 103",
        ],
    )
    cache = evidence(rows[-1])
    assert cache["charge_access"] == (0, 103, 1, 1)
    assert cache["current_access"] == (0, 103, 1, 1)
    assert cache["unsupported"] == 16 | 32


@pytest.mark.parametrize("count", [2, 4, 8])
def test_terminal_zero_metadata_records_do_not_grant_missing_access(
    native_receiver, count
):
    payload = b"\0\xc2\x0f\xa0" + b"\0" * count
    rows = run(
        native_receiver,
        setup() + [metadata_query(), feed(metadata_reply(payload), 101), "E 101"],
    )
    assert rows[-2] == ["A", "6"]
    cache = evidence(rows[-1])
    assert cache["charge_access"] == (1, 101, 1, 1)
    assert cache["current_access"] == (0, 101, 1, 1)
    assert cache["product"][3] == cache["permission"][3] == 0


@pytest.mark.parametrize("tail", [b"\0", b"\0\x01", b"\0\0\xc2\x0a\xa1"])
def test_ambiguous_metadata_tail_is_rejected_without_partial_access(
    native_receiver, tail
):
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(),
            feed(metadata_reply(b"\0\xc2\x0f\xa0" + tail), 101),
            "E 101",
        ],
    )
    assert rows[-2] == ["A", "1"] and evidence(rows[-1])["missing"] == 255


def test_metadata_does_not_refresh_telemetry_or_reuse_read_reply(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [
            feed(measurement(measure()), 0),
            metadata_query(59000),
            feed(metadata_reply(), 59001),
            "S 60001",
            "E 60001",
            "H 60001",
        ],
    )
    assert rows[-4] == ["A", "6"]
    assert all(math.isnan(value) for value in snapshot(rows[-3])["values"])
    assert evidence(rows[-2])["stale"] & 2
    assert rows[-1] == ["H", "1", "0", "60001"]


def test_telemetry_reply_cannot_consume_metadata_request(native_receiver):
    unrelated = encode_packet(
        0x53, b"\0\xc3\0\x01", sequence=28, nonce=73, keys=KEYS, key_id=0
    )
    rows = run(
        native_receiver,
        setup()
        + [
            metadata_query(),
            feed(unrelated, 101),
            feed(metadata_reply(), 102),
            "E 102",
        ],
    )
    assert rows[1:3] == [["A", "3"], ["A", "6"]]
    assert evidence(rows[-1])["work"][3] == 0


def test_real_receiver_supplies_only_observed_preflight_fields(native_receiver):
    payload = bytes.fromhex("C30001 C20A03E8 C3100703025803E80640 C30A0100")
    rows = run(
        native_receiver, setup() + [feed(packet(payload), 100), "E 100", "E 5101"]
    )
    assert rows[0] == ["A", "0"]
    live, stale = map(evidence, rows[1:])
    assert (
        live["missing"] == 1 | 4 | 16 | 32
    )  # No fabricated identity/permission/access.
    assert live["work"] == (1, 100, 1, 1)
    assert live["offers"] == (1 | 4 | 16, 100, 1, 1)
    assert live["alarm"] == (0, 100, 1, 1) and live["limit"] == (10, 100, 1, 1)
    assert stale["stale"] == 2 | 8 | 64 | 128


@pytest.mark.parametrize("group", [1, 2, 255])
def test_alarm_bits_are_not_whitelisted_for_start(native_receiver, group):
    payload = bytes.fromhex("C30A0601") + bytes([group]) + bytes.fromhex("00000200")
    live = evidence(
        run(native_receiver, setup() + [feed(packet(payload), 100), "E 100"])[-1]
    )
    assert live["alarm"] == (1, 100, 1, 1) and live["unsupported"] & 8


@pytest.mark.parametrize(
    "suffix",
    [
        "C310050202580258",  # Duplicate offered level.
        "C31003010546",  # Fractional/unknown offered level.
        "C30A0B0201000000000100000000",  # Duplicate alarm group.
    ],
)
def test_malformed_policy_revokes_control_evidence_without_partial_telemetry(
    native_receiver, suffix
):
    initial = packet(bytes.fromhex("C30001 C20A03E8"))
    malformed = packet(bytes.fromhex("C30004 " + suffix))
    rows = run(
        native_receiver,
        setup() + [feed(initial, 100), feed(malformed, 101), "E 101", "S 101"],
    )
    assert rows[1] == ["A", "1"]
    assert evidence(rows[2])["missing"] == 255
    assert snapshot(rows[3])["values"][0] == 1


def test_fractional_limit_is_not_truncated_into_control_permission(native_receiver):
    rows = run(
        native_receiver,
        setup() + [feed(packet(bytes.fromhex("C20A0546")), 100), "E 100", "S 100"],
    )
    assert evidence(rows[1])["limit"][3] == 0
    assert snapshot(rows[2])["values"][4] == 13.5


def test_c302_and_unrelated_frames_do_not_fill_or_refresh_control_work(native_receiver):
    rows = run(
        native_receiver,
        setup() + [feed(packet(b"\xc3\x02\x0e" + measure()), 100), "E 100"],
    )
    assert evidence(rows[-1])["missing"] & 2
    rows = run(
        native_receiver,
        setup()
        + [
            feed(packet(bytes.fromhex("C30001")), 100),
            feed(packet(bytes.fromhex("2A17")), 5000),
            "E 5101",
            "C 0",
            "C 1",
            "E 5102",
        ],
    )
    assert evidence(rows[2])["stale"] & 2
    assert evidence(rows[-1])["missing"] == 255


@pytest.mark.parametrize("layout", [14, 22])
@pytest.mark.parametrize("now", [0, 1000, 0xFFFFFF00])
def test_real_receiver_decodes_fields_and_expires_at_rollover(
    native_receiver, layout, now
):
    value = measure(layout=layout)
    frame = measurement(value)
    parsed = charge_measurements(value)
    rows = run(
        native_receiver,
        setup() + [feed(frame, now), f"S {now}", f"S {(now + 60001) & 0xFFFFFFFF}"],
    )
    assert rows[0] == ["A", "0"]
    live, stale = map(snapshot, rows[1:])
    assert live["values"][:4] == [
        4,
        parsed["power_w"],
        max(parsed["voltage_fields_v"]),
        parsed["current_fields_a"][0],
    ]
    assert live["total_wh"] == 0 and live["problem"]
    assert all(math.isnan(x) for x in stale["values"])


@pytest.mark.parametrize(
    "user_index,rtc", [(None, None), (7, None), (None, b"1234"), (255, b"1234")]
)
def test_optional_header_fields_do_not_shift_measurements(
    native_receiver, user_index, rtc
):
    frame = packet(
        b"\xc3\0\x04\xc2\x0a\x05\x14\x2a\x97", user_index=user_index, rtc=rtc
    )
    row = snapshot(run(native_receiver, setup() + [feed(frame, 1000), "S 1000"])[-1])
    assert row["values"][0] == 4 and row["values"][4:6] == [13, -23]


def test_only_fixed_read_request_is_constructed_and_reply_is_correlated(
    native_receiver,
):
    nonce, seq = 321, 17
    key, iv = derive_keys(KEY, IV, nonce)
    plain = b"\x52\xc3\0\xc3\x02\xc2\x0a\x2a\xc3\x10\xc3\x0a" + bytes([4]) * 4
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    cipher = enc.update(plain) + enc.finalize()
    request = (
        f"R 1000 0 {seq} {nonce} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"
    )
    payload = b"\0\xc3\0\x04"
    reply = encode_packet(0x53, payload, sequence=seq, nonce=123, keys=KEYS, key_id=0)
    wrong = encode_packet(
        0x53, payload, sequence=seq + 1, nonce=123, keys=KEYS, key_id=0
    )
    rows = run(
        native_receiver,
        setup() + [request, feed(wrong, 1100), feed(reply, 1200), feed(reply, 1300)],
    )
    decoded = decode_packet(bytes.fromhex(rows[0][1]), KEYS)
    assert (
        decoded.command == 0x52
        and decoded.payload == b"\xc3\0\xc3\x02\xc2\x0a\x2a\xc3\x10\xc3\x0a"
    )
    assert rows[1:] == [["A", "3"], ["A", "0"], ["A", "3"]]
    rows = run(native_receiver, setup() + [request, feed(reply, 13001)])
    assert rows[-1] == ["A", "3"]


@pytest.mark.parametrize(
    "payload",
    [
        b"\xc3\0\x04\xc3\0\x04",
        b"\xc3\0\xff",
        b"\xc2\x0a\x10\x01",
        b"\xc3\0\x04\x55",
        b"\xc3\x02\x0e\x04",
        b"\xc3\0",
    ],
)
def test_malformed_tags_cannot_partially_publish_or_refresh(native_receiver, payload):
    rows = run(native_receiver, setup() + [feed(packet(payload), 1000), "S 1000"])
    assert rows[0] == ["A", "1"]
    state = snapshot(rows[-1])
    assert state["accepted"] == 0 and all(math.isnan(x) for x in state["values"])


def test_unknown_key_crc_corruption_and_disconnect_do_not_create_readings(
    native_receiver,
):
    frame = measurement(measure())
    no_key = run(native_receiver, ["C 1", feed(frame, 1000), "S 1000"])
    assert no_key[0] == ["A", "2"] and snapshot(no_key[1])["accepted"] == 0
    broken = bytearray(frame)
    broken[4] ^= 1
    rows = run(
        native_receiver,
        setup() + [feed(bytes(broken), 1000), "C 0", feed(frame, 2000), "S 2000"],
    )
    assert rows[:2] == [["A", "1"], ["A", "4"]]
    assert all(math.isnan(x) for x in snapshot(rows[-1])["values"])


def test_energy_progress_duplicate_summary_jump_and_new_epoch(native_receiver):
    commands = setup()
    for now, frame in [
        (1000, measurement(measure(0, 0))),
        (61000, measurement(measure(30, 60))),
        (62000, measurement(measure(30, 60))),
        (65000, measurement(measure(350, 61, 5), 5)),
        (66000, packet(b"\xc3\0\x04")),
        (67000, measurement(measure(0, 1))),
    ]:
        commands += [feed(frame, now), f"S {now}"]
    snapshots = [
        snapshot(row) for row in run(native_receiver, commands) if row[0] == "S"
    ]
    assert [s["total_wh"] for s in snapshots] == [0, 30, 30, 30, 30, 30]
    assert math.isnan(snapshots[3]["values"][7]) and snapshots[3]["problem"]
    assert snapshots[-1]["values"][7] == 0.03 and snapshots[-1]["problem"]


def test_unrelated_valid_reply_does_not_refresh_other_fields(native_receiver):
    rows = run(
        native_receiver,
        setup()
        + [
            feed(measurement(measure()), 1000),
            feed(packet(b"\xc2\x0a\x05\x14"), 60000),
            "S 62000",
        ],
    )
    state = snapshot(rows[-1])
    assert state["values"][4] == 13
    assert all(math.isnan(state["values"][i]) for i in [0, 1, 2, 3, 5, 6, 7, 8])


def test_exported_helpers_match_the_reviewed_sources():
    root = Path(__file__).resolve().parents[1]
    for name in ("energy_step", "ble_write_gate", "aes_cbc_probe"):
        assert (
            root / "components/inateck_wallbox_receiver" / (name + ".h")
        ).read_bytes() == (
            root / "include/inateck_wallbox" / (name + ".hpp")
        ).read_bytes()


def test_every_truncation_and_invalid_header_preserves_previous_timestamp(
    native_receiver,
):
    frame = measurement(measure())
    broken_frames = [frame[:i] for i in range(len(frame))]
    for index, value in [(0, 0), (1, 0xC0), (2, 0x61), (8, 24), (8, 255)]:
        broken = bytearray(frame)
        broken[index] = value
        broken_frames.append(bytes(broken))
    rows = run(
        native_receiver,
        setup()
        + [feed(frame, 0)]
        + [feed(broken, 59999) for broken in broken_frames]
        + ["S 60001"],
    )
    assert rows[0] == ["A", "0"]
    assert all(row == ["A", "1"] for row in rows[1:-1])
    state = snapshot(rows[-1])
    assert state["accepted"] == 1
    assert state["rejected"] == len(broken_frames)
    assert all(math.isnan(value) for value in state["values"])


@pytest.mark.parametrize(
    "value,state",
    [
        (measure(state=4), 5),  # Conflicting C300/C302.
        (measure(layout=22)[0:1].replace(b"\x84", b"\x04") + measure(layout=22)[1:], 4),
        (measure(power=25001), 4),
        (measure(wh=1000, seconds=1), 4),
        (measure()[:6] + (5001).to_bytes(2, "big") + measure()[8:], 4),
        (measure()[:8] + (4001).to_bytes(2, "big") + measure()[10:], 4),
    ],
)
def test_contradictions_and_implausible_measurements_are_atomic(
    native_receiver, value, state
):
    rows = run(native_receiver, setup() + [feed(measurement(value, state), 0), "S 0"])
    assert rows[0] == ["A", "1"]
    assert all(math.isnan(v) for v in snapshot(rows[-1])["values"])


def test_checkpoint_restore_retains_total_but_never_restores_live_values(
    native_receiver,
):
    commands = setup() + [
        feed(measurement(measure(0, 0)), 0),
        feed(measurement(measure(30, 60)), 60000),
        "S 60000",
        "B",
        *setup(),
        "S 0",
        feed(measurement(measure(30, 60)), 1000),
        "S 1000",
    ]
    states = [snapshot(row) for row in run(native_receiver, commands) if row[0] == "S"]
    assert [s["total_wh"] for s in states] == [30, 30, 30]
    assert [s["problem"] for s in states] == [False, True, True]
    assert all(math.isnan(v) for v in states[1]["values"])
    assert states[2]["values"][7] == 0.03


def test_notification_in_network_slot_uses_only_configured_material(native_receiver):
    frame = encode_packet(
        0x56, b"\xc3\0\x01", sequence=1, nonce=73, keys=KEYS, key_id=16
    )
    rows = run(native_receiver, setup() + [feed(frame, 0), "S 0"])
    assert rows[0] == ["A", "0"]
    assert snapshot(rows[-1])["values"][0] == 1


def test_lost_reply_allows_retry_but_does_not_invent_response(native_receiver):
    nonce, seq = 321, 17
    key, iv = derive_keys(KEY, IV, nonce)
    plain = b"\x52\xc3\0\xc3\x02\xc2\x0a\x2a\xc3\x10\xc3\x0a" + bytes([4]) * 4
    encrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    cipher = encrypt.update(plain) + encrypt.finalize()
    args = f"0 {seq} {nonce} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"
    rows = run(
        native_receiver,
        setup() + [f"R 0 {args}", f"R 12000 {args}", "S 12000", f"R 12001 {args}"],
    )
    assert rows[0][1] != "-" and rows[1] == ["R", "-"] and rows[3][1] != "-"
    assert all(math.isnan(v) for v in snapshot(rows[2])["values"])


@pytest.mark.parametrize(
    "current,value",
    [(True, v) for v in [6, 8, 10, 13, 16, 20, 24, 32]] + [(False, 0), (False, 1)],
)
def test_fixed_control_encoder_interoperates_with_supplied_synthetic_material(
    native_receiver, current, value
):
    from inateck_wallbox.control import encode_charge_request, encode_current_request

    nonce, seq = 321, 7
    expected = (
        encode_current_request(value, sequence=seq, nonce=nonce, keys=KEYS)
        if current
        else encode_charge_request(
            bool(value),
            product_code="00500021",
            descriptor=0x20,
            sequence=seq,
            nonce=nonce,
            keys=KEYS,
        )
    )
    key, iv = derive_keys(KEY, IV, nonce)
    cipher = expected[10:]
    decrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    plain = decrypt.update(cipher) + decrypt.finalize()
    command = f"W 0 {int(current)} {value} 16 {seq} {nonce} {key.hex()} {iv.hex()} {plain.hex()} {cipher.hex()}"
    rows = run(native_receiver, setup() + [command])
    assert bytes.fromhex(rows[0][1]) == expected


def test_ack_does_not_refresh_telemetry_or_energy(native_receiver):
    ack = encode_packet(0x51, b"\0", sequence=7, nonce=123, keys=KEYS, key_id=0)
    rows = run(
        native_receiver,
        setup() + [feed(measurement(measure()), 0), feed(ack, 59999), "S 60001"],
    )
    assert rows[1] == ["A", "5"]
    state = snapshot(rows[-1])
    assert state["accepted"] == 1
    assert all(math.isnan(v) for v in state["values"])
