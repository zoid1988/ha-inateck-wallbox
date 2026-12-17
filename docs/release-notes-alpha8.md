# 0.1.0-alpha.8 — pinned bootstrap build and cancellation cleanup

The Origin setup download now selects Android build 28 (version 1.2.7), using
the version-specific link published by the mirror. It no longer requests a
moving latest build that would fail the existing fixed archive digest after
an unrelated app update. The app reader also checks the manifest version code.
Existing archive/library/response-material digests remain unchanged. No app is
executed and no app binary or manufacturer key table is bundled.

This does not make the mirror reliably available: the development GET returned
HTTP 403 on 2026-12-17. The source selection is supported by the version page and
the previously verified archive, but a new successful download is not claimed.
Clean-install release readiness still needs an accessible, verified source.
An existing valid private bootstrap cache continues to avoid downloading.

Cancelling setup while an executor thread created its temporary file previously
could lose ownership of the returned path/file descriptor. Cleanup could also
race an in-progress write. The download now retains ownership and finishes that
disk operation before propagating cancellation and removing the file. Repeated
cancellation does not close a stream while its worker is still writing.

The preparation has an overall 180-second cancellation deadline in addition to
per-request timeouts. File work already in progress is awaited before cleanup;
this is not a hard deadline for a blocked filesystem. Concurrent setup attempts
reuse the verified cache; cancelling a lock waiter leaves the owner running.
Malformed redirect ports and missing redirect targets produce fixed errors.

Synthetic tests reproduce the former leak, check cleanup, concurrency and
timeouts, and validate the build pin. They use generated app bytes and no account,
broker, ESP or charger. They do not prove live provider availability. The
integration remains read-only, with no change to charging or energy accounting.
