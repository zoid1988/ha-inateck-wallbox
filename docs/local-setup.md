<a id="lokale-einrichtung-und-schnelle-fehlerhilfe"></a>

# Local setup and quick troubleshooting

This guide maps existing ESPHome readings into the integration. No Origin sign-in
is required for that mapping. The receiver must expose its own sensors; assigning
them neither installs firmware nor starts charging. English UI labels are used
below; Home Assistant also provides the existing German translations.

<a id="messwerte-zuordnen"></a>

## Assign readings

Since Alpha 12, the local path stays visible without an existing ESPHome device.
The preparation screen explains the decoded sensors it needs. Once the receiver
has been added to HA, **Continue** checks HA's device list again. It opens no
device connection.

1. Select the local ESPHome receiver in the integration.
2. Assign **Status** (work state) and **Power**. Power is actual consumption in W or kW;
   the requested current limit in A is a separate optional field.
3. Add existing current, voltage, temperature and energy sensors. Leave missing
   optional sensors empty. Each entity can be assigned only once and must belong
   to the selected receiver.
4. Where available, add **Bluetooth connection** and **Age of last valid charger
   reply**. Bluetooth describes ESP-to-wallbox connectivity; the ESP's Wi-Fi/HA
   connection is a separate diagnostic observation.
5. Review the reported HA readings. Power, current, voltage, temperature and
   energy use normalized runtime units. **Change assignments**, **Choose another
   receiver** and **Check readings again** stay in the same wizard. Your name and
   deliberately empty optional fields survive editing.
6. Explicitly select **Create wallbox entry** to save. A powered-off or temporarily
   offline receiver can be assigned through its registered entities. Missing
   required readings and a reported energy problem are explained first. A dash
   is not zero; valid **0 W** remains a measurement.

The review reads existing HA states without subscriptions, account sign-in or
device commands. Without suitable reply-age/freshness sources, it does not
independently establish freshness. Saving rechecks device, mapping, registry
identity and units; a removed, disabled or replaced source is not silently accepted.

Common units such as kW instead of W, Wh instead of kWh or Fahrenheit instead of
Celsius are converted. A present but clearly wrong unit is shown at the relevant
field. An offline sensor with no unit does not block setup; this does not confirm
usable live readings.

On an error, previous choices remain. An optional field deliberately cleared is
not automatically refilled after correction. Failed reconfiguration replaces
the saved entry only after a successful correction.

<a id="fehlermeldung-im-zuordnungsformular"></a>

## Assignment-form errors

| Message | Next step |
| --- | --- |
| Required source missing | Select work state and actual power. |
| Assigned more than once | Use a separate suitable entity for each field. |
| Wrong device | Use sources from the selected ESP; correct the receiver first if necessary. |
| Entity removed | Choose an existing source. A new entity using the same name does not automatically replace the old binding. |
| Entity disabled | Look under Settings → Devices & services → Entities; enable the source or choose another. |
| Wrong entity type | Choose an appropriate sensor or binary sensor from the list. |
| Wrong unit | Check the quantity: W/kW for power, A/mA for current, V/mV for voltage, Wh/kWh for energy, seconds/minutes for reply age. |

Validation checks device, type, unique assignment and known units. It cannot
semantically distinguish two differently named power sensors on the same device.
Confirm that the selected source actually describes this wallbox.

<a id="hinweis-unter-reparaturen"></a>

## Repairs notice

Since Alpha 11, **Settings → System → Repairs** shows a notice when a saved
ESPHome device or assigned entity is removed, disabled or replaced by another
registration. An optional assignment still saved can also trigger it.

Open the notice and confirm the transition to existing reconfiguration. Select
suitable sensors; explicitly remove optional mappings no longer needed. For a
removed receiver, follow replacement below. Saved choices change only after your
confirmation. An already-open reconfiguration flow is reused.

The notice disappears when the saved mapping becomes valid again, for example
after re-enabling a source or successful reconfiguration. For an entry already
stopped by a setup error, reload or opening Repairs also checks the mapping.
Ignored notices are not recreated by rechecking. Each wallbox entry has its own
notice; deleting the entry removes that notice too.

If a local entry is stopped with a setup error, Repairs leads to reconfiguration
even when its source has recovered. Confirm the existing sensors there. Saving
reloads the entry even if the mapping is unchanged, allowing new readings again.
An already-loaded integration with valid sources needs no such reconfiguration.
Entity identifiers and custom names remain unchanged.

A temporary Wi-Fi/Bluetooth outage or unavailable state alone does not create
this notice; use local connection status for those cases. Deliberately selected
**Cloud** mode requires no local assignment. **Local preferred** still treats a
broken local binding as relevant even with cloud fallback. Repairs sends no
charging commands and installs no firmware.

<a id="entfernten-esphome-empfänger-ersetzen"></a>

