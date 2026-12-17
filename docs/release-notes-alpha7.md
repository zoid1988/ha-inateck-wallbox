# 0.1.0-alpha.7 — recovery across integration reloads

If the integration was unloaded while the receiver's reply age became invalid
and then valid again, the old adapter could expose cached power/status/energy
immediately after setup. It checked the binary link states, but did not retain
evidence from reply-age changes during that interval.

The adapter now checks the last state-or-attribute update of each configured
link/freshness diagnostic while restoring its in-memory recovery checkpoint.
A temporary wrong unit or restored flag also counts, even when the value itself
does not change. Affected readings remain unavailable until each source reports
again after recovery. Re-reporting the same measurement is sufficient. Identical
diagnostic reports without a state/attribute change do not invent an outage.

This remains a conservative reload policy within one HA process, not a persistent
packet journal or proof of the physical cause of an outage. No missing reading
becomes zero, and no energy history or quality warning is repaired. Existing
source mappings and explicit cloud-fallback choices remain unchanged.

New synthetic HA scenarios also follow cloud disconnect/recovery, old/retained
reply rejection, expired authentication after a working session, cancellation
of a pending account request, bounded retries/manual retry, account/service
errors and repeated reloads. They verify entity identity and cleanup of old
workers, listeners and timers. They do not prove physical ESP, BLE or charging
reliability. The public integration remains read-only.

Protocol runtime and package/HA version metadata now agree. New release-identity
tests reject a mismatched installation instead of silently reporting an older
protocol version.

Installation and rollback follow [the existing guide](ha-alpha.md). This change
does not install receiver firmware, add charging controls or provide the still
unfinished public decoded-ESP setup path. A local build is not a published
release or an update to an already-running HA installation.
