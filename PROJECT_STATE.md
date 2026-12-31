# Project state

This is the sole current development-status and next-action record. Read it with
[AGENTS.md](AGENTS.md). Detailed acceptance criteria and dated implementation
history remain in [the development plan](docs/entwicklungsplan.md); architecture
and decision rationale belong in [the design guide](docs/integration-plan.md).
Update this file during work, not only when a session ends.

## Verified baseline

- Checkpoint date: 31 December 2026.
- Code baseline: `910c8e043d1aa04400e07a6c9b6765a27948468b` on `main`.
  This is the verified implementation baseline, not a claim that later working
  documentation changes have been committed or pushed.
- Published prerelease: [v0.1.0-beta.1](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1),
  published 30 December 2026 at 22:35:57 UTC, at that code baseline. Publication
  was verified through GitHub metadata during the preceding repository assessment.
- HA manifest: `0.1.0-beta.1`; Python package: `0.1.0b1` (equivalent version).
  HA minimum: 2026.12.0. Public scope is experimental and read-only.
- Git status was clean before this documentation package. Inspect current status
  and diffs on every resume; this checkpoint is not a live working-tree monitor.

## Active package

**P3 test preparation complete; actual-model acceptance remains pending.
Target: OpenAI-backed Codex ↔ Ollama Cloud through the Mac client.**
During this follow-up the owner could not operate the laptop, but repository and
read-only CLI access remained available. The real model-switch procedure is now
prepared in the existing testing guide. No application code, service startup,
inference, model download or host configuration change was required. Communicate
with the owner in German; maintain documentation in English. P0–P2 remains
complete, including its repository-only handoff walkthrough.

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

Follow-up outcome: the [actual-model acceptance runbook](docs/testing.md#actual-model-switch-acceptance-p3)
contains copyable cold-start, bounded-write and read-only-resume prompts,
eleven observable acceptance criteria and a reduced result format. Test only in
a disposable copy and test both intended switch directions. Actual model/tool
execution remains pending: preparing instructions does not pass P3. This
follow-up is a local documentation checkpoint, not a release or remote push.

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
- Ruff target settings exist, but a pinned lint installation/CI step is not yet
  provided. Tooling changes are outside this documentation-only package.
- Actual Codex/Ollama transport, tool support and independent-model performance
  have not been tested. Repository-only continuity is necessary, not proof of
  compatibility with every model or host configuration.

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

## P3 preparation and observed host boundary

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
  actual Codex provider requests/tool behavior were not tested.
- `codex --help` exposes local Ollama provider selection, a named model, read-only
  sandboxing and working-directory selection. The guide records an unexecuted
  launch template; Desktop GUI behavior and actual provider requests were not
  tested. The later cloud clarification inspected only relevant non-secret
  selection/settings fields. No credential/key file or message content was read.
- No model inference/download, account change or host setting change was
  requested. The original CLI preflight started no service; the cloud
  clarification read only routing, selection and model metadata. Actual model
  sessions remain pending.
- Follow-up verification: documentation diff and public-tree check passed. The
  actual-model prompts and criteria were reviewed, not run as an AI evaluation.
  The preceding preparation passed static checks of 62 Markdown files, 332 local
  links including 18 section links and 52 literal paths. The subsequent cloud
  clarification adds official source links and updates only this file and the
  testing guide. The cloud clarification passed `git diff --check`, the
  public-tree check and the same 62-file/332-link/18-section/52-path static checks.
  No new files, application changes or new hardware/CI acceptance claims are
  introduced.

## Recommended next action

For hybrid workflow P3, use the intended OpenAI-backed and Ollama-Cloud-backed
Codex hosts/models and execute the prepared runbook in a disposable copy using
independent sessions. Do not select a small local model solely because it appeared
in the CLI inventory. Start with Prompt A;
review actual tool evidence before the temporary write probe. Basic local service
access and cloud selections are verified; actual context, model quality, request
routing in Codex and tool compatibility still need execution. Never assume every host
automatically reads AGENTS.md. Do not repeat the already-passed static walkthrough
as a substitute for these actual sessions.

After this package, the next product acceptance
is B1: confirm wallbox availability and follow the existing bounded read-only
procedure in the development plan. If hardware remains unavailable, report the
blocker rather than reopening completed onboarding or starting another protocol
research branch. B2/B3 and stable C1 remain gated independently of this
completed documentation milestone.

For every subsequent milestone record the date, verified source revision,
changed scope, command/environment/result, remaining blocker and next action.
Keep private evidence outside Git and summarize only reviewed, reduced facts.
