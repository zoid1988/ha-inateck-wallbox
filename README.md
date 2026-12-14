# Inateck Wallbox

Experimental support for the examined **Inateck VCS-Z4-22S** variant. The repository
contains a transport-free protocol library, an optional Origin account client
and the first read-only Home Assistant integration alpha.

## Home Assistant alpha

The self-contained component is in `custom_components/inateck_wallbox`. Its
initial adapter lets users select an existing ESPHome receiver and its wallbox
entities in the HA UI. It presents a separate wallbox device, normalizes units,
follows upstream availability and supports remapping and clean unloading. It
also mirrors optional energy-quality warnings and follows renamed sources by
their stable HA registry identities, preserving derived entity IDs. It
contains no controls. Optional Origin account linking is now available in Options;
the optional [MQTT observer](docs/cloud-observer.md) adds separate live cloud
diagnostics when explicitly enabled. Local readings remain independent and the
observer is off by default.

This first alpha requires already-configured ESPHome wallbox entities; it does
not flash a receiver or provide direct BLE setup. The **Origin cloud adapter is
still to be implemented**. The intended product supports local-preferred,
cloud-only and opt-in cloud fallback, with one shared entity interface. It is not
yet a Marketplace release or a working cloud integration.

See [alpha setup, scope and remaining work](docs/ha-alpha.md). A local review ZIP
can be built with `python tools/build_ha_alpha.py`; it is not deployed or uploaded.

## Protocol library

The Python codecs, parsers and portable C++ state logic below perform no network
or hardware I/O and do not load credentials. They remain independently testable.

## Current scope

- Encrypted, CRC-checked short application frames, including the observed
  unpadded exact-block reply variant.
- Explicitly injected key material; no manufacturer tables or real credentials.
- Current requests for 6/8/10/13/16/20/24/32 A and the examined product's C20F
  start/stop payloads. Encoders return bytes and never transmit them.
- C302 14-/22-byte measurement parsing, diagnostic tags and tag descriptors.
- Portable C++ command guards, feedback predicates and persistent energy-counter
  state transitions.
- Offline session replay across encrypted frames, measurement parsing and the
  native energy counter, using only synthetic inputs.
- A [counter-quality guard](docs/energy-quality.md) that holds unexplained energy
  jumps and flags incomplete totals rather than adding ambiguous summaries.
- Bounded protocol diagnostic reports that omit frames, keys, identifiers and
  measurement values; a synthetic example needs no hardware or account.
- Origin profile validation, bounded read/connection retry decisions and
  connection-generation-aware freshness tracking, all without transport or I/O.

The optional [Origin account client](docs/origin-client.md) adds explicit async
login, profile and device-list HTTP operations with validated response decryption
and network-key handoff. It requires caller-supplied response-decryption material;
an explicit app-data bootstrap and HA account-linking UI are available. Optional MQTT diagnostics are implemented; cloud-only setup and automatic
fallback remain pending. Importing the
package performs no I/O. It has no MQTT connection or charging commands.

Live research established telemetry and current adjustment under load. New
Home Assistant start/stop commands still need a supervised vehicle test. Other
models, firmware variants and unspecified protocol fields are not claimed to
work. The two additional words in the 22-byte measurement layout remain
uninterpreted; they are not labelled as extra phase currents.

## Run locally

<!-- ha-marketplace:exclude-start -->

Requires Python 3.11+ and a C++17 compiler (`c++`, GCC or Clang).

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install -r requirements-test.lock
python -m pip install --no-build-isolation --no-deps -e .
python tools/check_public_tree.py
python -m pytest
python -m build --no-isolation
```

The test suite needs **no device, network, account, environment credentials or
private files**. Test keys are generated from simple integer sequences. Native
tests use the standard C++ library and work without Apple-specific crypto APIs.
CI is prepared for Linux/Python 3.11, 3.13, 3.14 and macOS/Python 3.14. A successful
local run is not a claim that the GitHub-hosted jobs have already run.

## Synthetic example

```python
from inateck_wallbox.codec import KeyMaterial, KeyRing, decode_packet, encode_packet

# Deliberately synthetic test material. Never use these values on a real device.
keys = KeyRing({16: KeyMaterial(bytes(range(16)), bytes(range(16, 32)))})
frame = encode_packet(0x52, b'\xc3\x02', sequence=28, nonce=123, keys=keys)
packet = decode_packet(frame, keys)
assert packet.command == 0x52
```

<!-- ha-marketplace:exclude-end -->

The example ESPHome configuration subscribes to notifications only. It has no
charge-control automation. Supply your own local `secrets.yaml`; the tracked
example contains placeholders. Acquiring account/device keys and implementing
the future Home Assistant sign-in flow are outside this first prototype.

## Known limits

Energy accumulation starts at the first observed baseline, with no historical
backfill. It suppresses duplicates and handles the examined counter resets.
Energy erased during a complete unobserved outage cannot be reconstructed, and
a wholly missed session whose counters exceed the previous values is ambiguous.
Flash checkpoints are buffered. None of these counters is a billing meter.

The protocol's CRC is a compatibility checksum, not a modern authenticated
encryption construction. This package implements the examined format rather
than recommending it for new protocol designs.

See [protocol notes](docs/protocol.md), [testing](docs/testing.md),
[reduced diagnostics](docs/diagnostics.md), [roadmap](docs/roadmap.md),
[profile/recovery behavior](docs/profile-and-recovery.md),
[installation and updates](docs/install-and-update.md),
[future integration plan](docs/integration-plan.md) and [security](SECURITY.md).

## Publication status

Maintained in [zoid1988/ha-inateck-wallbox](https://github.com/zoid1988/ha-inateck-wallbox)
as a development prototype. The initial GitHub Actions run passed on all four
configured environments, including tests and source/wheel builds. This is not
an end-user release or a PyPI publication. No original-app binaries or decompiled
app source are included. This project is independent and is not affiliated with
Inateck.

## License

Copyright 2026 zoid1988 and contributors.

Licensed under the [Apache License 2.0](LICENSE). See the license for permissions,
conditions and warranty limitations. Third-party dependencies retain their own
licenses.
