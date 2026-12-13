"""Bounded protocol diagnostics with an explicit output allowlist and no I/O.

No input bytes, identifiers, crypto fields, raw measurements or exception text
are copied into a report. Callers supply frames and keys; it discovers neither.
"""
from collections.abc import Iterable
from itertools import islice

from . import __version__
from .codec import KeyRing, ProtocolError, decode_packet
from .diagnostics import WORK_STATES, parse_diagnostics, parse_set_acknowledgement
from .measurements import charge_measurements

COMMANDS = {
    0x50: "set_request", 0x51: "set_ack", 0x52: "read_tags",
    0x53: "read_tags_reply", 0x54: "read_metadata", 0x55: "metadata_reply",
    0x56: "notification",
}
TAGS = (0x2A, 0xC20A, 0xC20F, 0xC300, 0xC302, 0xC30A, 0xC310)


def build_diagnostic_report(frames: Iterable[bytes], keys: KeyRing, *, max_frames: int = 256) -> dict:
    """Summarize at most max_frames inputs, without accessing a device or file.

    A reached limit does not prove that more input existed: the iterator is never
    advanced past the limit. Counts include duplicates and are not an energy or
    connection-health record. Payloads outside the examined subset are omitted.
    """
    if type(max_frames) is not int or not 1 <= max_frames <= 4096:
        raise ValueError("max_frames must be an integer between 1 and 4096")
    if not isinstance(keys, KeyRing):
        raise TypeError("Explicit KeyRing required")
    report = {
        "schema_version": 1,
        "package_version": __version__,
        "frames_seen": 0, "frames_decoded": 0, "decode_failures": 0,
        "diagnostic_parse_failures": 0, "measurement_parse_failures": 0,
        "set_ack_parse_failures": 0, "unknown_tag_tails": 0,
        "layout_flag_mismatches": 0, "phase_missing_reports": 0,
        "commands": {name: 0 for name in (*COMMANDS.values(), "other")},
        "tag_counts": {f"{tag:04X}": 0 for tag in TAGS},
        "work_states": {name: 0 for name in (*WORK_STATES, "unknown")},
        "measurement_layouts": {"14": 0, "22": 0},
        "read_reply_results": {"zero": 0, "nonzero": 0},
        "set_ack_results": {"zero": 0, "nonzero": 0},
        "frame_limit": max_frames, "limit_reached": False,
    }
    for frame in islice(frames, max_frames):
        report["frames_seen"] += 1
        try:
            packet = decode_packet(frame, keys)
        except ProtocolError:
            report["decode_failures"] += 1
            continue
        report["frames_decoded"] += 1
        report["commands"][COMMANDS.get(packet.command, "other")] += 1
        if packet.command == 0x51:
            try:
                result = parse_set_acknowledgement(packet)
            except ProtocolError:
                report["set_ack_parse_failures"] += 1
            else:
                report["set_ack_results"]["zero" if result["result_code"] == 0 else "nonzero"] += 1
        elif packet.command in (0x53, 0x56):
            try:
                result = parse_diagnostics(packet)
            except ProtocolError:
                report["diagnostic_parse_failures"] += 1
                continue
            if packet.command == 0x53:
                report["read_reply_results"]["zero" if result["result_code"] == 0 else "nonzero"] += 1
            if result["result_code"] == 0 and result["unparsed_tail"]:
                report["unknown_tag_tails"] += 1
            for tag in result["tags"]:
                tag_id = tag["tag_id"]
                if tag_id in TAGS:
                    report["tag_counts"][f"{tag_id:04X}"] += 1
                if tag_id == 0xC300:
                    report["work_states"][tag["work_state"] or "unknown"] += 1
                elif tag_id == 0xC302:
                    try:
                        measurement = charge_measurements(tag["value"])
                    except ValueError:
                        report["measurement_parse_failures"] += 1
                        continue
                    report["measurement_layouts"][str(measurement["layout_bytes"])] += 1
                    report["layout_flag_mismatches"] += int(not measurement["layout_flag_consistent"])
                elif tag_id == 0xC30A:
                    report["phase_missing_reports"] += int(tag["phase_missing"])
    report["limit_reached"] = report["frames_seen"] == max_frames
    return report
