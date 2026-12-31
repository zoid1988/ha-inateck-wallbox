<a id="vorabversion-vorbereiten-oder-veröffentlichen"></a>

# Prepare or publish a prerelease

The manually started **Prepare or publish prerelease** workflow creates a
reviewable package and can publish it as a GitHub prerelease only when explicitly
selected. It does not publish a stable release or Marketplace catalog entry.
Regular device acceptance remains separate in the
[development plan](entwicklungsplan.md). Current publication and open gates are
recorded in [PROJECT_STATE.md](../PROJECT_STATE.md).

<a id="vorbereiten"></a>

## Prepare

Commit all version metadata and `docs/releases/<version>.md` together.
Example version identity: manifest `0.1.0-beta.1`, Python package `0.1.0b1`,
GitHub tag `v0.1.0-beta.1`. Only canonical beta/RC versions are accepted. Both
control locks must remain set in source. Release notes use absolute links so
they also work as downloads and in GitHub release text.

**Protocol tests**, **HA integration tests**, **ESPHome decoded receiver** and
**Repository validation** must all have succeeded for the exact selected commit
on `main`. An older green run or a PR run does not qualify. A newer failed or
still-running attempt blocks preparation. If path filters skipped a workflow,
dispatch it manually on that same `main` revision. The release workflow neither
waits nor polls for completion.

Under **Actions → Prepare or publish prerelease → Run workflow**:

- Select `main` and the intended unused beta/RC tag. `v0.1.0-beta.1` illustrates
  the format but is already published; do not try to publish it again.
- Initially leave `publish` **false**.

The resulting Actions artifact, `inateck-prerelease-<commit>`, is retained for
30 days and contains exactly five files: the component ZIP, `RELEASE-NOTES.md`,
`release.json`, `ci.json` and `SHA256SUMS`. The last file lists SHA-256 values for
the other four. The component archive uses the existing HA review ZIP layout.

Local preparation without GitHub access is possible. The following commands
rehearse the checked-out Beta 1 source; they do not republish its existing tag:

```sh
python tools/prepare_prerelease.py --tag v0.1.0-beta.1 --output dist/prerelease-local
python tools/prepare_prerelease.py --tag v0.1.0-beta.1 --output dist/prerelease-local --verify
```

The source tree must be fully committed and clean. The local offline rehearsal
explicitly records `checked: false` in `ci.json` and is not CI qualification.
Each new candidate needs an empty output directory. Verification rebuilds the
archive from the selected source and compares the notes too; recomputed hashes
alone do not make modified files match the source.

<a id="bewusst-veröffentlichen"></a>

## Publish deliberately

Run the workflow again for the same reviewed revision and unused tag, this time
with `publish: true`. Only the dependent publishing job receives
`contents: write`. It downloads only its own run's artifact, rechecks source,
hashes and current CI, and rejects an existing tag or release. Inputs reach the
tools through environment variables and quoted arguments.

The job then tags the full reviewed commit, uploads the files to a draft and
explicitly publishes it as **Prerelease**, with `latest=false`. It does not
replace/move tags, replace existing assets or start a discussion. An interrupted
upload can leave a draft or unused tag; inspect that manually rather than
assuming success or automatically removing it.

The workflow uses its short-lived `GITHUB_TOKEN`; a separate personal token is
not needed. Preparation and offline verification never create a tag or release.
After actual publication, update PROJECT_STATE.md with the verified tag, source
revision, publication result and next open acceptance gate. Do not mark B1/B2/B3
or regular C1 complete because the publishing job passed.

The underlying GitHub mechanisms are documented in the
[workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onworkflow_dispatchinputs),
[`gh release create`](https://cli.github.com/manual/gh_release_create) and
[`gh release edit`](https://cli.github.com/manual/gh_release_edit).
