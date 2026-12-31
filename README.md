# Inateck Wallbox

Experimental support for the examined **Inateck VCS-Z4-22S** variant. The repository
contains a transport-free protocol library, an optional Origin account client
and an experimental, read-only Home Assistant integration.

## Development approach

All project code, including the Home Assistant integration, was created through
**vibe coding with OpenAI Codex**.

<a id="home-assistant-beta-candidate--010-beta1"></a>

## Home Assistant Beta 1 — 0.1.0-beta.1

This is an experimental, read-only custom integration for Home Assistant
**2026.12.0+**, examined with the **VCS-Z4-22S**. It is not a finished consumer
release and is not included in the HACS/Marketplace default catalog.

<!-- ha-marketplace:exclude-start -->

[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=zoid1988&repository=ha-inateck-wallbox&category=integration)

Testers can add this repository through **Settings → Marketplace → Add from
link**, without waiting for catalog inclusion. Read the
[installation steps and current first-time setup limits](docs/marketplace.md)
before installing.

<!-- ha-marketplace:exclude-end -->

**Current readiness:** Marketplace installation, the setup dialog, update,
restart and removal have been [verified](docs/marketplace-install-test.md).
A [fresh Origin setup](docs/first-setup-check.md) completed automatic preparation,
real sign-in, supported-device selection and broker connection on 29 December 2026.
**Current live cloud measurements and the public ESPHome receiver's physical
setup still need acceptance.** Existing decoded ESPHome
status/power entities can be assigned without an Origin account. The integration
does not install receiver firmware. Charging start/stop and current adjustments
are not released features. See [first-time setup limits](docs/marketplace.md).

