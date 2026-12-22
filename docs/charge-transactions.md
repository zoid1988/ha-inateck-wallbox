# Charging-control transaction prototype

`include/inateck_wallbox/charge_transaction.hpp` adds a portable C++17 coordinator
for an explicit start, stop or current-limit request. It is a **development
building block**, compiled and exercised on the host. Alpha.10 connects it through a [hardware-locked adapter](control-adapter.md) to
the public receiver writer and prepares disabled local HA entities. No live
installation, operational control release or cloud-control path is introduced.

This step requires no account, keys, encrypted packets, charger or vehicle. The
module receives typed observations and an existing shared BLE write arbiter;
it neither encodes nor transmits application packets.

## Request lifecycle

```mermaid
flowchart LR
    A[Explicit request] --> B[Fresh preflight and shared writer ticket]
    B --> C[Recheck just before dispatch]
    C --> D[Bounded write completion]
    D --> E[Matching ACK and new correlated readings]
    E --> F[Confirmed request]
    B --> G[Refused or expired]
    C --> G
    D --> H[Unconfirmed or disconnected]
    E --> H
```

The constructor is disabled by default. Hardware acceptance and a separate
`ControlPolicy` with explicit owner consent are required; that policy must
provide an installation current ceiling for start/current requests. No
ceiling is inferred from the charger's offered maximum. Stop still needs a
supported, fresh, writable charger state but does not require a current ceiling.

Preflight requires a connected, nonzero connection generation and valid recent
observations of the examined product, work state and blocking-alarm status.
Start/current additionally need the reported current
limit and offered levels. Write capability must be observed for the requested
action. Unknown, unsupported, stale and previous-connection data fail closed.
The adapter must actually validate/decode these sources; setting a validity flag
on an old cache is not a substitute.

Owner consent is local configuration, not a decoded device flag. A policy change
invalidates a pending intent without an inverse command or automatic replay.
See [owner policy and revocation behavior](control-policy.md).

The accepted levels are 6/8/10/13/16/20/24/32 A, intersected with the device's
observed offered levels and the configured installation ceiling. Start is
blocked by a blocking alarm or an excessive existing limit. A current increase
is blocked by a blocking alarm; a supported reduction remains possible outside
fault states. An already observed target returns `NO_CHANGE`, without issuing a
write or claiming that a new command succeeded. There is no toggle operation.

Preparation lasts at most two seconds. Dispatch rechecks current observations,
connection generation and sequence range immediately before transport handoff.
The same write arbiter must protect reads, commands and every other GATT writer.
Its three-second ownership budget starts at acquisition, so preparation consumes
part of that write budget.
A competing click cannot replace a pending command and is never queued.

## What counts as confirmation?

A successful GATT completion establishes only that its write ticket completed.
A matching result-zero ACK establishes only the application acknowledgement.
This coordinator requires **both** that ACK and separate post-write evidence:

| Request | Required new evidence |
| --- | --- |
| Start | Correlated work state charging (4) and reported charging power at least 100 W. |
| Stop | Correlated paused state (5) with power at most 50 W in two distinct post-write reads; the next read must start at least two seconds after the first qualifying observation. A contradictory reading restarts this observation interval. |
| Set current | Correlated reported current limit equals the requested value. This does not claim that actual vehicle draw equals that limit. |

**100 W / 50 W / two seconds are provisional test policy, not validated device
calibration or electrical isolation evidence.** The power data is vendor telemetry,
not an independent meter. None of these synthetic rules establishes physical
safety, a stopped car, charging accuracy or emergency disconnection.

Only replies matched to newly issued reads after write completion may enter
`feedback`. The adapter supplies a nonzero increasing query ID and its send time.
Each next query must start no earlier than receipt of the preceding feedback.
Work/power must be from the same observation, after dispatch and that query, on
the same connection generation. Old IDs, old generations, partial/mixed samples,
queries before write completion and arbitrary notifications cannot substitute.
Unchanged values can qualify when reported in a genuinely new matched reply.

