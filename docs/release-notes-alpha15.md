# Alpha.15 — complete receiver lifecycle

This package completes receiver management within the existing HA integration:
edit sensor assignments, replace a still-registered receiver, deliberately detach
local assignment for cloud operation, and attach local sources again. It adds a
clear management menu and keeps HA Repairs directed at the relevant edit route.

Replacement retains the existing preview and same-physical-charger confirmation,
revalidates source identity/units/ownership and preserves entry/entity identities.
The old ESPHome source is not deleted. All management operations reject stale
saved revisions rather than overwriting another operation's changes.

Detachment requires an existing Origin link and explicit confirmation. Local
assignment/bindings and provisioning marker are removed, while fixed local roles
are retained as unavailable entities with their registry identities, custom names
and disabled preferences. Old ESPHome devices/sensors and keys are unchanged.
Cloud readings do not fill local energy and no counter/history is rebased. Later
attachment reuses the registrations for roles actually selected again.

The registered runtime reload callback now owns source-topology changes,
including replacements, detachments, same-assignment reconfiguration and registry
renames. Retired callbacks cannot reload a new runtime. Policy/account-only
updates retain their existing refresh behavior. Normal optional-field removal
continues to remove the explicitly unassigned derived entity.

Diagnostic schema 9 adds the bounded retained-role list. The existing cold-package
checker gains `--retained-local`; CI uses it to verify stored registrations and
names across fresh processes and reject restored cached local values. Common
pre-detachment entries are also checked separately across Alpha 14 → 15 → 14.
Retained-role behavior itself requires Alpha 15; use a pre-detachment HA backup
before downgrading to an older alpha that does not understand retained roles.

Tests use real HA flows/registries and synthetic transports, not hardware. The
package does not fix first-time Origin access, provision firmware, erase physical
keys, certify energy continuity or unlock charging controls. Source metadata
`0.1.0-alpha.15` / Python `0.1.0a15` creates no GitHub release or catalog submission.
See [receiver lifecycle](receiver-management.md) and the [ordered plan](entwicklungsplan.md).


## Verification

- 427 HA tests pass on each of HA 2026.12.0 and 2026.12.3, including 28 new
  receiver-management cases. The existing CI matrix also checks 2026.12.2.
- 1,234 standalone Python/native C++ tests pass.
- The German native HA interface on an isolated 2026.12.3 instance completes
  replacement while the old receiver still exists, confirmed detachment and
  confirmed reattachment. The same wallbox device, 23 entities and custom energy
  name remain. Detached energy is unavailable; reattachment displays the new
  source's reported 9.876 kWh without rebasing the old counter.
- The built 42-file component archive passes the three-process retained-local
  storage rehearsal. The separate Alpha 14 → 15 → 14 rehearsal passes for common
  pre-detachment configurations. Neither rehearsal migrates recorder statistics.
- Ruff, formatting, public-tree and whitespace checks pass for this change.

All observations above use synthetic sources. No production HA installation,
account, charger or ESP is changed by this package review. GitHub Actions remains
the commit-specific record for remote checks.