| Feature | Available now |
| --- | --- |
| Existing ESPHome wallbox values | Yes, selected in the HA setup UI; local data stays primary. |
| Guided local onboarding | Alpha.12 adds receiver prerequisites, normalized HA-state preview, explicit save, editing/rechecking and energy-problem/offline guidance. [Workflow and limits](docs/release-notes-alpha12.md). |
| Operation and self-diagnosis | Alpha.13 adds a guided read-only connection check, field coverage and actionable local/cloud/energy explanations. [Guide](docs/connection-check.md). |
| Reviewed source switching | Alpha.14 adds policy review before Apply and confirmed cloud-to-local attachment with identity/history preservation. [Guide](docs/source-switching.md). |
| Charging journal | Optional local sessions, reviewed-counter energy, dated prices, conservative costs, bounded storage and CSV. [Guide](docs/charging-journal.md). |
| Receiver lifecycle | Alpha.15 adds replacement while the old ESP remains, explicit local detachment and retained entity identities for later reattachment. [Guide](docs/receiver-management.md). |
| ESP key setup in HA | Explicit transfer/erase of Origin network slots to a compatible encrypted receiver; [guide](docs/receiver-provisioning.md). |
| Origin login in HA | Fresh GUI preparation, real sign-in, device selection and broker connection verified. See the [dated check](docs/first-setup-check.md). |
| Additional live cloud readings | Yes, separate diagnostic entities, explicitly enabled and off by default. |
| Setup without an ESPHome receiver | Fresh setup and broker connection verified; current device replies remain a separate pending check. |
| Local preferred with cloud fallback | Yes, separately enabled; cloud closes again after local recovery. |
| Local outage and freshness diagnosis | Yes, optional receiver/reply-age sources and conservative recovery; see [availability](docs/local-availability.md). |
| Replace a removed local receiver | Reconfigure the existing entry, assign the replacement sensors and confirm the same charger; entity identities are kept. See [local setup](docs/local-setup.md#entfernten-esphome-empfänger-ersetzen). |
| Missing or replaced local source | HA Repairs explains damaged saved assignments and opens explicit reconfiguration; ordinary radio outages do not require rebinding. See [repair help](docs/local-setup.md#hinweis-unter-reparaturen). |
| Charge start/stop and current controls | Prepared local entities are disabled and hardware-locked; no operational charging controls are released. See [adapter scope](docs/control-adapter.md). |
| Decoded ESPHome receiver | Experimental [external component](docs/decoded-receiver.md), compiled with synthetic keys. Explicit GUI transfer of Origin network keys in alpha.9; live BLE acceptance remains open. |

**Start with [the HA installation and setup guide](docs/ha-alpha.md).** For local sensor
assignment and connection messages, see the [local setup and troubleshooting guide](docs/local-setup.md).
Install the integration, then add **Inateck Wallbox** under Devices & services. Choose local ESPHome or
Origin cloud; no receiver is required for cloud setup. Python development tools
and the protocol package are not needed on HA. Local setup requires an existing
receiver with decoded status/power entities. The new [public receiver prototype](docs/decoded-receiver.md)
supplies those entities once usable keys are configured; the raw-hex YAML alone
is insufficient.

Origin setup/linking validates the account and selected wallbox. On first
use, HA asks permission to download about 52 MB of pinned Origin app data from
the third-party APKPure mirror; no app code is executed. Passwords are not stored.
Cloud setup uses read-only MQTT measurements. For a local receiver, **Options →
Choose data source** offers local preferred, local readings or cloud. Local
preferred keeps cloud closed during normal local operation. Optional fallback
waits 30 seconds after local loss and closes cloud after 10 seconds of stable
recovery. Existing entries keep their old mode and observer settings; they are
not opted into fallback. See [source selection and energy limits](docs/ha-alpha.md).
No cloud raw counter is merged into existing local energy statistics. This does
not change the wallbox's own network use.

A local review ZIP can also be built with `python tools/build_ha_alpha.py`.
[Beta 1](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1)
was published as a prerelease on 30 December 2026. Select a prerelease explicitly;
`main` can contain newer development work. See
[GitHub Releases](https://github.com/zoid1988/ha-inateck-wallbox/releases) for published assets.
See the [Beta 1 scope and limits](docs/releases/0.1.0-beta.1.md) and
[installation, update and rollback guide](docs/beta-testing.md).
Maintainers can use the [manual prerelease workflow](docs/prereleases.md) to
prepare a versioned ZIP with checksums and exact-commit CI evidence before
explicitly choosing publication.

## Community diagnostic helpers

Two optional, importable **HA script blueprints** provide a reduced diagnostic
snapshot and a planned-test marker. They work with existing HA sensors, need no
account or development tools and send no device or charging commands. See the
[import and usage guide](docs/community-diagnostics.md). They are separate from
the integration ZIP and do not change the installed receiver firmware.

Bug reports and observations from other setups are welcome through the guided
[GitHub issue forms](https://github.com/zoid1988/ha-inateck-wallbox/issues/new/choose).
See [contributing](CONTRIBUTING.md) for useful evidence and review boundaries.

## Development reading map

Agents start with [AGENTS.md](AGENTS.md), inspect Git status and read
[PROJECT_STATE.md](PROJECT_STATE.md) for the current goal, completed work,
blockers, evidence and next action. Git is the durable project context across
models and sessions; no provider-specific runtime is required.

| Question | Authority |
| --- | --- |
| What is the project and how do I install it? | This README, [HA setup](docs/ha-alpha.md), [beta installation](docs/beta-testing.md) |
| What is happening now? | [PROJECT_STATE.md](PROJECT_STATE.md), the sole current-status record |
| How does it work, and why? | [Architecture and decisions](docs/integration-plan.md) |
| What are the acceptance gates and priorities? | [Detailed development plan](docs/entwicklungsplan.md), [roadmap](docs/roadmap.md) |
| How should I change and verify it? | [Contributing](CONTRIBUTING.md), [test-command selection](docs/testing.md#choose-checks-by-change-scope), [CI](docs/ci.md) |
| How can a development task switch providers at a usage limit? | [Opt-in CLI supervisor and acceptance limits](docs/testing.md#opt-in-quota-aware-development-runner); separate from the HA runtime and phone model picker. |
| Can submitted tasks continue independently of an AI chat? | [Private queue and optional macOS worker](docs/testing.md#durable-queue-and-macos-worker); explicitly submitted tasks only, no phone ingress or automatic task generation. |
| What must stay private? | [Security and review](SECURITY.md) |

## Release and implementation history

Version notes below describe their dated scope, including development versions;
this index does not claim that every Alpha had a published GitHub release. Git
history contains earlier changes without a separate version note. Current
publication and acceptance status belongs in PROJECT_STATE.md.

| Version | Change record |
| --- | --- |
| Beta 1 | [Read-only prerelease scope and limitations](docs/releases/0.1.0-beta.1.md) |
| Alpha 17 | [Browser journeys and journal-form recovery](docs/release-notes-alpha17.md) |
| Alpha 16 | [Local charging journal, energy and costs](docs/release-notes-alpha16.md) |
| Alpha 15 | [Receiver lifecycle and retained identities](docs/release-notes-alpha15.md) |
| Alpha 14 | [Reviewed source switching](docs/release-notes-alpha14.md) |
| Alpha 13 | [Connection/data self-diagnosis](docs/release-notes-alpha13.md) |
| Alpha 12 | [Guided local onboarding](docs/release-notes-alpha12.md) |
| Alpha 11 | [Local-source repairs](docs/release-notes-alpha11.md) |
| Alpha 9 | [Explicit receiver provisioning](docs/release-notes-alpha9.md) |
| Alpha 8 | [Pinned preparation and historical download limitation](docs/release-notes-alpha8.md) |
| Alpha 7 | [Runtime lifecycle and source recovery](docs/release-notes-alpha7.md) |

The [native HA end-to-end laboratory](docs/end-to-end-lab.md) checks the built
integration with synthetic HTTPS/MQTT peers and real HA restarts, without a
charger, ESP or account. It is reproducible locally and in the HA CI matrix.

[Alpha 17](docs/release-notes-alpha17.md) adds real-browser regression journeys
for German/English desktop/mobile use and preserves unsaved journal choices
when correcting invalid settings. [Browser test guide](docs/browser-lab.md).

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
- A [charging transaction prototype](docs/charge-transactions.md) with bounded
  preparation/write/feedback phases, shared writer ownership and explicit
  confirmation rules. Alpha.10 connects a [locked adapter](docs/control-adapter.md)
  to the receiver writer and prepares local HA controls; physical release remains blocked.
- [Preflight evidence and state guards](docs/preflight-evidence.md), reduced
  operational diagnostics and a [hardware test procedure](docs/hardware-acceptance.md).
- A [BLE write arbiter](docs/esp-link-stability.md) with completion ownership,
  bounded timeouts and reconnect quarantine; no command queue or replay.
- A transport-free [HA outage journal](docs/esp-link-stability.md#evidence-after-ha-reconnects)
  retaining memory/radio observations before, during and after a connection gap.
- A [confirmed HA–ESP probe](docs/esp-roundtrip.md) using nonce echo and confirmation,
  with stale/duplicate handling and no charger command or network I/O in the helper.
- Notes on [receiver memory and transport limits](docs/esp-receiver-memory.md),
  separating resource budgets and diagnostic evidence from a proven reliability fix.
- An [offline receiver health report](docs/receiver-health-report.md) that keeps
  earlier outages visible across resets and rejects frozen flags as fresh proof.
- A [saved HA history importer](docs/receiver-history-import.md) for that report,
  with explicit source roles, conservative gap handling and reduced output.
- Offline session replay across encrypted frames, measurement parsing and the
  native energy counter, using only synthetic inputs.
- A [counter-quality guard](docs/energy-quality.md) that holds unexplained energy
  jumps and flags incomplete totals rather than adding ambiguous summaries.
- An [offline legacy energy-checkpoint converter](docs/energy-checkpoint-migration.md)
  that preserves exact words and uncertainty for migration review, without device writes.
- An [offline OTA size check](docs/ota-size-check.md) against a saved two-slot
  partition snapshot; file-size fit is separate from image/device acceptance.
- Bounded protocol diagnostic reports that omit frames, keys, identifiers and
  measurement values; a synthetic example needs no hardware or account.
- Origin profile validation, bounded read/connection retry decisions and
  connection-generation-aware freshness tracking, all without transport or I/O.

The optional [Origin account client](docs/origin-client.md) adds explicit async
login, profile and device-list HTTP operations with validated response decryption
and network-key handoff. It requires caller-supplied response-decryption material;
an explicit app-data bootstrap and HA account-linking UI are available. Optional
The HA component implements MQTT readings, cloud-only setup and explicitly
enabled fallback alongside the local adapter. Importing the protocol package performs no I/O, opens
no MQTT connection and transmits no charging commands.

Supervised tests on the installed private ESPHome prototype verified 6/10 A
adjustments under load, HA-triggered stop/start with vehicle confirmation, and
short reconnect/persistence checks. See the [dated hardware test status](docs/hardware-test-status.md)
for the tested path, earlier failures and remaining acceptance work. These results
do not accept the public receiver or its locked HA controls; long-term connection
reliability remains open. Other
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
python tools/check_diagnostic_package.py --wheel dist/*.whl
```

The test suite needs **no device, network, account, environment credentials or
private files**. Test keys are generated from simple integer sequences. Native
tests use the standard C++ library and work without Apple-specific crypto APIs.
CI is prepared for Linux/Python 3.11, 3.13, 3.14 and macOS/Python 3.14. A successful
local run is not a claim that the GitHub-hosted jobs have already run.

The [installed diagnostic rehearsal](docs/diagnostic-package-rehearsal.md) also
checks the built wheel in a fresh temporary environment with synthetic data.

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

Two separate ESPHome examples are available. `examples/ble_receiver.yaml` only
shows notification bytes as hex. The new `examples/decoded_receiver.yaml` uses
the public external component to decode status, power, voltage, current,
temperature and energy, with fixed read-only polls. It requires owner-supplied
key slots in local secrets; no manufacturer tables are bundled. See the
[receiver guide](docs/decoded-receiver.md) for setup, validation and limitations.
After Origin linking, the separate [receiver setup action](docs/receiver-provisioning.md)
can transfer account network keys to compatible firmware. No manual YAML key entry
is required for that path. Manufacturer slots are not supplied. There is no
ready-to-flash consumer firmware or charging-control automation in either example.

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
[architecture and integration design](docs/integration-plan.md) and [security](SECURITY.md).

## Publication status

Maintained in [zoid1988/ha-inateck-wallbox](https://github.com/zoid1988/ha-inateck-wallbox)
as an experimental community project. Beta 1 is a published read-only
prerelease, not a regular stable release or a default-catalog listing. The
standalone Python package has not been published on PyPI. Current acceptance
gates and verified evidence are recorded in [PROJECT_STATE.md](PROJECT_STATE.md);
a successful synthetic test does not establish device acceptance. No original-app
binaries or decompiled app source are included. This project is independent and
is not affiliated with Inateck.

## License

Copyright 2026 zoid1988 and contributors.

Licensed under the [Apache License 2.0](LICENSE). See the license for permissions,
conditions and warranty limitations. Third-party dependencies retain their own
licenses.
