# Roadmap

The current next task, completed work and blockers live only in
[PROJECT_STATE.md](../PROJECT_STATE.md). The [development plan](entwicklungsplan.md)
owns ordered work packages and acceptance criteria. The numbered topics below remain background
and links to existing implementation evidence, not a second work queue.

1. Keep the clean protocol/guard/counter core independently testable.
   Profile parsing, retry decisions, freshness generations and reduced diagnostic
   summaries are independently available; these helpers perform no I/O.
   A conservative counter-jump guard is available. The read-only HA alpha now
   mirrors upstream energy warnings and retains stable source bindings across
   entity-ID renames; it does not calculate or repair energy totals.
2. Observe ESP WLAN, memory, uptime and recovery over a longer interval in the
   private installation; those records do not belong in this repository.
   An [offline health report](receiver-health-report.md) now distinguishes
   advancing confirmed exchanges, frozen flags, observation gaps and resets
   without discarding earlier failures when device counters restart at zero.
3. Complete hardware acceptance for the public receiver and HA control adapter.
   A supervised session on the existing private ESPHome prototype verified
   low-current changes, stop/start and fresh power feedback; short HA/ESP/wallbox
   recovery checks also passed after earlier failed attempts. See the
   [dated hardware test status](hardware-test-status.md). Those observations
   do not accept a different public firmware image or its energy migration.
   A transport-free [transaction coordinator](charge-transactions.md) now models
   explicit intent, writer ownership, ACK plus post-write state/power evidence,
   cancellation and no-replay recovery. It is native-tested only; actual
   receiver/HA adapters are now prepared in [locked alpha.10](control-adapter.md).
   Full fresh preflight evidence and supervised acceptance of those public
   adapters remain open.
   [Normalized preflight observations](preflight-evidence.md) now handle known
   alarms/offers/access formats and reject unknown/stale data. The reader now
   performs bounded, correlated metadata and product-family info reads; the
   [source review](preflight-source-review.md) distinguishes those observations
   from the separate [local owner policy](control-policy.md). Owner opt-in and
   installation ceilings are no longer treated as device measurements. Fresh on-demand acquisition
   and BLE info/metadata acceptance remain open. A
   [device acceptance procedure](hardware-acceptance.md) and reduced diagnostics
   are prepared, not physically accepted.
4. Extend the read-only local HA alpha toward both adapters.
   GUI account linking/re-authentication, a pinned app-data bootstrap and
   optional read-only MQTT diagnostics are implemented. The observer is off by
   default and does not replace local readings. See [cloud observation](cloud-observer.md).
   Cloud-only GUI setup and local-preferred selection with explicit fallback
   are implemented in alpha.5. Local energy counters stay independent of cloud
   raw values; [the setup guide](ha-alpha.md) describes the availability policy.
   Alpha.6 adds optional local receiver/reply freshness evidence and conservative
   recovery of individual measurements; see [availability](local-availability.md).
   Alpha.7 additionally guards changes made while unloaded and verifies complete
   cloud failure/recovery and repeated-reload sequences with synthetic transports;
   see [release notes](release-notes-alpha7.md).
   Alpha.8 pins the Android bootstrap build and handles cancellation races and
   bounded preparation. Its mirror refusal is historical: fresh preparation and
   real GUI account/device setup passed on 29 December 2026; see the
   [first-setup record](first-setup-check.md). Live cloud replies remain a separate
   gate. The [Alpha 8 notes](release-notes-alpha8.md) retain the earlier failure.
   A public [decoded receiver prototype](decoded-receiver.md) now provides the
   read-only local entities with owner-supplied keys. Native synthetic tests,
   schema validation and a classic ESP32 build are available. Alpha.9 adds
   [explicit GUI network-key provisioning](receiver-provisioning.md); hardware
   BLE/provisioning acceptance remains open; the prototype
   is separate from the existing private firmware and its saved energy totals.
5. Review supported-device claims and prepare an end-user
   release only after the remaining behavior is verified.
   A [cold-process upgrade/rollback rehearsal](upgrade-rehearsal.md) now checks
   saved config entries, device/entity identities and local/cloud-only scenarios
   using actual trusted archives, without hardware or a real account.
