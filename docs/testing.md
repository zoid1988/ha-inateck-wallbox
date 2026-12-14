# What is verified

All fixtures are synthetic and generated in the tests. The original installation
is not required. Protocol tests cover malformed/truncated frames, unsupported
flags, supplied-key selection, exact-block CRC ambiguity, compact commands,
current levels, explicit intent and diagnostic/measurement layouts.

Native C++ tests compile the actual exported guard/counter headers. The guard
matrix covers 16,384 combinations, including unknown states. It also checks
millisecond rollover. Counter cases exercise duplicate readings, session reset,
wallbox power-cycle semantics, restored record progress, delayed packets,
nonzero reset confirmation and overflow rejection.

CI builds source/wheel distributions and runs the same self-contained checks.
It does not flash hardware, sign into an account or execute any device command.
The isolated CI job needs no repository secrets.

## Replay a complete synthetic session

Run `python -m pytest -q tests/test_session_replay.py` for the cross-component
checks. They feed generated encrypted notifications through the Python frame
decoder, diagnostic parser and C302 parser into the actual exported C++ energy
counter. Both examined C302 layouts run through the same scenarios:

- Charging, duplicate readings, pause, a new session and a delayed old packet.
- An observed wallbox counter reset and RAM reset with a retained checkpoint.
- A nonzero reset that needs two consistent lower-counter observations.
- SET acknowledgement, C20F, bad CRC and a measurement contradicting C300.
- Starting observation mid-session without counting the unobserved energy.
- Counter progress across the 32-bit millisecond clock rollover.

The native adapter reproduces the installed caller's C300 status gate and
new-session hint; it is not the complete ESPHome runtime. A simulated RAM reset
retains an in-memory copy of a saved record. It does not test flash checkpoint
timing or durability. Synthetic watt-hours are test inputs, not recorded charger
consumption. This suite never opens HA/BLE/cloud connections or sends commands.

## Command feedback

`python -m pytest -q tests/test_charge_feedback.py` checks the SET-result parser
and portable native confirmation predicates. Synthetic encrypted replies cover
sequence matching, ACK-only feedback, missing ACK with fresh C300 feedback,
explicit rejection, disconnect, missing/old/equal timestamps and clock rollover.
Unknown SET-result details remain uninterpreted. A C20F value is not accepted as
a SET acknowledgement or as proof of the actual work state.

The predicates were also compared offline against the saved examined firmware's
original C++ expressions; private source files are not needed by this repository.
These are decision-logic checks, not tests of ESPHome scheduling, BLE delivery,
actual timeout duration, automatic reconnection or physical charger behavior.

## Reduced diagnostic reports

`python -m pytest -q tests/test_support.py` checks the allowlisted report using
synthetic encrypted inputs, malformed payloads and credential-shaped marker
strings. Tests ensure unknown values, frame bytes and error text are omitted,
limits do not consume additional inputs and separate reports share no mutable
state. The sample script in `examples/diagnostics_demo.py` performs no I/O beyond
printing its generated summary.

## Profiles, read recovery and freshness

`tests/test_profile.py`, `tests/test_recovery.py` and `tests/test_freshness.py`
use supplied synthetic mappings and clocks. They cover observed profile shapes,
conflicting aliases, explicit decryption handoff, invalid URIs/ports, fixed error
reasons, HTTP outcomes, bounded retry decisions, server waiting hints, stale data
and old-generation callbacks. They do not call Origin or implement HA setup.
The packaged `examples/recovery_demo.py` exercises these helpers without waiting
or performing any network or device operation.

## Still requires a vehicle

The new live HA start/stop path must be tested with actual power/status feedback.
The accumulated consumption must be compared across several real charge
sections and a later controlled restart with a nonzero total. Synthetic tests
do not establish those physical effects or meter accuracy.
