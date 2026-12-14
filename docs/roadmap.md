# Roadmap

1. Keep the clean protocol/guard/counter core independently testable.
   Profile parsing, retry decisions, freshness generations and reduced diagnostic
   summaries are independently available; these helpers perform no I/O.
   A conservative counter-jump guard is available. The read-only HA alpha now
   mirrors upstream energy warnings and retains stable source bindings across
   entity-ID renames; it does not calculate or repair energy totals.
2. Observe ESP WLAN, memory, uptime and recovery over a longer interval in the
   private installation; those records do not belong in this repository.
3. Perform the supervised vehicle tests for live HA start/stop and consumption.
4. Extend the read-only ESPHome HA alpha with the Origin MQTT observation adapter.
   GUI account linking/re-authentication, a pinned app-data bootstrap and
   redacted diagnostics are implemented; cloud telemetry and cloud-only setup
   remain pending. The intended flow and
   dual-adapter behavior is in [the integration plan](integration-plan.md);
   the independent [Origin account HTTP client](origin-client.md) now supports
   encrypted profile/device reads with supplied response material. The account setup is wired into HA Options; MQTT observation, general cloud-only
   setup and the hybrid switching policy remain pending.
5. Review supported-device claims and prepare an end-user
   release only after the remaining behavior is verified.
