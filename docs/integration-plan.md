# Architecture and integration design

This is the architecture and decision authority, including the original setup
principles below. Read [PROJECT_STATE.md](../PROJECT_STATE.md) for current status,
[the development plan](entwicklungsplan.md) for acceptance criteria and
[testing](testing.md) for executable checks. The existing filename is retained
for stable links; this is implemented design, not a future-only proposal.

## System map and dependencies

```mermaid
flowchart LR
  BLE[Wallbox BLE] --> ESP[ESPHome external component]
  ESP --> API[Existing ESPHome entities in HA]
  API --> Local[LocalSource]
  GUI[HA setup and options] --> Account[Origin account adapter]
  Account --> Cloud[CloudSource: read-only MQTT]
  Local --> Policy[SelectedSource]
  Cloud --> Policy
  Policy --> Entities[Stable HA entities]
  Policy --> Journal[Opt-in charging journal]
  Journal --> Store[Private HA Store and CSV]
```

Cloud operation needs no ESP. Local mapping reads existing ESPHome HA entities;
the HA integration does not itself become a general BLE client or install
firmware. A cloud account is optional for existing local sensors. Local key
provisioning is an explicit separate operation, not a side effect of mapping.

| Layer / canonical location | Responsibilities and boundaries |
| --- | --- |
| `src/inateck_wallbox/` | Standalone Python package: codecs, parsers, state/diagnostic helpers and offline tools; optional Origin HTTP/bootstrap clients perform explicitly requested I/O. Importing the package does not discover credentials or contact a device. |
| `include/inateck_wallbox/` | Portable C++17 counters, guards, read/write coordination, preflight and transaction state; native tests need no ESP SDK. |
| `components/inateck_wallbox_receiver/` | ESPHome Python schema plus ESP-IDF/BLE C++ adapter, fixed read polls, configured keys, decoded sensors, persistence and locked control endpoint. |
| `custom_components/inateck_wallbox/` | Self-contained HA runtime, GUI flows, entity/source identity, policy, account adapter, journal, repairs and reduced diagnostics. No unpublished developer Python package is required on HA. |
| `examples/` and `blueprints/script/` | Receiver configuration examples, journal dashboard and optional notification/marker scripts. The raw-hex receiver is not a decoded sensor source. Blueprints ship separately from the integration ZIP. |
| `tests/`, `tests_ha/`, `tests_release/`, `tests_e2e/` | Standalone/native tests, real HA fixtures, cold-process storage probes and explicitly invoked native/browser loopback laboratories. |
| `tools/` and `.github/workflows/` | Reviewed builders, synchronization, validation, synthetic rehearsals and explicit prerelease publishing. No implicit flashing or production HA changes. |

## Source ownership and runtime compatibility

The standalone package supports Python 3.11+. HA runtime and HA/release fixtures
use Python 3.14; native HA laboratories require Python 3.14.2+. HA 2026.12.0,
2026.12.2 and 2026.12.3 are the configured test matrix. ESPHome compile CI pins
2026.12.0. Use the existing locks/workflows rather than silently changing pins.

The HA `_protocol/` directory is a reviewed runtime copy of ten canonical Python
modules: `codec`, `profile`, `recovery`, `origin`, `origin_http`, `bootstrap`,
`diagnostics`, `measurements`, `cloud_read` and `receiver_setup`. Change the
canonical module in `src/inateck_wallbox/`, then run
`python tools/sync_ha_protocol.py` and inspect the generated diff. Tests enforce
correspondence. Do not edit only the bundled HA copy.

Seven portable C++ headers also have receiver `.h` copies of their canonical
`include/inateck_wallbox/*.hpp` sources: `aes_cbc_probe`, `ble_write_gate`,
`charge_transaction`, `control_bridge`, `energy_step`, `preflight_evidence` and
`read_cycle`. Keep both copies synchronized, including expected `.hpp` to `.h`
include substitutions. These are reviewed source copies, not wrapper headers;
there is no equivalent automatic C++ sync command. Relevant checks include
`tests/test_control_bridge.py`, `tests/test_read_cycle.py`,
`tests/test_preflight_evidence.py` and `tests/test_receiver_protocol.py`.

