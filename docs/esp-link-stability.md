# ESP receiver connection stability

`include/inateck_wallbox/ble_write_gate.hpp` provides a small, transport-free
arbiter for an ESP adapter. It stores no keys, command payloads or retry queue.
It is a development building block, not a decoded, ready-to-flash receiver.
The HA custom integration does not install it or control an ESP's connections.

Every adapter path that writes a GATT characteristic must acquire the same gate.
This includes application-level read queries, which also use GATT writes. A busy
gate rejects a second request immediately. A charge/current command must acquire
ownership before constructing or sending its frame, and reject explicitly if
ownership is unavailable; it must not be queued for execution later.

The private adapter routes the five callers through one `single` ESPHome writer
script and one actual `ble_client.ble_write` action. This also avoids several
stock write actions on the same characteristic each receiving a deferred
completion callback for the same GATT event. Callers wait for their gate ticket
with a deadline; they do not wait indefinitely for a whole shared script queue.

A granted request gets a nonzero completion ticket. Only that ticket can release
the active request. A GATT completion releases ownership; it does not prove that
the charger accepted a command or changed its physical state. The existing
application-level acknowledgement and fresh-state guards remain necessary.

The timeout is three seconds, exclusive of the exact boundary. `begin`,
`complete` and the adapter's periodic `expire` call all check it. An overdue
operation quarantines the connection and requests recovery once. Stopping an
automation alone must not release that quarantine. The adapter must stop pending
work, disconnect the BLE client and complete a new BLE connection before calling
`connected()` to allow further work. It must not replay interrupted SET commands.
Polling `take_recovery_request()` consumes the request, not the quarantine.

`disconnected()` invalidates the active ticket and freshness. A later connection
starts without fresh telemetry. Only a newly validated application response may
call `valid_frame()`. Callers must check `has_frame()` before using
`frame_age_ms()`. The millisecond clock is supplied by the adapter; unsigned
subtraction supports rollover when intervals stay below one full clock cycle.
Completion tickets are not reused; sequence exhaustion fails closed.

The private prototype additionally separates WiFi disconnections, observed HA
state-subscription loss, BLE reconnections, GATT timeouts and skipped requests.
Its WiFi access-point identifier makes AP changes observable. Counters reset on
ESP boot; they do not replace persistent charging-energy records. HA connection
sampling can miss interruptions shorter than the sampling interval. A logger
client is not treated as an HA state subscriber.

The prototype reduces continuous raw-frame logging and pauses background polls
during an explicit charge/current command's read/send/feedback flow. It retains
the existing API reboot timeout; it adds no automatic full ESP reboot or charger
command retry. These changes do not establish the root cause of an earlier API
hang, nor do short successful checks establish long-term reliability.

## Evidence after HA reconnects

`include/inateck_wallbox/ha_link_journal.hpp` is a second, independent diagnostic
building block. An adapter samples the actual HA state subscription and supplies
WiFi/BLE connection flags, callback disconnect counts, validated-reply freshness
and internal heap/block sizes in bytes. No packets, identifiers, access-point
addresses, account data or charger measurements enter the journal.

It ignores the initial boot wait for a first HA connection. After a working
subscription disappears, it retains the last connected sample, samples memory
minima while the gap remains open, and records the recovery sample and observed
duration. Radio flags include the immediately preceding sample and recovery
sample; callback counter changes also identify brief losses between polls.
These are observed circumstances, not a diagnosis of the fault's cause.
WiFi reporting connected cannot rule out interference or a stuck IP stack.
Likewise, a state-subscription flag is not an end-to-end HA heartbeat: an old
socket can look subscribed until the stack notices its failure. The journal
times observed subscription gaps, not every interruption of actual delivery.
The newer private [round-trip adapter](esp-roundtrip.md) also requires confirmed
message delivery after its first successful handshake. It supplies this stronger
combined condition to the same journal; the raw subscription flag stays separate.

The journal retains one completed event, the current event, an episode count and
the longest observed duration in fixed-size RAM. Repeated recovery observations
do not close an event twice. Per-poll unsigned clock deltas support rollover;
duration/count addition saturates rather than overflowing. Sampling must occur
more often than a full millisecond-clock cycle. With a one-second sampling
interval, transition times are approximate. A blocked main loop cannot sample
the failure while blocked. State resets on a full ESP reboot; this adds no NVS
writes and does not replace a serial capture or HA history.

The private adapter exposes the last duration, longest duration, completed count,
heap before/minimum/after and minimum largest block, plus bounded context/status
text. Before any completed event, the last-event numeric fields are unknown,
not an invented zero-duration or zero-memory event. It adds no recovery action,
reboot, charge/current command or additional API/log connection.

## Offline validation

`python -m pytest -q tests/test_ble_write_gate.py` compiles the actual header with
a standard C++17 compiler. Cases cover competing writers, wrong/duplicate/late
completion tickets, timeout detection at entry and completion, one-shot recovery,
disconnect cancellation, freshness invalidation and clock rollover. It also runs
10,000 deterministic arbitration interleavings. These tests contain no radio or
network transport. ESPHome scheduling, GATT event delivery, power quality and
real reconnection behavior need separate hardware checks.

When investigating a device, keep power supply, cable, location, firmware and
diagnostic load recorded separately. A shorter main loop or temporarily good
signal does not by itself explain a disconnect. Avoid overlapping direct log
streams, and retain boot/uptime evidence to distinguish communication loss from
a full device restart. A serial capture can supply evidence during a network
hang that a later network log cannot reconstruct.
