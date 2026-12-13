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

## Still requires a vehicle

The new live HA start/stop path must be tested with actual power/status feedback.
The accumulated consumption must be compared across several real charge
sections and a later controlled restart with a nonzero total. Synthetic tests
do not establish those physical effects or meter accuracy.
