<a id="home-assistant-alpha-scope-and-setup"></a>

# Home Assistant integration: scope and setup

The self-contained custom integration is in `custom_components/inateck_wallbox`.
Version **0.1.0-beta.1** supports both Origin cloud setup without an ESP receiver
and local ESPHome readings. It is an experimental, read-only integration for the
examined **VCS-Z4-22S**, not a finished consumer release or default-catalog listing.

Alpha.15 adds a receiver-management menu, replacement while the old ESP remains
registered, confirmed local detachment and retained local entity identities for
later reattachment. See [receiver lifecycle and version limits](receiver-management.md).

Alpha.14 introduced reviewed source-policy changes and explicit same-charger
confirmation when attaching a local receiver to an existing cloud entry.
See [safe source switching](source-switching.md).

Alpha.13 introduced a guided connection/data check in integration options and a shared
reduced diagnostic snapshot. It separates local connectivity/freshness, cloud
state, energy quality and sensor coverage without requesting new device data.
See [operation and self-diagnosis](connection-check.md).

Alpha.12 introduced a complete local setup review: the local path stays visible without
a receiver, explains its prerequisites, previews normalized HA values and allows
editing, choosing another receiver, rechecking and explicit creation. Offline
required sources and reported energy problems have separate explanations. A
receiver replacement shows the same readings in its existing confirmation.
See [alpha.12 scope](release-notes-alpha12.md).

