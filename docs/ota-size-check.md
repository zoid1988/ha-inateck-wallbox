# Check OTA file size against a saved layout

`inateck_wallbox.ota_size` reads a saved partition snapshot and a local firmware
file. It reports byte-size fit and the SHA256 of the bytes read. It never opens
an ESP connection, reads flash, uploads an image or changes the running firmware.

ESP-IDF's [OTA documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/ota.html)
describes application updates into the OTA app slot not currently selected for
booting, with an OTA-data partition. This tool deliberately supports the narrow
case of two recorded application slots, `ota_0` and `ota_1`, and one 8192-byte OTA
data region. Factory-active and larger multi-slot layouts are not inferred.

## Saved snapshot

Use the **actual device's reviewed, current layout and running/target slot**,
recorded before the planned update. This synthetic example only illustrates
the JSON schema; it is not a layout to flash or assume for an existing ESP:

```json
{
  "schema_version": 1,
  "flash_size_bytes": 4194304,
  "active_partition": "app0",
  "target_partition": "app1",
  "partitions": [
    {"name": "nvs", "kind": "data", "subtype": "nvs", "offset": 36864, "size": 20480},
    {"name": "otadata", "kind": "data", "subtype": "ota", "offset": 57344, "size": 8192},
    {"name": "app0", "kind": "app", "subtype": "ota_0", "offset": 65536, "size": 1048576},
    {"name": "app1", "kind": "app", "subtype": "ota_1", "offset": 1114112, "size": 1572864}
  ]
}
```

All sizes and offsets are integer bytes, not hexadecimal strings or kB/MB.
Names identify rows within the snapshot; source names and offsets are not copied
into the report. Record all partitions, not just the two app rows, so overlaps
with NVS and other data regions can be detected. Duplicate/unknown JSON fields,
repeated names/subtypes, overlap, out-of-bounds regions, missing NVS/OTA data and
using the active slot as the target are rejected.

## Command and result

After installing the protocol package:

```sh
python -m inateck_wallbox.ota_size saved-layout.json firmware.ota.bin
```

Choose the reviewed **application OTA image**. The filename is not checked as
proof of its format. A factory image or arbitrary file can fit by size too.
`image_format_validated` and `installation_approved` therefore remain false.
The report contains:

- Actual input-file byte count and SHA256.
- Recorded active/target capacities and target margin, negative when too large.
- `fits_recorded_target`, separately from `fits_both_recorded_ota_slots`.
  A candidate may fit the next slot but not the other slot for a later update.
- Recorded NVS-region count and explicit limits; no device operations.

Exit status 0 means the inputs were assessed, **not that the file fits**. Inspect
the result fields. Invalid inputs return status 2 with a fixed error, without
source paths, raw layout contents or image bytes. Input is bounded to 64 KiB of
layout JSON, 32 partitions, 64 MiB recorded flash and 32 MiB of image bytes.
The firmware may contain credentials; keep real images/snapshots outside Git.

## What this does not establish

A snapshot can be stale or refer to another ESP; a later boot can change the
running/next OTA slot. File hashes identify the bytes read, not device identity
or authenticity. This is not an ESP image parser or full partition validator:
chip/revision, alignment, bootloader/table reservations, signature/encryption
requirements and rollback policy remain for the established image/update tools.
No protection is disabled or bypassed by this tool.

An NVS region in the snapshot is not a backup or an energy migration. The
[checkpoint candidate](energy-checkpoint-migration.md), entity/statistics review,
real OTA/rollback path and [hardware acceptance](hardware-acceptance.md) remain
separate. No installation action follows automatically from this report.
