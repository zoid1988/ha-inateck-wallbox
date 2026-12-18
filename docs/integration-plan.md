# Home Assistant setup: implemented modes and remaining boundaries

Alpha.9 includes local ESPHome setup, standalone Origin cloud setup and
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

Account sign-in and charger transport are separate responsibilities. The current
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

The new bounded `build_diagnostic_report` is a reusable protocol-summary building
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

The component reuses existing ESPHome source entities. Optional account linking
performs only explicit setup-time Origin HTTP requests. It opens no MQTT
connection by itself. A separate, explicitly enabled cloud observer fetches fresh
connection material and performs bounded read-only MQTT polls. Its diagnostic
entities remain independent of the primary ESPHome readings; disabling it closes
the connection. Cloud-only setup and availability-based selection are implemented; independent
local packet-liveness verification and cross-transport energy baselines are not. Physical start/stop effect, power feedback and
checkpoint durability with nonzero real energy still require the accompanied
hardware tests described in the testing notes.
