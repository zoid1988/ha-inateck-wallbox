# Community diagnostic helpers

Two optional **script blueprints** make it easier to record a reproducible
connection problem. They need Home Assistant **2026.12.0+**, but no development
environment, extra ESP, Origin login or installation of this custom integration.
They use sensors you already have. They do not install firmware, open USB,
connect to a broker, query a device or send charging commands.

## Import in Home Assistant

1. Open **Settings → Automations & scenes → Blueprints → Import blueprint**.
2. Paste one of these GitHub file links:
   - [Diagnostic snapshot](https://github.com/zoid1988/ha-inateck-wallbox/blob/main/blueprints/script/diagnostic_snapshot.yaml)
   - [Planned test marker](https://github.com/zoid1988/ha-inateck-wallbox/blob/main/blueprints/script/planned_test_marker.yaml)
3. Import, create a script from the blueprint and give it a useful name.
4. Select only sources you actually have. All entity inputs are optional;
   an empty selection does not invent an online state or a zero measurement.
5. Add the resulting script to a dashboard button using **Perform action**.

The YAML files can also be copied into
`config/blueprints/script/inateck_wallbox/` and imported through HA. The files are
separate from the custom integration ZIP; installing/updating the integration
does not install these scripts. Updating an imported blueprint is a separate,
explicit HA action. Existing scripts are not replaced by this repository.

## Diagnostic snapshot

Running this script creates a local HA notification named
**Inateck Wallbox - diagnostic snapshot**. The next run replaces that same
notification. Open HA notifications and copy the JSON block into a bug report.
No notification is sent to a phone or external service.

For a local receiver, select its HA/API connection, BLE connection and reply-age
sensor when available. A confirmed round-trip flag is a separate observation;
do not substitute an ordinary online flag. For cloud-only use, leave the local
section empty and select the cloud broker and current-measurements flags.

The report contains only fixed field names, normalized flags and numeric
diagnostics. It omits selected entity IDs, friendly names, network names,
addresses, account data, keys, raw telegrams and arbitrary text states. Inspect
the output before sharing; uptime, signal and outage counts can still be private.
It is a reduced operational snapshot, not an export of HA's full diagnostics.

| Value | Meaning |
| --- | --- |
| `on` / `off` | The selected binary sensor's reported state. |
| `unknown` | A selected flag is missing, unavailable or has an unexpected value. |
| `not_assigned` | No source selected for that flag/evidence role. |
| `null` | Numeric source unassigned, missing, unavailable, non-finite, out of range, fractional where an integer is required, or in the wrong unit. |
| `recent_reply_reported` | API and BLE flags report on, a valid reply-age source reports at most 40 s, and its HA report timestamp is no more than 90 s old. |
| `not_confirmed` | A configured reply-age source does not satisfy those display checks. |

The numeric sources require **s**, **dBm** and **B** as labelled in the selector;
disconnect counters have no unit. Units are not guessed or silently converted.
Choose the **internal** heap sources rather than a total that may include a
different memory region. These limits are display rules, not a proven device
heartbeat bound or permission to operate the charger.

A snapshot cannot prove continuous delivery, rule out a short outage, establish
charger safety or identify why an ESP stopped responding. A cloud broker flag
does not prove a wallbox reply. Capture before/after snapshots and keep the
original HA history privately for a longer investigation. For the existing
offline history tool, see [saved receiver history](receiver-history-import.md).

## Planned test marker

Run the marker **before** an intentional relocation or power interruption. It
adds an announcement to **Activity** (called Logbook in some HA versions).
Optionally attach it to a diagnostic sensor so it appears in that entity's
activity. Without a context entity, look in the unfiltered activity view.

The default note says **Planned move or power interruption announced**. From the
script dialog, or an automation calling this script, provide a more specific
`note`. Notes are limited to 240 characters. Record the actual stop, power-off,
power-on and return times separately; an announcement does not prove they occurred.

The marker does not stop a test, hide an outage, reset counters, change charging
or suppress warnings. Its retention follows your recorder/logbook configuration.
Keep notes free of credentials and raw frames. When testing the marker itself,
use an explicit note such as **TEST only; no physical action**.

## Kurz auf Deutsch

Unter **Einstellungen → Automatisierungen & Szenen → Blueprints** die oben
verlinkten Dateien importieren und daraus Skripte erstellen. Beim Diagnosebericht
nur vorhandene Sensoren zuordnen; der Bericht erscheint in den HA-Mitteilungen.
Der Marker schreibt ausschließlich eine Ankündigung in das Aktivitätsprotokoll.
Beide Skripte schalten nichts und starten keine Geräte neu. Alte oder unbekannte
Zustände sind kein Beweis für einen Absturz; der Bericht ersetzt keinen Dauertest.

## Verification

The actual blueprint files are imported, instantiated and run in the official HA
test environment on 2026.12.0 and 2026.12.2. Tests cover local and cloud-only
sources, empty inputs, frozen timestamps, missing/invalid values and units,
bounded marker notes and the notification/logbook actions. No real device or
account is needed. This is fixture verification, not physical receiver acceptance.
