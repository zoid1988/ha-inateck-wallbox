"""An installed package and its HA archive must identify the same release."""

import json
import tomllib
from importlib.metadata import version
from pathlib import Path

from packaging.version import Version

from inateck_wallbox import __version__


def test_imported_version_matches_installed_distribution():
    assert Version(__version__) == Version(version("inateck-wallbox-protocol"))


def test_ha_manifest_and_python_project_identify_same_release():
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text())
    manifest = json.loads(
        (root / "custom_components/inateck_wallbox/manifest.json").read_text()
    )
    assert Version(project["project"]["version"]) == Version(__version__)
    assert Version(manifest["version"]) == Version(__version__)
