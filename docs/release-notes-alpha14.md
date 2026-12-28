# Alpha.14 — safe source switching

Alpha 14 makes source-policy changes reviewable and cloud-to-local attachment
explicit while preserving the existing wallbox entry. It extends the existing
HA configuration and options flows, with German and English guidance.

Source selection now previews local, local-with-optional-observer, local preferred
without/with fallback, and cloud policies before Apply. It discloses the important
difference between local primary readings and closing optional cloud observation.
Editing, rechecking and cancelling make no saved changes or transport refreshes.
Apply commits the proposal; unchanged deliberate Apply retains the existing read
retry. Existing options outside the source policy are preserved. A stopped entry
is not automatically started, and changed saved settings invalidate an old proposal.

Attaching a decoded ESPHome receiver to an existing cloud-only entry now includes
measurement review, editing/rechecking and explicit same-physical-charger
confirmation. Until confirmation the cloud configuration stays saved and running.
Confirmation preserves the entry, account link and existing entity identities,
selects local preferred and turns fallback and separate cloud observation off.
Registry identities, units, ownership and concurrent settings changes are checked
again before committing. Local energy is displayed from the receiver; no cloud
energy is imported or used to repair historical statistics.

All 27 new workflow cases and all 399 HA tests passed locally on HA 2026.12.0
and 2026.12.3. They exercise passive reviews, edit/cancel paths, explicit Apply,
read retry, concurrent changes, unloaded/deleted entries, source-mode roundtrips,
identity/name/energy preservation and attachment confirmation/revalidation.
The existing runtime fallback and recovery cases remain part of the full suite.
These are synthetic tests, not acceptance of cloud access or physical devices.

All 1,234 standalone Python/native C++ tests passed. The 41-file component ZIP
passed a cold Alpha 13 → Alpha 14 → Alpha 13 saved-state rehearsal. The German
UI was exercised in a separate native HA 2026.12.3 source-copy installation:
attach the synthetic receiver to a synthetic cloud-only entry, review normalized
values, confirm the same charger, inspect local-preferred/fallback-off settings,
recheck/cancel a source proposal and explicitly apply a different local mode.
The synthetic cloud entry contained no account credentials and made no Origin
request; this was not a fresh Origin or Marketplace installation test.

That UI exercise identified HA's reload-listener compatibility warning. The
confirmed attachment now updates data and options together, and the registered
update listener owns the adapter-change reload. A final native HA flow and the
fixture suite verify the reload without that warning, preserving the primary
entity and closing cloud observation. Temporary servers and test authentication
were removed after verification. Commit-specific CI results are visible in Actions.

Version metadata is `0.1.0-alpha.14` (`0.1.0a14` for Python). No entry-schema
migration, firmware upload, GitHub release or catalog submission is made by this
source update. Public controls remain locked. See the [complete guide](source-switching.md)
and [ordered plan](entwicklungsplan.md).
