# Examined subset

The short modern frame starts with `A5`, a one-byte body length, control flags
and sequence. The examined encrypted CRC-protected application format carries
CRC16, a two-byte nonce, a key ID, an optional user index and AES-CBC ciphertext.
The CRC covers the plaintext, not all header fields.

The caller supplies 16-byte base keys and IVs. Temporary-key derivation is
implemented without storing any key table. Decode accepts valid PKCS#7 padding
or an exact block whose complete plaintext independently matches the CRC.
Malformed lengths, unsupported flags, absent key material and invalid CRCs fail.

Observed commands include `52` read tags, `53` read-tags reply, `54` read metadata,
`55` metadata reply, `56` notification, `50` set tags and `51` set acknowledgement.
An acknowledgement alone does not establish a physical charging state.

Examined tags include C300 work state, C302 charge measurements, C20A current
limit, C20F charge command, C310 offered current levels and C30A alarm groups.
C20F is not used as a substitute for C300 actual state. The examined product
model is hexadecimal `00500021`; its start byte is 1 and stop/pause byte is 0.
Other product families are rejected by the high-level charge encoder.

C302 supports 14 and 22 bytes. Measurements retain the reported voltage fields
and one identified current field. The words at offsets 14/16 in the long layout
are preserved without assigning them phase-current semantics.

Supported-tag descriptor low bits encode the value type and access mode. The
upper two bits remain uninterpreted. Type names are protocol names: DWORD has
three bytes here and QWORD has four; they are not C/C++ type sizes.

Sequence ranges are BLE 0–31, RF 32–63, MQTT 64–223 and notifications/other
224–255. The local BLE control encoder deliberately uses 4–27, leaving the
other IDs for fixed diagnostic reads in the examined prototype.

## SET acknowledgement versus device state

`parse_set_acknowledgement` reads the result byte of a verified `51` reply and
preserves unknown trailing bytes. It does not interpret a result as charging or
paused. Empty replies and other commands are rejected.

The portable predicates in `charge_feedback.hpp` match the examined firmware's
confirmation conditions. A nonempty SET reply belongs to a pending command only
when its sequence matches and the command has a nonzero send timestamp. An ACK
with result zero alone cannot confirm the requested operation. A nonzero result
prevents confirmation even if the target state is subsequently reported.

Confirmation requires an available connection and C300 state received strictly
after the send timestamp: charging (4) for start, paused (5) for stop. A missing
ACK (represented by -1) is permitted only with that separate device feedback.
The millisecond comparison supports a clock rollover within the short command
window. These predicates do not provide transport, timeout scheduling or retries.
In particular, `charge_wait_complete` also returns true for disconnection or a
an error result; only `charge_confirmed` expresses the state confirmation.
Neither predicate verifies physical power flow. That requires separate C302
measurements and supervised vehicle tests.
