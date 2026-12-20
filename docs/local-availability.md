# Local availability and recovery

The read-only HA alpha distinguishes the local receiver link from the charger's
Bluetooth link and from the age of verified replies. These are observations,
not an automatic diagnosis of a power supply, WiFi or charger hardware fault.
A missing Bluetooth link alone does not establish that the charger is powered off.

## Optional diagnostic sources

In **Reconfigure → Wallbox values**, existing local installations can additionally
select these ESPHome entities from the same receiver device:

| Source | Meaning |
| --- | --- |
| ESP HA connection | The receiver's reported API/subscription flag. It can remain on during a stuck connection. |
| ESP confirmed HA communication | The receiver's confirmed round-trip indicator, if its firmware and a separate HA sender provide one. |
| Age of last valid charger reply | Nonnegative age of an actually validated charger reply, in a supported duration unit. |

All three are optional. Exact original names or unambiguous expected suffixes
can suggest a mapping; the user still chooses it in HA. Each selection is bound
to its registry identity and receiver device. This integration does not install
firmware, a heartbeat sender or new ESP entities. See [confirmed HA–ESP
communication](esp-roundtrip.md) for the private adapter's separate handshake.
Existing mappings are not silently expanded during an update.

When mapped, unknown, restored, invalid or unavailable diagnostics cannot be
used as positive evidence. An unconfirmed receiver blocks live local readings
even if its raw API and Bluetooth flags remain on. An invalid reply age or an
age above **60 seconds** also blocks them. HA adds elapsed time since the age
sensor's **last report**, so an age sensor frozen at zero still expires. A
future report timestamp is rejected. HA checks the condition on state changes
and at the source-selection timer's five-second interval.

The freshness check deliberately does not use a measurement's `last_changed`:
unchanging zero power can be a legitimate repeatedly reported value. Without
an age source, the diagnostic explicitly says **Reply age not assigned**
(`freshness_unmonitored`). This
preserves old configurations without claiming to detect every frozen connection.
A receiver's age must really describe a validated charger response, not a local
poll attempt or any BLE byte. One fresh reply does not prove that every possible
measurement field was included in that reply.

## Diagnostic states

The **Local connection status** diagnostic remains available when local
measurements are unavailable, including while an explicitly enabled cloud
fallback is active. Its state is separate from **Active data source**.

| State | Interpretation |
| --- | --- |
| `receiver_unavailable` | Mapped receiver API indication is off or unavailable. Check the receiver path and diagnostic source. |
| `receiver_unconfirmed` | Mapped confirmed-communication indication is not on. Check the receiver and its separate sender. |
| `connection_unknown` | Mapped Bluetooth indication is missing, restored or invalid. |
| `wallbox_disconnected` | Receiver reports no Bluetooth connection. The charger may be off or out of range. |
| `freshness_unknown` | Mapped age is unavailable, restored, negative, nonfinite, has an invalid unit or a future timestamp. |
| `stale` | Validated replies are older than the allowed age, including elapsed time after the last age report. |
| `waiting_for_data` | Link evidence recovered; new status and power reports are still needed. |
| `source_unavailable` | Required status/power source, registry binding, receiver device or numeric value is unusable. |
| `freshness_unmonitored` | Required readings are available, but no reply-age source is configured. |
| `receiving` | Required readings and configured link/freshness checks pass. This does not prove charging behavior. |

Several faults can coexist; the table follows the priority of the first observed
blocking condition. Missing entities and disabled diagnostics can resemble a
receiver failure. Raw diagnostic entities and the reduced diagnostic download
provide the remaining evidence without claiming a particular physical cause.

## Conservative reconnect behavior

An observed receiver, confirmation, Bluetooth or reply-freshness failure
invalidates the live local readings. Restoring a link flag does not make old
power, status or energy current again. Each connection-dependent reading waits
for its own new, non-restored HA source report at or after recovery. Re-reporting
the same value counts; changing its numerical value is unnecessary. Reports
before recovery do not count, even when events arrive in one rapid off/on batch.

The recovery marker survives an unload/reload of this integration within the
same HA process. It contains only device identity, a flag and a timestamp in
memory; listeners and old runtime objects are not retained. A link flag changed
while the integration was unloaded also establishes a recovery barrier. Removal clears it.
It is not a persistent packet journal across complete HA restarts. Restored
upstream HA states remain unavailable until their source reports live data.

Alpha.7 also checks reply-age changes and link/freshness attribute changes made
while unloaded. For example, an invalid unit or restored-state flag can appear
and disappear while the value itself stays unchanged. After such an unobserved
interval, readings wait for their own reports after the latest relevant change.
Identical diagnostic reports alone do not introduce a new recovery barrier.

If the receiver suppresses unchanged reports after reconnect, a reading can
remain unavailable until it next reports. Configure the receiver to republish
its measurements after recovery rather than marking an old cache as fresh.
Missing values are never replaced with zero; accumulated energy is not
recalculated. Existing energy-quality warnings remain separately observable.

Local-preferred selection still requires explicit cloud-fallback permission and
the existing 30-second loss / 10-second recovery delays. A local fault never
enables cloud access by itself. Local-only diagnostics and energy counters are
not replaced with cloud values. Read-only synthetic HA tests cover stale and
frozen sources, repeated identical reports, invalid diagnostics, rapid reconnects,
reloads and both fallback-permission settings without a charger or account.
