# CI scope

Repository validation runs on every push and pull request: public-tree checks,
hassfest and Marketplace validation. None of their checks is ignored. The three
expensive workflows use matching `push.paths` and `pull_request.paths` filters.
All four test workflows keep `workflow_dispatch`, so every suite can be run
manually. A fifth workflow, `prerelease.yml`, separately prepares/publishes an
explicitly requested prerelease; it is not another automatic test suite.
See [test commands](testing.md#choose-checks-by-change-scope) and the
[prerelease procedure](prereleases.md).

The Python/native test job installs `requirements-test.lock`, then runs the
blocking `python -m ruff check .` step before package installation and tests.
Ruff `0.17.8` is pinned in both the lock and `pyproject.toml`; a mismatched local
version fails instead of silently changing the result. The repository-wide
selection is deliberately limited to Pycodestyle errors `E4`, `E7`, `E9` and
Pyflakes `F`, not the broader Ruff default style set.

| Change | HA tests and archive rehearsal | Python/native tests and package rehearsal | ESPHome validation/compile |
| --- | --- | --- | --- |
| README, docs and other Markdown only | No | No | No |
| HA component or `tests_ha`/`tests_release` | Yes | Component changes: yes; HA fixtures only: no | No |
| Blueprints | Yes | No | No |
| Shared `src`/`include` protocol code | Yes | Yes | Yes |
| Receiver `components` or `examples` | No | Yes | Yes |
| Standalone `tests` | Native bridge fixtures: yes; other tests: no | Yes | Yes, conservatively |
| Any workflow or shared dependency lock | Yes | Yes | Yes |
| HA/release tools | Yes | Yes | Only receiver/public-tree tools |

Manifest/HACS/package metadata and license changes retain the relevant HA and
package checks. Markdown exclusions come last, including Markdown under source
directories. The filters intentionally favor an extra run for shared changes
over silently missing a required check. No test cases or build steps were removed.

GitHub uses two-dot comparisons for pushes and three-dot comparisons for pull
requests. Path-filtered workflows must not be made unconditional required checks:
GitHub can leave a skipped workflow pending. Use the always-triggered repository
validation checks for unconditional branch requirements, and retain the relevant
suite evidence for code review. No branch protection settings are changed here.

Verification uses a representative path matrix (docs, HA code, HA fixtures,
blueprints, shared headers/Python, receiver code, examples, locks and workflows),
equal push/PR filters and the presence of all four manual triggers. A workflow
change itself triggers all suites; a later documentation-only status update
should trigger only Repository validation. Record actual runs separately from
this expected behavior.

[GitHub path-filter semantics](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)

## Downloadable HA review packages

Each successful HA matrix review artifact contains three files:

- `inateck-wallbox-ha-<version>.zip`: the built component;
- `inateck-storage-rehearsal.json`: synthetic cold-process storage results;
- `inateck-end-to-end.json`: native loopback laboratory results.

The artifact name contains the tested HA version, full source commit and run
attempt; retention is 30 days. Upload follows successful integration tests,
archive building and storage rehearsal. It also runs when the subsequent native
laboratory fails, so a failed run can still provide reduced diagnostic evidence.
A failed run can have only the reports actually produced before failure. The
presence of an artifact is not a pass: inspect the job and report outcomes.
Check the browser job and all other required jobs before accepting a commit.

Open [HA integration tests](https://github.com/zoid1988/ha-inateck-wallbox/actions/workflows/ha-tests.yml),
choose the intended commit's run, and download `ha-review-<HA version>-<commit>-<attempt>`
under **Artifacts**. GitHub requires a signed-in account for this download.
Extract the outer artifact ZIP first. It contains the component review ZIP and
the two reduced JSON reports, without private HA storage, account data or firmware. The
component ZIP retains `custom_components/inateck_wallbox/`; it is not the
direct-root archive required by HACS `zip_release`, which remains disabled.

The storage report's `sha256` in the `upgrade` phase identifies the exact inner component ZIP used in
the rehearsal. Checkout timestamps and permissions are normalized in that ZIP,
so unchanged sources produce identical bytes with the same Python/zlib build
environment. Cross-version compressor output is not guaranteed identical.
The report describes synthetic saved-state checks, with
`version_change: false` for the default same-version CI run; see the
[upgrade rehearsal guide](upgrade-rehearsal.md) for its limits.

These are temporary development review artifacts, not published releases or
automatic installations. Version numbers, HACS source installation, device
acceptance requirements and charging-control locks remain unchanged.

### Historical artifact verification

The following record predates addition of the native laboratory report. Its two
outer files and 38 component files describe that source revision, not the current
three-file artifact contract.

Verified on commit `e05ee38f313994092039878e71fc254ccf98177e`:
[all three HA jobs passed](https://github.com/zoid1988/ha-inateck-wallbox/actions/runs/52118360118)
and created the three named artifacts. The HA 2026.12.3 download was checked:
exactly the two documented outer members, all 38 inner component files matching
the source bytes, normalized ZIP metadata, and the same component SHA-256 in
all three report phases. The report confirms synthetic checks only and no
version change. This evidence concerns the review download, not device behavior.

## Documentation checkpoints and release qualification

AGENTS.md and PROJECT_STATE.md are Markdown and follow the documentation-only
path policy above. A status checkpoint must not claim that skipped suites ran
on its new commit. Preserve the verified code revision and distinguish inherited
CI from new local checks. Store concise reviewed results in PROJECT_STATE.md;
30-day artifacts or private temporary directories cannot be the only handoff.

The prerelease gate requires all four successful test workflows on the exact
selected `main` commit. A documentation-only checkpoint can legitimately skip
expensive push checks, but a later publication from that commit still needs the
missing workflows dispatched there explicitly. Do not weaken the gate or cite
an older green commit as equivalent. This release-only requirement does not mean
that every ordinary documentation edit needs firmware compilation.
