# Profile validation and connection recovery

These helpers are transport-free: they do not sign in, decrypt responses, save
sessions, connect, wait or schedule retries. They are also used by existing
clients: `origin.py` calls `parse_mqtt_profile`, and `origin_http.py` uses
`retry_after_seconds`. Their reviewed HA copies therefore participate in the
implemented account/cloud path. Not every standalone helper is the HA runtime
policy; [architecture](integration-plan.md) identifies the adapters and owners.

## Origin profile data

`parse_mqtt_profile` accepts the observed direct/legacy fields and nested
`data.mqtt_credentials` mapping. `mqttBroker`, `mqttPort`, `mqttUsername` and
`mqttPassword` aliases are supported. Multiple aliases must agree after
normalization; fields are never borrowed from a second credential source to
complete a partial profile.

The result normalizes the broker host/scheme and explicit port. Credentials keep
significant whitespace. It rejects missing fields, conflicting aliases, invalid
schemes/ports, URI user information, paths, query strings, fragments, controls and
malformed hosts. The parser does no DNS lookup and is not a network destination
authorization policy. Destination policy belongs to the calling transport.

The observed AES-256-CBC response envelope requires an explicitly supplied
`resolved_mqtt_credentials` mapping from the caller's authorized decryptor. The
helper contains no response-decryption key or manufacturer table. It cannot
verify an encrypted blob by accepting that mapping: the caller must decrypt and
validate it first. Unknown encryption schemes fail explicitly. HTTP/authentication
status must be checked before interpreting the profile.

`ProfileError.reason` is a fixed `ProfileProblem` value suitable for translation;
its message never contains the response or a failed credential. `MqttProfile`
hides every field in `repr`, but the object **contains credentials** for the
connection client. Do not serialize it into logs, diagnostics or issue reports.
Profile parsing does not update a saved session. Calling adapters must commit
validated replacements atomically and retain a working old session on failure.

## Retry decisions

`failure_from_http` distinguishes the examined endpoints' normal 200 result,
expired/rejected authentication (401), access denial (403), rate limiting (429),
temporary failures and unexpected responses. It does not interpret redirects as
successful sign-in or assume that 403 can be fixed by retrying a password.

`retry_decision` defaults to five retries with exponential delays beginning at
one second and a local backoff cap of 60 seconds. Counts 1–5 permit retries;
count 6 stops. A caller maintains that consecutive-failure count and resets it
only after verified recovery. This is prototype policy, not a claim about
Origin's required limits. It is not the HA worker's actual retry schedule:
`cloud.py` separately implements bounded reconnect delays and lifecycle cleanup.
Do not infer runtime jitter or scheduling from this pure helper.

Authentication requests reauthentication. Access denial, invalid profiles and
unexpected responses stop automatic attempts. Server waiting hints are never
shortened to the local backoff cap. A hint over the one-hour default server-wait
budget stops recovery instead of attempting earlier than requested.

`retry_after_seconds` accepts integer seconds or an HTTP date as specified by
[RFC 9110 section 10.2.3](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after).
The caller supplies an aware reference datetime for date values; there is no
hidden clock read. Bad headers produce no hint. A past date or zero hint still
uses the local backoff, preventing a tight retry loop.

This policy is for connections and read recovery. An unconfirmed current/start/
stop write must never be resubmitted by this helper's caller. The helper
accepts no command payload and performs no action itself.

## Freshness across reconnects

`FreshnessTracker.on_connected()` starts a new connection generation with no
fresh data. `on_disconnected()` clears all observation timestamps. A callback
tagged with an old generation is ignored after reconnect. Work state, current
limit, alarms and measurements are independent; one arriving does not make the
others fresh. Backwards updates and invalid timestamps are rejected.

Use process-local monotonic seconds for validated newly received observations.
Do not persist these timestamps or generations across a process restart. A future
timestamp, clock regression or missing observation is not fresh. The TTL boundary
is inclusive. Retained MQTT payloads or cached HA states need separate freshness
evidence; generation matching alone cannot establish their physical age.

Try `python examples/recovery_demo.py` for an entirely synthetic walkthrough.
