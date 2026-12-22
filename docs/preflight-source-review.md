# Preflight sources: observations and local policy

This review uses earlier saved, already decoded observations of the examined
VCS-Z4-22S and the public guard code. It makes no device/account request and
does not install firmware or enable charging controls. Raw captures, addresses,
account data and installation-specific source hashes stay private.

## Product family has a concrete source

A saved device-info request/reply uses **10 → 11**. The recorded request and
reply sequences match, the reply is reported checksum-valid, and the reply
arrives after the request. The successful payload is exactly 19 bytes:

| Byte offset in payload | Meaning used by this reader |
| --- | --- |
| 0 | Result; zero is required. |
| 1–4 | Big-endian product family; the examined value is `00500021`. |
| 5–8 | Chip model; not used for control permission. |
| 9–17 | Three version fields; not used for control permission. |
| 18 | Uninterpreted flag, called `network_flag` in the earlier parser; not used for control permission. |

The saved observation came from the existing prototype's log capture. It is
evidence for this layout and product value, not acceptance of the new public
reader or all firmware versions. The current reader accepts only this complete
layout from a matching outstanding info request in the same BLE connection.
Other product values remain explicit unsupported observations. A configured
model name or cloud inventory is not substituted for the response.

Private replay wraps the saved plaintext in newly generated synthetic envelopes
for the actual portable C++ receiver. It verifies the current parser, not the
original radio exchange or its encryption. Public regression cases use only
synthetic data; no real frame or developer key is distributed.

## Owner policy is independent of observed device conditions

The former `ControlSnapshot.allowed` was introduced by our conservative transaction model.
The reviewed records do **not** identify a vendor tag or mode with that meaning.
It would be inaccurate to describe this as a proven device field that happens
to be missing from today's packets, or to promise that another guessed read
will necessarily find it.

Several different concepts must stay distinct:

- **Owner intent:** permission for HA to control the charger, plus the chosen
  installation current ceiling.
- **Device capability:** the metadata declaration that a setting is writable.
- **Current device conditions:** actual work state, alarms, offered levels and
  fresh current/power feedback.
- **A device-side operating restriction:** a separate authorization/mode input,
  if a real, documented source is established.

The device-info network flag, a writable C20F descriptor, online/cloud status,
account ownership and a successful command do not grant owner consent.
The placeholder has now been removed from observations and replaced with a
separate, default-disabled local `ControlPolicy`. It requires explicit owner
enablement and an installation ceiling for start/current settings, independently
of hardware acceptance and fresh state/alarm/capability checks. No documented
vendor restriction is assumed to exist, and none is manufactured from another
field. See [policy checks and revocation](control-policy.md).

## Metadata has a saved compatibility case

A separate saved **Origin MQTT** 55 reply contains valid capability descriptors
followed by repeated 00/00 entries. The earlier strict duplicate-tag check
rejected that entire list. The parser now ignores only a terminal, even-length,
entirely zero sequence. It derives no rights from that suffix. Omitted rights
are still revoked; known duplicate tags, odd zero suffixes and nonzero data
after a zero tag still reject the candidate.

Native replay of that saved payload now reads the charge/current descriptors,
while no owner consent is created and telemetry remains unavailable.
This is a payload compatibility check. The original observation was on MQTT;
the public BLE request/reply still needs its own device acceptance.

## Resulting implementation boundary

Periodic reads retain one telemetry request per twenty-second cycle and at
most one extra request after its correlated reply. Extras alternate metadata
and device info, sharing the existing writer/connection. This keeps the traffic
bound unchanged; each extra source is normally sampled every forty seconds.
No missing/failed extra read is rapidly retried and no capability is invented.

Those diagnostic samples do not form the complete, fresh five-second preflight
needed before a future command. On-demand fresh acquisition, reviewed installation
policy, public BLE acceptance and supervised vehicle tests remain separate
open work. Both release locks stay false. See [preflight evidence](preflight-evidence.md)
and the [hardware acceptance procedure](hardware-acceptance.md).
