"""Short modern application frames, with explicitly supplied key material.

No key tables, credential loading, network clients or device transport live here.
Only encrypted, CRC-protected application frames are accepted.
"""
from collections.abc import Mapping
from dataclasses import dataclass, field

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class ProtocolError(ValueError):
    """Malformed, unsupported or unverifiable application packet."""


def _integer(value: int, low: int, high: int, label: str) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ProtocolError(f"Invalid {label}")
    return value


def _rol(value: int, count: int) -> int:
    count &= 7
    return ((value << count) | (value >> ((8 - count) & 7))) & 255


def derive_keys(key: bytes, iv: bytes, nonce: int) -> tuple[bytes, bytes]:
    """Derive temporary AES material; contains no manufacturer/device constants."""
    _integer(nonce, 0, 65535, "nonce")
    if not isinstance(key, bytes) or not isinstance(iv, bytes) or len(key) != 16 or len(iv) != 16:
        raise ProtocolError("AES key and IV must each contain 16 bytes")
    r = [nonce >> 8, nonce & 255]
    mask = [_rol((r[i & 1] ^ (i * 0x5A)) & 255, i & 3) ^ r[1 - (i & 1)] for i in range(16)]
    derived_key = bytes(_rol(key[i] ^ mask[i], (mask[i] + i) & 7) ^ mask[(i + 7) & 15] for i in range(16))
    derived_iv = bytes(_rol(iv[i] ^ mask[15 - i], (mask[15 - i] + i) & 7) ^ mask[(i + 11) & 15] for i in range(16))
    return derived_key, derived_iv


@dataclass(frozen=True)
class KeyMaterial:
    key: bytes = field(repr=False)
    iv: bytes = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.key, bytes) or not isinstance(self.iv, bytes) or len(self.key) != 16 or len(self.iv) != 16:
            raise ProtocolError("AES key and IV must each contain 16 bytes")


class KeyRing:
    def __init__(self, material: Mapping[int, KeyMaterial]):
        self._material = dict(material)
        for key_id, value in self._material.items():
            _integer(key_id, 0, 23, "key ID")
            if not isinstance(value, KeyMaterial):
                raise ProtocolError("KeyMaterial required")

    def temporary(self, key_id: int, nonce: int) -> tuple[bytes, bytes]:
        _integer(key_id, 0, 23, "key ID")
        try:
            material = self._material[key_id]
        except KeyError:
            raise ProtocolError("Requested key material is not available") from None
        return derive_keys(material.key, material.iv, nonce)

    def export_network_material(self) -> dict[int, KeyMaterial]:
        """Explicit credential handoff, restricted to account network slots.

        Values are secrets. The returned mapping is independent of this ring;
        callers must not log, expose in entity state or persist it in diagnostics.
        """
        return {key: value for key, value in self._material.items() if 16 <= key <= 23}

    def __repr__(self):
        return f"KeyRing(key_ids={sorted(self._material)})"


def crc16(data: bytes) -> int:
    result = 0xFFFF
    for value in data:
        result ^= value
        for _ in range(8):
            result = (result >> 1) ^ (0xA001 if result & 1 else 0)
    return result


def encode_command(command: int) -> bytes:
    _integer(command, 0, 0x3FFF, "command")
    if command < 0xC0:
        return bytes([command])
    return bytes([0xC0 | (command >> 8), command & 255])


@dataclass(frozen=True)
class DecodedPacket:
    sequence: int
    control: int
    key_id: int
    nonce: int
    user_index: int | None
    command: int
    payload: bytes
    rtc: bytes | None
    padding: str


def encode_packet(command: int, payload: bytes, *, sequence: int, nonce: int,
                  keys: KeyRing, key_id: int = 16, user_index: int | None = None,
                  rtc: bytes | None = None) -> bytes:
    _integer(sequence, 0, 255, "sequence")
    _integer(nonce, 0, 65535, "nonce")
    if not isinstance(payload, bytes):
        raise ProtocolError("Payload must be bytes")
    if rtc is not None and (not isinstance(rtc, bytes) or len(rtc) != 4):
        raise ProtocolError("RTC field must contain four uninterpreted bytes")
    if user_index is not None:
        _integer(user_index, 0, 255, "user index")
    control = 0x60 | (0x04 if user_index is not None else 0) | (0x08 if rtc is not None else 0)
    plaintext = encode_command(command) + (rtc or b"") + payload
    pad = 16 - len(plaintext) % 16
    key, iv = keys.temporary(key_id, nonce)
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    encrypted = encryptor.update(plaintext + bytes([pad]) * pad) + encryptor.finalize()
    body = bytes([control, sequence]) + crc16(plaintext).to_bytes(2, "big")
    body += nonce.to_bytes(2, "big") + bytes([key_id])
    if user_index is not None:
        body += bytes([user_index])
    body += encrypted
    if len(body) >= 0xC0:
        raise ProtocolError("Extended frame lengths are not implemented")
    return bytes([0xA5, len(body)]) + body


def decode_packet(frame: bytes, keys: KeyRing) -> DecodedPacket:
    if not isinstance(frame, bytes) or len(frame) < 25 or frame[0] != 0xA5:
        raise ProtocolError("Incomplete short application frame")
    if frame[1] >= 0xC0 or frame[1] != len(frame) - 2:
        raise ProtocolError("Unsupported or inconsistent frame length")
    control = frame[2]
    if control & 0x60 != 0x60 or control & 0x93:
        raise ProtocolError("Only encrypted CRC-protected application frames are supported")
    expected_crc = int.from_bytes(frame[4:6], "big")
    nonce = int.from_bytes(frame[6:8], "big")
    key_id = frame[8]
    offset = 9
    user_index = None
    if control & 0x04:
        user_index = frame[offset]
        offset += 1
    encrypted = frame[offset:]
    if not encrypted or len(encrypted) % 16:
        raise ProtocolError("Invalid AES block length")
    key, iv = keys.temporary(key_id, nonce)
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(encrypted) + decryptor.finalize()
    count = padded[-1]
    if 1 <= count <= 16 and padded[-count:] == bytes([count]) * count and crc16(padded[:-count]) == expected_crc:
        plaintext, padding = padded[:-count], "pkcs7"
    elif crc16(padded) == expected_crc:
        plaintext, padding = padded, "none_crc_verified"
    else:
        raise ProtocolError("Payload padding or CRC is invalid")
    if not plaintext:
        raise ProtocolError("Missing command")
    command, index = plaintext[0], 1
    if command >= 0xC0:
        if len(plaintext) < 2:
            raise ProtocolError("Truncated command")
        command = ((command & 0x3F) << 8) | plaintext[1]
        index = 2
    rtc = None
    if control & 0x08:
        if len(plaintext) < index + 4:
            raise ProtocolError("Truncated RTC field")
        rtc = plaintext[index:index + 4]
        index += 4
    return DecodedPacket(frame[3], control, key_id, nonce, user_index,
                         command, plaintext[index:], rtc, padding)
