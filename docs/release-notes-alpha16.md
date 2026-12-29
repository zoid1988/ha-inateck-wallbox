# Alpha.16 — local charging journal

Adds an opt-in charging observation journal to the existing HA configuration
interface: power-based sessions with grouped pauses, reviewed local cumulative
counter differences, dated per-kWh prices, conservative cost/calendar attribution,
bounded HA storage, journal sensors, standard dashboard card and CSV export.
German and English descriptions cover setup, unknown values and storage errors.

No additional device transport is opened. Existing source selection, fresh-data
gates and public charging-control locks remain in force. Cloud activity can be
recorded but raw cloud energy is not used for costs. Reloads, data gaps, source
replacement and counter anomalies cannot silently join baselines. Existing
entities retain their IDs; disabled/default unused journals add no entities.

Journal settings/storage are independent of Origin session and source options.
The export action returns bounded CSV to HA administrators/system automations.
The actual HA component package now includes its service description YAML; both
the packager and cold archive reader allow only that additional named file.
The existing cold-process rehearsal gains `--journal`, used alongside retained
local checks in CI. It verifies exact stored history/cost and incomplete active
checkpoints through three fresh processes.

See [setup, accounting and privacy limits](charging-journal.md). Source versions
are `0.1.0-alpha.16` / Python `0.1.0a16`; this creates no release, deployment,
hardware acceptance or operational charging-control approval.


## Verification

- 479 HA cases pass on each of HA 2026.12.0 and 2026.12.3, including 52 new
  journal cases. The regular CI matrix also checks 2026.12.2.
- 1,234 standalone Python/native C++ cases pass.
- The 47-file component ZIP passes the retained-local and journal rehearsal
  across three fresh processes (five scenarios per process).
- Alpha 15 → 16 → 15 passes for common older configurations, including retained
  local roles. This does not claim journal support on Alpha 15.
- The German native HA interface passes enable/settings, a future tariff change,
  CSV display and readable journal overview. The actual published dashboard
  template renders complete/incomplete sessions in a native Markdown table with
  unknown totals kept empty and partial energy shown separately.
- Ruff, formatting, public-tree and whitespace checks pass for this change.

All histories, transports and accounts in this feature review are synthetic.
Real charger metering, physical session boundaries and device acceptance remain
separate. No production installation or GitHub release is created by this review.
