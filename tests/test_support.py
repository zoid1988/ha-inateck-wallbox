import json

import pytest

from inateck_wallbox.codec import KeyRing, ProtocolError, encode_packet
from inateck_wallbox.support import build_diagnostic_report


def frame(keys, command, payload):
    return encode_packet(command, payload, sequence=7, nonce=123, keys=keys, user_index=1)


def test_counts_verified_packets_and_failures_without_values(keys):
    measurement = b"\x04\x00\x00\x3c\x07\x08\x08\xfc\x03\x0f\x00\x00\x00\x1e"
    packets = [frame(keys, 0x53, b"\x00\xc3\x00\x04\xc3\x02\x0e" + measurement),
               frame(keys, 0x51, b"\x00"), frame(keys, 0x51, b"\x07"), b"malformed"]
    report = build_diagnostic_report(packets, keys)
    assert (report["frames_seen"], report["frames_decoded"], report["decode_failures"]) == (4, 3, 1)
    assert report["commands"]["read_tags_reply"] == 1
    assert report["work_states"]["charging"] == 1
    assert report["measurement_layouts"] == {"14": 1, "22": 0}
    assert report["set_ack_results"] == {"zero": 1, "nonzero": 1}
    assert report["read_reply_results"] == {"zero": 1, "nonzero": 0}
    assert not report["limit_reached"]


@pytest.mark.parametrize("command,payload,field", [
    (0x51, b"", "set_ack_parse_failures"),
    (0x56, b"\xc3", "diagnostic_parse_failures"),
    (0x56, b"\xc3\x02\x01\x04", "measurement_parse_failures"),
])
def test_malformed_payloads_counted_without_exception_text(keys, command, payload, field):
    report = build_diagnostic_report([frame(keys, command, payload)], keys)
    assert report[field] == 1
    assert report["decode_failures"] == 0


def test_unknown_values_and_credential_shaped_strings_never_reach_output(keys):
    secret = b"SYNTHETIC_ACCOUNT_PASSWORD_7f1a"
    packets = [
        frame(keys, 0x55, secret),  # Opaque metadata content is not exported.
        frame(keys, 0x51, b"\x00" + secret),
        frame(keys, 0x53, b"\x01" + secret),
        frame(keys, 0x56, b"\xc2\x99" + secret),
        secret, secret.decode(), {"account": secret.decode()},
    ]
    report = build_diagnostic_report(packets, keys)
    encoded = json.dumps(report)
    for value in (secret.decode(), secret.hex(), packets[0].hex(), repr(keys)):
        assert value not in encoded
    assert report["unknown_tag_tails"] == 1
    assert report["decode_failures"] == 3
    forbidden = {"payload", "raw_value_hex", "key_id", "nonce", "sequence", "user_index",
                 "account", "password", "device_id", "address", "error_message"}
    assert not forbidden.intersection(report)
    assert report["read_reply_results"] == {"zero": 0, "nonzero": 1}


def test_no_input_past_limit_is_consumed(keys):
    def bounded():
        yield frame(keys, 0x56, b"\xc3\x00\x05")
        raise AssertionError("Input must not be consumed past the selected limit")
    report = build_diagnostic_report(bounded(), keys, max_frames=1)
    assert report["frames_seen"] == 1 and report["limit_reached"]
    assert report["work_states"]["paused"] == 1


def test_key_provider_error_text_is_not_exported(keys):
    class UnavailableKeys(KeyRing):
        def temporary(self, key_id, nonce):
            raise ProtocolError("SYNTHETIC_PRIVATE_ERROR_DETAILS")
    report = build_diagnostic_report([frame(keys, 0x56, b"\xc3\x00\x04")], UnavailableKeys({}))
    assert report["decode_failures"] == 1
    assert "SYNTHETIC_PRIVATE_ERROR_DETAILS" not in json.dumps(report)


@pytest.mark.parametrize("limit", [True, False, 0, -1, 4097, 1.5, "1", None])
def test_invalid_limit_rejected_before_consuming_input(keys, limit):
    def never():
        raise AssertionError("Invalid options must not consume input")
        yield
    with pytest.raises(ValueError):
        build_diagnostic_report(never(), keys, max_frames=limit)


def test_missing_explicit_keys_are_rejected():
    with pytest.raises(TypeError):
        build_diagnostic_report([], None)


def test_reports_do_not_share_mutable_state(keys):
    first = build_diagnostic_report([frame(keys, 0x56, b"\xc3\x00\x04")], keys)
    second = build_diagnostic_report([], keys)
    assert first["work_states"]["charging"] == 1
    assert second["work_states"]["charging"] == 0 and second["frames_seen"] == 0


def test_unknown_work_state_and_phase_alarm_are_not_guessed(keys):
    payload = bytes.fromhex("C3 00 7F C3 0A 06 01 02 00 00 04 00")
    report = build_diagnostic_report([frame(keys, 0x56, payload)], keys)
    assert report["work_states"]["unknown"] == 1
    assert report["phase_missing_reports"] == 1


def test_long_measurement_and_flag_mismatch_are_distinguished(keys):
    raw = bytes([4]) + bytes(21)  # 22 bytes but missing the corresponding flag.
    report = build_diagnostic_report([frame(keys, 0x56, b"\xc3\x02\x16" + raw)], keys)
    assert report["measurement_layouts"] == {"14": 0, "22": 1}
    assert report["layout_flag_mismatches"] == 1


def test_other_commands_and_duplicates_are_only_counted(keys):
    packet = frame(keys, 0x1234, b"synthetic opaque details")
    report = build_diagnostic_report([packet, packet], keys)
    assert report["commands"]["other"] == 2
    assert report["frames_seen"] == report["frames_decoded"] == 2
