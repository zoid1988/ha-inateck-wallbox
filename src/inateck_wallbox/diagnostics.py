"""Parse the examined diagnostic subset without guessing unknown tag lengths."""
from .codec import DecodedPacket, ProtocolError

FIXED = {0xC300: 1, 0x2A: 1, 0xC20A: 2, 0xC20F: 1}
VARIABLE = {0xC302, 0xC310, 0xC30A, 0xC316}
WORK_STATES = ("unplugged", "plugged", "fault", "waiting", "charging", "paused", "complete", "charge_error")


def parse_set_acknowledgement(packet: DecodedPacket) -> dict:
    """Read the SET result byte; it does not establish a charging state.

    Unknown trailing bytes are retained. The caller must match the pending
    request's sequence and obtain separate, fresh C300 status feedback.
    """
    if packet.command != 0x51:
        raise ProtocolError("A SET acknowledgement is required")
    if not packet.payload:
        raise ProtocolError("Missing SET result")
    return {"result_code": packet.payload[0], "unparsed_tail": packet.payload[1:]}


def parse_diagnostics(packet: DecodedPacket) -> dict:
    if packet.command not in (0x53, 0x56):
        raise ProtocolError("A read-tags reply or notification is required")
    payload, index = packet.payload, 0
    result = {"result_code": 0, "tags": [], "unparsed_tail": b""}
    if packet.command == 0x53:
        if not payload:
            raise ProtocolError("Missing read-tags result")
        result["result_code"], index = payload[0], 1
        if payload[0]:
            result["unparsed_tail"] = payload[1:]
            return result
    while index < len(payload):
        start = index
        tag = payload[index]
        index += 1
        if tag >= 0xC0:
            if index >= len(payload):
                raise ProtocolError("Truncated tag")
            tag = (tag << 8) | payload[index]
            index += 1
        if tag in FIXED:
            length = FIXED[tag]
        elif tag in VARIABLE:
            if index >= len(payload) or payload[index] >= 0xC0:
                raise ProtocolError("Missing or unsupported value length")
            length, index = payload[index], index + 1
        else:
            result["unparsed_tail"] = payload[start:]
            break
        if index + length > len(payload):
            raise ProtocolError("Truncated diagnostic value")
        value = payload[index:index + length]
        index += length
        item = {"tag_id": tag, "value": value}
        if tag == 0xC300:
            code = value[0] & 127
            item.update({"work_state_code": code, "work_state": WORK_STATES[code] if code < 8 else None})
        elif tag == 0xC20A:
            item["current_setting_a"] = int.from_bytes(value, "big") / 100
        elif tag == 0xC20F:
            item["charge_control_register"] = value[0]  # Never interpreted as actual charging state.
        elif tag == 0x2A:
            item["temperature_c"] = -(value[0] & 127) if value[0] & 128 else value[0]
        elif tag == 0xC310:
            if not value or len(value) != 1 + 2 * value[0]:
                raise ProtocolError("Invalid supported-current list")
            item["gears_a"] = [int.from_bytes(value[i:i + 2], "big") / 100 for i in range(1, len(value), 2)]
        elif tag == 0xC30A:
            if not value or len(value) != 1 + 5 * value[0]:
                raise ProtocolError("Invalid alarm group list")
            groups = [{"group": value[i], "bitmap": int.from_bytes(value[i + 1:i + 5], "big")} for i in range(1, len(value), 5)]
            item["alarm_groups"] = groups
            item["phase_missing"] = any(g["group"] == 2 and g["bitmap"] & 0x400 for g in groups)
        result["tags"].append(item)
    return result
