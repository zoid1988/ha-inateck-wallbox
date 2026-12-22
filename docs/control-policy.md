# Owner consent and device evidence

Charging controls have independent requirements: software hardware-acceptance
locks, explicit local owner consent, an installation current ceiling, and fresh
observed device conditions. Device telemetry cannot opt the owner in, and owner
consent cannot make stale or unsupported device data valid.

## Native policy

`ControlPolicy` contains `owner_enabled` (default false) and
`installation_limit` (default zero). It is supplied separately from
`ControlSnapshot` to `ChargeTransaction` and `ControlBridge`. Snapshots contain
only product, work state, alarms, write capabilities, offered levels and current
limit. The old synthetic `allowed` measurement and `permission()` writer have
been removed; no vendor operating-permission flag is assumed.

Both owner consent and the independent hardware-acceptance constructor input
are required for every command. Start and current-setting also require an
installation ceiling of 6–32 A. No ceiling is inferred from offered levels.
Stop retains its existing device-state/capability checks and can be requested
without a current ceiling when the owner has enabled control. The observed
product, work, alarms and appropriate capabilities must still be fresh, from
the current connection, and suitable for the action.

Local `set_policy()` changes configuration, never a setting on the charger.
There is no policy-changing packet or native API action. The public ESP
component constructs an empty, disabled policy and retains its false compile-time
release lock. No public activation UI or YAML opt-in is added by this refactor.

## Policy changes during a request

A changed native policy cancels a prepared request before dispatch and releases
only its own writer ticket. After transport handoff it ends monitoring with
`cancelled / policy_changed`: the operation remains marked dispatched and may
already have affected the charger. A late write completion still releases only
its old ticket; it cannot complete a newer operation. No inverse command, retry
or stored request is sent. Re-enabling consent does not resume a cancelled ID.
An identical policy update is a no-op; an actual ceiling change invalidates a
pending intent too. A new request must satisfy the current ceiling and freshness
barrier.

## HA consent

The prepared HA adapter reads the independent config-entry option
`local_control_enabled`. Only the actual boolean `true` is consent; absent,
false, numeric and string values remain disabled. The public setup UI does not
offer activation while the adapter remains release-locked. Storing this option
does not unlock HA or firmware, and cannot override a disabled receiver policy.
The receiver's installation ceiling remains authoritative; HA cannot raise it.

A disabled or release-locked HA client performs no control RPC polling or
submission. Cached interface metadata can still be checked without I/O. With
both gates accepted in synthetic tests, HA captures the immutable options object
for each intent and checks it before/after awaited RPCs. Replacing it invalidates
the request even if consent was revoked and restored before a response arrives.
After a possible submit, loss of confirmation is reported as unconfirmed; HA
does not assume the command was undone. Fresh consent/refresh only inspects the
receiver and never repeats an old submission.

The reduced HA diagnostic includes `owner_enabled` separately from
`release_locked`. Device-evidence mask bit 2 is now **reserved and always zero**;
the other bit numbers are unchanged. A zero bit 2 is not a grant of consent.
Earlier alpha reports used that bit for the removed `allowed` placeholder and
must be interpreted using their original format.

## Tests and remaining boundary

Native tests cover default opt-out, independent hardware locks, fresh telemetry
that cannot grant consent, revocation before/after handoff, ceiling changes,
dispatch recheck, late completions and no replay after re-enabling. HA tests cover
strict consent values, passive disabled clients, receiver refusal, option changes
during inspect/submit, revocation/restoration and default-locked builds.

These are synthetic checks; no device is contacted. A coherent fresh on-demand
preflight sequence, reviewed real installation/rollback settings and
[public hardware acceptance](hardware-acceptance.md) are still required before
operational controls can be released. A future verified device-side restriction
would be a separate observed condition, not a replacement for owner consent.
