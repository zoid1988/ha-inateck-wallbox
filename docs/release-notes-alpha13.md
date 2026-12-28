# Alpha.13 — operation and self-diagnosis

Alpha 13 adds a complete **Connection and data check** to the existing HA options
flow. It helps users separate source assignment, ESP–HA, Bluetooth, reply-age,
cloud and local energy-quality observations after onboarding. It is an extension
of the read-only integration, not a separate diagnostic application.

The overview identifies the selected primary source and provides local coverage
counts. Separate pages explain the current local, cloud and energy condition;
field coverage identifies affected roles and counts structural/unit/value faults.
Each page supports reevaluation and return to the overview. German and English
pages contain specific next checks and explain the evidence limits.

A recheck only reads existing HA/observer state. It does not subscribe, request
measurements, retry cloud access, log in, change settings, repair counters or send
charging commands. Public controls remain locked. Failed/unloaded entries and
entry removal during an open check are handled explicitly. Stored registry
identities still protect against source-name reuse; source renames are followed.

Diagnostic schema 8 adds the shared `connection_check` snapshot, with fixed
reason/field codes, booleans and counts rather than private IDs, names or readings.
The new overview and downloadable section are generated from the same observation
function. A broker connection or old receiving label is not accepted as fresh
cloud data. Local energy quality remains local even when cloud is selected.

Software acceptance uses real HA flow managers and synthetic sources: full
navigation, no-I/O/no-mutation checks, faults and recovery, frozen reply age,
invalid units/values, disabled/deleted/reused/renamed sources, cloud states and
freshness, energy quality, cloud-only operation, unloaded/failed/removed entries,
privacy and bilingual page/handler completeness. Real device and account gates
remain open; these checks do not certify physical behavior.

Local acceptance on 28 December 2026: 40 new workflow cases, all 372 HA tests
passed on both HA 2026.12.0 and 2026.12.3, and 1,234 standalone Python/native C++
tests passed. The 40-file component ZIP passed a cold Alpha 12 → Alpha 13 →
Alpha 12 saved-state rehearsal for local, synthetic cloud and release-locked
control entries. Existing identities, source bindings, energy and customizations
were preserved. Commit-specific CI remains visible in Actions.

The German options workflow was exercised in a separate native HA 2026.12.3
process using a source-copy installation and synthetic sensors: overview, local
freshness limitation, disabled cloud, reported energy problem, all 14 field roles
and return to options. The standard HA HTTP download contained schema 8 and the
expected shared snapshot. This is not a new Marketplace installation or a real
receiver/account test. The loopback server and disposable test authentication
were removed after verification.

Version metadata is `0.1.0-alpha.13` (`0.1.0a13` for the Python package). No entry
schema migration is required. No GitHub release, device firmware deployment or
catalog submission is created by this source update. See the
[usage guide](connection-check.md) and [ordered plan](entwicklungsplan.md).
