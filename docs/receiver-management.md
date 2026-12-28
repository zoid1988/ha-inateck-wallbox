# Receiver lifecycle in Home Assistant

Alpha 15 adds **Reconfigure → Manage local receiver** to an entry that already
has a local assignment. It keeps the existing wallbox entry and offers three
separate operations. No hardware/account access occurs merely by opening the
menu. Closing or cancelling retains the saved configuration.

## Edit sensor assignments

Select **Edit sensor assignments** to keep the current ESP. Existing validation
and explicit optional-field removal still apply. If the assigned ESP was removed
from HA, editing leads to the existing replacement selector. HA Repairs uses this
edit route directly rather than offering an unrelated detachment operation.

## Replace an existing receiver

Select **Assign another receiver**. The old ESP may still exist and work in HA;
it need not be deleted first. The same receiver is rejected with a hint to use
sensor editing. A receiver assigned to another wallbox entry is also rejected.

Select decoded sensors, review the normalized readings and explicitly confirm
that they describe **the same physical charger**. Until confirmation the old
assignment remains active. Before saving, the receiver, registry identities,
units and ownership are checked again. If another operation changed saved
settings, reopen management instead of overwriting them.

The entry, primary entity IDs, custom names and account link stay associated.
The old ESPHome device and its source sensors are untouched. The new receiver's
energy counter is used as actually reported. No counter is copied, offset,
rebased or joined to historical consumption. Check its value before confirming.
The identity confirmation is yours; measurements do not identify a charger.

## Deliberately detach local assignment

This operation is available only with an existing Origin link. A stored link
is not proof of working cloud access. Without one, the dialog keeps the local
assignment and offers return/cancel.

Explicit confirmation switches the same entry to cloud mode. It removes the
local assignment/bindings and its provisioning marker, with fallback and the
separate cloud observer flag off. Cloud primary operation may start its existing
read-only connection. No charging command is sent.

The ESP and its source sensors are **not deleted or changed**. Keys on the ESP
are **not erased** by detaching. If the device is to be handed to someone else,
remove keys first through the existing provisioning-removal step or its firmware
configuration. The old marker is not reused for a different receiver.

Previously assigned local wallbox roles keep their entity/registry identities,
custom names and enabled/disabled preferences. Local-only readings become
**unavailable**, not zero, restored cached readings or cloud energy. This keeps
HA history associated with the same entities; it does not reconstruct missing
history or change long-term statistics. There is no new background observer for
these inactive entities. Deleting the former upstream ESP later does not remove
these wallbox registrations or create a missing-local-source repair in cloud mode.

To attach a receiver again, use **Reconfigure** on this cloud-only entry and
follow the existing reviewed attachment flow. Reassigned roles reuse their
registrations. Omitted optional fields are handled as explicit omissions, as in
normal local setup. No energy is transferred between receivers or sources.

## Persistence and version limits

Only a fixed allowlist of retained role names is stored as `retained_local_fields`;
no readings, counters or account credentials are added to that marker. HA
**diagnostic schema 9** exposes those role names in the shared connection-check
snapshot. Retained roles do not indicate live local connectivity.

Before updating experimental integration versions, keep an HA backup. Retained
local roles require Alpha 15 or newer. Older alphas do not understand this marker
and can prune inactive registrations. Restore a backup made before detachment
before downgrading to such a version. The basic Alpha 14 → 15 → 14 rehearsal
covers the common pre-detachment configurations only. A separate three-process
Alpha 15 storage rehearsal verifies retained registrations, names and unavailable
cached readings; CI includes it in the existing archive check.

The [development plan](entwicklungsplan.md) still requires real receiver/cloud
and stability acceptance. These workflows install no firmware and do not certify
physical connectivity, energy accuracy or charging behavior.