This is an adapter contract, not cryptographic replay protection. The coordinator
cannot prove that a caller has correlated a reply correctly or prevent a caller
from bypassing it. It must not be used to relabel cached data as live evidence.
The public receiver does not yet expose all required capability/alarm observations
or wire these transactions to its writer.

An ACK without suitable telemetry remains `ACK_ONLY`. Observed target/effect
without the matching ACK remains `EVIDENCE_ONLY`. A nonzero ACK rejects the
request. A 12-second feedback deadline closes an incomplete request as
`UNCONFIRMED`; later evidence/ACKs do not silently revive it. This stricter
coordinator leaves the older low-level [feedback predicates](protocol.md#set-acknowledgement-versus-device-state)
unchanged; those legacy predicates permitted state confirmation without an ACK.

A confirmed result describes that request's observed outcome. It is not a live
charging-state sensor and must remain distinct from current state/power data.

## Cancellation, timeouts and reconnection

- A prepared request can be cancelled without sending anything.
- Cancellation after handoff can leave the charger changed. It never asserts
  that charging stopped or was undone, and never sends an inverse command.
- An outstanding write keeps its separate owner ticket even if a subsequent
  UI attempt is refused. Its completion may release only that ticket; it cannot
  release a merely prepared/newer request. Spurious callbacks are ignored.
- The shared arbiter's three-second write timeout quarantines the connection.
  A late completion cannot release quarantine. The real adapter's BLE callbacks
  own connection recovery; the coordinator causes no reconnect or reboot itself.
- A lost/changed connection ends a pending request. A new generation needs new
  observations. An error, cancellation, timeout or successful command creates a
  freshness barrier before the next explicit request on that generation.
- No command, intent, timer or queue is persisted. Reconstructing the coordinator
  starts idle. Time passing, HA reload or BLE reconnection cannot create a request.

Use one persistent coordinator per receiver, not a new instance per UI call.
Call `tick` regularly, including after external writer events, and supply monotonic
unsigned millisecond timestamps. Zero timestamps are valid when the observation
validity bit is set. The short windows support the 32-bit clock rollover; they
are not a journal across arbitrarily long unsampled intervals or power loss.
Actual scheduling, write handoff, ACK ownership, read correlation and receiver
resource use still need integration and hardware acceptance.

## Offline verification

```sh
python -m pytest -q tests/test_charge_transaction.py tests/test_ble_write_gate.py
```

Use the protocol test environment. If running in a larger environment with HA's
autoloaded pytest plugin, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`; these native
tests need no HA fixtures. The harness compiles the actual coordinator and
shared arbiter with a C++17 compiler and warnings treated as errors.

Cases cover default-disabled policy, unsupported/stale data, ceilings, every
current level, duplicate clicks, expired preparation, changed preflight,
ACK-only/no-power/no-ACK outcomes, explicit rejection, query/connection/ticket
correlation, stable stop observations, contradictory power, write failure,
quarantine, cancellation before/after dispatch, late/spurious callbacks,
reconstruction without replay, zero timestamps and clock rollover.
Ten thousand deterministic event interleavings check lifecycle invariants.
These are native logic tests, not ESPHome, radio, vehicle or physical-effect tests.

## Remaining adapter and acceptance work

1. Supply complete fresh capability/setting/alarm/limit observations from the
   validated local reader; do not infer missing support or install an owner ceiling.
2. Connect one coordinator to the receiver's actual shared writer and explicitly
   bounded response-capable action. Derive write success from its real transport
   callback, never merely from an automation continuing. Preserve separate read/command correlation,
   cancellation, generation changes and late callbacks. Test the real adapter's
   scheduling and memory before exposing it as supported firmware.
3. Add HA controls only for an explicitly supported adapter, with opt-in, clear
   pending/unconfirmed feedback and no automatic restart/limit restoration.
   No cloud fallback for a local control request.
4. Perform supervised tests: all accepted current limits under load, start/stop
   with actual car/charger feedback, missing ACK/reply, ESP disconnect/restart,
   and the previously observed case where a stop request did not stop the car.
5. Recheck energy continuity independently. A control result must not repair or
   reset accumulated energy or invent missing consumption.

No existing HA/ESP installation needs to change to review this prototype. The
public integration remains a read-only telemetry integration.
