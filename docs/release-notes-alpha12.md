# Alpha.12 — guided local onboarding

This source candidate completes a coherent local configuration workflow for an
**existing ESPHome receiver with decoded wallbox sensors**. It does not install
receiver firmware or complete the still-unverified first-time Origin path.

The local choice remains available without an ESPHome device. A preparation
screen explains decoded status/power requirements and rechecks HA's registry
when the user continues. Once sensors are selected, the review shows normalized
power, current/limit, reported voltage, temperature, session/total energy and
reply age where available. Missing values use a dash, while actual zero remains
zero. Required-source unavailability and a reported energy problem have distinct
descriptions, in German and English.

The review offers explicit creation, editing sensor assignments, choosing another
receiver and checking readings again. It creates no entry or subscriptions until
the user saves; changing receiver discards the old sensor draft while keeping
the selected name. Before storage, registry identities, units and receiver
ownership are revalidated. Removed/reused/disabled sources return to correction;
a receiver claimed by another entry is rejected. Normal reconfiguration keeps
its established behavior. Receiver replacement retains its separate same-charger
confirmation and now shows the same measurement preview.

The preview uses the existing local availability and conversion rules; it reads
HA states, not BLE or an account. It is not independent proof of freshness,
metering accuracy or physical receiver behavior. Explicit offline setup remains
possible. Existing entry data needs no schema migration, and existing entities,
history associations and source mode options keep their established identities.

Automated acceptance covers the whole new flow, cancellation, rechecking,
editing, cleared optional fields, switching receiver, unit normalization,
zero/unavailable values, energy warnings, races before save and replacement
confirmation. These use actual HA flow managers with synthetic sources and no
network. Live Origin onboarding and public ESP/BLE/provisioning/stability
acceptance remain separate gates. Public charging controls stay locked.

The German UI was also exercised in a separate native HA 2026.12.3 process
using a local source copy and synthetic registry entries/states: select receiver,
accept suggested assignments, review the energy warning, edit and return,
recheck, explicitly create, and inspect the resulting device. The rendered
preview converted 1.5 kW to 1500 W, 1000 mA to 1 A, 73.4 °F to 23 °C and
30 Wh to 0.03 kWh; unassigned reply age remained a dash. The created entry
showed local measurements and the energy problem. This was not a new Marketplace
installation or a physical device test. The temporary server was stopped.

Local acceptance on 28 December 2026: all 332 HA tests passed on both
2026.12.0 and 2026.12.3, plus 1,234 standalone Python/native C++ tests. Ruff,
formatting, public-tree and diff checks passed. The 38-file Alpha 12 component
archive passed a cold Alpha 11 → Alpha 12 → Alpha 11 rehearsal on HA 2026.12.3
for local, synthetic cloud-only and release-locked control entries. Registry
identity, names/options, source bindings, energy values and measurement metadata
were preserved. These saved-state checks do not certify real devices or accounts.
Commit-specific CI results are available under the repository's Actions tab.

Version metadata and review archives identify `0.1.0-alpha.12` (`0.1.0a12` for
the Python package). Updating source metadata does not create a GitHub release
or a catalog submission. See the [ordered development plan](entwicklungsplan.md)
and [local walkthrough](local-setup.md).
