# Preflight evidence in the locked receiver

`PreflightEvidence` stores separate values, timestamps and connection generations
for product, actual work state, operating permission, alarms, charge/current
access, offered levels and current limit. A new connection or invalid packet
cannot reuse an earlier connection's control permission. Telemetry and energy
have their existing independent lifetimes; control evidence expires after five
seconds and is checked again immediately before dispatch.

| Observation | Implemented source | Remaining boundary |
| --- | --- | --- |
| Actual work state | Explicit C300 value, never inferred from C302 or C20F | Live device acceptance |
| Current limit | Exact C20A hundredths, restricted to the examined levels | A fractional/unknown setting cannot be rounded into permission |
| Offered levels | Complete C310 count/WORD list | Unknown, duplicate or fractional levels reject the candidate packet |
| Alarms | Complete C30A count/group/bitmap list | Every nonzero bit blocks start/increase; no exempt alarm bit |
| Charge/current access | Fixed 54 read and complete successful, correlated 55 descriptor reply | Live BLE exchange acceptance remains open |
| Product family | Fixed 10 read and successful, correlated 11 device-info reply | Examined 19-byte layout only; fresh BLE acceptance remains open |
| Operating permission | Separate conservative local policy input | No vendor permission/mode field has been verified; the intended source still needs definition |

Operating permission remains **missing in production**. It is an input to our
local guard model, not an already identified vendor field. A configured MAC,
model name, account inventory, credential presence, successful read or writable
descriptor does not supply it. The permission interface is exercised only by
synthetic fixtures; there is no YAML, HA service or network action for supplying
a manufactured approval. See the [source review](preflight-source-review.md)
for the distinction between observations and local policy requirements.

Device info must be the successful, complete 19-byte layout observed in an
earlier saved response: result, four-byte product family, four-byte chip model,
three three-byte version fields and a final flag called `network_flag` in the
earlier parser. Only the product family
enters the control snapshot. Another reported family remains unsupported; it is
never replaced with the examined value. The network flag and versions do not
grant operating permission. This observation does not establish a unique or
cryptographic device identity.

The descriptor parser follows the existing `metadata.py` format. A C20F
descriptor must have lower six bits `20`, C20A must have `21`: the examined types
and read/write access. High bits are not assigned new meaning. A replacement
complete list revokes omitted access. Nonzero result, truncation or duplicate
non-tail tags invalidates both access observations. A terminal, even-length
sequence consisting solely of 00/00 records is accepted as opaque tail data and
grants no capability. Odd-length zero tails, nonzero data following a zero tag,
and duplicates of actual tags are rejected. This matches the saved metadata
shape without assigning an authorization meaning to its zero entries.
Old connection-generation input is ignored. A descriptor is a capability
declaration, not user authentication.

READ_TAGS polls include C310 and C30A alongside C300/C302/C20A/2A. A portable
`ReadCycle` keeps at least twenty seconds between telemetry requests after a
three-second connection warmup. A matching telemetry reply schedules **at most
one additional read** in that cycle, alternating metadata and device info, using
the same writer and BLE connection. Notifications, control ACKs and unmatched
replies cannot schedule it.
If the writer is occupied for more than five seconds after the telemetry reply,
the extra-read opportunity expires; the next telemetry cycle takes priority.
There is no rapid retry if a read is lost or refused.

The established metadata request is the fixed 54 command without parameters;
device info uses fixed 10 with no parameters. Their 55/11 replies must match the
pending request kind, sequence and current connection, and arrive within
2.5 seconds. Normal telemetry polls use sequences 0–3; extra reads share 28–31.
Reconnect and failed transport handoff abandon pending reads. A
duplicate, late, unsolicited or wrong-kind reply cannot refresh access evidence.
These are application correlation checks, not a new authentication mechanism.

Metadata and info replies do not refresh telemetry, measurement timestamps,
reply-age, energy or control-effect evidence. Their separate reduced counters are
`metadata` and `info`; the general accepted-frame count includes both kinds.

Partial telemetry replies fill only fields actually present. Complete packet
validation precedes application; malformed policy data cannot partly update
work state. Invalid packets revoke cached control evidence while leaving
previous telemetry samples to expire normally. No cryptographic primitive,
key discovery or account/bootstrap mechanism changes.

Five-second validity is deliberately stricter than the normal twenty-second
poll interval. A future operational adapter must acquire fresh correlated
preflight data, including a defined operating-permission source,
before handing over a command. This change does not add that complete exchange
or unlock either release flag. Alternating periodic extra reads do not supply
all preflight fields within the five-second window; an on-demand acquisition
sequence is still needed. It must not be made usable by relaxing freshness
or assuming the missing values.

## Native checks

`tests/test_preflight_evidence.py` runs actual C++ evidence and transaction code
with synthetic observations. It covers permission denial, wrong/read-only
descriptors, replacement/revocation, malformed lists, alarm bits, offered
subsets, fractional limits, stale/future data, clock rollover, reconnection and
the dispatch recheck. Receiver tests separately feed complete synthetic frames
through the actual decoder and verify that only observed fields enter the
snapshot. The actual metadata encoder/decoder is exercised with synthetic
supplied material for wrong kind/sequence, timeouts, duplicates, malformed and
replacement lists, expiry and reconnection. `tests/test_read_cycle.py` checks
the actual bounded scheduler, including lost replies, expired opportunities and
clock rollover. Neither those tests nor a compiled image prove a real BLE
metadata/info exchange or operating permission. Info tests also check unsupported
models, every truncated layout, network flags that cannot grant permission,
and the absence of telemetry/energy freshness updates.

The [hardware acceptance procedure](hardware-acceptance.md) lists the separate
read-only and vehicle phases and the diagnostic masks used to record them.
