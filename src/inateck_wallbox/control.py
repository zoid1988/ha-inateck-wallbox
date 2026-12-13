"""Transport-free request encoders; no hardware action is executed here."""
from .codec import KeyRing, ProtocolError, _integer, encode_packet

SUPPORTED_AMPS = (6, 8, 10, 13, 16, 20, 24, 32)


def _sequence(sequence: int) -> None:
    _integer(sequence, 4, 27, "BLE control sequence")


def encode_current_request(amps: int, *, sequence: int, nonce: int, keys: KeyRing) -> bytes:
    if type(amps) is not int or amps not in SUPPORTED_AMPS:
        raise ProtocolError("Unsupported current level")
    _sequence(sequence)
    return encode_packet(0x50, b"\xc2\x0a" + (amps * 100).to_bytes(2, "big"),
                         sequence=sequence, nonce=nonce, keys=keys, user_index=1)


def encode_charge_request(start: bool, *, product_code: str, descriptor: int,
                          sequence: int, nonce: int, keys: KeyRing) -> bytes:
    if type(start) is not bool:
        raise ProtocolError("Explicit boolean intent required")
    if not isinstance(product_code, str):
        raise ProtocolError("Product code must be a hexadecimal string")
    text = product_code.strip().removeprefix("0x").removeprefix("0X")
    if not text or len(text) > 8 or any(c not in "0123456789abcdefABCDEF" for c in text) or int(text, 16) != 0x500021:
        raise ProtocolError("Only the examined product family is supported")
    _integer(descriptor, 0, 255, "descriptor")
    if descriptor & 0x3F != 0x20:
        raise ProtocolError("C20F must be confirmed as a one-byte read/write value")
    _sequence(sequence)
    return encode_packet(0x50, b"\xc2\x0f" + bytes([int(start)]),
                         sequence=sequence, nonce=nonce, keys=keys, user_index=1)
