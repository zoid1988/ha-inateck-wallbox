import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

import pytest


def scanner():
    path = Path(__file__).resolve().parents[1] / "tools/check_public_tree.py"
    spec = importlib.util.spec_from_file_location("public_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_public_tree():
    assert scanner().inspect(Path(__file__).resolve().parents[1]) == []


def test_scanner_reports_locations_without_values(tmp_path):
    fragment = "eyJ" + "synthetic_test_only"
    fake = ".".join([fragment, fragment, "x" * 24])
    (tmp_path / "sample.txt").write_text(fake)
    issues = scanner().inspect(tmp_path)
    assert len(issues) == 1 and "JWT-like" in issues[0]
    assert fake not in issues[0]
    (tmp_path / "firmware.bin").write_bytes(b"not a firmware")
    assert any("binary file type" in issue for issue in scanner().inspect(tmp_path))


def copy_brand_icons(root):
    source = (
        Path(__file__).resolve().parents[1] / "custom_components/inateck_wallbox/brand"
    )
    target = root / "custom_components/inateck_wallbox/brand"
    target.mkdir(parents=True)
    for path in source.glob("*.png"):
        shutil.copyfile(path, target / path.name)
    return target


def test_scanner_accepts_only_reviewed_brand_image_locations(tmp_path):
    target = copy_brand_icons(tmp_path)
    assert scanner().inspect(tmp_path) == []
    shutil.copyfile(target / "icon.png", tmp_path / "private.png")
    assert scanner().inspect(tmp_path) == ["private.png: unexpected binary content"]


def test_brand_images_cannot_hide_text_metadata(tmp_path):
    target = copy_brand_icons(tmp_path)
    path = target / "icon.png"
    data = path.read_bytes()
    content = b"tEXt" + b"Comment\0private-metadata-marker"
    chunk = (
        struct.pack(">I", len(content) - 4)
        + content
        + struct.pack(">I", zlib.crc32(content))
    )
    path.write_bytes(data[:33] + chunk + data[33:])
    issues = scanner().inspect(tmp_path)
    assert len(issues) == 1 and "metadata" in issues[0]
    assert "private-metadata-marker" not in issues[0]


@pytest.mark.parametrize("corruption", ["dimensions", "checksum", "trailing_data"])
def test_corrupt_brand_images_are_rejected(tmp_path, corruption):
    path = copy_brand_icons(tmp_path) / "icon.png"
    data = bytearray(path.read_bytes())
    if corruption == "dimensions":
        data[16:20] = struct.pack(">I", 128)
        data[29:33] = struct.pack(">I", zlib.crc32(data[12:29]))
    elif corruption == "checksum":
        data[29] ^= 1
    else:
        data += b"unexpected trailing data"
    path.write_bytes(data)
    assert len(scanner().inspect(tmp_path)) == 1


def test_ha_zip_keeps_brand_assets_and_rejects_unreviewed_binaries(tmp_path):
    root = Path(__file__).resolve().parents[1]
    target = copy_brand_icons(tmp_path)
    component = target.parent
    (component / "manifest.json").write_text(json.dumps({"version": "test"}))
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("build_ha_alpha.py", "check_public_tree.py"):
        shutil.copyfile(root / "tools" / name, tools / name)
    result = subprocess.run(
        [sys.executable, str(tools / "build_ha_alpha.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    package = tmp_path / "dist/inateck-wallbox-ha-test.zip"
    first_build = package.read_bytes()
    with zipfile.ZipFile(package) as archive:
        for name in ("icon.png", "icon@2x.png"):
            assert (
                archive.read("custom_components/inateck_wallbox/brand/" + name)
                == (target / name).read_bytes()
            )
        assert all(
            info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist()
        )
        assert all(info.external_attr >> 16 == 0o100644 for info in archive.infolist())
    for path in component.rglob("*"):
        if path.is_file():
            os.utime(path, (1700000000, 1700000000))
            path.chmod(0o600)
    result = subprocess.run(
        [sys.executable, str(tools / "build_ha_alpha.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert package.read_bytes() == first_build
    (component / "unreviewed.png").write_bytes((target / "icon.png").read_bytes())
    result = subprocess.run(
        [sys.executable, str(tools / "build_ha_alpha.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0 and "Unexpected alpha source" in result.stderr
