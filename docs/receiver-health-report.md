# Offline receiver health report

`inateck_wallbox.receiver_health` evaluates a saved observation window without
opening HA, BLE, MQTT or Origin connections. It neither restarts the receiver
nor changes the charger. This is a developer diagnostic tool, separate from
the HA integration and its live availability policy.

For saved HA history arrays, use the [history importer](receiver-history-import.md).
It reconstructs recorded source states without adding fictional polling samples
or exposing the configured entity IDs in the report.

A receiver's error counters can return to zero after a reboot. A final snapshot
of zero errors therefore cannot establish that the entire observation was
healthy. Keep the original HA history outside the public repository and assess
the complete fixed-version window, including earlier outages.

## Input and command

Install the protocol package, then supply a local JSON file:

```json
{
  "end": 150,
  "timeout": 90,
  "observations": [
    {"at": 0, "health": true, "rounds": 10, "uptime": 300},
    {"at": 30, "health": true, "rounds": 11, "uptime": 330},
    {"at": 60, "health": false},
    {"at": 90, "health": true, "rounds": 0, "uptime": 2},
    {"at": 120, "health": true, "rounds": 1, "uptime": 32}
  ]
}
```

```sh
python -m inateck_wallbox.receiver_health observations.json
```

`at` and `end` are relative seconds from the start of the observation, not
absolute timestamps. Samples must be strictly ordered inside `[0, end]`.
`health` is the confirmed round-trip health flag, not BLE connectivity or a
generic online flag. `rounds` is the receiver's successful confirmed-exchange
counter. Missing or unavailable values become `null`, never zero or false.
Optional `uptime` is seconds. Optional `internal_free` and `internal_block` are
integer bytes from the same internal 8-bit-capable heap throughout the window.

The example produces 60 confirmed seconds, 30 explicitly unconfirmed seconds,
60 unknown seconds and one reset observation. Its current state is confirmed;
this does not erase the earlier failure. No percentage threshold is interpreted
as a reliability certification.

## Evidence rules

- A first sample establishes a baseline. A true flag alone never proves that
  confirmed exchanges are still advancing.
- Increasing rounds with a true health flag provide proof for at most `timeout`
  seconds. Identical counter reports do not extend it. A continuously observed
  plateau becomes unconfirmed when the proof expires.
- An explicitly false health flag is unconfirmed immediately. A missing flag
  or round counter is unknown and clears previous proof.
- A collector gap at least as long as the timeout clears proof. Time beyond
  the last sample's coverage is unknown. The first new sample establishes a
  baseline; a subsequent increase is required to confirm recovery.
- A decreasing uptime or round counter clears proof and records a reset
  observation. Both decreasing in one snapshot count as one observation.
  Earlier durations and memory minima remain in the report.

Reset observations are not a reboot count. Separately delivered counter and
uptime updates from the same restart can produce two observations. Restarts
hidden inside a recording gap may produce none.

The report includes durations for all three states, their relative-time
segments, the current evidence, a continuously confirmed tail, reset evidence
and observed memory minima. Only the first 64 segment/reset details are
retained; full-window durations and counts still include all samples. Input is
limited to 100,000 samples and a window of 366 days. The CLI additionally limits
the JSON file to 16 MiB. Oversized or invalid input fails rather than silently
producing a successful partial result. Arbitrary metadata fields are rejected;
raw observations, identities, error strings and source paths are not copied
into the output. Relative timing and diagnostic statistics may still be private.

## Collection limits

Collect snapshots more frequently than the evidence timeout, preferably at the
receiver's diagnostic interval. An adapter for HA's compressed history must
carry state forward accurately, retain unavailable transitions and counter
changes, and preserve the original history separately. Do not invent progress
from an unchanged sensor's `last_changed` or use a late cached poll as proof of
the exact instant at which a measurement occurred. Missing recorder history,
clock discontinuities and source replacements require separate review.

An uptime decrease suggests a restart or timer reset, not its cause. Reboots
entirely hidden inside a gap may be missed; a gap with no visible decrease does
not establish continuous operation. Periodic memory minima can miss transient
exhaustion. A healthy current tail does not prove that earlier failures were
fixed, and a no-charger observation does not validate BLE or charging behavior.
See [memory and transport evidence](esp-receiver-memory.md).
