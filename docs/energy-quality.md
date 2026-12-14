# Ambiguous charge counters: retain trusted progress and flag the gap

The examined charger can report a lower counter and duration while charging.
Later, a stopped C302 reply can jump to a much larger value without a matching
duration increase. It may be a summary spanning earlier phases. Its exact scope
is not established, so it must not automatically be added as fresh energy.

The existing whole-session plausibility test does not catch that transition:
a value may be plausible for an entire duration but impossible as the change
between two consecutive readings. A generated regression reproduces this class
of double counting through encrypted packets, the actual parsers and native C++.
The private captured-data replay separately reproduced the old installed result;
customer recordings and real credentials are not distributed in this repository.

## Conservative guard

`energy_step` now bounds a positive change against the increase in the device's
reported duration: at most 25 kW plus 20 Wh tolerance for rounding/report jitter.
The 25 kW ceiling is deliberately above this examined 22-kW model; it is not a
universal charger capability. This is a rejection bound, not power integration or
an estimate of missing energy. A delayed or batched arrival cannot make an old
jump acceptable merely by waiting longer on the receiver.

After the existing basic plausibility checks, a change beyond that envelope
returns **7**, marking an untrusted sequence.
The accumulated total, last trusted raw value and duration remain unchanged.
A persistent quality bit keeps further forward readings blocked until a newly
observed counter epoch can be established by the existing reset rules. A normal
small final increment is still counted. A clearly observed new reset clears the
quality bit and allows subsequent measured progress.
That recovery starts reliable counting of the new phase; it does not fill the
earlier gap or make the lifetime total complete again. A caller must retain that
historical incompleteness separately if it displays lifetime data quality.

The five-word persisted record and its magic remain compatible with existing
checkpoints. The high bit of `record[4]` stores the quality latch; the low 63 bits
are the epoch counter. Consumers must mask off that quality bit when displaying
the epoch count. No old accumulated total is reduced or recalibrated on upgrade.
Saved quality metadata survives a simulated RAM restart. Actual checkpoint
timing and flash durability remain the caller's responsibility; a power failure
before saving can lose the latest record, including its quality latch.

## User-visible meaning

A caller must present result 7 as **incomplete or uncertain energy**, retain the
last trusted total, and avoid presenting the held reading as a complete charge.
It must not silently revert to a normal status on repeated ambiguous values,
infer a summary offset, add estimated watt-hours, clear the flag merely because
time has passed, or repair the historical HA statistics automatically.

This guard prevents the demonstrated unexplained addition. It does **not** solve
the vendor's complete counter semantics or guarantee the exact final energy.
Some genuine tail energy may be omitted when the summary cannot be assigned
reliably. Total correctness after fully unobserved resets/outages is not claimed.
The vendor raw measurement remains a raw measurement; the trusted accumulated
total and its quality must be treated separately.

## Scope and tests

The library changes no device, HA state, firmware, stored historical readings or
cloud account. Existing clients must explicitly adopt the new helper and expose
its quality result. The currently packaged read-only HA observation component
still mirrors its upstream entities; changing this header alone does not upgrade
an installed ESP or implement a second accumulator in HA.

Tests cover both examined C302 layouts, stopped-summary jumps, active jumps,
duplicates, long receive gaps, saved quality restoration, reset recovery,
plausible final increments, rounding boundaries and millisecond rollover. The
existing native guard/counter and session-replay tests remain in the suite.
