# Home Assistant alpha: scope and setup

The first custom integration exists in `custom_components/inateck_wallbox`.
It is a development alpha, not a finished end-user release or a Marketplace
default-catalog integration.

Alpha.3 added **Options → Origin sign-in** for an existing local wallbox.
Alpha.4 adds optional, separate **Cloud live readings**, off by default. See
[Origin client and bootstrap](origin-client.md) for the exact current scope.

## Implemented now

- UI selection of an existing ESPHome receiver and its wallbox entities.
- Suggestions for the examined prototype's source names; manual confirmation.
- Separate wallbox device with status, power, current, current limit, reported
  voltage, temperature, session/recorded-total energy and optional BLE connection.
- Optional energy-quality problem and recording-status entities. A known energy
  warning stays visible during a BLE loss while numeric readings become
  unavailable. Missing, invalid or restored binary states are never treated as
  a healthy `off` indication.
- Conversion of supported source units to W, A, V, Celsius and kWh.
- Upstream unknown/unavailable and invalid numeric values stay unavailable.
  An optional BLE connection entity gates the measurement availability.
- Changing the source mapping without changing the new entity identities.
- Following source entity-ID renames through stable HA registry identities,
  including renames made while the component was unloaded. Reusing the name of a
  deleted source does not silently connect a different sensor.
- Clean unloading and diagnostic output that omits source IDs, names and readings.

Primary local readings observe the selected existing entities. This alpha has no current selector,
start/stop button, services or BLE client. Its optional Origin account linking
does not open a background connection by itself. Explicitly enabling Cloud live
readings adds a separate MQTT connection and read-only diagnostic entities.
The component does not change
firmware, source entities, automations, the energy dashboard or cumulative energy
calculations. It does not estimate missing energy or infer extra phase currents.

## Requirements

Home Assistant 2026.12.0 or later (CI-tested with 2026.12.0 and 2026.12.2) and
an already-configured ESPHome receiver with
wallbox status and power entities. The examined source names are suggested, but
the user confirms the actual mapping. No private device address or entity ID is
hardcoded. The existing ESPHome integration owns receiver connectivity; this
component listens to its HA state events.

Open the integration’s Options to link Origin. First-time setup explains the
one-time 52 MB app-data download from APKPure and asks for consent. Then enter
email/password and select/confirm the matching wallbox. Rejected or different
accounts cannot silently replace a saved link. To use a different account/device,
unlink explicitly first. Passwords are not stored. Linking an account does not enable cloud telemetry. Alpha.4 adds a separate
**Options → Cloud live readings** switch, off by default. See the [observer
scope and freshness policy](cloud-observer.md).

The component follows upstream availability. It does not independently prove a
packet's physical freshness from `last_changed`: unchanged values may be
suppressed by HA/ESPHome. A future hybrid adapter needs its own validated liveness
evidence before deciding whether local data has failed.

## Install from source or a locally built ZIP

`python tools/build_ha_alpha.py` creates
`dist/inateck-wallbox-ha-0.1.0-alpha.4.zip`. All runtime files, translations and
the license are inside `custom_components/inateck_wallbox`; no source library,
private credentials, recordings or compiler are needed by the installed folder.

1. Back up HA and, when updating, keep a copy of the old
   `custom_components/inateck_wallbox` folder. This is an experimental component.
2. Obtain the source using GitHub's **Code → Download ZIP** or clone the
   repository. Extract it locally. A source archive has an outer repository
   folder; do not copy that outer folder into HA.
3. Copy the complete `custom_components/inateck_wallbox` folder into your HA
   configuration directory's `custom_components/`. The resulting file must be
   `<HA configuration>/custom_components/inateck_wallbox/manifest.json`.
   Do not copy the repository root or install the Python library on HA.
4. Restart Home Assistant, then open **Settings → Devices & services → Add
   integration → Inateck Wallbox**. Choose the existing ESPHome receiver, select
   its required status and power entities, and map any optional measurements.
5. Confirm that local readings match the existing ESPHome entities. With an
   optional BLE connection mapping, a lost BLE link makes measurements unavailable.
6. To use Origin, open the entry's **Options → Origin sign-in**, consent to the
   one-time app-data download, sign in and confirm the same physical wallbox.
   Then separately enable **Options → Cloud live readings** if wanted. Account
   linking alone leaves cloud observation off.
7. Under the wallbox device, find the `Cloud` diagnostic entities. Broker
   connectivity alone does not establish current device data; check **Cloud ·
   Readings current** and the cloud transport status. Names are translated by
   HA's language setting. These readings do not replace the primary local entities.

The repository's `examples/ble_receiver.yaml` only receives FFE1 bytes as hex.
It does **not** create decoded status/power sensors, acquire keys or provide the
full receiver firmware used during private development. An unconfigured ESP or
that raw-hex example alone cannot complete this version's setup. Owners without
an existing compatible receiver should wait for cloud-only setup.

### Update, rollback and removal

