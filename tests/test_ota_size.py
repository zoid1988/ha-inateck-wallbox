"""Synthetic saved layouts/files; no image upload, ESP or network operation."""

import copy
import hashlib
import json
import subprocess
import sys

import pytest

from inateck_wallbox import ota_size as module
from inateck_wallbox.ota_size import assess_ota_size, image_identity


def layout():
    return {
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


def test_target_and_future_slot_capacity_are_separate():
    report = assess_ota_size(layout(), 1200000)
    assert report["fits_recorded_target"] is True
    assert report["fits_both_recorded_ota_slots"] is False
    assert report["target_margin_bytes"] == 372864
    assert report["installation_approved"] is False
    assert report["image_format_validated"] is False
    assert report["device_operations"] == 0


@pytest.mark.parametrize(
    "size,fits,margin", [(1572863, True, 1), (1572864, True, 0), (1572865, False, -1)]
)
def test_exact_fit_and_one_byte_over(size, fits, margin):
    report = assess_ota_size(layout(), size)
    assert report["fits_recorded_target"] is fits
    assert report["target_margin_bytes"] == margin


def test_active_slot_reversal_changes_actual_target_capacity():
    source = layout()
    source["active_partition"], source["target_partition"] = "app1", "app0"
    assert assess_ota_size(source, 1200000)["fits_recorded_target"] is False


@pytest.mark.parametrize(
    "damage",
    [
        "overlap",
        "outside",
        "same_slot",
        "missing_nvs",
        "missing_otadata",
        "bad_otadata_size",
        "duplicate_slot",
        "third_slot",
        "duplicate_name",
        "bool_offset",
        "float_size",
        "negative_offset",
        "zero_size",
        "unknown_field",
    ],
)
def test_bad_layouts_are_rejected(damage):
    source = layout()
    if damage == "overlap":
        source["partitions"][3]["offset"] -= 1
    elif damage == "outside":
        source["flash_size_bytes"] = 2000000
    elif damage == "same_slot":
        source["target_partition"] = "app0"
    elif damage == "missing_nvs":
        source["partitions"][0]["subtype"] = "other"
    elif damage == "missing_otadata":
        source["partitions"][1]["subtype"] = "other"
    elif damage == "bad_otadata_size":
        source["partitions"][1]["size"] -= 1
    elif damage == "duplicate_slot":
        source["partitions"][3]["subtype"] = "ota_0"
    elif damage == "third_slot":
        source["partitions"][3]["subtype"] = "ota_2"
    elif damage == "duplicate_name":
        source["partitions"][3]["name"] = "app0"
    elif damage == "bool_offset":
        source["partitions"][0]["offset"] = True
    elif damage == "float_size":
        source["partitions"][0]["size"] = 20480.0
    elif damage == "negative_offset":
        source["partitions"][0]["offset"] = -1
    elif damage == "zero_size":
        source["partitions"][0]["size"] = 0
    else:
        source["private"] = "PRIVATE-INPUT"
    with pytest.raises(ValueError):
        assess_ota_size(source, 1000000)


@pytest.mark.parametrize("size", [0, -1, True, 1.5, 33554433])
def test_invalid_image_lengths_are_not_coerced(size):
    with pytest.raises(ValueError):
        assess_ota_size(layout(), size)


def test_snapshot_is_not_mutated_and_labels_are_not_reported():
    source = layout()
    source["partitions"][0]["name"] = "PRIVATE_LABEL"
    before = copy.deepcopy(source)
    report = assess_ota_size(source, 1024)
    assert "PRIVATE_LABEL" not in json.dumps(report)
    assert source == before


def run_cli(source, image):
    return subprocess.run(
        [sys.executable, "-m", "inateck_wallbox.ota_size", str(source), str(image)],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_cli_hashes_actual_bytes_and_does_not_expose_file_data_or_paths(tmp_path):
    source, image = tmp_path / "layout.json", tmp_path / "private-image.bin"
    source.write_text(json.dumps(layout()))
    content = b"PRIVATE_IMAGE_DATA" * 100
    image.write_bytes(content)
    result = run_cli(source, image)
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["image_bytes"] == len(content)
    assert report["image_sha256"] == hashlib.sha256(content).hexdigest()
    assert report["image_format_validated"] is False
    assert "PRIVATE_IMAGE_DATA" not in result.stdout and str(image) not in result.stdout
    assert image.read_bytes() == content


def test_empty_and_oversized_images_are_rejected(tmp_path, monkeypatch):
    image = tmp_path / "image.bin"
    image.write_bytes(b"")
    with pytest.raises(ValueError):
        image_identity(image)
    image.write_bytes(b"a" * 11)
    monkeypatch.setattr(module, "MAX_IMAGE_BYTES", 10)
    with pytest.raises(ValueError):
        image_identity(image)


def test_cli_duplicate_fields_and_invalid_input_have_fixed_error(tmp_path):
    source, image = tmp_path / "layout.json", tmp_path / "image.bin"
    image.write_bytes(b"a")
    source.write_text('{"schema_version":2,"schema_version":1}')
    result = run_cli(source, image)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == "Invalid saved layout or firmware file.\n"


def test_nonstring_active_slot_is_rejected():
    source = layout()
    source["active_partition"] = []
    with pytest.raises(TypeError):
        assess_ota_size(source, 1)


def test_factory_active_layout_is_not_guessed():
    source = layout()
    source["active_partition"] = "factory"
    with pytest.raises(ValueError):
        assess_ota_size(source, 1)


def test_cli_layout_read_is_bounded(tmp_path, monkeypatch, capsys):
    source, image = tmp_path / "layout.json", tmp_path / "image.bin"
    source.write_bytes(b" " * 100)
    image.write_bytes(b"a")
    monkeypatch.setattr(module, "MAX_LAYOUT_BYTES", 10)
    monkeypatch.setattr(sys, "argv", ["ota_size", str(source), str(image)])
    with pytest.raises(SystemExit) as result:
        module.main()
    assert result.value.code == 2
    assert capsys.readouterr().err == "Invalid saved layout or firmware file.\n"
