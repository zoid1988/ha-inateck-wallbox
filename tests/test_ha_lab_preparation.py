"""Manifest-driven preparation without importing or starting Home Assistant."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def preparation(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "tools/prepare_ha_lab.py"
    spec = importlib.util.spec_from_file_location("lab_preparation", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module,
        "distribution",
        lambda _: SimpleNamespace(locate_file=lambda _: tmp_path),
    )
    monkeypatch.setattr(module, "BROWSER_COMPONENTS", ("synthetic",))
    return module


def manifest(root, domain, **values):
    target = root / domain / "manifest.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(values))


def test_dependency_cycle_and_duplicate_pins_resolve_without_loading_components(
    preparation, tmp_path
):
    manifest(
        tmp_path,
        "synthetic",
        dependencies=["child"],
        requirements=["Package_Name==1.2"],
    )
    manifest(
        tmp_path,
        "child",
        dependencies=["synthetic"],
        requirements=["package-name==1.2", "another==3.4"],
    )
    assert preparation.browser_requirements() == ["another==3.4", "package-name==1.2"]


@pytest.mark.parametrize(
    "requirement",
    ["package>=1", "https://outside.example.test/package.whl", "--option"],
)
def test_preparation_accepts_only_exact_package_pins(
    preparation, tmp_path, requirement
):
    manifest(tmp_path, "synthetic", requirements=[requirement])
    with pytest.raises(ValueError, match="browser requirement"):
        preparation.browser_requirements()


def test_conflicting_transitive_versions_fail_before_installation(
    preparation, tmp_path
):
    manifest(tmp_path, "synthetic", dependencies=["child"], requirements=["package==1"])
    manifest(tmp_path, "child", requirements=["package==2"])
    with pytest.raises(ValueError, match="Conflicting"):
        preparation.browser_requirements()
