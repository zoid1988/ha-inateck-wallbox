# Rehearse installation, upgrade and rollback without hardware

`tools/check_ha_upgrade.py` runs three independent Python/HA-fixture processes:
baseline installation, candidate installation with its saved state, and the
baseline again using the candidate's saved state. Each imports only its extracted
component ZIP. It does not modify running HA, execute firmware, contact an
account or require a receiver/charger.

Use the existing [HA test environment](testing.md#ha-component-tests). Supply
trusted project archives: their Python code is deliberately loaded. This is a
compatibility check, not a sandbox for unknown code.

```sh
python tools/check_ha_upgrade.py \
  --baseline previous-release.zip \
  --candidate dist/inateck-wallbox-ha-0.1.0-alpha.15.zip \
  --report rehearsal.json
```

Archives must use this project's `custom_components/inateck_wallbox/` layout.
Both are structurally checked before any stage starts. Outside paths, aliases,
symlinks, duplicate files, unexpected file types and oversized archives are
rejected. Installs and intermediate saved states are temporary. The optional
report contains versions, hashes and fixed check results, not raw snapshots.

## Saved state and scenarios

Synthetic HA storage uses the real Store encoding. The next process loads config
entries with HA's native deserializer and loads native device/entity registries
from those envelopes. No registry objects survive in memory between processes.

Three configurations run in each stage:

- **Local preferred, linked account, fallback off:** preserve entry data, options,
  source bindings, registry/entity/device identities, custom names, a renamed
  derived entity and a disabled optional entity. Confirm power/session/total
  values, measurement units/classes and the energy-quality warning. Restored
  readings initially stay unavailable; fresh reports and the normal 10-second
  recovery debounce are required. No account or broker client may start.
- **Cloud-only without a bootstrap cache:** preserve the linked synthetic session,
  mode, identities and custom name without an ESP source. Setup waits for
  bootstrap material, missing power stays unavailable, and no local energy
  total or accumulating statistics class is invented. No real login, download
  or broker request occurs.
- **Local preferred with a compatible native control interface:** repeat local
  preservation while the receiver advertises the exact control action. Alpha 9
  has no adapter; Alpha 10 creates disabled controls and keeps both direct calls
  and a deliberately enabled start entity locked, without any control RPC.
  Same-version cold restarts preserve that saved user enable without activating
  commands. Rolling back may remove new controls while preserving primary
  measurements, bindings and energy values.

Baseline identities must remain through candidate and rollback. A new diagnostic
may disappear when the old component is restored; existing primary entities
must keep their identities.

## CI cold-process check

With no archive arguments the tool reads the current manifest and uses its
already-built ZIP for all three processes:

```sh
python tools/build_ha_alpha.py
python tools/check_ha_upgrade.py
```

The report then says `version_change: false`. This verifies saved-state restart
behavior, not compatibility with an older release. HA CI runs this mode after
integration tests. Release review should also supply the actual previous ZIP.
Separate runs against HA 2026.12.0, 2026.12.2 and 2026.12.3 keep the core version fixed
within each baseline/candidate/rollback sequence.

Successful HA jobs keep the exact component ZIP and their synthetic JSON report
as downloadable [CI review artifacts](ci.md#downloadable-ha-review-packages).
Match the report's candidate SHA-256 to the inner ZIP, not the outer GitHub
artifact container. The download does not add a previous-version comparison.

## Limits

This exercises actual component archives and HA storage readers in isolated
fixtures. It is not a full HA OS boot, backup restore, HACS update or browser GUI
test. The cloud-only case deliberately lacks bootstrap material; live Origin
telemetry and session validity are separate checks. Source readings are synthetic,
so preserved energy numbers do not validate metering accuracy or NVS writes.
Recorder/statistics database contents are not loaded or migrated by this test.
Keep the documented full HA backup and component rollback procedure for real
updates. Success does not resolve an ESP or BLE hardware fault.

## Beta 1 qualification

Beta 1 retains the Alpha-17 component storage formats. Release preparation uses
the actual Alpha-17 archive as baseline and the built Beta-1 archive as candidate,
with both `--retained-local` and `--journal`, to rehearse Alpha-17 → Beta-1 →
Alpha-17 in fresh processes. This supplements the regular same-version CI
rehearsal; it does not claim a real HA backup restore or physical device test.
The [beta guide](beta-testing.md) describes the user-facing rollback procedure.

## Retained local roles from Alpha 15

`python tools/check_ha_upgrade.py --retained-local --report retained.json` uses
the current built archive for all three processes and adds retained-local storage
to the existing scenarios. It verifies registry IDs/custom names and refuses
cached restored readings without a local source. Both selected archives must
support retained roles if this flag is used with explicit versions. CI includes
this check in its regular archive rehearsal.

The separate Alpha 14→15→14 check without this flag covers common older-format
entries, not detachment followed by downgrade. Before downgrading a detached
entry to an alpha older than 15, restore a pre-detachment HA backup: older code
can prune inactive registrations it does not recognize.


## Journal storage from Alpha 16

`python tools/check_ha_upgrade.py --retained-local --journal --report journal.json`
adds saved journal history to the existing current-package rehearsal. CI runs
this mode. It checks exact energy/cost, a restart-interrupted session remaining
unknown, registry/custom-name identity and no account/broker access. The actual
per-entry HA Store is carried through all three fresh processes.

Both archives must support journal storage when `--journal` is supplied. The
separate Alpha 15→16→15 check without that flag covers common older-format
configurations, including retained local roles; it does not claim older code
understands journal history or preserves journal-specific entity registrations.