<a id="esphome-empfänger-verwalten-oder-ersetzen"></a>

## Manage or replace an ESPHome receiver

Open **existing wallbox entry → Reconfigure → Assign another receiver**. Since
Alpha 15, the old ESP may still exist in HA. Select the new receiver already
configured through ESPHome, assign its sensors and explicitly confirm that they
belong to **the same physical wallbox**. Since Alpha 12, confirmation displays
the replacement's reported readings. The old configuration stays saved until
confirmation; cancelling applies no new assignment.

If removal of the receiver stopped the wallbox entry with a setup error, open
this replacement through its notice under **Settings → System → Repairs**.
Final confirmation reloads that same wallbox entry with the new source.

A receiver assigned to another wallbox entry is rejected. This is rechecked
immediately before saving: if another open dialog has already claimed it, the
outdated dialog ends as already configured. The successful binding survives and
no second entry is created. Removed, disabled or replaced sensors must be selected
again. A temporarily offline but still registered ESP opens ordinary assignment;
it does not require receiver replacement.

If another window deletes the integration entry while a dialog is open, its
next step reports that removal, including final receiver confirmation. ESPHome
sources remain intact; a new setup can begin through **Add integration**.

The integration entry, derived entity IDs, custom names, options and existing
Origin link remain. HA history therefore remains attached to its existing
entities. A replacement energy counter is used at its actually reported value:
the flow transfers no ESP counter, fills no missing energy and repairs no
long-term statistics. Review total energy before confirming. A separately
[prepared offline migration candidate](energy-checkpoint-migration.md) can help
review an old counter, but it does not perform device migration.

Replacement applies to local entries with present or removed receivers. It
installs no firmware and transfers no wallbox credentials. Same-wallbox identity
is your explicit confirmation, not automatic physical identification. Configure
a different charger as a separate wallbox entry.

<a id="warum-fehlen-aktuelle-werte"></a>

## Why are current readings missing?

Open the device's **Local connection status** diagnostic and then the mapped
ESPHome sources. The first fault points to a connection/source to inspect; it
does not prove a specific hardware defect.

| Indication | What to check |
| --- | --- |
| ESP connection unavailable | Is the ESP reachable through ESPHome? Is the assigned connection status valid? |
| HA–ESP communication unconfirmed | Does the actual confirmation sensor report a new acknowledgement? A Wi-Fi icon alone is insufficient. |
| Bluetooth status unknown | Does the selected Bluetooth entity exist and provide a valid on/off state? |
| No Bluetooth connection to wallbox | Check power and radio range. This indication alone does not establish that the wallbox is powered off. |
| Reply freshness unknown | Does the reply-age sensor provide a valid nonnegative duration in the correct unit? |
| Wallbox replies stale | No current valid reply for more than 60 seconds. A frozen age source also continues aging to stale inside HA. |
| Waiting for new readings after reconnect | Wait for new status and power reports. A recovered link does not release old measurements automatically. |
| Source or receiver unavailable | Check state/power sources, entity mapping, enabled status and units. |
| Reply age not assigned | Existing values can display, but freshness cannot be independently monitored without that diagnostic. Add a suitable existing age sensor through reconfiguration. |
| Local replies current | Required readings and configured connection/freshness checks are valid. This does not confirm physical charging operation. |

**0 W is a measurement; unavailable means missing valid data.** Zero may remain
unchanged for a long time. An unchanged value alone does not prove a frozen link.
Missing values are not replaced with zero. Reconnection does not repair energy
warnings or incomplete history.

For observation limits and recovery, see [local availability](local-availability.md).
This guide does not change cloud selection, readings, counter totals or automatic
charging settings.

<a id="nach-der-einrichtung"></a>

## After setup

Since Alpha 13, **Configure → Check connection and data** guides you through
local connectivity, cloud status, energy quality and sensor coverage. Rechecking
evaluates existing states without querying the device. See the
[connection check and its limits](connection-check.md).

<a id="vom-cloud-eintrag-zum-lokalen-empfänger"></a>

## Attach a local receiver to a cloud entry

Since Alpha 14, adding a local receiver preserves the existing cloud configuration
until explicit same-physical-wallbox confirmation. Preview, editing and rechecking
are available before saving. Afterwards, local preferred applies with fallback
and separate cloud diagnostics off. Entry, account link and existing entity
identities remain; energy is not transferred between sources. See
[source switching and limits](source-switching.md).

<a id="lokale-zuordnung-lösen-und-später-wieder-verwenden"></a>

## Detach and later reuse a local assignment

Since Alpha 15, receiver management offers an explicitly confirmed switch to
the existing cloud link. Local wallbox displays retain their registrations and
names but remain unavailable without sources. The ESP and source sensors are
not deleted; keys remaining on the ESP are not erased. For reattachment and
important downgrade limits, see [receiver lifecycle](receiver-management.md).
