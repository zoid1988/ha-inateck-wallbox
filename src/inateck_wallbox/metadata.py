"""Supported-tag descriptors. High bits and unknown types stay uninterpreted."""
from .codec import ProtocolError

VALUE_TYPES = {0: ("HEX", 1), 1: ("WORD", 2), 2: ("DWORD", 3), 3: ("QWORD", 4),
               4: ("PCT", 1), 5: ("BOOL", 1), 6: ("FLOAT", 4),
               7: ("HEX_ARRAY", None), 8: ("STRING", None)}
ACCESS_TYPES = {0: "READ_ONLY", 1: "WRITE_ONLY", 2: "READ_WRITE"}


def decode_descriptor(value: int) -> dict:
    if type(value) is not int or not 0 <= value <= 255:
        raise ProtocolError("A descriptor byte is required")
    kind, access = value & 15, (value >> 4) & 3
    name, width = VALUE_TYPES.get(kind, ("UNKNOWN", None))
    return {"type_code": kind, "type_name": name, "fixed_length_bytes": width,
            "access_code": access, "access_name": ACCESS_TYPES.get(access, "UNKNOWN"),
            "high_bits_uninterpreted": value & 0xC0, "raw_descriptor": value}


def parse_supported_tags(payload: bytes) -> dict:
    """Parse the payload of an already CRC-checked 0x55 packet."""
    if not payload:
        raise ProtocolError("Missing metadata result byte")
    result = {"result_code": payload[0], "tags": []}
    if payload[0]:
        result["error_data"] = payload[1:]
        return result
    index = 1
    while index < len(payload):
        tag = payload[index]
        index += 1
        if tag >= 0xC0:
            if index >= len(payload):
                raise ProtocolError("Truncated tag")
            tag = (tag << 8) | payload[index]
            index += 1
        if index >= len(payload):
            raise ProtocolError("Missing descriptor")
        result["tags"].append({"tag_id": tag, **decode_descriptor(payload[index])})
        index += 1
    return result