Alpha.11 introduced a native HA Repairs warning for missing, disabled or replaced local
source assignments, with an explicit hand-off to reconfiguration. See the
[repair guide](local-setup.md#hinweis-unter-reparaturen) and [change notes](release-notes-alpha11.md).

Since alpha.10, disabled local start/stop/current entities are prepared for a compatible
new receiver. Independent firmware and HA release locks keep them unavailable;
enabling an entity does not enable charging commands. See the
[adapter scope, tests and remaining hardware checks](control-adapter.md).

## Requirements

Home Assistant 2026.12.0 or later (test matrix: 2026.12.0, 2026.12.2 and 2026.12.3).
For cloud setup, an Origin account with a supported charger and Internet access
are sufficient. For local setup, first configure an ESPHome receiver that exposes
wallbox status and power entities; other readings are optional.

`examples/ble_receiver.yaml` only receives FFE1 bytes as hex. Its diagnostic
state shows at most 64 bytes, followed by the full byte count and an explicit
`truncated` marker for longer notifications. This keeps the display below HA's
255-character state limit; it is not a full packet export or decoder input.
The example disables API and WiFi timeout reboots, just like the decoded
receiver; this does not repair connection faults. It does not create
decoded status/power sensors, acquire keys or provide the complete receiver
firmware used in private development. The integration does not flash an ESP.
The new [decoded receiver prototype](decoded-receiver.md) adds a separate public
external component and example with these entities. It needs owner-supplied key
slots; alpha.9 adds explicit GUI transfer of account network keys to compatible
firmware. Physical BLE acceptance and whether these slots alone suffice for
first setup remain pending. See [receiver provisioning](receiver-provisioning.md). Owners without usable keys/receiver can use the Origin setup
path instead.

## Install through the Marketplace

On Home Assistant 2026.12.0 or later, testers can already install this public
repository through **Settings → Marketplace → Add from link**. A GitHub
connection in the Marketplace is needed for repositories added from links.
See the [step-by-step guide and first-time setup limitations](marketplace.md).
Catalog inclusion is not needed for this route. Beta 1 is published as
[v0.1.0-beta.1](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1);
select the desired prerelease explicitly rather than assuming it is a stable
update. For a fixed source, check the selected version/tag; `main` can contain
newer changes. Back up HA before an installation or update.

After installation, follow any restart request shown by the Marketplace, then
add **Inateck Wallbox** under Devices & services and configure its source as
described below. Existing decoded ESPHome status/power sensors can be assigned
without an Origin account. The [fresh Origin setup check](first-setup-check.md)
passed automatic preparation, real sign-in, device selection and broker
connection on 29 December 2026. Actual fresh device readings and public receiver
acceptance remain separate hardware checks. The third-party preparation download
can still be unavailable temporarily.

## Manual installation and source setup

1. Back up HA and keep the previous component folder when updating.
2. Clone this repository or use GitHub's **Code → Download ZIP** and extract it.
   Copy `custom_components/inateck_wallbox` into your HA configuration directory.
   The result must be `<HA configuration>/custom_components/inateck_wallbox/manifest.json`.
   Do not copy the repository's outer folder or install the protocol library on HA.
3. Restart HA, then open **Settings → Devices & services → Add integration →
   Inateck Wallbox**. Choose **Local preferred · ESPHome** or **Origin cloud · no ESP**.
4. For local setup, choose the receiver and map its status/power and optional
   measurements. Review the reported values, edit or recheck as needed, then
   explicitly choose **Create wallbox entry**. An offline receiver can be assigned;
   the review explains which values are unavailable. This is a preview of HA
   states, not an independent hardware or freshness confirmation.
5. For cloud setup, sign in with Origin and select the supported charger. On first
   use, HA asks permission to download about 52 MB of pinned Origin app data from
   the third-party APKPure mirror. No app is executed; credentials go only to Origin.
   Account/profile/device validation must succeed before the entry is saved.
6. The cloud path starts read-only MQTT telemetry; the local path starts with
   local preferred and cloud fallback off. Use the entry's **Options** to link an
   Origin account to an existing local charger or choose its data mode.

Installing the HA integration requires no shell login, pasted token, private
developer files, compiler or phone backup. Building the separate experimental
ESP receiver does require ESPHome; compatible firmware can receive account
network keys through the explicit GUI step. The HA folder contains its runtime,
translations, license and brand icons. Developers can build the same folder as a local review archive with
`python tools/build_ha_alpha.py`, producing `dist/inateck-wallbox-ha-0.1.0-beta.1.zip`.
Successful HA jobs also provide temporary [CI review downloads](ci.md#downloadable-ha-review-packages)
of this archive and its synthetic test report.
Published Beta 1 assets are available from the release link above; see
[installation, update and rollback](beta-testing.md). Public source visibility,
prerelease publication and passing HACS validation do not imply inclusion in a
default catalog. The historical filename of this guide is retained for links.

## Data modes

For an entry with a local receiver, **Options → Choose data source** offers:

| Mode | Behavior |
| --- | --- |
| Local preferred | Keep this integration's cloud connection closed while local status and power are available. Cloud fallback is off unless explicitly enabled. |
| Local readings | Preserve the earlier local-only observation behavior. A separately enabled Cloud live readings option can run a diagnostic observer. |
| Origin cloud | Use correlated cloud readings as primary measurements. Requires a verified Origin link; a receiver is optional. |

With explicitly enabled fallback, local unavailability must persist for at least
30 seconds before a cloud connection starts, including after a cold HA start.
After local status/power recover stably for 10 seconds, measurements return to
local and the cloud client closes. A five-second policy timer evaluates these
delays. A diagnostic **Active data source** sensor shows local, cloud or no
available source. No connection is opened merely because Origin is linked.
Selecting a local mode does not change the charger's own vendor-network traffic.

Local selection follows the ESPHome entities' availability, validated units,
non-restored state and optional receiver/BLE/reply-age diagnostics. It does not
use unchanged measurements' `last_changed` as a heartbeat. Without appropriate
freshness diagnostics, apparently available frozen readings cannot be detected
independently. Cloud availability instead uses bounded matching
read replies and per-field expiry; broker connectivity alone is not device data.

Local status retains the receiver's text; cloud status uses protocol state keys
such as `unplugged` and `charging` (translated for cloud-only enum sensors).
Automations comparing status strings must account for the selected source;
numeric units remain normalized across modes. Existing ESPHome source entities
are unchanged by selecting another primary source.

## Energy and entity identity

Local session/total energy is never filled or rebased from cloud counters. During
cloud selection those primary local energy sensors are unavailable. Returning to
local reuses their original entities and unchanged source values. Historical
warnings remain visible through local loss; missing/invalid/restored problem
states are not considered healthy. No missing energy is invented or repaired.

The raw cloud session counter remains a separate diagnostic with **no** accumulating
statistics class. A cloud-only entry creates no lifetime total or primary session
energy statistics. It exposes the remaining cloud measurements as primary sensors.
These counters are not a billing meter, and vendor summary semantics remain
ambiguous; see [energy quality](energy-quality.md).

Primary identities remain tied to the same entry across mode changes. Source
entity renames follow stable registry identities; deleted/replaced sources need
explicit remapping rather than guessing from a reused name. Verified Origin
identity prevents duplicate chargers, including after account unlink. Unlink
removes the saved session, not the physical-device binding or the provider's copy.
A different physical charger needs a separate entry.

A cloud-only entry can gain a local receiver through **Reconfigure**. Select the
ESPHome device and mappings; the same wallbox entry and existing measurement
identities remain, local preferred is selected, and existing raw cloud energy
is not promoted into a local energy total. A receiver already assigned to another
entry cannot be attached again.

## Updates, rollback and old entries

Back up HA and the old component folder, replace the complete component folder,
then restart HA. Do not mix versions. Restore the old folder and restart to roll
back; keep a full HA backup for restoring entry/storage state if needed. Do not
edit `.storage` manually. No firmware or charger setting is changed by installation.
For developer checks of actual ZIPs across isolated HA processes and saved
synthetic registries, see [upgrade rehearsal](upgrade-rehearsal.md). It supplements
the backup procedure; it does not restore or inspect a real Recorder database.

Earlier local entries retain their mode, entity IDs, mappings, quality warnings,
Origin session and explicitly chosen diagnostic observer setting. Nothing opts
an existing entry into automatic fallback. To adopt local preferred, use Options.
To expose new optional quality entities, use Reconfigure and select the receiver's
energy-recording text and data-quality problem entities.

Removing this integration leaves the separate ESPHome integration configured.
Origin unlink does not revoke the bearer session at the provider. Passwords and
password digests are never stored. Session expiry requests HA reauthentication;
a failed cloud path does not disable functioning local readings.

## Local selection help

Local assignment errors identify the affected field: duplicate source, wrong
receiver/type, deleted/disabled entity or incompatible known unit. Compatible
units are accepted. Missing readings/metadata while offline do not prevent
assignment, and existing runtime mappings are still validated structurally.
Cleared optional selections stay empty after an error. See the
[local setup and troubleshooting guide](local-setup.md).

## Troubleshooting

If HA requests a restart when removing the integration after a platform unload
failure, follow that request. Removal also closes this entry's own observers,
connections and timers; HA can still need a restart for remaining platform state.

The integration's diagnostic payload uses schema 9 and includes `entry_state`
and `runtime_available`. A failed setup or an unloaded entry can still produce
a diagnostic download. Without a loaded runtime it contains only fixed setup
and policy fields; runtime counters, active source and field availability are
omitted rather than invented. An unrecognized stored adapter is reported as
`unsupported`, without echoing its raw value. This report does not restart or
reconfigure the entry. HA adds its own system/issue metadata around the payload;
review the complete download before sharing it.

| Symptom | Check |
| --- | --- |
| Missing from Add integration | Folder layout, minimum HA version, HA restart and logs. |
| No receiver or invalid mapping | The selected ESPHome device must already expose distinct status/power entities. Use cloud setup if no decoded receiver exists. |
| Cloud setup fails | Account access, charger support and the consented bootstrap download; a different pinned app archive needs a reviewed integration update. |
| Cloud measurements unavailable | In local preferred this is expected while local works. For cloud operation check the link, selected mode and fresh-device indicator. |
| Broker connected without fresh data | Confirm charger power and Origin connectivity. A broker acknowledgement does not prove a charger reply. |
| Origin sign-in requested | Reauthenticate the same charger/account through HA. Local operation remains independent. |
| Cloud retries exhausted | Resolve the connection issue, then explicitly save the current source mode again, or retry Cloud live readings in local diagnostic mode. |
| Charger already configured | Use the existing entry's Options/Reconfigure; do not create a second entry for the same charger. |
| Energy warning | Preserve the warning and review [energy quality](energy-quality.md); the integration cannot repair historical gaps. |

Include HA version, integration version/commit, model and a reviewed reduced
diagnostic report in an issue. Keep credentials, account responses and raw frames
private; see [security](../SECURITY.md).

## Local availability and recovery

Alpha.6 adds a separate local connection-status diagnostic, optional confirmed
receiver/reply-age checks, and per-reading recovery after a local outage. Old
cached readings are not freed merely by reconnecting. Existing mappings remain
valid; add optional diagnostics through Reconfigure. See [local availability and
recovery](local-availability.md) for setup, timing, evidence limits and states.

Alpha.7 additionally preserves the recovery barrier when reply freshness or
diagnostic attributes changed while the integration was unloaded. See
[the alpha.7 notes](release-notes-alpha7.md) for the concrete trigger and tests.

Alpha.8 pins the bootstrap download to the examined Android build and fixes
temporary-file ownership when setup is cancelled. See [the alpha.8 notes](release-notes-alpha8.md)
for the tested behavior and the remaining mirror-availability limitation.

Alpha.9 adds explicit GUI transfer/erase of Origin network keys to the public
receiver via the existing encrypted ESPHome connection. It does not enable
charging controls, opt into cloud fallback or migrate firmware energy records.
See [receiver setup and limits](receiver-provisioning.md).

## Remaining work

Live acceptance of the receiver/provisioning path, stable vendor-bootstrap
distribution, longer reliability observation and a reviewed release remain open.
Alpha.10 prepares disabled local start/stop buttons and a current selector only
for receivers advertising the new interface. Both firmware and HA retain a
release lock; enabling an entity does not enable charging writes. See
[locked adapter and acceptance](control-adapter.md). Firmware command feedback and energy behavior still need the
supervised vehicle tests before general charging controls can be offered.