## HA runtime ownership and data flow

`__init__.py` owns a `WallboxRuntime` per config entry: selected source, cloud
source, optional local controls, journal and listener/reload callbacks. Reload
or removal must stop that runtime's own workers, timers and subscriptions.
Suspended callbacks must not mutate a replacement runtime. The failure-sequence
fixtures preserve these lifecycle boundaries.

`source.py` observes existing ESPHome entities, normalizes units and resolves
saved bindings through stable registry identities. `policy.py` selects primary
readings. Local-preferred mode waits 30 seconds after local loss before eligible
opted-in fallback and 10 seconds of stable recovery before returning to local.
Cloud-only mode enables cloud directly. Local mode may use its separately enabled
diagnostic observer. Healthy local-preferred mode closes the cloud connection;
linking an account alone does not enable every cloud role.

`cloud.py` validates the linked account/device, obtains connection data and owns
the bounded read-only MQTT worker. Broker connectivity and fresh charger replies
are different observations. Missing, stale or invalid data stays unavailable;
zero is a valid measurement, not an outage replacement. Cloud raw counters do
not replace local energy statistics. See [source selection](source-switching.md),
[availability](local-availability.md) and [cloud observation](cloud-observer.md).

`journal_model.py` contains bounded session/energy/cost calculations without I/O;
`journal.py` binds the model to source events, native HA storage and private CSV
export. It is explicitly enabled, preserves unknown intervals rather than
inventing energy and uses dated tariffs. See [journal limits](charging-journal.md).

## State, identity and distribution

| State | Owner and compatibility rule |
| --- | --- |
| Config entry data/options | HA owns persistence of selected backend, source bindings, stable wallbox identity, linked session and user options. Passwords and password-derived login hashes are not persisted. Reauthentication updates the existing account/device entry only after validation. |
| Entity/device registries | HA registry identities preserve entity IDs, names, disabled preferences and history across supported source changes/reloads. A reused entity name is not the old source identity. |
| Origin preparation cache | `origin_account.py` uses a version-1 private HA Store, `inateck_wallbox.origin_bootstrap`; no cache content belongs in Git or diagnostics. Explicit first-use consent, bounded verified download and cleanup are described in the setup guide. |
| Charging journal | `journal.py` uses a version-1 private HA Store per entry, `inateck_wallbox.charging_journal.<entry_id>`. CSV is private activity data, not a diagnostic attachment. |
| Local recovery checkpoints | Runtime memory in HA retains reload evidence where applicable; process-local freshness timestamps must not be interpreted as durable proof across restarts. |
| Receiver credentials/energy | ESP firmware owns configured credentials and persisted counters. An HA update or receiver reassignment does not transfer counters or firmware. The offline migration candidate is not an applied device migration. |
| Public packages | HA folder is self-contained; the review ZIP keeps `custom_components/inateck_wallbox/`. `hacs.json` does not enable direct-root `zip_release`. Standalone wheels/source packages and ESP firmware are separate products. |

Keep manifest/Python/tag versions semantically aligned (for example HA
`0.1.0-beta.1`, Python `0.1.0b1`, tag `v0.1.0-beta.1`). A published prerelease is
not a regular stable release or catalog inclusion. See [release preparation](prereleases.md)
and [saved-state upgrade/rollback limits](upgrade-rehearsal.md).

## Decision register

These entries consolidate decisions already reflected in code and existing
guides; the documentation consolidation does not introduce new runtime behavior.
Append rationale and compatibility consequences when a decision changes.

