"""Modern application sequence ranges from Origin's original SessionIdManager.

No device or cloud transport. BLE control deliberately reserves some IDs in its
separate caller; these are the complete protocol ranges, not polling assignments.
"""
RANGES = {'ble': (0, 31), 'rf': (32, 63), 'mqtt': (64, 223), 'other': (224, 255)}


def next_session_id(protocol: str, previous: int) -> int:
    if protocol not in RANGES:
        raise ValueError('Unknown protocol')
    lower, upper = RANGES[protocol]
    if type(previous) is not int or not lower <= previous <= upper:
        raise ValueError('Previous session ID outside protocol range')
    return lower if previous == upper else previous + 1
