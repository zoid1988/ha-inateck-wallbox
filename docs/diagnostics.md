# Reduced protocol diagnostics

`build_diagnostic_report` turns a bounded sequence of encrypted frames into a
JSON-compatible protocol summary. The caller supplies its own `KeyRing`. The
function opens no files, discovers no credentials and connects to no service or
device. It never sends a request or a charging command.

From a repository checkout or unpacked source archive, try the fully synthetic
example after installing the package:

```sh
python examples/diagnostics_demo.py
```

The example generates four inputs: a work-state notification, a C302 measurement,
a SET acknowledgement and an invalid frame. It prints a report showing three
decoded packets, one decode failure and one short measurement layout. The
example does not use a real charger, account or manufacturer key table.

## Report contents

The output uses a fixed allowlist:

- Schema/package version, input/decoded/failure counts and the selected limit.
- Counts of known command types and selected tag IDs.
- Counts of work-state reports, the two examined C302 layouts and flag mismatches.
- Counts of zero/nonzero read/SET results, unknown tails and phase-loss reports.

Malformed packets, missing keys and invalid CRCs all contribute to the decode
failure count; this report cannot distinguish those causes. Unknown commands
are counted in a single `other` bucket. Unknown payloads and trailing bytes are
omitted. Counts are not interpreted as successful device operations: in
particular, a zero SET result still does not establish physical charging.

The report contains no raw/encrypted frames, plaintext values, keys, IVs, key IDs,
nonces, sequence/user indices, error text, account/device identifiers, endpoints,
timestamps, voltage/current readings or energy totals. The operational-state
counts are still information about the observed device, so review a report
before sharing it. This is not a general-purpose scrubber for arbitrary logs or
Home Assistant configuration files.

## Bounds and interpretation

The default limit is 256 input frames; the allowed range is 1–4096. Inputs are
consumed lazily and never beyond the limit. `limit_reached` means the selected
number was processed, not that extra data definitely existed. Duplicates are
counted; the report is neither a unique-event count nor an energy accumulator.

An empty sample does not establish that the charger is disconnected. For
example, HA state events may suppress identical values; an initial cached frame
is not evidence of a newly received packet. A caller must describe its capture
method and freshness separately. This report does not implement connection
monitoring or a UI download. The separate HA component implements its own
entry diagnostics endpoint with fixed local-quality and cloud-status/counter
fields; it omits source identities, measurements and credentials.

HA diagnostic schema 6 adds a fixed `local_control` section: release lock,
interface seen, local status, monitoring/stopped flags, observed receiver lock
or `not_observed`, and counts of inspect/submit/status RPC attempts. Downloading
diagnostics performs no control RPC, login or retry. Attempt counts do not prove
delivery. Targets, request/boot IDs, capabilities payloads and peer exception
text are omitted. The public locked client performs no control RPCs.
Reduced ESP operational logs are described in the
[hardware procedure](hardware-acceptance.md#gezielte-diagnose-statt-rohdaten).

## HA connection-check snapshot (schema 8)

The HA entry download now adds `connection_check`, shared with the existing
options flow. Fixed local field-role/status codes, selected source, cloud
status/freshness, local energy-quality state, booleans and counts help separate
assignment faults from unavailable or stale data. No measurements, names, source
IDs, credentials or unknown status text are included. Stopped entries report
no runtime evidence. See [the complete workflow](connection-check.md).

## Retained local roles (HA schema 9)

Schema 9 keeps the shared connection check and adds its fixed allowlisted
`retained_local_fields` list. It records inactive local entity roles after
deliberate detachment, never source IDs, counter values or credentials. Local
energy quality is unconfigured when no local source is assigned; retained roles
do not supply a live measurement. See [receiver lifecycle](receiver-management.md).