For an update, back up HA and the old component folder, review the new commit's
notes, replace the complete component folder and restart HA. Do not mix files
from different versions. Existing mappings and the saved Origin link remain in
HA's private config entry. Record the source commit because no release is tagged.

If the new alpha fails, restore the previous component folder and restart HA;
retain the HA backup for restoring entry/storage state if needed. Do not delete
HA's `.storage` files manually. **Reconfigure** adjusts entity mapping;
**Options** manages the Origin link and cloud observation. Removing this
integration removes its observation entry and derived entities, while the
separate ESPHome source remains configured. Origin unlink removes the saved
link from the entry; it does not revoke the session at the provider.

### Troubleshooting

| Symptom | Check |
| --- | --- |
| Integration is missing from Add integration | Folder layout above, HA restart and HA logs. |
| No receiver or no valid mapping | The ESPHome device must already exist in HA and expose distinct status/power entities. |
| Cloud entities are unavailable | Link Origin and explicitly enable cloud readings; disabled readings intentionally show unavailable. |
| Broker connected, no fresh readings | Confirm the charger is powered and online in Origin; broker acknowledgement is not a device reply. |
| App download rejected as changed | Update the integration after a reviewed bootstrap update; do not bypass the digest check. |
| Origin sign-in requested again | Use HA's reauthentication flow for the same account/device. Local readings continue independently. |
| Cloud retries exhausted | Resolve the connection issue, then explicitly retry through Cloud live readings in Options. |
| Energy-quality warning | Read [energy-quality notes](energy-quality.md); this component cannot repair historical gaps. |

When sharing an issue, include HA version, integration version/commit, model and
a reduced integration diagnostic report. Review it before sharing. Keep raw logs,
credentials, account responses and device frames private; see [security](../SECURITY.md).

Existing mappings without the two optional quality fields still load. To expose
them after updating the receiver firmware, open Reconfigure and select the
receiver's energy recording text and energy data-quality problem entities. They
are read-only diagnostics: the component does not decide that a held total is
complete, clear an upstream warning, repair statistics or calculate energy.
A missing quality mapping means **not configured**, not a verified healthy meter.
The warning can describe a historical gap even after new charging data resumes.

The first successful setup of this version records each source's stable registry
identity. Renames after that point are followed automatically; derived entity IDs
remain unchanged. A source already missing before upgrading an old mapping still
needs explicit Reconfigure. A deliberately replaced/deleted source also needs
explicit remapping; its old name alone does not establish identity.

Building this alpha does not deploy to or restart an existing HA installation.
Its source entities and ESP stability observation remain independent.

## Target: local-first plus cloud-only

The user-facing target has three deliberate policies:

| Policy | Intended behavior |
| --- | --- |
| Local preferred | Use the local receiver after setup; keep the integration's cloud connection idle/closed while local operation is usable. |
| Cloud only | Support an owner with no ESP receiver through Origin sign-in and the owned-device connection. |
| Cloud fallback | Only when explicitly enabled, permit cloud reads after validated local failure; return to local when validated data recovers. |

The source protocol shared by the entities has read-only value, availability and
subscription methods. The first implementation observes ESPHome entities. Optional GUI account linking is implemented. An optional separate MQTT observer is implemented. Automatic source switching
is **not implemented** yet. No fake cloud option is offered in this alpha's setup.

An expired optional cloud session must not disable working local entities. Ask
for cloud reauthentication when that path is needed, while preserving local
operation. No account refresh loop should run merely because local-only data is
being displayed.

Before hybrid release, both sources must resolve to one physical wallbox identity,
with explicit migration of provisional local-entry identities and consistent
energy baselines. Reconnection or source switching must never re-send a command
or restore a previous current setting. Choosing a local integration mode does not
change the charger's own vendor-network behavior.

## Still missing without a vehicle

1. Review the pinned app-bootstrap distribution mechanism for release; a changed
   mirror archive intentionally fails instead of silently adopting new material.
2. Add cloud-only setup and shared source arbitration. The optional MQTT
   observer now exists separately from local readings. GUI account
   linking and same-account/device reauthentication are implemented for the
   existing local adapter, without changing its local operation.
3. Implement local-preference/fallback and stable identities across both
   adapters. The separate observer already has bounded reconnect/read recovery
   and correlated reply freshness; that is not automatic source arbitration.
4. HACS catalog inclusion and a reviewed first release. The component now ships
   original local brand icons; passing CI is not catalog inclusion. Public
   source availability alone does not mean catalog inclusion. The CI catalog
   action runs for public repositories; manual source installation is the
   documented route until that validation and release work are complete.

The Marketplace's [integration structure](https://contributors.home-assistant.io/marketplace/guides/integrations/)
and [catalog process](https://contributors.home-assistant.io/marketplace/guides/catalog/)
describe packaging and validation. Public repository visibility and a release are
separate later actions; neither is performed by building the alpha ZIP.

The actual charger effect of the new HA start/stop path, independent power
feedback and checkpoint durability with nonzero real energy still require the
supervised vehicle tests before controls are offered by the general integration.
