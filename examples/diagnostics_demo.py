"""Print a small diagnostic report from synthetic frames; no device access."""
import json

from inateck_wallbox.codec import KeyMaterial, KeyRing, encode_packet
from inateck_wallbox.support import build_diagnostic_report


def main():
    keys = KeyRing({16: KeyMaterial(bytes(range(16)), bytes(range(16, 32)))})
    measurements = bytes([4]) + (60).to_bytes(3, "big") + (1800).to_bytes(2, "big")
    measurements += (2300).to_bytes(2, "big") + (783).to_bytes(2, "big") + (30).to_bytes(4, "big")
    frames = [
        encode_packet(0x56, b"\xc3\x00\x04", sequence=224, nonce=1, keys=keys),
        encode_packet(0x56, b"\xc3\x02\x0e" + measurements, sequence=225, nonce=2, keys=keys),
        encode_packet(0x51, b"\x00", sequence=7, nonce=3, keys=keys),
        b"synthetic malformed frame",
    ]
    print(json.dumps(build_diagnostic_report(frames, keys), indent=2))


if __name__ == "__main__":
    main()
