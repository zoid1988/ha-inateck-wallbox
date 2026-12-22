# Development

Keep tests transport-free and self-contained. Use generated synthetic keys and
payloads, never a developer's real account or local configuration. Network or
hardware access must not occur during imports or tests.

Run the public-tree check, Python tests and native C++ tests before committing.
Native tests must remain portable across Linux and macOS. Document unknown
protocol fields instead of guessing their electrical meaning.

Standalone library code, tools and protocol tests support Python 3.11+.
Ruff's project settings keep their syntax compatible with 3.11; only the HA
component and its HA/release fixtures target Python 3.14. Use the project
settings when formatting so a newer interpreter does not introduce unsupported
syntax into the standalone tools.

Device operations and an eventual Home Assistant integration need separate
review. Do not add a generic arbitrary-register writer or an automatic charge
attempt to a startup, reconnection, test or CI path.

## Commit identity and privacy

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
