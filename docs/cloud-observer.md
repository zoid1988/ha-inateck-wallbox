# Optional Origin MQTT live diagnostics

Alpha.4 adds an explicitly enabled read-only MQTT observer alongside ESPHome.
Open Options → Cloud live readings to enable/disable it. It is off by default,
including after linking an account. Disabling/unloading closes the client and
cancels its workers/timers. Local values and entity identities stay independent.

## Reads and identity

Activation reads the Origin profile and inventory with the saved session. The
account, selected device ID, auth ID, examined model and saved MAC (if present)
must match. MQTT credentials and device network keys remain in memory. A random
client ID, clean session and two exact owned-device/account subscriptions avoid
replacing the app/device client or subscribing to other devices. The observer
uses its own connection, not the existing HA MQTT broker. TLS verification stays
enabled for `mqtts`; a provider `mqtt` profile is not described as encrypted.

The only publications are the observed CE00/CE01 heartbeat/status queries and
fixed encrypted `0x52` reads of C300/C302/C20A/2A. Polls wait 30 seconds between
reads; replies have a 12-second acceptance window. There is no generic publisher,
SET, current adjustment or charge start/stop path. Transient failures have three
bounded retries, then require manual retry through Options. Authentication
rejection requests reauthentication without failing the local entry.

## Current data and energy

Broker acknowledgement is not fresh device data. Only a CRC-valid, non-retained
`0x53` reply matching the active pending MQTT sequence and connection generation
updates readings. Wrong topics, retained data, notifications, duplicates, expired
windows, contradictory states and malformed layouts do not refresh data. Accepted
fields expire after 90 seconds; missing values are unavailable, never zero-filled.
The interval is a display-validity policy, not a proven device heartbeat bound.
Sequence correlation is not a cryptographic freshness/authentication mechanism.

Separate diagnostic entities show cloud status, power, reported voltage/current,
current limit, temperature and raw session energy. The energy raw value has no
accumulating statistics class: it is not a lifetime total or a complete charge.
The known ambiguous vendor counter semantics still apply. No cloud value changes
existing energy baselines, statistics, automations or dashboard configuration.
Diagnostics expose fixed status/counters, not hostnames, topics, identifiers,
credentials, frames, raw exceptions or measurement values.

## Boundaries

This version implements the optional observer, not automatic source fallback or
cloud-only setup. Local-first arbitration, cross-transport energy baselines and
cloud controls remain separate work. MQTT observation can be checked without a
car; physical charging effects and meter accuracy still need vehicle tests.

## Observed hardware check

A no-vehicle check on 2026-12-14 confirmed two correlated, CRC-valid device
replies over one MQTT connection. Reported unplugged status, zero power and the
current limit agreed with the local source; voltage updated on the second poll.
The observer was disabled afterward: its broker/freshness indicators went off
and its measurements became unavailable. The local energy baseline and ESP
write-attempt counter were unchanged. This check does not verify active charging,
cloud commands, long-term reliability or metering accuracy.
