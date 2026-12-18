"""Archive boundaries for the temporary, synthetic HA upgrade rehearsal."""

import importlib.util
import json
import stat
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def tool():
    path = Path(__file__).resolve().parents[1] / "tools/check_ha_upgrade.py"
    spec = importlib.util.spec_from_file_location("upgrade_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def archive(tmp_path, *, manifest=None, extras=(), initializer=True):
    path = tmp_path / "synthetic.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "custom_components/inateck_wallbox/manifest.json",
            json.dumps(
                manifest
                if manifest is not None
                else {"domain": "inateck_wallbox", "version": "0.1.0-alpha.test"}
            ),
        )
        if initializer:
            z.writestr(
                "custom_components/inateck_wallbox/__init__.py",
                "# synthetic, not executed\n",
            )
        for name, value in extras:
            z.writestr(name, value)
    return path


def test_valid_archive_installs_only_its_component_in_empty_temp_root(tool, tmp_path):
    source = archive(tmp_path)
    target = tmp_path / "installation"
    result = tool.install_archive(source, target)
    assert result["version"] == "0.1.0-alpha.test"
    assert len(result["sha256"]) == 64
    assert (target / "custom_components/inateck_wallbox/__init__.py").is_file()
    assert len(list(target.rglob("*.py"))) == 1


@pytest.mark.parametrize(
    "name",
    [
        "../outside.py",
        "/outside.py",
        "custom_components/inateck_wallbox/../../outside.py",
        "custom_components/inateck_wallbox/./__init__.py",
        "custom_components/inateck_wallbox//__init__.py",
        "custom_components/inateck_wallbox\\outside.py",
        "custom_components/other/__init__.py",
        "custom_components/inateck_wallbox/private.bin",
    ],
)
def test_unexpected_or_aliased_paths_fail_before_any_write(tool, tmp_path, name):
    source = archive(tmp_path, extras=[(name, b"synthetic")])
    target = tmp_path / "installation"
    with pytest.raises(ValueError):
        tool.install_archive(source, target)
    assert not target.exists()


def test_duplicate_member_is_not_last_write_wins(tool, tmp_path):
    with pytest.warns(UserWarning):
        source = archive(
            tmp_path,
            extras=[("custom_components/inateck_wallbox/__init__.py", b"duplicate")],
        )
    with pytest.raises(ValueError, match="Duplicate"):
        tool.read_archive(source)


def test_symlink_member_is_rejected(tool, tmp_path):
    source = archive(tmp_path)
    with zipfile.ZipFile(source, "a") as z:
        link = zipfile.ZipInfo("custom_components/inateck_wallbox/link.py")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(link, "../target")
    with pytest.raises(ValueError, match="Unsupported"):
        tool.read_archive(source)


@pytest.mark.parametrize(
    "manifest",
    [
        [],
        {},
        {"domain": "other", "version": "1"},
        {"domain": "inateck_wallbox", "version": ""},
        {"domain": "inateck_wallbox", "version": 1},
    ],
)
def test_incomplete_or_wrong_manifest_fails(tool, tmp_path, manifest):
    with pytest.raises(ValueError, match="manifest"):
        tool.read_archive(archive(tmp_path, manifest=manifest))


def test_missing_initializer_is_not_a_complete_component(tool, tmp_path):
    with pytest.raises(ValueError, match="manifest"):
        tool.read_archive(archive(tmp_path, initializer=False))


@pytest.mark.parametrize("limit", ["MAX_ARCHIVE_BYTES", "MAX_EXPANDED_BYTES"])
def test_archive_size_limits_reject_without_install(tool, tmp_path, monkeypatch, limit):
    source = archive(tmp_path)
    monkeypatch.setattr(tool, limit, 1)
    with pytest.raises(ValueError, match="limit"):
        tool.install_archive(source, tmp_path / "installation")
    assert not (tmp_path / "installation").exists()


def test_invalid_candidate_never_starts_baseline_process(tool, tmp_path):
    baseline = archive(tmp_path)
    broken = tmp_path / "broken.zip"
    with zipfile.ZipFile(broken, "w") as z:
        z.writestr("unrelated.txt", "not an integration")
    with patch.object(tool.subprocess, "run") as run:
        with pytest.raises(ValueError):
            tool.check_transition(baseline, broken, "unused-python")
    run.assert_not_called()


def test_one_sided_version_selection_is_rejected(tool, monkeypatch):
    monkeypatch.setattr(tool.sys, "argv", ["check_ha_upgrade", "--baseline", "old.zip"])
    with patch.object(tool, "check_transition") as run:
        with pytest.raises(SystemExit) as error:
            tool.main()
    assert error.value.code == 2
    run.assert_not_called()
