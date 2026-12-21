# Assess a saved Home Assistant history

`inateck_wallbox.receiver_history` joins a saved HA history export and feeds the
existing [offline receiver health report](receiver-health-report.md). It reads
local files only: no HA login, account request, ESP connection or device command.
It is a developer diagnostic tool, not an installed HA feature or release gate.

Supply the JSON array of per-entity arrays returned by HA's history API. Both
ordinary rows and `minimal_response` rows are supported. In a compressed series,
the first row identifies the entity; later rows can omit that identifier.
Keep real exports outside this repository.

## Example

Save this deliberately synthetic export as `history.json`:

```json
[
  [
    {"entity_id": "binary_sensor.receiver_roundtrip", "state": "on", "last_changed": "2026-01-01T00:00:00Z"}
  ],
  [
    {"entity_id": "sensor.receiver_rounds", "state": "10", "last_changed": "2026-01-01T00:00:00Z"},
    {"state": "11", "last_changed": "2026-01-01T00:00:30Z"},
    {"state": "12", "last_changed": "2026-01-01T00:01:00Z"}
  ]
]
```

After installing the protocol package, run:

```sh
python -m inateck_wallbox.receiver_history history.json \
  --start 2026-01-01T00:00:00Z --end 2026-01-01T00:01:30Z \
  --health binary_sensor.receiver_roundtrip --rounds sensor.receiver_rounds
```

The result has 30 unknown seconds followed by 60 confirmed seconds. The initial
true flag and counter establish a baseline; only subsequent counter growth is
credited as delivery evidence. No percentage is a reliability certification.

Use the **confirmed HA–ESP exchange** flag and its successful-round counter.
A generic online flag or BLE connection flag is not an equivalent source.
Optional `--uptime`, `--internal-free` and `--internal-block` arguments select
additional entities. Uptime is seconds; memory must use the same internal
8-bit-capable heap and report integer bytes. Source roles must be distinct.
The default proof timeout is 90 seconds; `--timeout` accepts up to 3600 seconds.

## Reconstruction rules

- Explicitly selected sources are joined in timestamp order. Updates from
  different sources at the same instant are applied together. Input series
  order does not change the result.
- Timestamps require a timezone. `last_updated` is used when present, otherwise
  `last_changed`; an update before its own change is invalid. Equal/reversed
  timestamps within one source, repeated series and mixed identities are rejected.
- Leading context rows seed the recorded state at the requested start. Earlier
  counter growth and rows after the requested end receive no credit.
- State values are carried forward until their next recorded change. Missing,
  unavailable, malformed numeric or restored values become unknown, never zero.
  Fractional counters are not rounded; large integers are parsed without float
  rounding. Missing configured sources are listed by role, without their IDs.
- No periodic observations are inserted between events. Long gaps expire proof;
  recovery needs a new baseline followed by fresh growth. Earlier outages,
  reset observations and memory minima remain in the full-window result.

## Limits and privacy

Compressed history is **not a continuous collector log**. A carried-forward
value is a recorded state, not a fresh measurement of every source at each
joined event. HA downtime, omitted recorder data and short interruptions can
hide activity. A reset hidden entirely in a gap may be missed. Separately
delivered uptime/counter resets can create more than one reset observation.
This report neither certifies an uninterrupted 24-hour run nor identifies the
cause of an outage. Keep the original export for private review.

The CLI reads at most 16 MiB. Input is limited to 1000 series, 100,000 rows and
100,000 reconstructed observations over at most 366 days. Exceeding a limit
fails instead of silently reporting a truncated success. JSON source attributes,
entity IDs, absolute timestamps and input paths are not copied into the report.
Invalid files receive a fixed error without raw content or a traceback. Relative
timings and diagnostic statistics may still be private.
