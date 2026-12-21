"""Check file size against a saved two-slot OTA layout; never access a device."""

import argparse
import hashlib
import json
import re
from itertools import pairwise
from pathlib import Path

MAX_LAYOUT_BYTES = 65536
MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_FLASH_BYTES = 64 * 1024 * 1024
LABEL = re.compile(r"[A-Za-z0-9_]{1,32}\Z")


def _integer(value: object, *, positive: bool = False) -> bool:
    return type(value) is int and (value > 0 if positive else value >= 0)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated layout field")
        result[key] = value
    return result


def assess_ota_size(layout: object, image_bytes: int) -> dict:
    """Assess arithmetic fit only; the recorded layout is not device attestation."""
    fields = {
        "schema_version",
        "flash_size_bytes",
        "active_partition",
        "target_partition",
        "partitions",
    }
    if type(layout) is not dict or set(layout) != fields:
        raise ValueError("Invalid layout schema")
    if type(layout["schema_version"]) is not int or layout["schema_version"] != 1:
        raise ValueError("Unsupported layout schema")
    flash = layout["flash_size_bytes"]
    if not _integer(flash, positive=True) or flash > MAX_FLASH_BYTES:
        raise ValueError("Invalid flash size")
    if not _integer(image_bytes, positive=True) or image_bytes > MAX_IMAGE_BYTES:
        raise ValueError("Invalid image size")
    partitions = layout["partitions"]
    if type(partitions) is not list or not 1 <= len(partitions) <= 32:
        raise ValueError("Invalid partition list")
    names, ota, regions = {}, {}, []
    nvs_count = ota_data_count = 0
    for row in partitions:
        if type(row) is not dict or set(row) != {
            "name",
            "kind",
            "subtype",
            "offset",
            "size",
        }:
            raise ValueError("Invalid partition schema")
        name, kind, subtype = row["name"], row["kind"], row["subtype"]
        if not isinstance(name, str) or not LABEL.fullmatch(name) or name in names:
            raise ValueError("Invalid or repeated partition name")
        if (
            kind not in ("app", "data")
            or not isinstance(subtype, str)
            or not LABEL.fullmatch(subtype)
        ):
            raise ValueError("Invalid partition type")
        offset, size = row["offset"], row["size"]
        if (
            not _integer(offset)
            or not _integer(size, positive=True)
            or offset + size > flash
        ):
            raise ValueError("Partition outside recorded flash")
        names[name] = row
        regions.append((offset, offset + size))
        if kind == "app" and subtype.startswith("ota_"):
            if subtype not in ("ota_0", "ota_1") or subtype in ota:
                raise ValueError("Unsupported or repeated OTA slot")
            ota[subtype] = row
        if kind == "data" and subtype == "nvs":
            nvs_count += 1
        if kind == "data" and subtype == "ota":
            ota_data_count += 1
            if size != 8192:
                raise ValueError("Invalid OTA data size")
    ordered = sorted(regions)
    if any(right[0] < left[1] for left, right in pairwise(ordered)):
        raise ValueError("Overlapping recorded partitions")
    if set(ota) != {"ota_0", "ota_1"} or ota_data_count != 1 or nvs_count < 1:
        raise ValueError("Required two-slot receiver layout missing")
    active_name, target_name = layout["active_partition"], layout["target_partition"]
    if not isinstance(active_name, str) or not isinstance(target_name, str):
        raise TypeError("Invalid active or target partition")
    if active_name == target_name or {active_name, target_name} != {
        p["name"] for p in ota.values()
    }:
        raise ValueError("Target must be the other recorded OTA slot")
    active, target = names[active_name], names[target_name]
    return {
        "schema_version": 1,
        "assessment": "file_size_against_recorded_layout_only",
        "image_bytes": image_bytes,
        "recorded_flash_bytes": flash,
        "active_slot_bytes": active["size"],
        "target_slot_bytes": target["size"],
        "target_margin_bytes": target["size"] - image_bytes,
        "fits_recorded_target": image_bytes <= target["size"],
        "fits_both_recorded_ota_slots": image_bytes
        <= min(active["size"], target["size"]),
        "nvs_regions_recorded": nvs_count,
        "image_format_validated": False,
        "installation_approved": False,
        "device_operations": 0,
        "limits": [
            "The snapshot may be stale or belong to another device.",
            "No chip, image type, alignment, boot policy, signature or encryption validation.",
            "No NVS backup, migration, network availability or physical rollback proof.",
        ],
    }


def image_identity(path: Path) -> tuple[int, str]:
    if not path.is_file():
        raise ValueError("Regular image file required")
    size, digest = 0, hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(65536):
            size += len(chunk)
            if size > MAX_IMAGE_BYTES:
                raise ValueError("Image size limit exceeded")
            digest.update(chunk)
    if size == 0:
        raise ValueError("Empty image")
    return size, digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check an OTA file against a saved layout; no device access."
    )
    parser.add_argument("layout", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    try:
        if not args.layout.is_file():
            raise ValueError("Regular layout file required")
        with args.layout.open("rb") as stream:
            raw = stream.read(MAX_LAYOUT_BYTES + 1)
        if len(raw) > MAX_LAYOUT_BYTES:
            raise ValueError("Layout size limit exceeded")
        layout = json.loads(raw, object_pairs_hook=_unique)
        size, digest = image_identity(args.image)
        report = assess_ota_size(layout, size)
        report["image_sha256"] = digest
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(2, "Invalid saved layout or firmware file.\n")
    print(json.dumps(report, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