| ID | Decision and reason | Consequence / evidence |
| --- | --- | --- |
| D-01 | Independent protocol core plus reviewed runtime copies avoids requiring an unpublished Python package inside HA or an ESP SDK for core tests. | Preserve source ownership above; [tests](testing.md). |
| D-02 | Support cloud-only and local-preferred use; local operation should need no ongoing cloud use after deliberate setup. | Account linking, diagnostic observation and fallback are separate choices; [source switching](source-switching.md). |
| D-03 | Retain entry/entity identity across supported reconfiguration, replacement and detachment. | Preserve registry bindings, retained roles and saved-state compatibility; [receiver lifecycle](receiver-management.md). |
| D-04 | Keep energy provenance local and acknowledge gaps/unknown quality instead of synthesizing continuity. | No cloud-counter merge, billing claim or automatic old-counter transfer; [energy quality](energy-quality.md), [journal](charging-journal.md). |
| D-05 | GUI account setup validates replacements before committing and never stores a password. | Identity-preserving reauthentication and private session/cache storage; setup principles below and [security](../SECURITY.md). |
| D-06 | Public read-only scope precedes physical control acceptance. | Both `control.py:HARDWARE_ACCEPTED` and `receiver.h:HARDWARE_CONTROL_ACCEPTED` remain false. Startup/recovery never replays old control intent; [control adapter](control-adapter.md), [hardware procedure](hardware-acceptance.md). |
| D-07 | Synthetic, private-prototype and public-device evidence are distinct. | B1/B2/B3 and the unchanged-setup 24-hour criterion cannot be closed by CI or Beta publication; [acceptance plan](entwicklungsplan.md), [hardware record](hardware-test-status.md). |
| D-08 | Git is provider-neutral project memory; current status has one owner. | [AGENTS.md](../AGENTS.md) defines incremental handoffs; [PROJECT_STATE.md](../PROJECT_STATE.md) owns current work. No AI runtime dependency or provider-specific memory is required. |
| D-09 | Optional development supervision uses fresh CLI sessions and bounded, explicit-quota fallback instead of changing an active chat's model or guessing balances. | [Runner procedure and limits](testing.md#opt-in-quota-aware-development-runner). It is outside HA/runtime dependencies, preserves Git checkpoints, serializes cooperating runs and stops on generic errors. Synthetic routing acceptance does not prove live quotas or mobile control. |
| D-10 | Durable private task delivery is opt-in and separate from model inference. Only submitted tasks may run; uncertain execution parks for explicit review. | [Queue and per-user worker](testing.md#durable-queue-and-macos-worker). Content-addressed runtime snapshots, fixed status/cancellation and a bounded idle-safe launchd scan provide same-host continuity without reading chats, generating work or opening network access. Queued tasks are local operational input, not Git project memory. |

<a id="home-assistant-setup-implemented-modes-and-remaining-boundaries"></a>

## Implemented setup scope

The integration includes local ESPHome setup, standalone Origin cloud setup and
local-preferred source selection with separately enabled fallback. The account
client/bootstrap and read-only MQTT transport are bundled. See the [current
setup guide](ha-alpha.md) for executable instructions and supported modes.
Primary measurements share stable entry identities. Cloud raw counters do not
replace local energy statistics; general charging controls are still absent.

## Setup principles

1. Add the integration from Home Assistant's UI.
2. Enter the Origin email and password in the UI. No shell command, local login
   server, pasted token or manual credential-file editing should be required.
3. Validate the session and the required account/device connection data before
   committing setup. Keep a working old session until a replacement is valid.
4. Let the user select an owned device. Use its stable identity to prevent
   duplicate entries; reject unsupported product families explicitly.
5. Establish read-only data first. Show charging controls only once that transport
   and product's actual behavior have passed the required tests.

The form labels, descriptions and errors should use HA's translated config-flow
strings. This follows the official [config-flow model](https://contributors.home-assistant.io/core/integrations/config-flow/).

## Errors and recovery

| Condition | Intended behavior |
| --- | --- |
| Rejected credentials | Explain that sign-in failed; let the user correct them. |
| Network or service failure | Explain that Origin is unavailable; preserve the current entry and distinguish this from invalid credentials. |
| Incomplete account profile | Explain that Origin did not supply a usable device connection; retain a validated session where possible, without storing partial replacement credentials. |
| No usable device | Explain the missing/unsupported device; do not create an apparently working charger. |
| Expired or revoked session | Request sign-in again for the existing entry. |
| Different account/device during reauthentication | Reject the mismatch instead of silently replacing the original charger. |
| Device temporarily unavailable | Mark current data unavailable; do not convert stale readings into live measurements. |

Reuse a valid session. Implement refresh only if a real, verified refresh mechanism
exists; do not assume one or store the password merely to sign in again silently.
The password and password-derived login hash must not be persisted or logged.
Only necessary session/connection credentials belong in HA's private config entry,
never entity attributes, source code, fixtures, Git or diagnostic output.

The account implementation uses HA's existing-entry reauthentication flow,
including the account/device identity check, rather than adding a second entry.
The relevant HA behavior is documented in
[reauthentication and reconfiguration](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/).

## Transport boundaries

Account sign-in and charger transport are separate responsibilities. The historical
private prototype uses an ESPHome BLE adapter; that custom installation is not an
automatic, general HA Bluetooth integration. Cloud observation also does not by
itself prove cloud command delivery or charging control.

A public [decoded ESPHome receiver](decoded-receiver.md) is now available as an
experimental external component. It accepts explicitly configured owner key
slots, performs fixed read polls and exports decoded measurements plus energy
quality/freshness diagnostics. Synthetic tests and a classic ESP32/ESP-IDF build
verify the implementation without hardware. Alpha.9 implements explicit [GUI-to-ESP network-key provisioning](receiver-provisioning.md).
The first BLE acceptance test and preservation of old firmware energy totals
remain separate work; this is not yet a complete consumer local-setup path.

The supported paths and their prerequisites/recovery behavior are documented in
the setup guide. Required keys must
come through an explicit supported path; do not bundle extracted manufacturer
tables. No startup, reconnect or reauthentication may re-send an old start/stop
request or restore an earlier current limit automatically.

## Diagnostics and tests that need no car

The bounded `build_diagnostic_report` is a reusable protocol-summary building
block. The HA diagnostics endpoint omits credentials and personal fields from its own
entry/runtime data; the protocol helper alone does not sanitize those objects.
See [HA diagnostics requirements](https://contributors.home-assistant.io/core/quality-scale/diagnostics/).

Before any real account or charger test, use synthetic service responses to test
rejected login, network failure, malformed profile, device selection, duplicate
setup, wrong-account reauthentication, cancellation and retention of an old valid
session. Bounded reconnect/backoff, read-only publications and cleanup are covered by
MQTT runtime fixture tests. The account HTTP client now has synthetic workflow and transport
boundary tests; the HA account-linking and native reauthentication flows now have synthetic
fixture tests. Cloud-only setup, duplicate prevention, fallback/recovery and energy isolation
now have real HA-fixture coverage with synthetic transports.
The initial pure profile/recovery/freshness helpers and
their synthetic tests are now available independently; see
[profile and recovery](profile-and-recovery.md). They do not implement transport,
session storage or the HA flow itself.

The component reuses existing ESPHome source entities. Setup-time account
validation does not itself open MQTT. The runtime policy then enables the
read-only cloud worker for cloud mode, eligible opted-in fallback, or a separately
enabled local diagnostic observer. Disabling all applicable cloud roles closes
that connection; disabling only diagnostic entities does not disable a selected
cloud data source. Cloud-only setup and availability-based selection are
implemented. Independent physical packet-liveness proof without suitable source
evidence and cross-transport energy baselines are not. Physical start/stop effect,
power feedback and checkpoint durability with nonzero real energy still need the
accompanied hardware tests described in the testing notes.
