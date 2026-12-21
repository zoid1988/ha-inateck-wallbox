"""Rehearse trusted project wheels in a disposable, dependency-free environment."""

import argparse
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import zipfile
import zlib
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

MAX_WHEEL_BYTES = 8 * 1024 * 1024
REQUIRED = {
    "inateck_wallbox/" + name + ".py"
    for name in (
        "__init__",
        "receiver_health",
        "receiver_history",
        "energy_migration",
        "ota_size",
    )
}


def inspect_wheel(path: Path) -> tuple[bytes, dict]:
    if not path.is_file() or path.suffix != ".whl":
        raise ValueError("Project wheel required")
    with path.open("rb") as stream:
        data = stream.read(MAX_WHEEL_BYTES + 1)
    if len(data) > MAX_WHEEL_BYTES:
        raise ValueError("Wheel size limit exceeded")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > 256 or sum(i.file_size for i in infos) > MAX_WHEEL_BYTES:
            raise ValueError("Expanded wheel limit exceeded")
        names = [i.filename for i in infos]
        if len(set(names)) != len(names) or not REQUIRED <= set(names):
            raise ValueError("Incomplete or ambiguous diagnostic wheel")
        for info in infos:
            name = PurePosixPath(info.filename)
            if (
                name.is_absolute()
                or ".." in name.parts
                or "\\" in info.filename
                or str(name) != info.filename.rstrip("/")
                or stat.S_ISLNK(info.external_attr >> 16)
                or info.flag_bits & 1
            ):
                raise ValueError("Unsupported wheel member")
        metadata = [i for i in infos if i.filename.endswith(".dist-info/METADATA")]
        if len(metadata) != 1 or metadata[0].file_size > 65536:
            raise ValueError("Invalid wheel metadata")
        fields = BytesParser().parsebytes(archive.read(metadata[0]))
        name, version = fields.get("Name"), fields.get("Version")
        if (
            name != "inateck-wallbox-protocol"
            or not isinstance(version, str)
            or not 1 <= len(version) <= 64
        ):
            raise ValueError("Unexpected wheel distribution")
    return data, {
        "distribution": name,
        "version": version,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def environment() -> dict:
    keep = (
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LC_ALL",
    )
    return {key: os.environ[key] for key in keep if key in os.environ}


def command(args: list[str], cwd: Path, *, timeout: int = 60) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        env=environment(),
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError("Diagnostic rehearsal command failed")
    return result.stdout


def run_rehearsal(wheel: Path) -> dict:
    data, identity = inspect_wheel(wheel)
    with tempfile.TemporaryDirectory(
        prefix="inateck-diagnostic-rehearsal-"
    ) as temporary:
        work = Path(temporary)
        artifact = work / wheel.name
        artifact.write_bytes(data)  # Install exactly the bytes whose hash was reviewed.
        venv = work / "environment"
        command([sys.executable, "-I", "-m", "venv", str(venv)], work)
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        command(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-index",
                "--no-deps",
                "--no-compile",
                str(artifact),
            ],
            work,
        )
        probe = (
            "import json,inateck_wallbox,importlib.metadata;from pathlib import Path;import sys;"
            'print(json.dumps({"module":inateck_wallbox.__version__,"distribution":'
            'importlib.metadata.version("inateck-wallbox-protocol"),"isolated":'
            "Path(inateck_wallbox.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())}))"
        )
        installed = json.loads(
            command([str(python), "-I", "-c", probe, str(venv)], work)
        )
        if installed != {
            "module": identity["version"],
            "distribution": identity["version"],
            "isolated": True,
        }:
            raise RuntimeError("Installed identity mismatch")

        def write(name, value):
            path = work / name
            path.write_text(json.dumps(value))
            return str(path)

        def cli(module, *args):
            return json.loads(
                command(
                    [str(python), "-I", "-m", "inateck_wallbox." + module, *args], work
                )
            )

        samples = [
            {"at": 0, "health": True, "rounds": 10, "uptime": 1000},
            {"at": 30, "health": True, "rounds": 11, "uptime": 1030},
            {"at": 60, "health": False, "rounds": 11, "uptime": 1030},
            {"at": 90, "health": True, "rounds": 0, "uptime": 2},
            {"at": 120, "health": True, "rounds": 1, "uptime": 32},
        ]
        direct = cli(
            "receiver_health",
            write("observations.json", {"end": 150, "observations": samples}),
        )
        ids = {
            "health": "binary_sensor.receiver_roundtrip",
            "rounds": "sensor.receiver_rounds",
            "uptime": "sensor.receiver_uptime",
        }
        histories = []
        for role, entity in ids.items():
            rows = []
            for sample in samples:
                value = sample[role]
                state_value = (
                    ("on" if value else "off") if role == "health" else str(value)
                )
                seconds = sample["at"]
                rows.append(
                    {
                        "last_changed": f"2026-01-01T00:{seconds // 60:02d}:{seconds % 60:02d}Z",
                        "state": state_value,
                    }
                )
            rows[0]["entity_id"] = entity
            histories.append(rows)
        imported = cli(
            "receiver_history",
            write("history.json", histories),
            "--start",
            "2026-01-01T00:00:00Z",
            "--end",
            "2026-01-01T00:02:30Z",
            "--health",
            ids["health"],
            "--rounds",
            ids["rounds"],
            "--uptime",
            ids["uptime"],
        )
        if (
            any(imported.get(key) != value for key, value in direct.items())
            or direct["seconds"] != {"confirmed": 60, "unconfirmed": 30, "unknown": 60}
            or direct["reset_observations"] != 1
        ):
            raise RuntimeError("History reconstruction rehearsal failed")
        legacy = [
            "494e415445434b31",
            "00000000000004b0",
            "00000000000001f4",
            "0000000000000258",
            "8000000000000002",
        ]
        candidate = cli(
            "energy_migration",
            write("legacy.json", {"schema_version": 1, "legacy_words": legacy}),
        )
        if (
            candidate.get("words") != legacy
            or candidate.get("history_incomplete") != 1
            or candidate.get("reserved") != 0
        ):
            raise RuntimeError("Energy candidate rehearsal failed")
        layout = {
            "schema_version": 1,
            "flash_size_bytes": 4194304,
            "active_partition": "app0",
            "target_partition": "app1",
            "partitions": [
                {
                    "name": "nvs",
                    "kind": "data",
                    "subtype": "nvs",
                    "offset": 36864,
                    "size": 20480,
                },
                {
                    "name": "otadata",
                    "kind": "data",
                    "subtype": "ota",
                    "offset": 57344,
                    "size": 8192,
                },
                {
                    "name": "app0",
                    "kind": "app",
                    "subtype": "ota_0",
                    "offset": 65536,
                    "size": 1048576,
                },
                {
                    "name": "app1",
                    "kind": "app",
                    "subtype": "ota_1",
                    "offset": 1114112,
                    "size": 1572864,
                },
            ],
        }
        image = work / "synthetic-not-firmware.bin"
        payload = b"\x00" * 1048577
        image.write_bytes(payload)
        size = cli("ota_size", write("layout.json", layout), str(image))
        if (
            size.get("fits_recorded_target") is not True
            or size.get("fits_both_recorded_ota_slots") is not False
            or size.get("image_format_validated") is not False
            or size.get("installation_approved") is not False
            or size.get("image_sha256") != hashlib.sha256(payload).hexdigest()
        ):
            raise RuntimeError("OTA size rehearsal failed")
    return {
        "schema_version": 1,
        "synthetic_only": True,
        "artifact": identity,
        "isolated_install_verified": True,
        "dependency_downloads_requested": False,
        "checks": {
            "installed_identity": True,
            "history_matches_direct_report": True,
            "earlier_outage_and_reset_retained": True,
            "energy_words_and_warning_preserved": True,
            "target_and_other_slot_distinguished": True,
            "image_acceptance_not_inferred": True,
        },
        "passed": True,
        "hardware_acceptance": False,
        "device_operations_by_rehearsal": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run_rehearsal(args.wheel)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        EOFError,
        zipfile.BadZipFile,
        zlib.error,
        subprocess.TimeoutExpired,
    ):
        parser.exit(2, "Diagnostic package rehearsal failed.\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
