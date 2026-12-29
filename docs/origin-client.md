# Origin account client and pinned app-data bootstrap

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
  passwords. The optional HA observer uses the account's own MQTT credentials.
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

## Explicit response-key bootstrap

The account client still accepts an explicitly supplied `ResponseCipher` and
performs no implicit discovery. A separate `bootstrap` helper can read one
examined public Android app archive as data. It requires the exact pinned archive,
package/version, library digest and response-constant digest before returning
only the response material. It never executes app code, extracts files to disk
or imports manufacturer/device key tables. Public compatibility metadata is
included; the response constant and app binaries are not distributed here.

The HA setup provider offers a consented, one-time download of about 52 MB from
APKPure, with redirects restricted to the examined HTTPS download hosts. This is
a third-party distribution mirror, not a vendor-operated download service. The
URL selects the examined **1.2.7 / Android version code 28**, rather than a
moving `latest` download. The version-specific link was checked against the
[mirror's version page](https://apkpure.net/inateck-origin/com.inateck.synergy/download/1.2.7)
and the manifest of the previously verified archive. Archive, package/build,
library and response-material pins must all match; another build fails closed.
The provider can still refuse or remove this file. A development GET on
2026-12-17 returned HTTP 403; at that date a fresh successful download of this
exact route had not been established. A fresh preparation check on
**29 December 2026** using the unchanged public
provider and empty HA storage then succeeded: HTTP 302 followed by HTTP 200,
51,725,573 bytes, all existing pins accepted and a validated new cache. No
account was used by that preparation-only check. A separate fresh native GUI
then completed the owner's real sign-in, supported-device selection and cloud
entry creation with broker connection. This confirms first setup on that date,
not permanent mirror availability or current charger readings. See the
[first-setup check](first-setup-check.md).
The extracted response material is cached in HA's private storage. Login
credentials are never sent to the download mirror. Cancelling setup cancels the
background task. Already-running file creation/writes finish before cleanup,
including when cancellation races an executor result. Concurrent setup attempts
serialize and reuse a verified cache. Cancelling a waiting attempt does not
cancel the current owner. An overall 180-second preparation deadline requests
cancellation; disk work already in progress must finish before cleanup can
complete. Invalid ports and missing redirect targets produce fixed download
errors; they do not leak raw URL-parser errors or loop over an empty target.

## Connection ownership and next work

Creating or importing the client does not connect. `async_login`,
`async_profile` and `async_devices` each perform one explicitly awaited request
through the supplied transport. The optional aiohttp adapter borrows a session;
the caller closes it. Supply a session without secret-bearing request tracing or
default account credentials. HTTPS certificate verification must remain enabled.

HA alpha.3 now bundles a reviewed source-identical subset of this client and
has an **Options → Origin sign-in** flow for an existing local wallbox. It checks
login, profile and supported-device inventory, then requires explicit confirmation
that the selected Origin device is the same local wallbox. Only a fully validated
candidate replaces the saved session. Password, password digest, email, full
profile, MQTT credentials and device network-key tables are not persisted by this
account-linking stage. The necessary bearer session and selected identity are
stored in HA's private config entry. A hashed physical-device binding is retained
after unlink to prevent silent replacement or duplicate entries. Account/device mismatch, cancellation or
failure leaves the previous session and local entities intact. Explicit unlink
removes this entry's saved session; it does not revoke it at Origin.

This completes GUI **account linking**. Alpha.4 also adds the optional
[MQTT observer](cloud-observer.md), separate from local values. Existing
local readings continue independently. Alpha.5 adds cloud-only setup and
local-preferred/fallback with stable wallbox binding across modes and receiver
attachment. The separate observer uses bounded
sequence/generation correlation and per-field expiry. There are no cloud controls. No runtime account polls or MQTT connection are
opened while the optional observer is disabled. Native HA reauthentication is available for the linked
entry when that path needs it; no guessed refresh endpoint is implemented.

When a cloud session expires, request reauthentication only for the cloud path.
Never disable a functioning local source, replay an old command or reconnect to
the cloud periodically while local-only operation is selected.

## Verification

The synthetic tests exercise encrypted login/profile/inventory workflows,
network-key handoff into the existing frame codec, wrong account/key handling,
malformed responses, credential redaction, cancellation, HTTP failures, response
limits and retry decisions. They make no sockets or real account requests.

An early private verification compared a saved real Origin device list with its
previously decoded result: device identity and all eight network keys matched.
A previously saved session was subsequently rejected; its unverified expiry
claim did not establish the reason for rejection.

Later on 14 December 2026, a fresh native HA sign-in succeeded. New profile and
inventory requests confirmed the selected account/device identity. The optional
MQTT observer then received two correlated, CRC-valid device replies in a
no-vehicle check and was explicitly disabled afterward. Local readings and the
energy baseline remained unchanged. This establishes that account linking and
read-only MQTT telemetry worked in that examined installation; it does not prove
other models, cloud charge control or long-term session validity. See
[cloud observation](cloud-observer.md) for the current boundaries.
