# Connection and data check in Home Assistant

From the Inateck integration entry, open **Configure → Check connection and
data** (German: **Konfigurieren → Verbindung und Daten prüfen**). This Alpha 13
workflow evaluates existing HA state. It opens no connection, sends no query,
retries no operation and changes no assignments or settings. **Recheck** takes a
new snapshot; it does not request new measurements from the receiver or cloud.

The overview states whether the primary measurements currently come from local
sources, cloud, no usable selected source, or a stopped integration. Counts are
explicitly for **local** fields, even when cloud is active. Existing source-policy
switchover delays remain in force. A separate local or cloud diagnostic may
therefore differ from the selected primary source.

## Follow the layer that needs attention

- **Local receiver:** distinguishes missing/disabled/replaced assignments, invalid
  readings or units, unavailable ESP communication, unconfirmed communication,
  unknown/disconnected Bluetooth, unknown/stale reply age, recovery awaiting new
  reports, and readable sources without independent freshness monitoring.
- **Cloud path:** explains disabled/setup-required, connection/reconnection,
  waiting for device data, current replies, old/missing replies, reauthentication,
  device mismatch, account failure, exhausted retries and stopped/unknown states.
  A broker connection alone is not fresh device data. A historical `receiving`
  status is reported as no fresh data once the existing freshness test fails.
- **Energy quality:** separately describes the local receiver's optional problem
  signal. Unassigned, unknown, reported problem and no problem reported are
  distinct. Cloud use does not turn raw cloud energy into a local total counter.
- **Sensor coverage:** shows all 14 fixed local field roles, without private entity
  names or measurements. `✓` means readable, `—` unassigned, `?` unavailable,
  `⏸` not running or awaiting reports, and `⚠` an assignment/unit/value problem.
  Counts distinguish missing, disabled, wrong-source and invalid assignments,
  invalid units and invalid values. A readable zero is still a valid reading.
  `✓` describes readability, not a healthy value: a readable energy-problem
  signal can still report a problem, explained on the energy page.

The pages suggest the appropriate existing path: inspect ESPHome source entities,
use **Reconfigure** or **HA Repairs** for assignments, check power/range/app
occupancy for reported Bluetooth loss, or use existing Origin account options
for account errors. The check itself does none of these actions. In particular,
it does not fix a counter, infer a hardware failure, reconnect Bluetooth or
silently enable cloud fallback.

Missing optional fields are allowed. A replaced source with a reused entity name
is not silently accepted: stored registry identity is respected. Renames of the
same registered source remain supported. Unavailable/restored data is not turned
into a zero measurement or healthy connection.

## Stopped entries and support

If setup failed or the entry was unloaded, structural registry observations are
still possible. Runtime measurements, cloud freshness and energy quality are
not inferred from a leftover runtime object. Removing the entry while the check
is open ends the flow without recreating or changing it.

HA's standard **Download diagnostics** includes the same fixed observation model
as `connection_check` in diagnostic **schema 9**. Existing fields remain; the new
section contains only fixed field/reason codes, booleans and counts. It contains
no private names, source IDs, readings, account responses, raw frames or secrets.
Unknown cloud status text is reduced to `unknown`. A reduced report still reveals
operational status, so review it before sharing.

This is not a continuous monitor or a physical acceptance test. Missing reply-age
telemetry prevents independent freshness confirmation; a readable problem signal
is not a calibration or counter-continuity certificate. Fresh Origin onboarding,
public receiver provisioning/BLE, hardware stability and charging acceptance
remain governed by the [development plan](entwicklungsplan.md).

Alpha 15 also includes a fixed `retained_local_fields` list. These are inactive
local entity roles retained after deliberate detachment, not live local source
assignments or connectivity evidence. See [receiver management](receiver-management.md).
