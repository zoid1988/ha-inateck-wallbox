"""Bounded MQTT read correlation and display state; no transport or SET support."""

from .codec import KeyRing, ProtocolError, decode_packet, encode_packet
from .diagnostics import WORK_STATES, parse_diagnostics
from .measurements import charge_measurements
from .recovery import _seconds

READ_TAGS = b"\xc3\x00\xc3\x02\xc2\x0a\x2a"
DATA_KEYS = (
    "status",
    "power",
    "current",
    "current_limit",
    "voltage",
    "temperature",
    "session_energy",
)


class CloudReadState:
    """Only a non-retained CRC-valid, matching live read reply updates values.

    Generation and a bounded pending sequence reject old callbacks and replies.
    This protocol has no cryptographic freshness proof; sequence correlation is
    not an authentication mechanism. No total is inferred from session counters.
    """

    def __init__(self, *, ttl_s=90, reply_timeout_s=12):
        self.ttl_s = _seconds(ttl_s, positive=True)
        self.reply_timeout_s = _seconds(reply_timeout_s, positive=True)
        self.generation = 0
        self.connected = False
        self._keys = None
        self._pending = None
        self._values = {}
        self._seen = {}
        self.accepted = 0
        self.rejected = 0
        self.read_requests = 0

    def begin(self, keys: KeyRing):
        if not isinstance(keys, KeyRing):
            raise TypeError("Network key material required")
        self.generation += 1
        self.connected = True
        self._keys = keys
        self._pending = None
        self._values.clear()
        self._seen.clear()
        return self.generation

    def disconnect(self):
        self.connected = False
        self._keys = None
        self._pending = None
        self._values.clear()
        self._seen.clear()

    def request(self, sequence, nonce, *, now):
        now = _seconds(now)
        if not self.connected or self._keys is None:
            raise ValueError("No active cloud generation")
        if type(sequence) is not int or not 64 <= sequence <= 223:
            raise ValueError("MQTT sequence required")
        if self._pending is not None and now - self._pending[1] <= self.reply_timeout_s:
            raise ValueError("Previous read is still pending")
        frame = encode_packet(
            0x52, READ_TAGS, sequence=sequence, nonce=nonce, keys=self._keys, key_id=16
        )
        self._pending = (sequence, now)
        self.read_requests += 1
        return frame

    def accept(self, frame, *, retained, now, generation):
        now = _seconds(now)
        if (
            retained
            or not self.connected
            or generation != self.generation
            or self._pending is None
        ):
            self.rejected += 1
            return False
        sequence, sent = self._pending
        if (
            not 0 <= now - sent <= self.reply_timeout_s
            or not isinstance(frame, bytes)
            or len(frame) > 257
        ):
            self.rejected += 1
            return False
        try:
            packet = decode_packet(frame, self._keys)
            if packet.command != 0x53 or packet.sequence != sequence:
                raise ValueError()
            diagnostic = parse_diagnostics(packet)
            if diagnostic["result_code"] or diagnostic["unparsed_tail"]:
                raise ValueError()
            values = {}
            seen_tags = set()
            state = None
            measurement = None
            for row in diagnostic["tags"]:
                tag = row["tag_id"]
                if tag in seen_tags or tag not in (0xC300, 0xC302, 0xC20A, 0x2A):
                    raise ValueError()
                seen_tags.add(tag)
                if tag == 0xC300:
                    state = row["work_state_code"]
                    if row["work_state"] is None:
                        raise ValueError()
                    values["status"] = row["work_state"]
                elif tag == 0xC302:
                    measurement = charge_measurements(row["value"])
                elif tag == 0xC20A:
                    amps = row["current_setting_a"]
                    if not 0 <= amps <= 40:
                        raise ValueError()
                    values["current_limit"] = amps
                elif tag == 0x2A:
                    values["temperature"] = row["temperature_c"]
            if measurement is not None:
                if not measurement["layout_flag_consistent"]:
                    raise ValueError()
                measured_state = measurement["prefix_byte"] & 127
                if (
                    measured_state >= len(WORK_STATES)
                    or state is not None
                    and measured_state != state
                ):
                    raise ValueError()
                voltage = max(measurement["voltage_fields_v"])
                current = measurement["current_fields_a"][0]
                if (
                    not 0 <= voltage <= 500
                    or not 0 <= current <= 40
                    or measurement["power_w"] > 25000
                ):
                    raise ValueError()
                values.update(
                    status=WORK_STATES[measured_state],
                    power=measurement["power_w"],
                    current=current,
                    voltage=voltage,
                    session_energy=measurement["session_energy_kwh"],
                )
            if not values:
                raise ValueError()
        except (ProtocolError, ValueError, TypeError, KeyError):
            self.rejected += 1
            return False
        self._values.update(values)
        self._seen.update({key: now for key in values})
        self._pending = None
        self.accepted += 1
        return True

    def available(self, key, *, now):
        now = _seconds(now)
        return (
            self.connected
            and key in self._seen
            and 0 <= now - self._seen[key] <= self.ttl_s
        )

    def value(self, key):
        return self._values.get(key)
