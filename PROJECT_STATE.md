# Project state

This is the sole current development-status and next-action record. Read it with
[AGENTS.md](AGENTS.md). Detailed acceptance criteria and dated implementation
history remain in [the development plan](docs/entwicklungsplan.md); architecture
and decision rationale belong in [the design guide](docs/integration-plan.md).
Update this file during work, not only when a session ends.

## Verified baseline

- Checkpoint date: 31 December 2026.
- HA/protocol implementation baseline: `910c8e043d1aa04400e07a6c9b6765a27948468b` on `main`.
  This is the verified implementation baseline, not a claim that later working
  documentation changes have been committed or pushed.
- Published prerelease: [v0.1.0-beta.1](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1),
  published 30 December 2026 at 22:35:57 UTC, at that code baseline. Publication
  was verified through GitHub metadata during the preceding repository assessment.
- HA manifest: `0.1.0-beta.1`; Python package: `0.1.0b1` (equivalent version).
  HA minimum: 2026.12.0. Public scope is experimental and read-only.
- Git status was clean at the start of the Ruff package. Inspect current status
  and diffs on every resume; this checkpoint is not a live working-tree monitor.
- Repository development baseline for the active Ruff package:
  `29828193c938c409fecb4311e1f3e2d85c305b00` on `main`, with a clean worktree and
  eight local commits ahead of `origin/main`. The owner authorized publication of
  those eight commits and the new Ruff package. Normal Git push is currently
  blocked because the terminal has no HTTPS GitHub username/credential. The
  Desktop UI tool cannot access a window, and SSH has no trusted host entry.
  Fetch confirmed a fast-forward before the failed push. No new credential,
  host trust, force-push or remote-history replacement was attempted.

## Active package

**Reproducible Ruff baseline complete; GitHub publication blocked by sign-in.**
Ruff `0.17.8` is pinned in the test lock and required by project configuration.
The explicit repository-wide `E4/E7/E9/F` baseline and existing `py311`/`py314`
targets are documented. CI runs the same blocking `python -m ruff check .`
command after locked installation, with existing tests/builds/filters retained.
The six scoped findings were fixed through unused-import cleanup and an explicit
same-name pytest-fixture re-export. No broad formatting or application changes.

The installed detached worker continues using its reviewed private runtime
snapshot; repository import cleanup did not replace the installed snapshot,
host service or any runtime file. Hardware/control locks
remain unchanged.

**Reviewed scope:** exactly these nine files changed:
`requirements-test.lock`, `pyproject.toml`, `.github/workflows/test.yml`,
`CONTRIBUTING.md`, `docs/testing.md`, `docs/ci.md`, `PROJECT_STATE.md`,
`tools/run_hybrid_task.py` and `tests/test_hybrid_queue.py`. The detached DeepSeek
job left all changes unstaged/uncommitted; the root review then stabilized one
pre-existing resume test in that same test file. Its setup now uses explicit
synthetic quota failures and a 5-second success budget instead of assuming
Python starts within 100 ms. Existing timeout/cancellation tests remain intact.

**Independent review passed:** Python 3.14.5, pytest 9.2.0 and Ruff 0.17.8 in the
existing standalone environment. Ruff passed; the targeted runner/queue suite
passed **72 tests in 15.45 seconds**, and the full self-contained/native suite
passed **1,392 tests in 27.90 seconds**. Public-tree and whitespace checks passed.
Pin/rule selection, Python targets and CI ordering were independently inspected.
The initial detached run's timing failure is retained in the dated evidence
below; it was resolved before this acceptance. No HA/firmware test, hardware
operation, host setting change or installed runtime update was performed. No
remote CI was run or accepted, because publication remains blocked.

**Previous milestone: private queue/worker ready for explicitly submitted bounded tasks.**
Added `tools/hybrid_queue.py`, 34 queue regressions and cancellation integration
with the runner. It persists only explicitly submitted tasks in private local
Git metadata, processes one bounded task per wake, never generates tasks, and
parks uncertain/failed work for review. The owner selected already-submitted
tasks only; no independent phone ingress is planned in this package.

