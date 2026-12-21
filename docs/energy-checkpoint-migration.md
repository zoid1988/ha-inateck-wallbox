# Prepare a legacy energy-checkpoint candidate

`inateck_wallbox.energy_migration` prepares a **logical review candidate** for
the public receiver's energy record from the examined private five-word record.
It reads a local JSON file only. It does not read NVS, connect to HA/ESP/Origin,
install firmware or write a device. No import action is added to the receiver.
Physical installation and energy/entity migration remain separate acceptance work.

## Required source

Use the five exact unsigned 64-bit words from an initialized, owner-provided
checkpoint, with independently reviewed source/receiver identity. Each word must
be exactly 16 hexadecimal characters. Hex strings preserve values above the
precision of JSON consumers that convert numbers to floating point.

The examined logical layout is:

1. Format marker/version.
2. Accumulated observed total in integer Wh.
3. Last trusted raw session counter in Wh.
4. Last trusted device duration in seconds.
5. Epoch count and the latched uncertain-forward-jump bit.

The old historical-warning flag was stored separately. Its absence from these
five words must not be interpreted as clean history. The candidate therefore
always sets `history_incomplete` to 1 and `reserved` to 0; all five original words,
including the uncertain-jump bit, are preserved exactly.

A displayed HA kWh value, an OTA application image or the rounded energy graph
does **not** supply this checkpoint. The tool does not invent the missing raw
counter, duration or epochs from a total, and does not extract anything from a
flash image. Structural validity is not proof of authenticity or meter accuracy.

## Synthetic example

Save this example as `legacy-energy.json`; it contains no installation data:

```json
{
  "schema_version": 1,
  "legacy_words": [
    "494e415445434b31",
    "00000000000004b0",
    "00000000000001f4",
    "0000000000000258",
    "0000000000000002"
  ]
}
```

After installing the protocol package:

```sh
python -m inateck_wallbox.energy_migration legacy-energy.json --output candidate.json
```

The candidate contains the same five words, the two additional record fields,
and explicit schema/purpose/target labels. It is JSON for review, **not an NVS
image, OTA binary or installation command**. No platform byte order or flash
offset is inferred. An existing output file, including the input file itself,
is never overwritten. On POSIX, newly created candidates use mode 0600. Without `--output`,
the candidate is printed to stdout; real energy values may be private.

The CLI accepts at most 4096 input bytes and rejects unknown or duplicate schema fields,
uninitialized/unsupported markers, malformed words and raw counters/durations
that exceed their actual 32-bit measurement width. Invalid input produces a
fixed error without echoing paths or source content. Keep real checkpoints and
candidates outside the public repository and issue attachments.

## What is verified and what remains open

Native tests construct the **actual public `EnergyRecord`**, check its 48-byte
layout, and restore the candidate through the portable receiver. They verify
exact large totals, no restored live measurement, no double-counting of the old
session, fresh progress, uncertain-jump hold, supported new epochs and overflow
rejection. No BLE frame, key, radio or flash operation is used by these tests.

This verifies the logical conversion and counter behavior only. It does not
prove a real export is current, belong to the correct wallbox, survive physical
NVS power loss, match an installed preference namespace or preserve HA entity
and statistics identities. There is no automatic conversion on boot and no GUI
or remote import feature. Before real migration, retain the original backup,
review the complete source/target identities and installation/rollback path,
then explicitly test persistence and fresh energy reconciliation on hardware.
See the [hardware acceptance procedure](hardware-acceptance.md).
