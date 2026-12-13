import pytest
import json
from pathlib import Path
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from inateck_wallbox.codec import (KeyMaterial, KeyRing, ProtocolError, crc16,
                                  decode_packet, derive_keys, encode_packet)
from inateck_wallbox.control import encode_charge_request, encode_current_request


def test_crc_known_answer():
    assert crc16(b"123456789") == 0x4B37


def test_independent_synthetic_reference_vectors(keys):
    fixture = json.loads((Path(__file__).parent / "fixtures/synthetic_reference.json").read_text())
    key, iv = keys.temporary(fixture["derived_key_id"], fixture["derived_nonce"])
    assert key.hex() == fixture["derived_key_hex"]
    assert iv.hex() == fixture["derived_iv_hex"]
    for vector in fixture["read_info_frames"]:
        frame = encode_packet(0x10, b"", sequence=vector["sequence"], nonce=vector["nonce"],
                              key_id=vector["key_id"], keys=keys)
        assert frame.hex() == vector["packet_hex"]


@pytest.mark.parametrize("key_id", range(24))
@pytest.mark.parametrize("nonce", [0, 1, 0x1234, 65535])
@pytest.mark.parametrize("owner,rtc", [(None, None), (1, None), (None, b"\x01\x02\x03\x04"), (1, b"\x01\x02\x03\x04")])
def test_synthetic_roundtrips(keys, key_id, nonce, owner, rtc):
    frame = encode_packet(0x56, b"\xc3\x00\x04", keys=keys, key_id=key_id,
                          nonce=nonce, sequence=31, user_index=owner, rtc=rtc)
    packet = decode_packet(frame, keys)
    assert (packet.command, packet.payload, packet.sequence) == (0x56, b"\xc3\x00\x04", 31)
    assert (packet.nonce, packet.key_id, packet.user_index, packet.rtc) == (nonce, key_id, owner, rtc)
    assert packet.padding == "pkcs7"


def raw_exact_block(keys, plaintext, expected_crc=None):
    key, iv = keys.temporary(16, 0x1234)
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    cipher = encryptor.update(plaintext) + encryptor.finalize()
    body = b"\x60\x1c" + (crc16(plaintext) if expected_crc is None else expected_crc).to_bytes(2, "big")
    body += b"\x12\x34\x10" + cipher
    return bytes([0xA5, len(body)]) + body


@pytest.mark.parametrize("tail", [0, 1, 2, 15, 16, 255])
def test_exact_block_requires_crc_even_with_padding_like_tail(keys, tail):
    plain = b"\x53" + b"\x00" * 14 + bytes([tail])
    packet = decode_packet(raw_exact_block(keys, plain), keys)
    assert packet.payload == plain[1:]
    assert packet.padding == "none_crc_verified"
    with pytest.raises(ProtocolError):
        decode_packet(raw_exact_block(keys, plain, expected_crc=crc16(plain) ^ 1), keys)


@pytest.mark.parametrize("command", [0, 0x10, 0xBF, 0xC0, 0xFF, 0x1234, 0x3FFF])
def test_extended_command(keys, command):
    assert decode_packet(encode_packet(command, b"x", sequence=0, nonce=0, keys=keys), keys).command == command


def test_corrupt_and_truncated_frames(keys):
    frame = encode_packet(0x53, b"\x00\xc3\x00\x04", sequence=28, nonce=3, keys=keys)
    for end in range(len(frame)):
        with pytest.raises(ProtocolError):
            decode_packet(frame[:end], keys)
    for offset in [0, 1, 4, 6, 9, len(frame) - 1]:
        modified = bytearray(frame)
        modified[offset] ^= 0x01
        with pytest.raises(ProtocolError):
            decode_packet(bytes(modified), keys)


@pytest.mark.parametrize("control", [0, 0x40, 0x20, 0x61, 0x62, 0x70, 0xE0])
def test_unsupported_control_flags(keys, control):
    frame = bytearray(encode_packet(0x10, b"", sequence=0, nonce=0, keys=keys))
    frame[2] = control
    with pytest.raises(ProtocolError):
        decode_packet(bytes(frame), keys)


@pytest.mark.parametrize("amps", [6, 8, 10, 13, 16, 20, 24, 32])
def test_current_request_payload(keys, amps):
    packet = decode_packet(encode_current_request(amps, sequence=4, nonce=2, keys=keys), keys)
    assert packet.command == 0x50 and packet.user_index == 1
    assert packet.payload == b"\xc2\x0a" + (amps * 100).to_bytes(2, "big")


@pytest.mark.parametrize("amps", [True, False, 0, 7, 33, -1, "13", 13.0])
def test_invalid_currents(keys, amps):
    with pytest.raises(ProtocolError):
        encode_current_request(amps, sequence=4, nonce=2, keys=keys)


@pytest.mark.parametrize("start", [False, True])
def test_explicit_charge_intent(keys, start):
    packet = decode_packet(encode_charge_request(start, product_code="00500021", descriptor=0xA0,
        sequence=27, nonce=65535, keys=keys), keys)
    assert packet.payload == b"\xc2\x0f" + bytes([int(start)])


@pytest.mark.parametrize("change", [{"start": 1}, {"product_code": "00500020"}, {"descriptor": 0xA1},
                                   {"descriptor": 0}, {"sequence": 3}, {"sequence": 28}, {"nonce": -1}])
def test_charge_rejects_unconfirmed_inputs(keys, change):
    args = dict(start=True, product_code="00500021", descriptor=0xA0, sequence=4, nonce=0, keys=keys)
    args.update(change)
    with pytest.raises(ProtocolError):
        encode_charge_request(**args)


def test_sensitive_material_is_not_in_reprs():
    material = KeyMaterial(bytes(range(16)), bytes(range(16, 32)))
    assert repr(material) == "KeyMaterial()"
    assert "key_ids=[16]" in repr(KeyRing({16: material}))
    with pytest.raises(ProtocolError):
        KeyMaterial(b"short", bytes(16))
    with pytest.raises(ProtocolError):
        derive_keys(bytes(16), bytes(16), True)
