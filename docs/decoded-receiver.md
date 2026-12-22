# Experimental decoded ESPHome receiver

`components/inateck_wallbox_receiver` and `examples/decoded_receiver.yaml` add a
public, read-only receiver for the examined Inateck VCS-Z4-22S protocol. This is a
source prototype, locally compiled with **ESPHome 2026.12.0**, classic **ESP32**
and **ESP-IDF 6.1.1**. It has not yet been installed or accepted against a real
charger. Other ESP variants and firmware are not verified.

## What it provides

- FFE0/FFE1 notifications decoded into status, power (W), voltage (V), current
  and configured limit (A), temperature (°C), session duration (s), session and
  accumulated observed energy (kWh).
- BLE connectivity, last validated reply age, receiver state and energy quality.
  The main measurement/quality names match the HA integration's existing local
  mappings; the extra receiver-state and duration entities remain ESPHome sources.
- Fixed READ_TAGS requests, including alarm groups and offered levels, with
  at least 20 seconds between telemetry polls after a three-second connection warmup.
  Each matched reply permits at most one additional fixed read, alternating
  READ_METADATA and device info, sharing the writer. Lost reads do not trigger
  immediate retries. Valid metadata supplies charge/current capability descriptors;
  info supplies the reported product family. Neither grants operating permission.
  Prepared current/start/stop actions remain independently hardware-locked in
  firmware and HA; there is no operational control, pairing, reset or generic
  write-command interface. Read polls still write protocol
  request bytes to FFE1; this is not a passive scanner.
- A three-second write-completion timeout and connection quarantine with one BLE
  disconnect request. Old completion tickets cannot release a newer operation.
  Reconnection depends on ESPHome's BLE client, not on periodic ESP reboots.
- Independent [preflight evidence](preflight-evidence.md) and reduced 30-second
  diagnostics for the [later hardware acceptance](hardware-acceptance.md).

Both examined 14-/22-byte C302 layouts are recognized. Voltage is the largest
reported voltage word. Only the first known current word is exposed; two extra
words in the longer layout remain uninterpreted. No electrical phase identity,
charger variant or meter accuracy is inferred from these fields.

## Keys are a prerequisite

No device credentials, original-app key tables or manufacturer keys are included.
The component accepts key/IV slots **0–23**, with exactly 32 hexadecimal characters
for each key and IV. Configure only material legitimately available to you.
`poll_key_slot` must select a configured slot if the list is not empty. Incoming
packets select their own slot; receiving another slot needs its material too.

Before GUI provisioning, with `keys: []` and no saved NVS slots, the firmware
compiles, exposes diagnostics and reports `keys_required`; it sends no polls. This is not a successful live
measurement setup. The synthetic keys used by tests cannot operate a charger.

The HA Origin login retains the session for its cloud client. Alpha.9 adds a
separate **Options → ESP · transfer Origin keys** action, which transfers fresh
account network slots to a compatible receiver over its encrypted native API.
See [receiver setup](receiver-provisioning.md). It does not obtain manufacturer
slots or prove that account slots alone suffice for first BLE setup.

## Local development setup

1. Clone/download the complete repository. Keep the `examples` and `components`
   directories beside each other; the local external-component path is relative
   to the YAML file. Copying only the YAML does not supply the component.
2. Use a separate development ESP with a suitable partition layout. Set its
   identity and hardware configuration deliberately; the example is classic ESP32.
3. Create an untracked `examples/secrets.yaml` with your own WiFi SSID/password,
   API encryption key, OTA password and wallbox MAC, using the secret names in
   the example. If usable key/IV slots are available, replace `keys: []` with the
   commented `!secret` configuration and set the matching `poll_key_slot`. For
   GUI provisioning, keep `keys: []`. The same wallbox MAC must be used for the
   component and its declared `ble_client_id`; validation checks that binding.
4. In an isolated ESPHome 2026.12.0 environment, run:

   ```sh
   python -m esphome config examples/decoded_receiver.yaml
   python -m esphome compile examples/decoded_receiver.yaml
   ```

These commands do not upload. Review compiler partition/size output before any
later installation.

For a saved device layout, the [offline size check](ota-size-check.md) compares
the actual image byte count with the recorded next slot; it never uploads.

Build output and firmware embed configured secrets: keep
`.esphome`, binaries and expanded YAML out of Git and public issue attachments.
The component's normal logs report whether material is present, never its bytes.

