"""Exercise trusted HA ZIPs across fresh processes with synthetic saved storage.

No live HA, network, account, ESP or charger is used. Only temporary installs
are replaced. Both archives contain Python code: use trusted project artifacts.
"""

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

PREFIX = "custom_components/inateck_wallbox/"
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_EXPANDED_BYTES = 16 * 1024 * 1024


def read_archive(path: Path) -> tuple[dict[str, bytes], dict]:
    """Validate complete component archives before writing any member."""
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Archive size limit exceeded")
    members = {}
    total = 0
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > 256:
            raise ValueError("Archive member limit exceeded")
        for info in archive.infolist():
            name = PurePosixPath(info.filename)
            if (
                not info.filename.startswith(PREFIX)
                or ".." in name.parts
                or "\\" in info.filename
                or name.is_absolute()
                or str(name) != info.filename.rstrip("/")
                or info.flag_bits & 1
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                raise ValueError("Unsupported archive member")
            if info.is_dir():
                continue
            if info.filename in members:
                raise ValueError("Duplicate archive member")
            if name.suffix not in (".py", ".json", ".png") and name.name not in {
                "LICENSE",
                "services.yaml",
            }:
                raise ValueError("Unexpected component file")
            total += info.file_size
            if total > MAX_EXPANDED_BYTES:
                raise ValueError("Expanded archive size limit exceeded")
            value = archive.read(info)
            if len(value) != info.file_size:
                raise ValueError("Invalid archive member size")
            members[info.filename] = value
    try:
        manifest = json.loads(members[PREFIX + "manifest.json"])
        if (
            manifest["domain"] != "inateck_wallbox"
            or not isinstance(manifest["version"], str)
            or not manifest["version"]
            or PREFIX + "__init__.py" not in members
        ):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid component manifest") from None
    return members, manifest


def install_archive(path: Path, destination: Path) -> dict:
    members, manifest = read_archive(path)
    for name, value in members.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
    return {
        "version": manifest["version"],
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def check_transition(
    baseline: Path,
    candidate: Path,
    python: str,
    *,
    retained_local: bool = False,
    journal: bool = False,
) -> dict:
    root = Path(__file__).resolve().parents[1]
    _, old_manifest = read_archive(baseline)
    _, new_manifest = read_archive(candidate)
    report = {
        "synthetic_only": True,
        "retained_local_check": retained_local,
        "journal_check": journal,
        "version_change": old_manifest["version"] != new_manifest["version"],
        "phases": [],
    }
    with tempfile.TemporaryDirectory(prefix="inateck-upgrade-check-") as temp:
        work = Path(temp)
        previous = None
        for index, (label, artifact) in enumerate(
            (("baseline", baseline), ("upgrade", candidate), ("rollback", baseline))
        ):
            install = work / label
            install.mkdir()
            identity = install_archive(artifact, install)
            tests = install / "tests_ha"
            tests.mkdir()
            shutil.copy2(root / "tests_ha/conftest.py", tests / "conftest.py")
            shutil.copy2(
                root / "tests_release/ha_transition_stage.py", tests / "test_stage.py"
            )
            shutil.copy2(root / "pytest-ha.ini", install / "pytest-ha.ini")
            output = work / f"state-{index}.json"
            environment = {
                **os.environ,
                "PYTHONPATH": str(install),
                "INATECK_TRANSITION_INPUT": str(previous) if previous else "",
                "INATECK_TRANSITION_OUTPUT": str(output),
                "INATECK_TRANSITION_VERSION": identity["version"],
                "INATECK_RETAINED_CHECK": "1" if retained_local else "0",
                "INATECK_JOURNAL_CHECK": "1" if journal else "0",
            }
            result = subprocess.run(
                [
                    python,
                    "-m",
                    "pytest",
                    "-c",
                    "pytest-ha.ini",
                    "-q",
                    "--disable-warnings",
                    "--tb=short",
                    "tests_ha/test_stage.py",
                ],
                check=False,
                cwd=install,
                env=environment,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode:
                raise RuntimeError(f"{label} failed:\n{result.stdout}\n{result.stderr}")
            saved = json.loads(output.read_text())
            report["phases"].append(
                {
                    "phase": label,
                    **identity,
                    "scenarios": {key: value["checks"] for key, value in saved.items()},
                }
            )
            previous = output
    report["passed"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--retained-local",
        action="store_true",
        help="Also exercise retained-local entities; both archives must support this format",
    )
    parser.add_argument(
        "--journal",
        action="store_true",
        help="Also exercise journal storage; both archives must support it",
    )
    args = parser.parse_args()
    if args.baseline is None and args.candidate is None:
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / PREFIX / "manifest.json").read_text())
        args.baseline = args.candidate = (
            root / "dist" / ("inateck-wallbox-ha-" + manifest["version"] + ".zip")
        )
    elif args.baseline is None or args.candidate is None:
        parser.error("Supply both --baseline and --candidate, or neither")
    report = check_transition(
        args.baseline.resolve(),
        args.candidate.resolve(),
        args.python,
        retained_local=args.retained_local,
        journal=args.journal,
    )
    encoded = json.dumps(report, indent=2)
    if args.report:
        args.report.write_text(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
