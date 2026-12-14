# Home Assistant alpha: scope and setup

The first custom integration exists in `custom_components/inateck_wallbox`.
It is a private development alpha, not yet published to the Marketplace.

Alpha.3 added **Options → Origin sign-in** for an existing local wallbox. Account
linking is separate from the still-unimplemented cloud telemetry adapter. See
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

Only selected existing values are observed. This alpha has no current selector,
start/stop button, services or BLE client. Its optional Origin account linking
uses setup-only HTTP requests, without a background cloud connection. It does not change
firmware, source entities, automations, the energy dashboard or cumulative energy
calculations. It does not estimate missing energy or infer extra phase currents.

## Requirements

Home Assistant 2026.12.0 or later and an already-configured ESPHome receiver with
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

## Build and manually try a private alpha

`python tools/build_ha_alpha.py` creates
`dist/inateck-wallbox-ha-0.1.0-alpha.4.zip`. All runtime files, translations and
the license are inside `custom_components/inateck_wallbox`; no source library,
private credentials, recordings or compiler are needed by the installed folder.

On a test HA installation, copy that folder into the configuration's
`custom_components/` directory, then add **Inateck Wallbox** under Devices &
services. Restart the test instance if its loader needs to rediscover a manually
copied component. Choose the ESPHome receiver, review the suggested status/power
and optional readings, and finish setup. Use Reconfigure to adjust the entity
mapping. Removal only removes this observation component.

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
3. Cloud read subscriptions, bounded recovery and source liveness; then the
   local-preference/fallback policy with stable identities across both adapters.
4. Brand assets, public documentation and a reviewed first release. The HACS
   catalog check is deferred while this repository stays private.

The Marketplace's [integration structure](https://contributors.home-assistant.io/marketplace/guides/integrations/)
and [catalog process](https://contributors.home-assistant.io/marketplace/guides/catalog/)
describe packaging and validation. Public repository visibility and a release are
separate later actions; neither is performed by building the alpha ZIP.

The actual charger effect of the new HA start/stop path, independent power
feedback and checkpoint durability with nonzero real energy still require the
supervised vehicle tests before controls are offered by the general integration.
