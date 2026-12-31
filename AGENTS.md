# Agent instructions

These instructions apply to every development agent, regardless of model,
provider or session. Git-tracked sources and verified evidence are the durable
project context. Conversation history is not a substitute for repository records.

## Start or resume

1. Inspect `git status --short --branch`, recent commits and the relevant diffs.
   Preserve unrelated and user-owned work. Do not reset, clean or overwrite it.
2. Read [PROJECT_STATE.md](PROJECT_STATE.md), [README.md](README.md),
   [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
3. Read the [architecture and decisions](docs/integration-plan.md), the relevant
   work package in [the development plan](docs/entwicklungsplan.md), and the
   source/tests/topic guides needed for that task. Do not rediscover the entire
   repository or repeat completed investigations at every startup.
4. Check whether an interrupted operation actually completed. A recorded command
   or an in-progress task is not evidence that a test, build, commit or release
   succeeded. Inspect existing output and Git state before repeating an operation.
5. Record the active goal, current bounded step and blockers in PROJECT_STATE.md
   before implementation. Keep one active package unless independent work has
   been explicitly requested. Unavailable hardware remains a blocker.

## Documentation ownership

- PROJECT_STATE.md is the sole current-status and next-action authority.
- README.md is the overview, reading map and release-history index.
- docs/integration-plan.md owns architecture, invariants and decision rationale.
- docs/entwicklungsplan.md owns detailed acceptance criteria and dated evidence;
  docs/roadmap.md provides direction, not a second live work queue.
- CONTRIBUTING.md owns development conventions; SECURITY.md owns private-data
  rules; docs/testing.md and docs/ci.md own check selection and execution.
- Existing release notes are historical change records. Preserve their dated
  scope, failures and results; do not rewrite history to describe today's state.

Keep maintained project documentation and agent instructions in English. Respect
explicit user communication preferences separately. Preserve UI translations and
actual identifiers. Reuse an existing authority instead of adding duplicate plans,
status tables or provider-specific memory files. If sources, tests and docs
conflict, verify the evidence and record the discrepancy; do not revert working
behavior merely to match old documentation.

## Implementation invariants

Respect the compatibility and decision register in docs/integration-plan.md.
`src/inateck_wallbox/` owns the mirrored Python protocol modules; regenerate HA
copies with `python tools/sync_ha_protocol.py`. Do not hand-edit only a vendored
copy. Preserve the documented C++ header mirrors and their regression checks.

Standalone code/tools support Python 3.11+; HA and its release fixtures use the
separate Python 3.14 environment. Preserve HA entry/entity identities, saved
configuration compatibility, measurement provenance and local energy baselines.
Do not merge cloud raw energy into local statistics or invent missing values.

Synthetic tests do not establish device acceptance. Preserve both public control
locks and the no-replay rules. Do not send live commands, flash firmware, change
production HA or publish a release as a side effect of setup, testing or recovery.
Such operations need authorization and their own acceptance procedure.

## Verification and interruption-safe checkpoints

Use portable commands from docs/testing.md. Start with checks relevant to the
change, then complete required checks for that scope. Ordinary tests are
transport-free. Explicit synthetic loopback labs are separate; they must never
borrow real accounts, devices, production HA storage or private credentials.

Update PROJECT_STATE.md after a meaningful milestone, after important test
results and before a long-running operation. Record:

- completed work and remaining changes, including relevant files;
- verified source revision, command/workflow, environment and result;
- whether evidence is synthetic, live, historical or not freshly verified;
- failures, interrupted/not-run checks, decisions, blockers and next atomic step.

Synchronize affected guides when behavior changes. Store architectural rationale
in the existing decision register and link to it from the checkpoint. Prefer
reviewable milestones over a large unrecorded working tree. Do not depend on an
end-of-session summary: no instruction can run after a session is terminated.

When authorized, create scoped checkpoint commits after reviewing the diff and
staged files. Never include unrelated work or private data. Push only when
authorized. An uncommitted checkpoint survives only in that workspace; a fresh
clone needs committed state, and another machine needs the corresponding remote
commit. Do not claim that a local update has been committed or pushed.

At handoff, leave a concise current checkpoint and report changes, verification,
limitations and the recommended next action. Use durable public CI/source links
or summarized results; expiring artifacts and private temporary paths must not
be the only record. Use a verified code baseline rather than trying to embed a
state file's own future commit hash.

## Secrets and private evidence

Never store credentials, passwords, API keys, tokens, private profiles, personal
device/account identifiers, raw private captures or firmware images in docs,
fixtures, commits or handoffs. Follow SECURITY.md, use placeholders and fixed
reduced reports, and review scanner output before sharing. Record blocked access
requirements and continue independent authorized work.
