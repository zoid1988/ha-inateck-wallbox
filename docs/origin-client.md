# Origin account client: implemented transport, explicit bootstrap gap

The protocol package now contains an independent asynchronous account client:
`inateck_wallbox.origin` and the optional `inateck_wallbox.origin_http` transport.
It does not import the private development scripts, open local files or depend
on a particular installation. Install the optional HTTP dependency with
`pip install 'inateck-wallbox-protocol[cloud]'` once the package is distributed;
this repository's wheel can be installed with the same extra for development.
The package has not been published to PyPI.

## Implemented

- Account login using the observed Origin 1.2.7 wire format: normalized email and
  MD5 of the trimmed UTF-8 password, sent over HTTPS. This vendor-required digest
  is not a suitable password storage format; neither password nor digest is
  stored by this client. The temporary payload is cleared even on cancellation.
- Read and validate `auth/profile`, including the authenticated account identity
  and the separately encrypted account MQTT configuration.
- Read `device/list` and decode its encrypted communication-key fields. Return
  device identity, name, model information and only device-specific network keys
  (IDs 16–23). Ignore original/device manufacturer key tables and device MQTT
  passwords. Use the account's own MQTT credentials for a future app connection.
- Report MQTT-unsupported products separately. A device in this inventory is
  not a claim that its product or controls are supported. Origin's empty model
  label is preserved as unknown, while its optional numeric code is retained.
- Caller-owned sessions, a fixed three-endpoint allowlist, no redirects, 20-second
  request timeouts, a 1 MiB streamed response limit and strict JSON validation.
- Reject duplicate keys/identities, invalid topics, ambiguous credentials,
  non-finite numbers, excessive nesting, unsupported encryption and malformed
  key material. Object representations and fixed error reasons omit secrets.
- Distinguish expired login, denied access, rate limiting, service/network
  failure and decoding failure. Expose a parsed `Retry-After` hint to the existing
  bounded recovery policy. The client does not retry or silently reauthenticate.
- Preserve the caller's existing immutable session on a failed replacement.
  The caller must commit a replacement only after profile/device validation.

## Response-key bootstrap remains unresolved

`ResponseCipher` requires explicitly supplied response-decryption material. It
has no built-in manufacturer constant, cache path, environment discovery or
fallback to another account/device's credentials. An encrypted response without
this material fails with `response_key_required`.

The examined app contains a fallback response constant. The private development
installation already has it, but it is **not included** in the Python package or
HA ZIP. A normal user's setup must not require finding/pasting this value or
editing a private credential file. A supported, reviewed distribution or
acquisition mechanism still needs to be established before exposing cloud login
as a usable HA setup option. This client makes the decryption boundary explicit;
it does not solve key bootstrap by pretending encrypted fields are absent.

## Connection ownership and next work

Creating or importing the client does not connect. `async_login`,
`async_profile` and `async_devices` each perform one explicitly awaited request
through the supplied transport. The optional aiohttp adapter borrows a session;
the caller closes it. Supply a session without secret-bearing request tracing or
default account credentials. HTTPS certificate verification must remain enabled.

The current HA component remains the local ESPHome-only observation alpha. The
new library is **not bundled into its runtime ZIP or wired into its config flow**.
No cloud menu is offered until its whole path works. Missing pieces are response
key bootstrap, GUI login/reauthentication/device selection, MQTT subscriptions,
validated charger-data freshness, shared device identity/migration and local-first
source selection with explicitly enabled fallback. No MQTT connection, charging
command, persistent session store or automatic refresh is implemented here.

When a cloud session expires, request reauthentication only for the cloud path.
Never disable a functioning local source, replay an old command or reconnect to
the cloud periodically while local-only operation is selected.

## Verification

The synthetic tests exercise encrypted login/profile/inventory workflows,
network-key handoff into the existing frame codec, wrong account/key handling,
malformed responses, credential redaction, cancellation, HTTP failures, response
limits and retry decisions. They make no sockets or real account requests.

The separate private verification compared the saved real Origin device-list
response with the previously decoded result: device identity and all eight
network keys matched, including three temporary-key nonces each. One live
`auth/profile` GET on 14 December 2026 returned `auth_required`; the stored
session was rejected. Its unverified expiry claim is still in the future, so
the reason for rejection is not established. This is not a successful fresh
login or live inventory test.
No password, MQTT connection, replacement credential file or charger command was
used by that verification. A fresh authorized sign-in is still required for the
next complete live account test.
