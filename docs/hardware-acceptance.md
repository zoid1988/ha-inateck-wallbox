<a id="geräteabnahme-öffentlicher-empfänger-und-ladesteuerung"></a>

# Hardware acceptance: public receiver and charging controls

This procedure is prepared, **not yet passed on hardware**. The public build
remains read-only with independent ESP/HA release locks. In this build, start/stop
buttons cannot switch charging even if enabled in the entity registry. The
procedure itself performs no installation or commands. A separate maintenance
window must be agreed for later device work. These phase/case IDs are local to
this procedure, not the similarly named development-plan packages.

<a id="vor-der-installation"></a>

## Before installation

- Back up the existing ESP configuration, includes, actual OTA image, partition
  layout and energy/entity state. The public receiver format does not automatically
  import the old private NVS counter. The [offline converter](energy-checkpoint-migration.md)
  only prepares a logical review candidate; it replaces neither export nor an
  actual device import.
- Record commit, ESPHome/SDK version, SHA-256 of the installable image and free OTA
  slot. A synthetic compile is not evidence of the existing ESP's partitioning.
  The [offline size check](ota-size-check.md) compares an image with a saved table;
  it does not replace current device/image inspection.
- Use one power supply, cable and fixed location. Change and record one variable
  at a time. No charging during firmware work.
- Verify installation and rollback. If OTA is unavailable or the image does not
  fit, the owner must provide USB access; do not upload an unbacked replacement
  image first.

<a id="a--esp-und-ha-noch-ohne-wallboxauto"></a>

## A — ESP and HA, without wallbox or car

| Case | Procedure and expected evidence |
| --- | --- |
| A1 Identity | Associate the installed commit/image hash; record boot reason and advancing uptime. A configuration hash alone is insufficient. |
| A2 Locks | Control entities are disabled by default. A deliberately enabled test entity stays unavailable and direct invocation is rejected as locked. HA diagnostics show no control RPCs. |
| A3 Restart | Test ESP and HA restart separately: no saved charging intent is replayed; old readings do not establish authorization. |
| A4 Connection | Ordinary HA connection loss causes no periodic API/Wi-Fi timeout reboot. Both `reboot_timeout` values stay 0. This does not prove a fault-free ESP. |

<a id="b--wallbox-eingeschaltet-weiterhin-ohne-auto"></a>

## B — Wallbox powered, still without car

| Case | Procedure and expected evidence |
| --- | --- |
| B1 Read path | Confirm FFE0/FFE1 connection and new correlated read replies. Judge write completion, ACK and telemetry separately. A green connected flag alone is insufficient. |
| B2 States | Actually observe plausible C300/C20A/C310/C30A and matching 11 device-info/55 metadata replies; missing fields remain missing. Info/metadata must not refresh measurements or confirm a charging command. |
| B3 Permissions | Check local owner opt-in and installation current ceiling independently of measurements. Both publication locks stay active. Info/metadata and a complete fresh preflight still need hardware acceptance; names, network flag and existing keys do not replace consent or state checks. |
| B4 Interruption | Test wallbox power cycle and radio loss separately. Old replies must not confirm a new connection. Read attempts stay bounded; no repeated SET command. |
| B5 Counters | Compare before/after totals and quality warnings across ESP restart. Do not claim automatic import of an old total or an uninterrupted interval. |
| B6 Stability | Observe at least one fixed 24-hour window under active BLE load. Uptime, new read replies and resource observations must advance; frozen flags are not evidence. |

A fully fresh preflight exchange and an explicitly reviewed test-firmware
package must exist before phase C. Changing two constants alone does not meet
those conditions. A successful read-only phase does not release charging commands.

The [21 December 2026 device tests](hardware-test-status.md) concern the already
installed private prototype. They supplement observations but do not replace
any public-receiver acceptance case in this procedure.

<a id="c--beaufsichtigter-test-mit-auto"></a>

## C — Supervised vehicle test

These later cases need a separately reviewed test build and a known installation
current ceiling. Never test values above that ceiling. Complete one change at a
time; no automatic test sequence.

| Case | Expected evidence |
| --- | --- |
| C1 Current limit | Start at an agreed low value, for example 6 A, then 10 A within the installation ceiling. Exactly one SET, matching ACK and fresh C20A value each time. Record requested limit separately from actual vehicle current. |
| C2 Start | Exactly one command, actual C300 state, new C302 power and vehicle indication. Record battery heating or vehicle-side limits separately. |
| C3 Stop | Exactly one command, ACK, fresh paused state and repeated low power. Also confirm that the vehicle actually stopped. |
| C4 Unconfirmed | If the box acknowledges but the vehicle keeps charging, mark unconfirmed and do not retry automatically. End the test and stop normally through the vehicle/manufacturer controls. |
| C5 Abort/restart | Interrupt connection/HA monitoring only in the agreed state. No command replay on return and no inferred success from a lost confirmation. |
| C6 Energy | Compare a real session and restart separately; successful switching does not prove meter accuracy or billing suitability. |

The existing 100 W/50 W/two-second thresholds are provisional software values.
Only device observations can establish whether they describe the actual behavior.

<a id="gezielte-diagnose-statt-rohdaten"></a>

## Focused diagnostics instead of raw data

At boot the receiver emits a reduced `diag boot` line; every 30 seconds it emits
two `diag` lines at INFO level:

- Uptime `t`, local connection generation `gen`, link, writer occupancy,
  quarantine, transaction phase and reason.
- `missing`, `stale`, `unsupported` masks: bit 0 product, 1 work state,
  2 reserved (not owner opt-in), 3 alarm, 4 charge-write permission,
  5 current-write permission, 6 current offers, 7 current limit. Values are
  bitmasks. `unsupported` includes blocking values such as active alarms; it is
  not a blanket decision for every action, especially stop.
- Connections/disconnections, queued writes including charging commands, write
  errors, writer timeouts, ACKs and correlated read replies. Confirmed metadata
  and device-info replies are counted separately as `metadata`/`info`. ACK count
  includes unrelated/negative ACKs and is not a success count.
- Accepted/rejected frames, missing keys, free internal heap, largest internal
  block and minimum heap, for internal 8-bit-capable regions. Minimum heap is
  since boot, not an exact event timestamp.

Counters saturate instead of overflowing and restart after reboot. `writes`
counts BLE-stack acceptance, not delivery or effect. A diagnostic line is not a
heartbeat unless its uptime advances. It contains no frames, keys, MACs,
account/request/boot IDs or raw power/energy readings. Reduced HA diagnostics add
lock state and invocation counts without extra RPCs. Other ESPHome/Wi-Fi logs
are not thereby sanitized; do not attach full configurations publicly.

Use a short-lived diagnostic client: HA plus one diagnostic client already use
the two API slots. If the ESP becomes unreachable again, USB/serial recording
may be needed before reset. Missing network logs alone cannot distinguish radio,
power, firmware and memory faults. These lines neither fix nor establish the cause.

<a id="protokoll-pro-fall"></a>

## Per-case record

Record case ID, timestamp/timezone, commit/image hash, location/power supply,
initial state, exactly one action, expectation, observation, result
`passed / failed / not tested` and unresolved deviation. Keep readings in the
private test record; use reduced counters/phases for public reports. A skipped
case never counts as passed.
