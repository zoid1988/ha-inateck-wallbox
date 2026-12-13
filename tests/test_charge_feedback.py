"""Offline feedback checks: ACK, fresh device state and disconnect are separate."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from inateck_wallbox.codec import ProtocolError, decode_packet, encode_packet
from inateck_wallbox.diagnostics import parse_diagnostics, parse_set_acknowledgement


@pytest.fixture(scope="module")
def feedback_binary(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("charge-feedback") / "feedback"
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required for feedback checks"
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
                    "-I", str(root / "include"), str(root / "tests/native/charge_feedback.cpp"),
                    "-o", str(binary)], check=True, capture_output=True, text=True)
    return binary


def evaluate(binary, command):
    process = subprocess.run([str(binary)], input=command + "\n", text=True,
                             capture_output=True, check=True)
    return tuple(bool(int(v)) for v in process.stdout.split())


@pytest.mark.parametrize("code", [0, 1, 7, 255])
def test_set_result_preserves_unknown_details(keys, code):
    packet = decode_packet(encode_packet(0x51, bytes([code]) + b"\x12\x34",
        sequence=7, nonce=123, keys=keys), keys)
    result = parse_set_acknowledgement(packet)
    assert result == {"result_code": code, "unparsed_tail": b"\x12\x34"}
    assert not any("state" in k for k in result)


@pytest.mark.parametrize("command,payload", [(0x51, b""), (0x53, b"\x00"), (0x56, b"\xc2\x0f\x00")])
def test_non_ack_or_missing_result_is_rejected(keys, command, payload):
    packet = decode_packet(encode_packet(command, payload, sequence=7, nonce=123, keys=keys), keys)
    with pytest.raises(ProtocolError):
        parse_set_acknowledgement(packet)


@pytest.mark.parametrize("start", [False, True])
@pytest.mark.parametrize("ack", [-1, 0])
def test_only_fresh_target_state_confirms(feedback_binary, start, ack):
    state = 4 if start else 5
    assert evaluate(feedback_binary, f"F {int(start)} 1 {ack} {state} 1000 1001") == (True, True)
    assert evaluate(feedback_binary, f"F {int(start)} 1 {ack} 255 1000 1001") == (False, False)


@pytest.mark.parametrize("start", [False, True])
@pytest.mark.parametrize("ack", [1, 7, 255])
def test_explicit_rejection_blocks_confirmation_even_with_target_state(feedback_binary, start, ack):
    state = 4 if start else 5
    assert evaluate(feedback_binary, f"F {int(start)} 1 {ack} {state} 1000 1001") == (True, False)


@pytest.mark.parametrize("start", [False, True])
@pytest.mark.parametrize("sent,seen", [(1000, 999), (1000, 1000), (0, 1001), (1000, 0)])
def test_missing_or_preexisting_state_does_not_confirm(feedback_binary, start, sent, seen):
    state = 4 if start else 5
    assert evaluate(feedback_binary, f"F {int(start)} 1 0 {state} {sent} {seen}") == (False, False)


@pytest.mark.parametrize("start", [False, True])
def test_disconnect_aborts_without_success(feedback_binary, start):
    state = 4 if start else 5
    assert evaluate(feedback_binary, f"F {int(start)} 0 0 {state} 1000 1001") == (True, False)


@pytest.mark.parametrize("start", [False, True])
def test_feedback_clock_rollover(feedback_binary, start):
    state = 4 if start else 5
    assert evaluate(feedback_binary, f"F {int(start)} 1 0 {state} {2**32-256} 50") == (True, True)
    assert evaluate(feedback_binary, f"F {int(start)} 1 0 {state} 50 {2**32-256}") == (False, False)


@pytest.mark.parametrize("start", [False, True])
def test_wire_ack_needs_matching_request_and_fresh_c300(feedback_binary, keys, start):
    expected_sequence, sent_at = 7, 1000
    wrong = decode_packet(encode_packet(0x51, b"\x00", sequence=6, nonce=123, keys=keys), keys)
    right = decode_packet(encode_packet(0x51, b"\x00", sequence=7, nonce=124, keys=keys), keys)
    assert not evaluate(feedback_binary, f"A 1 {sent_at} {wrong.sequence} {expected_sequence}")[0]
    assert evaluate(feedback_binary, f"A 1 {sent_at} {right.sequence} {expected_sequence}")[0]
    result = parse_set_acknowledgement(right)["result_code"]
    assert evaluate(feedback_binary, f"F {int(start)} 1 {result} 255 {sent_at} 1001") == (False, False)
    target = 4 if start else 5
    state_packet = decode_packet(encode_packet(0x56, b"\xc3\x00" + bytes([target]),
        sequence=224, nonce=125, keys=keys), keys)
    state = parse_diagnostics(state_packet)["tags"][0]["work_state_code"]
    assert evaluate(feedback_binary, f"F {int(start)} 1 {result} {state} {sent_at} 1001") == (True, True)


@pytest.mark.parametrize("pending,sent,received,expected", [
    (0, 1000, 7, 7), (1, 0, 7, 7), (1, 1000, 6, 7), (0, 0, 7, 7),
])
def test_reply_without_matching_pending_request_is_ignored(feedback_binary, pending, sent, received, expected):
    assert evaluate(feedback_binary, f"A {pending} {sent} {received} {expected}") == (False,)
