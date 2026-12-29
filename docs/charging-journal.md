# Charging journal — Alpha 16

The optional journal records charging **observations** locally in Home Assistant.
It starts when enabled, uses existing validated sources, and sends no device,
cloud, firmware or charging-control request. No earlier HA history is imported.
Real charger/meter accuracy and the public receiver still need hardware acceptance.

## Set up in the HA interface

1. Open **Settings → Devices & services → Inateck Wallbox → Configure →
   Charging journal**. Recording is off by default; no journal entities or
   journal file are created for an unused journal.
2. Set **electricity price** before recording. Use the complete price per kWh
   in the selected currency. A zero price is an explicit free tariff.
3. Open **recording settings**, choose the currency, and enable recording.
   Enable counter accounting only after reviewing the existing local cumulative
   energy sensor, its unit and its counter behavior. Unchecked energy accounting
   still permits activity records, with unknown energy/cost.
4. Choose a power threshold (default 50 W) and idle timeout (default 5 minutes).
   The threshold detects activity; it is not an electrical safety limit or a
   command. A return to activity before the timeout adds a pause to the same
   record. After the timeout, the next activity begins another record.
5. Add the [dashboard card](../examples/charging_journal_dashboard.yaml) using
   **Edit dashboard → Add card → Manual**. Change its single `journal` entity
   variable to this wallbox's **Charging journal** sensor ID. It uses standard
   HA Markdown/Jinja and needs no custom frontend resource.

The journal provides its status/recent records, last completed session energy,
cost and duration, and today's/month's recorded energy and costs. Its aggregate
sensors have no accumulating statistics class and do not replace the original
energy counter. The dashboard shows at most ten recent records. Generic shared
integration diagnostics do not include journal activity or prices.

## What is and is not measured

Source power must be available and current. Local power reports older than
90 seconds are rejected even without receiver reply-age diagnostics. Existing
source availability/recovery rules also apply. Cloud data uses its existing
freshness checks. Missing power ends an open record as incomplete; it never
becomes zero. A new source or cumulative-counter identity cannot inherit an open
record's baseline. HA reload/restart closes the previous observed segment as
incomplete; resumed activity begins another segment. Physical sessions across
these unknown intervals are not automatically joined.

Energy is a difference between consecutive valid, recent **local cumulative
counter** readings. It is not integrated from power, derived from current or
voltage, or copied from raw cloud energy. A mapped energy-problem flag must be
available and report no problem. Counter decreases, invalid/missing counters and
unexplained positive jumps invalidate complete energy/cost. The broad plausibility
bound rejects increments above 100 kW × elapsed time plus 0.01 kWh; it is a
diagnostic bound, not a supported charger rating. Subsequent observed deltas stay
available separately as partial energy; a reset is not silently repaired.

Times reflect samples, not exact plug insertion/removal. Start can include the
last observed idle-to-active interval; an already-running charge has an unknown
beginning. Duration includes grouped pauses, excluding the final idle timeout.
Observed active seconds count only consecutive active observations. An individual
record is limited to seven days. No journal record is a billing certificate.

## Prices, midnight and daylight saving

Prices are fixed per kWh, effective from a selected **local date's midnight** in
the journal's saved timezone. Set the first tariff before recording. Future
dates can be added/replaced; past dates and today's tariff after records exist
are locked. Historical costs are not retrospectively repriced. At most 64 tariff
dates are stored. Currency stays fixed once records or tariffs exist. This first
version does not implement hourly spot prices, taxes or currency conversion.

HA floating-point inputs are normalized to nine decimal places to remove binary
conversion tails (for example after Wh → kWh conversion); smaller nonzero inputs
are rejected rather than becoming zero. Accounting then uses Decimal arithmetic,
with no intermediate cent rounding. HA/card
display rounding does not alter CSV amounts. All timestamps are stored as UTC;
calendar attribution uses the saved timezone, including DST. Changing HA's
timezone later does not relabel old journal data.

If an energy interval crosses midnight, the journal cannot know its distribution
between days. It does not prorate. That interval remains unallocated to daily
totals. An interval wholly within a month can still count toward that month; a
month boundary stays unallocated to monthly totals. If the price changes inside
an interval, its cost is unknown. A session's counter difference can therefore be
known while its daily allocation or cost remains unknown. **Empty is unknown;
explicit numeric zero is zero.** Totals concern the retained recorded sessions,
not an independently verified full day's/month's charging history.

## CSV export and privacy

The journal menu displays up to 50 records as a copyable CSV block, newest first.
Save as UTF-8 and import with a comma delimiter. For up to 500 records, use the
response action from **Developer tools → Actions**:

```yaml
action: inateck_wallbox.export_journal
data:
  entry_id: YOUR_WALLBOX_CONFIG_ENTRY_ID
  limit: 500
```

HA displays response data containing `filename`, `csv`, `currency` and `timezone`.
Automations/scripts can use `response_variable`. Export requires an administrator
or a system automation context; the entry ID must identify a loaded Inateck entry.
It returns text in memory, writes no public file and accepts no filesystem path.
The normal GUI CSV preview remains inside HA's existing configuration interface.

CSV contains observation timestamps, duration, observed active time, pause count,
complete/partial energy, known cost, currency, source type and fixed quality codes.
It omits account/session credentials, hardware addresses, entity names and source
IDs. Activity times can still be personal; review before sharing. Open records
are marked `open`/`open_incomplete`. Unknown energy/cost fields are empty. Fixed
codes such as `data_gap`, `restart`, `counter_reset`, `counter_jump`,
`energy_unavailable`, `tariff_missing`, `tariff_boundary`, `calendar_boundary`
and `month_boundary` explain incomplete output.

## Storage and updates

Up to 500 completed records for at most 365 days are retained, plus one open
record. Pruning marks affected period aggregates incomplete. Settings, tariffs
and records use a per-entry HA Store included in normal HA configuration backups.
Changed observations are coalesced at 30 seconds; idle sampling does not rewrite
unchanged history. Expired records are pruned even while recording is disabled.
Shutdown flushes the current state. An abrupt
power loss can lose observations since the last successful save. Save errors
are visible and can be retried from settings. Invalid stored schema/data blocks
recording and is not replaced with invented history; restore a HA backup.

Disabling recording retains history. Removing this integration entry removes
only its journal store and does not delete upstream ESPHome sensors. Journal
settings do not refresh, reconnect or reauthenticate the data sources. Journal
settings/forms reject stale saved settings and unloaded/removed entries.

Downgrading to Alpha 15 does not expose journal features and prunes unknown journal entities, including
their custom registry settings. Its older removal code
does not know this journal store. Preserve a full backup before downgrading or
removing an entry with older code. There is no journal backfill/import or private
energy-checkpoint transfer in this feature.