The example disables both WiFi and API `reboot_timeout` explicitly, so a missing
HA client/network does not trigger those timeout reboots. This does not prove
that the previously observed private ESP hangs are fixed. It also does not carry
the private firmware's full diagnostics or command path.

## Freshness and failures

A complete frame must pass size/flag checks, supplied-key AES-CBC decryption,
CRC, command, full tag validation and plausibility bounds before measurements
change. Short encrypted frames only; malformed, unknown or duplicate tags reject
the whole packet. Structured tags not published as measurements are skipped only
when their recognized lengths are valid.

Telemetry read replies must match the pending kind/sequence and arrive within
12 seconds; metadata and info use separate pending kinds and 2.5-second deadlines. A
completed GATT write alone is not a reply. Unsolicited validated notifications
are accepted too. The vendor format's CRC/CBC is not authenticated encryption;
notification validity does not prove cryptographic freshness or reject every
replay. No such security guarantee is claimed.

Each measurement expires independently after 60 seconds; unrelated valid tags do
not refresh it. Numeric values become unavailable rather than zero. BLE loss
invalidates live readings immediately. `receiver_status` distinguishes missing
keys, missing incoming slot, disconnection, waiting, stale data and write timeout.
A fresh unrelated tag can keep that overall reply indicator alive while another
measurement is unavailable: map both required status/power and optional BLE/reply
age in the HA integration. See [HA local availability](local-availability.md).
Raw notification bytes are internal and are not published as HA text entities.
Metadata/info replies never refresh the telemetry reply-age or confirm charging.
The [source review](preflight-source-review.md) explains the examined info layout,
opaque zero-only metadata tail and the independent [owner policy](control-policy.md).

## Energy and replacing firmware

The accumulator uses the reviewed [counter guard](energy-quality.md). It starts
at zero observed total against the first raw baseline; no earlier energy is
invented. Ambiguous jumps preserve the trusted total and invalidate current
energy readings until a supported new epoch. Missing intervals, nonzero initial
baselines and checkpoint restore retain an explicit historical warning, including
after a later session starts. Session energy has no accumulating statistics class.
The data-quality binary remains unknown before the first energy record exists.

This component uses a **separate 48-byte preference record**. It does not import
the private firmware's old five-word record or automatically preserve that
installation's total/entity identity. Do not flash it over an existing energy
installation without backups and a reviewed identity/checkpoint migration plan.

An [offline checkpoint converter](energy-checkpoint-migration.md) can prepare
a logical review candidate from an exact legacy record. It does not read or
write NVS, add an import action or perform this installation/migration.

Changed records are offered to ESPHome preferences at most once per minute and
on graceful shutdown. Persistence is buffered; abrupt power loss can lose recent
progress. Physical flash durability and continuity with a nonzero real total
are not established by native tests. This is not a billing meter.

## Reproducible checks without hardware

The regular protocol test environment runs:

```sh
python -m pytest -q tests/test_receiver_protocol.py
```

This compiles the actual portable C++ receiver and feeds generated encrypted
frames through it. Python cryptography supplies an AES oracle; the harness checks
key/IV derivation and cipher inputs, but does not execute ESP hardware AES.
It covers layouts, malformed/truncated inputs, optional headers, independent
expiry and clock rollover, correlated replies, missing slots, energy jumps,
checkpoints and connection loss. Helper copies are compared byte-for-byte with
`include/inateck_wallbox`; update both when modifying shared helpers.
The firmware separately runs the public NIST AES known-answer check at boot;
that chip-side check is still awaiting the first physical installation.

In the isolated pinned ESPHome environment:

```sh
python tools/check_receiver_config.py
python tools/check_receiver_config.py --compile
```

The tool creates temporary synthetic secrets only, accepts valid/no-key configs,
rejects bad/duplicate/missing slots the wrong framework, a mismatched BLE target and an unencrypted API, and optionally
compiles. It never uploads, opens device logs or accesses an account. Compilation
may download the ESPHome platform/toolchain; it is not an offline dependency
installation. CI includes the same synthetic schema/build job; local success does
not imply a GitHub-hosted run has completed.

## Still pending

GUI provisioning is implemented and synthetically tested in alpha.9, with live
acceptance still pending. First BLE subscriptions/read replies on hardware, radio and
HA reconnect behavior, long-duration resource observation, persisted energy under
real power loss and any migration from old firmware. A later supervised vehicle
test must confirm measurements/energy under load. This prototype introduces no
public charging controls and changes no installed device.
