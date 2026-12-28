# Review source changes before applying

Alpha 14 completes the source-switching workflow inside the existing integration.
It neither installs a receiver nor makes first-time Origin access reliable. A
stored account link is not proof of working cloud data. Public charging controls
remain locked.

## Change an existing local entry's source policy

Open **Configure → Select data source**. Select a mode and explicitly allow cloud
fallback if wanted. The next page is a **proposal**, not a saved setting:

| Proposal | Effect after Apply |
| --- | --- |
| Local | Local primary measurements; no fallback. An already enabled optional cloud observer stays enabled and is disclosed separately. |
| Local preferred, no fallback | Local primary measurements; separate cloud observation is disabled. Local loss does not implicitly enable cloud. |
| Local preferred with fallback | The existing cloud read path may start after 30 seconds of local loss and closes after 10 seconds of stable recovery. Separate observation is disabled. |
| Cloud | Cloud supplies the primary supported measurements. Local assignments and their identities remain saved. Local energy is not replaced by a cloud counter. |

Review counts describe **current local availability before applying**. They do
not predict connectivity under the proposal. Missing or stale readings are not
turned into zero. Existing freshness rules and switchover delays stay unchanged.
Cloud use/fallback requires an existing Origin link.

**Edit selection**, **Recheck preview** and **Cancel without changes** leave the
stored options and transports unchanged. **Apply** is the explicit commit point
and can change the existing read-only connection policy. Applying the same
unchanged options performs the pre-existing deliberate read retry, once; simply
rechecking a preview never does. An unloaded/failed entry is not automatically
started by changing options; inspect its state and use HA's existing reload path
when appropriate. No charging command is sent.

If another operation changes saved data or options while the dialog is open, it
ends without overwriting the newer configuration. Reopen it and review the current
state. This includes changes to account linking or receiver assignments. Private
comparison snapshots exist only inside the flow; they are not diagnostics,
entity attributes or persisted draft files.

## Add a receiver to an existing cloud-only entry

Use the existing entry's **Reconfigure** action. Select an existing ESPHome receiver
and its decoded wallbox sensors. Review the normalized measurements, edit the
mapping, choose another receiver or recheck. The existing cloud configuration
continues until the final confirmation.

Choose **Confirm assignment**, then explicitly confirm that the receiver reads
**the same physical charger**. This is the user's confirmation, not automatic
identity detection from radio or measurements. Closing the review or leaving the
checkbox unchecked applies nothing.

On confirmation the same entry is updated and reloaded with local preferred;
cloud fallback and separate cloud observation are explicitly off. The account
link remains for later deliberate use. Existing primary entity identities and
custom names are retained. The local energy counter starts from its reported
value; cloud energy, missing past energy and HA statistics are not reconstructed
or merged. Review that counter before confirming.

The receiver, registry identities, units and ownership are checked again before
saving. Removed/disabled/replaced sources need correction. A receiver claimed by
another entry is rejected. Changed entry settings require a fresh reconfiguration;
a deleted entry is not recreated. Existing local sensor reconfiguration and the
separate confirmed replacement flow keep their established behavior.

These workflows can be exercised with synthetic HA sources. They do not prove
physical identity, real cloud access, receiver radio operation, meter accuracy
or long-term stability. Those remain separate [development gates](entwicklungsplan.md).
