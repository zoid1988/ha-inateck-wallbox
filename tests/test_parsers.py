import pytest
from inateck_wallbox.codec import ProtocolError, decode_packet, encode_packet
from inateck_wallbox.diagnostics import parse_diagnostics
from inateck_wallbox.measurements import charge_measurements
from inateck_wallbox.metadata import decode_descriptor, parse_supported_tags
from inateck_wallbox.session_ids import RANGES, next_session_id


def test_short_measurements_are_synthetic():
    raw = bytes([4]) + (120).to_bytes(3, "big") + (1000).to_bytes(2, "big")
    raw += (2300).to_bytes(2, "big") + (435).to_bytes(2, "big") + (250).to_bytes(4, "big")
    parsed = charge_measurements(raw)
    assert parsed["duration_s"] == 120 and parsed["power_w"] == 1000
    assert parsed["voltage_fields_v"] == [230.0]
    assert parsed["current_fields_a"] == [4.35]
    assert parsed["session_energy_kwh"] == .25
    assert parsed["layout_flag_consistent"]


def test_long_measurements_preserve_unknown_words():
    raw = bytes([0x84]) + (360).to_bytes(3, "big") + (6000).to_bytes(2, "big")
    raw += b"".join(v.to_bytes(2, "big") for v in [2300, 2310, 2290, 850, 123, 456])
    raw += (600).to_bytes(4, "big")
    parsed = charge_measurements(raw)
    assert parsed["current_fields_a"] == [8.5]
    assert parsed["additional_word_fields"] == {"14": 123, "16": 456}
    assert parsed["layout_flag_consistent"]


@pytest.mark.parametrize("length", [0, 1, 13, 15, 21, 23, 100])
def test_unknown_measurement_layout_rejected(length):
    with pytest.raises(ValueError):
        charge_measurements(bytes(length))


def test_metadata_preserves_high_bits_and_unknown_types():
    tags = parse_supported_tags(bytes.fromhex("00 C2 0F A0 C2 0A A1 C3 02 87 2A CF"))["tags"]
    assert tags[0]["tag_id"] == 0xC20F
    assert tags[0]["fixed_length_bytes"] == 1 and tags[0]["access_code"] == 2
    assert tags[0]["high_bits_uninterpreted"] == 0x80
    assert tags[-1]["type_name"] == "UNKNOWN"
    assert decode_descriptor(0x82)["fixed_length_bytes"] == 3
    assert decode_descriptor(0x83)["fixed_length_bytes"] == 4


@pytest.mark.parametrize("payload", [b"", b"\x00\xc2", b"\x00\xc2\x0f", b"\x00\x2a"])
def test_truncated_metadata(payload):
    with pytest.raises(ProtocolError):
        parse_supported_tags(payload)


def test_diagnostics_do_not_use_control_register_as_work_state(keys):
    payload = bytes.fromhex("00 C2 0F 00 C3 00 04 C2 0A 05 14 2A 85 C3 0A 06 01 02 00 00 04 00")
    packet = decode_packet(encode_packet(0x53, payload, sequence=0, nonce=0, keys=keys), keys)
    tags = parse_diagnostics(packet)["tags"]
    assert tags[0]["charge_control_register"] == 0
    assert tags[1]["work_state"] == "charging"
    assert tags[2]["current_setting_a"] == 13
    assert tags[3]["temperature_c"] == -5
    assert tags[4]["phase_missing"]


def test_unknown_tag_tail_is_preserved(keys):
    data = bytes.fromhex("C3 00 05 C2 99 01 02")
    packet = decode_packet(encode_packet(0x56, data, sequence=224, nonce=0, keys=keys), keys)
    result = parse_diagnostics(packet)
    assert result["tags"][0]["work_state"] == "paused"
    assert result["unparsed_tail"] == bytes.fromhex("C2 99 01 02")


@pytest.mark.parametrize("transport", list(RANGES))
def test_sequence_ranges_wrap(transport):
    low, high = RANGES[transport]
    assert next_session_id(transport, high) == low
    assert next_session_id(transport, low) == low + 1
    with pytest.raises(ValueError):
        next_session_id(transport, high + 1)
