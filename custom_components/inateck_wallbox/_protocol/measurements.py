"""Decode the two C302 layouts already verified against Origin's ARM code.

Field names deliberately preserve uncertainty about electrical phase semantics.
This module contains no transport, credentials or control functions.
"""
def charge_measurements(value: bytes) -> dict:
    if len(value) not in (14, 22):
        raise ValueError('Unverified C302 payload length')
    result = {
        'layout_bytes': len(value), 'prefix_byte': value[0],
        'three_field_flag': bool(value[0] & 0x80),
        'layout_flag_consistent': bool(value[0] & 0x80) == (len(value) == 22),
        'duration_s': int.from_bytes(value[1:4], 'big'),
        'power_w': int.from_bytes(value[4:6], 'big'),
        'raw_value_hex': value.hex(' ').upper(),
    }
    if len(value) == 14:
        result['voltage_fields_v'] = [int.from_bytes(value[6:8], 'big') / 10]
        result['current_fields_a'] = [int.from_bytes(value[8:10], 'big') / 100]
        result['session_energy_kwh'] = int.from_bytes(value[10:14], 'big') / 1000
    else:
        result['voltage_fields_v'] = [int.from_bytes(value[i:i+2], 'big') / 10 for i in (6, 8, 10)]
        result['current_fields_a'] = [int.from_bytes(value[12:14], 'big') / 100]
        # Preserve the additional words without assigning unverified phase semantics.
        result['additional_word_fields'] = {str(i): int.from_bytes(value[i:i+2], 'big') for i in (14, 16)}
        result['session_energy_kwh'] = int.from_bytes(value[18:22], 'big') / 1000
    return result
