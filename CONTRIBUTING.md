# Contributing

Reproducible bug reports, documentation fixes and observations from other
setups are welcome. Use the issue forms and, when useful, the optional
[community diagnostic blueprints](docs/community-diagnostics.md).

Keep the observed path clear: local receiver, cloud-only or local preferred with
or without fallback. A broker connection, a fresh reply and physical charging
behavior are different observations. Record intentional moves, power changes
and USB opening separately from unexplained failures. No new charging experiment
is needed to report a problem.

Do not commit real credentials, key material, account responses, packet captures,
raw device frames, private HA exports or firmware images. Keep original evidence
privately; review reduced reports before posting. For security concerns, follow
[SECURITY.md](SECURITY.md).

For a change, explain the trigger, resulting behavior and how it was verified.
Include relevant regression tests for a real failure; keep fixtures synthetic
and independent of hardware, accounts and private files. AI-assisted contributions
are welcome; the resulting behavior and evidence still need review.

The [testing guide](docs/testing.md) describes the standalone, HA and ESPHome
checks. Blueprint changes belong in `blueprints/script/`, with execution tests
in `tests_ha/test_community_blueprints.py`. Those tests are automatically included
in the existing HA workflow. Blueprint helpers ship separately from the HA
integration ZIP and must remain free of device/control actions.

Preserve the public hardware release locks and the distinction between synthetic
verification, private prototype observations and public receiver acceptance.
Documentation or a successful simulated test must not silently unlock controls
or turn an untested device variant into a supported model.

## Development

Agents follow [AGENTS.md](AGENTS.md). Read and maintain
[PROJECT_STATE.md](PROJECT_STATE.md) during meaningful milestones; it is the sole
current-status record. Architecture and rationale live in
[the design guide](docs/integration-plan.md).

Keep ordinary pytest tests transport-free and self-contained. Use generated synthetic keys and
payloads, never a developer's real account or local configuration. Network or
hardware access must not occur during imports or tests.

The separately invoked [native HA laboratory](docs/end-to-end-lab.md) is the
explicit exception for loopback HTTPS/MQTT. It runs only in temporary native HA
processes, uses synthetic credentials, generated certificates and inert archive
data, refuses non-loopback connections/listeners and accepts read-only charger
commands only. Do not enable external endpoints or weaken production TLS to make
the lab pass. It never uses physical devices or an existing HA configuration.

The complementary [browser journeys](docs/browser-lab.md) may launch a dedicated
temporary Chromium against the same loopback fixtures. Keep HTTP/WebSocket
routing restricted, credentials synthetic and profiles disposable. Publish only
the fixed reduced report and synthetic PNGs, not browser traces or session data.

For code changes, run `python -m ruff check .`, the public-tree check, Python
tests and native C++ tests before committing, plus the relevant HA/release
checks. For documentation-only changes, follow the bounded checks in
[the testing guide](docs/testing.md#choose-checks-by-change-scope); do not
compile unchanged firmware or claim inherited CI as a fresh run. Native tests
must remain portable across Linux and macOS. Document unknown protocol fields
instead of guessing their electrical meaning.

Standalone library code, tools and protocol tests support Python 3.11+.
`requirements-test.lock` pins Ruff 0.17.8, `pyproject.toml` enforces that exact
version, and CI runs the same `python -m ruff check .` command. Ruff's project
settings keep syntax compatible with 3.11; only the HA component and its
HA/release fixtures target Python 3.14. Use the project settings when linting or
formatting so a newer interpreter does not introduce unsupported syntax into the
standalone tools. The repository-wide lint gate intentionally selects only the
Pycodestyle error families `E4`, `E7`, `E9` and Pyflakes `F`; broader Ruff
defaults are not part of this baseline.

Device operations and changes to the existing Home Assistant integration need
review appropriate to their scope. Do not add a generic arbitrary-register writer
or an automatic charge attempt to a startup, reconnection, test or CI path.

## Commit identity and privacy

For a beta/RC package, follow the [manual prerelease procedure](docs/prereleases.md).
The preparation mode builds a reviewed ZIP/checksum/source-identity bundle; only
an explicitly selected publishing job creates a prerelease after exact-commit CI
qualification. Existing tags/assets are never replaced. Software beta status does
not complete device acceptance or enable charging controls.

Use the GitHub-provided no-reply address for both author and committer when you
want to keep your personal address private. Configure the repository's Git name
and email before committing, and inspect both identities with
`git show -s --format=fuller HEAD` before pushing.

A GitHub API commit can default to the account's primary email. Local Git
configuration does not override that server-side default. Tools creating commits
through the API must explicitly support author/committer identities; otherwise
create the commit locally and push it with the normal authenticated Git workflow.
Do not add a mailmap containing the personal address as a privacy workaround:
the original metadata and the mailmap would still disclose it.
