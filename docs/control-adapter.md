# Locked local control adapter — alpha.10

Alpha.10 connects the transaction coordinator to a shared ESPHome writer,
prepares HA start/stop/current entities and exercises the complete software path
with simulated responses. **The public build cannot activate charging controls.**
No firmware or HA installation is changed by building/reviewing this source.

## What is connected

The receiver now registers one BLE writer node. It resolves FFE0/FFE1 during
service discovery, copies the characteristic handle and consumes real
`ESP_GATTC_WRITE_CHAR_EVT` status for its outstanding connection/handle/ticket.
Reads and commands share the same arbiter. The prior YAML write automation has
been removed to avoid parallel writers. Timeout requests one BLE disconnect;
actual BLE callbacks own reconnection. There is no automatic ESP reboot.

A portable `ControlBridge` owns a persistent transaction, outstanding write,
request identity and bounded feedback-read schedule. Its transport interface
is backed by the receiver in firmware and by a fake transport in native tests.
It constructs only the established fixed start/stop/current requests with
owner-supplied material; no generic BLE payload action is exposed.
No authentication/key-discovery mechanism is added or changed.

Application ACKs are separate from telemetry. They never refresh reply-age,
measurement or energy freshness. Feedback requires a correlated read reply;
unsolicited notifications cannot confirm a control request. Work evidence must
include the actual work-state tag, rather than borrowing a cached/measurement-only
state. Read timeouts abandon only their matching pending read. New feedback
queries are bounded reads, never retries of the charging write.

The API action `inateck_receiver_control_v1` offers inspect, submit, status and
cancel, with request ID, charger target and expected boot identity. Repeating the
current submit ID/parameters returns the existing result without another write.
Changing parameters under the same ID is rejected. A changed target/boot or an
unrelated pending request cannot silently replace the operation.
Only the current request is retained in RAM; this is not a persistent/global
deduplication store. Clients must not retry old submissions after another request
or a receiver restart. The HA client never retries a submission.

## Two independent release locks

Firmware uses a compile-time false `HARDWARE_CONTROL_ACCEPTED`. HA separately
constructs its control client with `HARDWARE_ACCEPTED=False`. No YAML setting,
HA option, service call, request parameter or re-enabled entity changes these
locks. Native/HA tests explicitly inject acceptance into synthetic instances;
that is not a consumer activation option.

The reader supplies observed work/limit/alarm/offer evidence, bounded metadata
reads and correlated device-info product-family responses. Owner consent and
the installation ceiling are separate local configuration, never telemetry;
see [control policy](control-policy.md) and the [source review](preflight-source-review.md).
The BLE info/metadata exchanges
are implemented but not physically accepted. See [preflight sources](preflight-evidence.md).
A release flag must never fabricate those observations.
**Physical acceptance and completion of those validated preflight sources are
both still required.** Merely changing the release constants is insufficient and
is not an installation procedure.

The public receiver also has a disabled default owner policy. HA separately
requires explicit owner consent in its prepared adapter; this refactor adds no
public activation UI. Consent cannot override either release lock, receiver
refusal, installation ceiling or stale/unsupported device evidence.

Until then, ordinary telemetry remains read-only. The locked HA client checks
cached ESPHome interface metadata only, without control RPC polling or extra
ESP/API connections. It makes no account request, uses no cloud fallback and
performs no app-data bootstrap.

## Prepared HA entities

Only a local receiver advertising the exact response-capable action causes the
new entities to be registered. Older receivers and cloud-only entries gain no
buttons/selects. A receiver appearing after HA startup can be recognized without
recreating the wallbox entry.

- **Start charging** and **Stop charging** buttons, disabled by default.
- **Charging current limit** selector, disabled by default. Choices are the
  reported supported levels below the installation ceiling. No default 32 A or
  optimistic setting is invented; the selected value follows measured source data.
- **Charging control status**, a diagnostic showing the release lock, pending,
  confirmed, rejected or unconfirmed last request independently of current power.

Even manually enabling prepared action entities leaves them unavailable in this
public build, and direct handler calls are rejected before any RPC. Entity IDs,
measurement mappings and energy totals remain independent of control results.

## Failure and restart behavior

A test-enabled client performs a fresh read-only inspection, then submits once
and monitors that exact ID/boot/target. A confirmed response must include matching
ACK and effect flags. An ACK alone, changed boot/receiver, invalid response,
network timeout, lost response or unexpected exception cannot report success.
Peer error text is never echoed into a user-facing error.

A competing command is rejected while the first is pending. HA cancellation or
unload stops local monitoring; it does not send an inverse command or assume
that a submitted operation was undone. No request is persisted, replayed on
reload/reconnect or moved to cloud. The receiver's bounded observation may finish
independently. A new HA instance may inspect current state but does not resubmit.

The native bridge retains completion ownership even after cancellation. A late
old write callback cannot complete a newer prepared operation. Firmware also
checks its active BLE connection and characteristic for a write result. Real
ESP event ordering, connection-ID reuse and radio behavior still need hardware
acceptance; native simulations are not proof of those stack properties.

## Reproducible tests

`tests/test_control_bridge.py` runs the actual portable bridge with a fake typed
transport. No test frame is a real charger packet. Existing native transaction,
shared-writer and receiver interoperability tests cover ownership, phase/time
boundaries and known framing with deliberately synthetic supplied material.

`tests_ha/test_local_controls.py` loads the real HA integration and API models
with a synthetic native API endpoint. Six scenarios also run actual C++ bridge
and transaction code in a test-only stdio process, with only the API and radio
boundaries replaced: start, stop, limit change, missing ACK, missing stop effect
and receiver restart. These assert exactly one charging write, not just a success
response from a fake service. The known “stop requested, car still charging” case
ends unconfirmed. This remains simulated telemetry, not a physical charge test.

The ESPHome schema/build tool compiles the locked classic ESP32/ESP-IDF example
using synthetic secrets and never uploads it. No test extracts app keys or signs
into a live account. Local telemetry/assignment/recovery tests remain separate
from the control acceptance scenarios.

## Required before release

1. Complete validated, current preflight observations on the examined receiver;
   verify supported settings and alarms rather than assuming permission.
2. Test the actual ESP GATT handoff/callback/ACK/read correlation and resources,
   including disconnection, late callbacks, timeout and reconnect.
3. Supervise vehicle tests for actual current limits, start and stop effect,
   particularly an apparent stop that leaves charging active. Calibrate the
   provisional 100 W/50 W/two-second policy from device evidence.
4. Verify energy/NVS continuity independently and review both release locks.

These open items prevent an operational control-release claim. The earlier
ESP stability investigation and Origin first-setup limitation remain separate.
The [German hardware acceptance procedure](hardware-acceptance.md) defines the
next device phases and reduced diagnostics; no physical case is marked passed.
