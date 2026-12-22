"""Validate the public receiver with generated secrets, optionally compile it.

All files/build outputs are temporary. No firmware upload, logs connection,
device discovery or account request is performed. Requires pinned ESPHome.
"""

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

KEYS = """keys:
    - slot: 0
      key: '000102030405060708090a0b0c0d0e0f'
      iv: '101112131415161718191a1b1c1d1e1f'"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--compile", action="store_true", dest="compile_firmware")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    template = (root / "examples/decoded_receiver.yaml").read_text()
    template = template.replace(
        "path: ../components", "path: " + json.dumps(str(root / "components"))
    )
    provisioned = template.replace("keys: []", KEYS)
    cases = {
        "notification_preview": (
            (root / "examples/ble_receiver.yaml").read_text(),
            True,
        ),
        "no_keys": (template, True),
        "provisioned": (provisioned, True),
        "network_slot": (
            provisioned.replace("slot: 0", "slot: 16").replace(
                "id: receiver", "id: receiver\n  poll_key_slot: 16"
            ),
            True,
        ),
        "bad_hex": (
            provisioned.replace("000102030405060708090a0b0c0d0e0f", "not-hex"),
            False,
        ),
        "duplicate_slot": (
            provisioned.replace(KEYS, KEYS + KEYS.removeprefix("keys:")),
            False,
        ),
        "missing_poll_key": (provisioned.replace("slot: 0", "slot: 16"), False),
        "unencrypted_api": (
            provisioned.replace(
                "  encryption:\n    key: !secret api_encryption_key\n", ""
            ),
            False,
        ),
        "wrong_ble_target": (
            provisioned.replace(
                "  mac_address: !secret wallbox_mac\n  ble_client_id:",
                '  mac_address: "00:00:00:00:00:02"\n  ble_client_id:',
            ),
            False,
        ),
        "wrong_framework": (
            provisioned.replace("type: esp-idf", "type: arduino"),
            False,
        ),
    }
    report = {"synthetic_configuration_only": True, "validation": {}}
    with tempfile.TemporaryDirectory(prefix="inateck-receiver-check-") as name:
        directory = Path(name)
        api_key = base64.b64encode(bytes(range(32))).decode()
        (directory / "secrets.yaml").write_text(
            f"api_encryption_key: {api_key}\nota_password: synthetic-ota-only\n"
            "wifi_ssid: synthetic-network\nwifi_password: synthetic-password\n"
            'wallbox_mac: "00:00:00:00:00:01"\n'
        )
        for label, (content, valid) in cases.items():
            path = directory / (label + ".yaml")
            path.write_text(content)
            result = subprocess.run(
                [args.python, "-m", "esphome", "config", str(path)],
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if (result.returncode == 0) != valid:
                raise RuntimeError(
                    f"Unexpected config result for {label}:\n{result.stdout}\n{result.stderr}"
                )
            report["validation"][label] = "accepted" if valid else "rejected"
        if args.compile_firmware:
            # One build with supplied synthetic AES slots. No upload command exists.
            result = subprocess.run(
                [
                    args.python,
                    "-m",
                    "esphome",
                    "compile",
                    str(directory / "provisioned.yaml"),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=1500,
            )
            if result.returncode:
                raise RuntimeError(
                    f"Receiver compilation failed:\n{result.stdout}\n{result.stderr}"
                )
            report["compiled"] = True
            binary = (
                directory
                / ".esphome/build/inateck-wallbox-receiver/build/firmware.ota.bin"
            ).read_bytes()
            report["synthetic_ota_bytes"] = len(binary)
            report["synthetic_ota_sha256"] = hashlib.sha256(binary).hexdigest()
            report["build_summary"] = [
                line
                for line in (result.stdout + result.stderr)
                .replace("\r", "\n")
                .splitlines()
                if line.startswith(("RAM:", "Flash:", "INFO Build Info:"))
            ]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
