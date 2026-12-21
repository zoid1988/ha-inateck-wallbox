"""Bounded trusted-wheel inspection and credential-free subprocess setup."""

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "diagnostic_package_tool", ROOT / "tools/check_diagnostic_package.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def wheel(tmp_path, *, name="inateck-wallbox-protocol", omit=None, extra=None):
    path = tmp_path / "inateck_wallbox_protocol-0.1.0a10-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for member in sorted(module.REQUIRED):
            if member != omit:
                archive.writestr(member, "# synthetic inspection fixture\n")
        archive.writestr(
            "inateck_wallbox_protocol-0.1.0a10.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: {name}\nVersion: 0.1.0a10\n",
        )
        if extra:
            archive.writestr(extra, "PRIVATE-MARKER")
    return path


def test_complete_wheel_identity_and_snapshot_bytes(tmp_path):
    path = wheel(tmp_path)
    data, identity = module.inspect_wheel(path)
    assert data == path.read_bytes()
    assert identity["distribution"] == "inateck-wallbox-protocol"
    assert identity["version"] == "0.1.0a10"
    assert str(path) not in json.dumps(identity)


@pytest.mark.parametrize(
    "damage",
    ["missing_module", "wrong_distribution", "traversal", "absolute", "backslash"],
)
def test_invalid_artifact_is_rejected_before_install(tmp_path, damage):
    options = {}
    if damage == "missing_module":
        options["omit"] = "inateck_wallbox/receiver_history.py"
    elif damage == "wrong_distribution":
        options["name"] = "other-project"
    else:
        options["extra"] = {
            "traversal": "../outside.py",
            "absolute": "/outside.py",
            "backslash": "bad\\member.py",
        }[damage]
    with pytest.raises(ValueError):
        module.inspect_wheel(wheel(tmp_path, **options))


def test_wheel_read_has_a_bound(tmp_path, monkeypatch):
    path = wheel(tmp_path)
    monkeypatch.setattr(module, "MAX_WHEEL_BYTES", 10)
    with pytest.raises(ValueError):
        module.inspect_wheel(path)


def test_child_environment_does_not_inherit_account_or_source_context(monkeypatch):
    for key in (
        "HA_TOKEN",
        "SUPERVISOR_TOKEN",
        "ORIGIN_PASSWORD",
        "PYTHONPATH",
        "PYTHONHOME",
    ):
        monkeypatch.setenv(key, "PRIVATE-MARKER")
    env = module.environment()
    assert "PRIVATE-MARKER" not in env.values()
    assert (
        not {
            "HA_TOKEN",
            "SUPERVISOR_TOKEN",
            "ORIGIN_PASSWORD",
            "PYTHONPATH",
            "PYTHONHOME",
        }
        & env.keys()
    )


def test_cli_failure_has_no_peer_error_or_source_path(tmp_path, monkeypatch, capsys):
    def failed(path):
        raise RuntimeError("PRIVATE-MARKER")

    monkeypatch.setattr(module, "run_rehearsal", failed)
    monkeypatch.setattr(
        sys,
        "argv",
        ["check_diagnostic_package", "--wheel", str(tmp_path / "private.whl")],
    )
    with pytest.raises(SystemExit) as result:
        module.main()
    output = capsys.readouterr()
    assert result.value.code == 2 and output.out == ""
    assert output.err == "Diagnostic package rehearsal failed.\n"
