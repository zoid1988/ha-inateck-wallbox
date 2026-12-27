# Alpha.11 — native Home Assistant source repairs

When a saved ESPHome device or entity assignment is missing, disabled or replaced,
Home Assistant now offers an entry-bound **Repairs** warning. Opening it explains
the problem; explicit confirmation opens the existing reconfiguration flow.
Cancelling keeps the original assignment and warning. Re-enabling the source or
saving a valid mapping clears it. An already-open reconfiguration is reused.
Existing entry/entity identities, names and energy history remain attached to
the same integration entry. See the [repair guide](local-setup.md#hinweis-unter-reparaturen).

Ordinary WLAN/BLE loss, unavailable readings and invalid measurement units alone
do not create a structural repair. Cloud-only mode does not require the old
local mapping; local preferred still reports a broken local assignment even
when fallback is enabled. Ignored issues stay ignored across checks and reloads.
Entry removal also removes its repair. No firmware or config-entry schema
migration is introduced.

The HA test matrix now includes **2026.12.3**, retaining **2026.12.0** as the
minimum and **2026.12.2** as an intermediate regression target. Tests exercise
the actual issue registry, Repairs manager and configuration flows with synthetic
devices. Archive upgrade/rollback rehearsals use isolated HA storage and processes.
These checks do not establish full HA OS/HACS installation, browser rendering,
physical charging, Origin availability or radio stability.

Public charging controls remain disabled and hardware-locked. Building this
version does not deploy it to an existing installation, flash an ESP or publish
a GitHub release. The receiver and live charger acceptance remain separate work.