The per-user macOS launchd agent is installed and registered, using private
content-addressed copies of the reviewed scripts and a 60-second awake scan.
The first background Python start was blocked by the Documents-folder privacy
request; that unstarted smoke job was cancelled and remains terminal. The owner
then approved access. A fresh read-only task at `1d6ff3e` completed through the
installed launchd worker with `deepseek-v4.1-flash:cloud`, one Ollama attempt,
no edits, no review flag and no outstanding model task. The service returned to
not-running/exit 0 while remaining registered for its next awake interval.
Installed runtime copies match the reviewed source files exactly. This accepts
the tested same-host detached read-only path, not live quota exhaustion, code
quality, new phone input or hardware gates. No further permission, account/default
change, public listener or device operation was introduced by verification.

**Previous milestone: bounded quota-aware CLI runner complete.** The owner wants
automatic OpenAI/Ollama Cloud task handoff rather than manual phone model
selection. Added `tools/run_hybrid_task.py` and 38 transport-free regressions:
one cooperating runner, narrow provider-limit detection, one bounded fallback,
private reduced checkpoints and interruption/resume safeguards. Both real
read-only provider paths also completed in disposable clones. Limits were
simulated, not exhausted on real accounts. At that stage no host/default/GUI change, daemon,
phone task interface, balance polling or device operation was introduced. This
chat does not change its own model. See the [procedure and limitations](docs/testing.md#opt-in-quota-aware-development-runner).

**P3 cross-provider CLI handoff accepted for the tested models/host.**
Fresh OpenAI→DeepSeek and DeepSeek→OpenAI write/resume directions passed in two
disposable clones. The earlier DeepSeek-only probe also remains valid. This
establishes scoped CLI continuity without chat history, not general coding
quality or Desktop model-picker acceptance. No application, HA/device,
default-model, account-setting, publication or push change was made.
Target workflow remains OpenAI-backed Codex ↔ Ollama Cloud through the Mac client.
The owner could not operate the laptop during preparation, but repository/CLI
access remained available. Read-only preflight was followed by the actual model
sessions recorded below. No application changes, device operations, model-weight
download or host/default configuration edit was needed. Communicate with the
owner in German; maintain documentation in English. P0–P2 remains complete,
including its repository-only handoff walkthrough.

Completed in P0–P2:

- Added the agent entry point, document authority map and incremental checkpoint
  procedure in AGENTS.md.
- Established this current-state file and the single-owner status policy.
- Expanded the existing architecture guide with component/data flow, persistence,
  canonical/mirrored source ownership, compatibility and a decision register.
- Corrected release/setup/roadmap/helper drift, clarified cloud-worker policy,
  added reading/release/test indexes and documented the current CI artifact scope.
- Translated maintained non-English guides and the detailed development plan;
  retained legacy section anchors and clearly dated historical evidence. The
  former plan status ledger is frozen history, not a second current work queue.

P0–P2 delivery: local commit `a98aa78`,
`Document provider-neutral development and interruption-safe handoffs`.
The worktree was clean at this follow-up's start; `main` was one commit ahead of
its existing `origin/main` tracking reference. No new remote synchronization or
push was performed. Inspect Git again on resume; this is a dated observation.

Earlier P3 preparation created the
[actual-model acceptance runbook](docs/testing.md#actual-model-switch-acceptance-p3):
copyable cold-start, bounded-write and read-only-resume prompts, eleven observable
criteria and a reduced result format. Preparation alone did not pass P3. The
actual DeepSeek test result below supersedes the earlier unexecuted status;
full cross-provider directions remain separate. No push/release is part of it.

## Product milestones and open gates

These are inherited acceptance results, not tests rerun by this documentation
session. Full historical environments and test totals remain in the plan/guides.

| Package | Current status | Evidence or remaining acceptance |
| --- | --- | --- |
| A0 | Complete | Scoped CI and documented workflow filters; plan A0. |
| A1 | Complete | Real Marketplace installation/update/restart/removal on HA 2026.12.3; [record](docs/marketplace-install-test.md). |
| A2 | Complete, 29 December | Fresh preparation, GUI sign-in, supported-device selection and broker connection; [record](docs/first-setup-check.md). This does not prove live readings. |
| L1–L5 | Software acceptance complete | Local onboarding, self-diagnosis, source switching, receiver lifecycle and optional journal; Alpha 12–16 notes linked from README. |
| L6–L7 | Software acceptance complete | Native end-to-end laboratory and Alpha 17 browser journeys; [native lab](docs/end-to-end-lab.md), [browser lab](docs/browser-lab.md). |
| L8 | Beta 1 published | Versioned read-only prerelease and publishing workflow; [scope](docs/releases/0.1.0-beta.1.md), [procedure](docs/prereleases.md). |
| B1 | Pending; requires wallbox | Fresh real cloud replies and plausible measurements, then HA restart/recovery; no car or ESP needed. |
| B2 | Pending; requires ESP and wallbox | Exact public firmware, provisioning, fresh BLE readings, persisted setup/restart and explicit energy baseline handling. |
| B3 | Waiting for B2 | Marked recovery tests and unchanged-setup 24-hour observation; twelve hours is an interim report. |
| C1 | Waiting for A1/A2/B1/B2/B3 | Regular read-only release; Beta 1 publication does not complete this gate. |
| D1 | Deferred | Public charging controls need their own preflight and supervised vehicle acceptance. |
| D2 | Deferred/optional | Catalog submission is separate from installation through a repository link. |

## Known issues, limits and blockers

- B1/B2/B3 remain unaccepted. Last recorded hardware availability in the product
  plan: wallbox/ESP unavailable during the December development pause. Their
  present availability was not rechecked for this documentation task. Do not
  repeatedly contact devices; confirm availability before scheduling acceptance.
- Earlier private-receiver tests do not accept the public firmware. Private ESP
  failures and interrupted observation windows are not a completed continuous
  stability test; see [hardware status](docs/hardware-test-status.md).
- Fresh setup passed on 29 December; the earlier mirror HTTP 403 is historical,
  not a current reproduced blocker. Future mirror availability is not guaranteed.
- Public controls remain locked in both HA and receiver code. Synthetic success,
  prerelease publication and a connected broker do not lift these restrictions.
- The owner already contacted the manufacturer: no official API is available or
  planned according to that report. No repeated manufacturer inquiry is pending;
  see [access status](docs/origin-vendor-request.md).
- Ruff 0.17.8 is pinned in the test lock and required by project configuration;
  CI runs the same repository-wide `python -m ruff check .` command. The gate is
  intentionally limited to Pycodestyle errors `E4`, `E7`, `E9` and Pyflakes `F`,
  so broader default style findings remain outside this baseline.
- The pre-existing 100 ms queue-resume test assumption was exposed in the first
  detached Ruff run and resolved in the reviewed test follow-up above. Earlier
  successful runs remain dated evidence; they did not guarantee absence of flakiness.
- Codex CLI read/write/resume and both fresh OpenAI↔DeepSeek directions passed
  for the recorded setup. The first bounded Ruff write task is reviewed here;
  Desktop switching, broader coding quality and other model/host combinations
  remain unaccepted; do not generalize
  the scoped workflow result into universal compatibility.
- The standalone runner is invoked per task; the optional installed queue worker
  provides scheduled same-host task processing; the post-approval detached
  read-only path is accepted above. Neither accepts new phone chat requests independently of an available
  chat session or monitors/resets account balances. Uncertain execution after a
  crash needs review, not automatic replay. Process completion is not proof of
  task correctness or passed tests. Local queue inputs do not survive a fresh clone.

## Verification and evidence

| Scope | Result and provenance |
| --- | --- |
| Baseline source and docs | Assessment checked 266 tracked files, 60 Markdown files, 240 local file-link targets with none missing, Python runtime mirrors and corresponding C++ mirrors. Static checks only; the rows below distinguish new documentation validation. |
| Baseline CI | GitHub metadata checked during assessment: Protocol tests, HA integration tests, ESPHome decoded receiver and Repository validation successful on the baseline. This is inherited remote evidence, not a fresh local run. |
| P0–P2 documentation scope | 21 Markdown files added/updated: two new entry/state documents and 19 existing documents; no non-Markdown change relative to the code baseline. Existing release notes and UI translation files unchanged. |
| P0–P2 check environment | Local macOS, Python 3.14.5, Git 2.54.0. Temporary static/Git walkthrough helpers were not added as application tests. |
| P0–P2 public-tree and whitespace | `python3 tools/check_public_tree.py` and `git diff --check` passed locally on 31 December. Scanner is heuristic; the documentation diff was also reviewed. |
| P0–P2 local references | Temporary static checker examined all 62 Markdown files: 331 local links, including 17 section links, and 52 literal implementation paths; no missing target or duplicate explicit anchor. External URLs were not revalidated. Legacy heading anchors from changed existing documents were preserved. |
| P0–P2 repository-only cold start | Disposable snapshot of the tracked baseline plus reviewed documentation, without chat/private data: nine static checks passed for purpose, status ownership, version, release/gates, next acceptance, canonical sources, control locks, test environments and evidence/privacy rules. |
| P0–P2 synthetic interruption | Five checks passed in a disposable local Git repository: committed checkpoint recoverable, uncommitted step visible from a fresh process, saved/unfinished states distinguishable, no assumed completion, local/remote durability boundary documented. Temporary copy removed. |
| Walkthrough reproducibility | Follow the [documented procedure](docs/testing.md#repository-only-handoff-walkthrough). The initial temporary harness had a wording-match error, corrected in the harness; final checks passed without a repository behavior change. |
| Not run in P0–P2 | No fresh application pytest/build/firmware, remote CI dispatch, live account/device operation, publication, or actual Codex/Ollama model execution. Earlier CI/device results remain historical evidence. |
| Runner source, 31 December | Based on `664c6d8e3a6d399c2d0f1c4832124e370a1103e5` plus the reviewed working patch. Only an optional development tool, its regressions and existing documentation changed; HA/protocol/receiver sources are untouched. Tool SHA-256: `51678b7541eec39f20873c310c190fb0a038a56d43b6a6e0e252b26b041fb46a`; tests SHA-256: `cc34d1ae747917ab492c53a442ae0d93a6f0442a66c04ae2fb27f8e201b05e69`. |
| Runner synthetic acceptance | Python 3.14.5, pytest 9.2.0 and existing locked standalone dependencies: `python -m pytest -q tests/test_hybrid_runner.py` passed **38 tests**. Real synthetic subprocesses cover both fallback orders, both quotas exhausted, malformed/contradictory streams, non-quota failures, preserved partial edits, shared-worktree locking, timeout/descendant cleanup, SIGTERM, matching resume and private reduced output. No services are contacted by these tests. |
| Runner regression suite | `python -m pytest -q` passed **1,358 tests in 21.21 seconds**, including native C++ regressions. New files also parsed with Python 3.11 syntax settings; this is not a separate Python 3.11 runtime run. No HA or firmware behavior changed or was newly accepted. |
| Runner live smoke | Two disposable clones without push remotes; each used a short read-only AGENTS/state task. OpenAI primary and Ollama primary each returned `completed`, exit 0, with tracked diffs preserved. CLI 0.180.0-alpha.5.1 and existing sign-ins/models; no raw events/answers retained. The initial restricted-execution attempt returned a generic provider error and correctly did not switch; rerunning with outer service access and the same child read-only sandbox succeeded. Temporary clones/tasks removed. This establishes process routing only, not task correctness, live quota fallback or mobile integration. |
| Queue source, 31 December | Based on `bce7b89` plus the reviewed working patch. Only development tools, their regressions and existing documentation changed. Queue SHA-256: `e045f57d827ea80993dc1fb3c4cc3c08012481c6ccfbf77a4b7dfac9c142b036`; extended runner: `7338453b8a211ed6b64ece79dd2152af089a42d4f764886cfb53862d7e3a6ba5`; queue tests: `6d02eb9a4e07247529c77ab9db7c0b9eb4897a2b959daa35fa14d48b5bacb6a8`. |
| Queue software acceptance | Python 3.14.5 and pytest 9.2.0 in the existing locked standalone environment: `python -m pytest -q` passed **1,392 tests in 28.63 seconds**, including 34 new queue tests and 38 runner tests. New coverage includes idempotent submission, bounded serial processing, both fallback orders, cancellation, crash review, identity-safe resolution/resume, changed HEAD, private storage, malformed records and mocked service install/removal. Python 3.11 syntax parsing passed for new/changed tools; no separate 3.11 runtime run. The initial empty-ID regression exposed a fallback-to-new-ID bug; fixed and included in the passing suite. |
| Queue initial host activation | macOS 27.3: previewed configuration, explicitly installed the per-user LaunchAgent and verified it registered. Runtime scripts are private versioned snapshots; no public endpoint or credential/default edit. An explicitly queued DeepSeek read-only smoke job and launchd kickstart reached an OS privacy request before queue claim/provider execution. Filtered own-worker privacy metadata confirmed the Documents-folder policy/request; no raw logs or process IDs are published. Job cancellation confirmed `cancelled`, empty attempts, no unfinished model work. Host end-to-end acceptance was **blocked at that checkpoint**; the later result below is separate evidence. |
| Detached post-approval acceptance, 31 December | Source `1d6ff3ec0f2dc33677154568bee154a833ec36b7`, macOS 27.3, existing Python/Codex/Ollama versions and sign-ins. Owner explicitly reported Documents access allowed. Service first showed idle/exit 0. Enqueued one fresh read-only AGENTS/state task with Ollama preferred and a 120-second per-provider bound, then kickstarted only the owned launchd service. Fixed queue/runner status confirmed `completed`, exactly one Ollama attempt, read-only mode, matching source HEAD and no review flag; installed scripts byte-match source. Service returned to not-running/exit 0; the old cancelled job was not replayed. Only the operator's PROJECT_STATE.md checkpoint was modified before the test; no worker changes appeared. No raw inputs, model answers, credentials or job/process identifiers are published. This verifies detached delivery/process completion, not answer quality, real quota fallback, writable-task acceptance or hardware. Documentation/public-tree/diff checks are fresh; the earlier 1,392-test suite was not rerun for this documentation-only checkpoint. |
| Initial detached Ruff submission, 31 December | Source `29828193c938c409fecb4311e1f3e2d85c305b00` plus nine allowed unstaged files. Python 3.14.5, pytest 9.2.0, Ruff 0.17.8. The operator verified Ruff through PyPI and installed it only in the temporary standalone environment before submission; the model needed no network install. Ruff reproduced 52 broad-default and six scoped findings before configuration; `python -m ruff check .` passed after explicit scope/import cleanup. The model's full suite produced **1 failed, 1,391 passed in 128.38 seconds**; its isolated 100 ms queue-resume failure also reproduced at unchanged `HEAD`. The model correctly reported the failure and did not broaden its assigned test edits. Public-tree/diff checks passed; no commit/push or device operation. This was an initial failed test result, not final package acceptance. |
| Reviewed Ruff acceptance, 31 December | Same source baseline plus the reviewed nine-file patch and root's targeted test stabilization. The installed detached worker completed one real writable task using Ollama/DeepSeek, without inherited chat, commit, push or runtime/default changes. Root independently verified exact pin 0.17.8, `E4/E7/E9/F`, retained py311/py314 targets, CI ordering and scope; lint passed, **72 targeted tests passed in 15.45 seconds** and **1,392 full Python/native tests passed in 27.90 seconds**. Public-tree/diff checks passed. No application/firmware source or runtime snapshot changed. Remote fetch confirmed the eight earlier commits were a fast-forward; HTTPS push failed without credentials, Desktop tooling failed, and strict SSH stopped at absent host trust. Publication is authorized but **not completed**; no remote CI result is claimed. |

## P3 preparation and observed host boundary

This historical preparation record predates the actual compatibility run below.

- CLI probes: Ollama client `0.40.22`; Codex `0.180.0-alpha.5.1`.
  The initial restricted `ollama --version` reported no connection. Repeating
  that read-only command with sufficient execution permissions succeeded;
  `ollama list` and all five `ollama show` calls then succeeded too. The initial
  warning is not evidence that the owner's daemon was stopped.
- Downloaded local model inventory: `llama3:8b`, `llama3.2:3b`, `phi3:mini`,
  `mistral:7b` and `gemma3:1b`. Two declare tools. This inventory does not identify
  the owner's actual app/integration selection and is not the intended alternate
  inference path or a Codex compatibility/coding-quality pass.
- The owner clarified that the Mac client uses Ollama Cloud. Read-only inspection
  confirmed cloud features enabled, a cloud-model app selection and a cloud-model
  Codex integration selection. Recent response model metadata also named cloud
  models; no conversation content was read. The local API reported no loaded
  models at inspection. Neither the empty local loaded list nor downloaded weights
  contradicts cloud use. Exact personal settings/history are not exported here.
- Corrected earlier interpretation: the intended choice is between OpenAI and
  Ollama Cloud usage allowances, not OpenAI credits versus Mac inference memory.
  A local API can relay cloud requests. See [Ollama Cloud](https://docs.ollama.com/cloud)
  and [usage](https://docs.ollama.com/cloud/usage). Current account balances and
  actual Codex provider requests/tool behavior were not tested at that stage.
- `codex --help` exposes local Ollama provider selection, a named model, read-only
  sandboxing and working-directory selection. The guide records an unexecuted
  launch template; Desktop GUI behavior and actual provider requests were not
  tested. The later cloud clarification inspected only relevant non-secret
  selection/settings fields. No credential/key file or message content was read.
- No model inference/download, account change or host setting change was
  requested. The original CLI preflight started no service; the cloud
  clarification read only routing, selection and model metadata. Actual model
  sessions were still pending at that preparation checkpoint.
- Follow-up verification: documentation diff and public-tree check passed. The
  actual-model prompts and criteria were reviewed, not run as an AI evaluation.
  The preceding preparation passed static checks of 62 Markdown files, 332 local
  links including 18 section links and 52 literal paths. The subsequent cloud
  clarification adds official source links and updates only this file and the
  testing guide. The cloud clarification passed `git diff --check`, the
  public-tree check and the same 62-file/332-link/18-section/52-path static checks.
  No new files, application changes or new hardware/CI acceptance claims are
  introduced.

<a id="verified-deepseek-compatibility-probe"></a>

## Current workflow acceptance

- CLI cross-provider continuity passed: `gpt-6.1-sol` through the existing ChatGPT
  sign-in and `deepseek-v4.1-flash:cloud` through Mac Ollama. Four fresh serial
  sessions covered both write→read directions without inherited conversations.
- Tested documentation/source snapshot: `b21164e2fe5bf70e24f3cb71695aa6c3a4e3ce24`.
  Both opposite-provider readers correctly identified the unfinished work and
  preserved file hashes, HEAD and index. No application edits or synthetic test
  changes were merged; default model selections remained unchanged.
- H1, R1–R4, T1–T3 and I1–I3 passed **for the tested CLI scope**. Desktop switching,
  substantive coding quality, other hosts/models and device gates remain separate.
- Durable details: [both cross-provider directions](docs/testing.md#verified-cross-provider-cli-handoff)
  and the earlier [DeepSeek-only probe](docs/testing.md#verified-deepseek-compatibility-probe).
  The records include models, source revisions, commands, results, limitations and
  the temporary-marker verifier correction; there is no need to rerun passed work.
- Both disposable clones and private transient traces were removed after review.
  No credentials, account balances/IDs, raw conversations or model reasoning are
  published. The result is a local documentation checkpoint; no push or release.

## Recommended next action

The Ruff package and targeted test stabilization have passed independent local
review. Publish the scoped checkpoint together with the eight earlier commits
once the owner supplies a working normal GitHub sign-in/Push origin action.
Publication is already authorized; do not ask for it again. Fetch/recheck the
remote before any retry, never force-push or recreate history through the API,
and verify the actual remote SHA and relevant new CI runs after publication.
No credentials should be sent in chat or stored in documentation. Desktop tools
currently cannot access the app window; do not repeat long failed UI probes.

After publication, the next product acceptance remains B1: confirm wallbox
availability and follow the existing bounded read-only procedure in the
development plan. If hardware remains unavailable, report the blocker rather than
reopening completed onboarding or starting another protocol research branch.
B2/B3 and stable C1 remain gated independently. The final local suite is green;
it is not remote CI evidence or physical-device acceptance. Do not repeat the
successful write task merely to increase counts or enqueue new roadmap work
without an explicit bounded request.

For every subsequent milestone record the date, verified source revision,
changed scope, command/environment/result, remaining blocker and next action.
Keep private evidence outside Git and summarize only reviewed, reduced facts.
