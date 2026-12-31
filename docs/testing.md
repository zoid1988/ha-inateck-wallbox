# What is verified

## Choose checks by change scope

Start at the repository root and inspect Git status. Use separate virtual
environments for standalone and HA work; commands below must use the active
environment's Python. Dependencies and browser preparation may require network
access; ordinary pytest runs do not contact real accounts, devices or services.
Native/browser laboratories are explicitly invoked synthetic loopback exceptions.

| Change | Required local verification | Additional evidence when applicable |
| --- | --- | --- |
| Documentation only, including agent/state files | `git diff --check`, `python tools/check_public_tree.py`, review changed claims against sources and check local Markdown links/anchors | Repository-only cold-start/interruption walkthrough for handoff changes. Do not rebuild unchanged firmware or report historical CI as a fresh run. |
| Standalone Python, portable C++ or shared protocol | Locked standalone environment, targeted regressions, then `python -m pytest` (includes native C++), public-tree and diff checks | Build/install rehearsal for packaging/CLI changes; relevant HA mirrors/tests and receiver checks for shared code. |
| HA runtime, flows, entities or blueprints | Separate HA environment; targeted cases then `python -m pytest -c pytest-ha.ini`, public-tree and diff checks | Build archive; saved-storage/native/browser rehearsals for lifecycle, persisted data, distribution or GUI changes. HA CI covers .0/.2/.3. |
| Receiver schema, firmware or relevant shared headers | Native protocol regressions; pinned ESPHome schema check and, for relevant firmware/build changes, compile | Compile is not installation or public BLE/provisioning acceptance. Follow [hardware acceptance](hardware-acceptance.md) separately. |
| Release tooling/metadata | Matching package/archive checks, synthetic storage compatibility and `tests/test_prerelease.py` in the standalone suite | Exact-source CI qualification and explicit publishing authorization; [procedure](prereleases.md). |

### Standalone and native checks

Python 3.11+ and C++17 (`c++`, or the documented `CXX` override):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m ruff check .
python tools/check_public_tree.py
python -m pytest
```

For package/CLI changes, additionally run:

```sh
python -m build --no-isolation
python tools/check_diagnostic_package.py --wheel dist/*.whl
```

Use a clean `dist/` or select one explicit wheel if multiple versions exist.
Reinstall the editable package after version metadata changes; installed package
identity can otherwise lag behind the source. These commands do not publish.

### Home Assistant checks

Python 3.14.2+ in a separate environment:

```sh
python3.14 -m venv .venv-ha
source .venv-ha/bin/activate
python -m pip install -r requirements-ha-test.txt
python -m pytest -c pytest-ha.ini
python tools/build_ha_alpha.py
```

The requirements file pins HA 2026.12.3; CI explicitly installs the matching
fixture versions for 2026.12.0/.2/.3. Native/browser execution needs its separate
preparation, not just pytest dependencies. Use the existing guides rather than
copying a developer's transient environment or private configuration:

- [Saved-storage upgrade/rollback](upgrade-rehearsal.md), including retained-local
  and journal scenarios for applicable versions.
- [Native loopback end-to-end laboratory](end-to-end-lab.md).
- [German/English desktop/mobile browser journeys](browser-lab.md).
- [Receiver schema/compile checks](decoded-receiver.md), pinned by
  `.github/workflows/receiver.yml`.
- [CI filters, artifacts and release qualification](ci.md).

The test lock pins Ruff 0.17.8, `pyproject.toml` requires that exact version and
CI runs the same `python -m ruff check .` command after installing the lock. The
repository-wide gate intentionally selects only Pycodestyle errors `E4`, `E7`,
`E9` and Pyflakes `F`. This is a reproducible correctness baseline, not the
broader Ruff default style set; do not broaden it or apply bulk fixes as part of
an unrelated change.

### Recording evidence and resuming

Record source revision, environment, exact command or durable workflow link,
result and limits in [PROJECT_STATE.md](../PROJECT_STATE.md). Label synthetic,
live, historical, interrupted and not-run evidence accurately. On interruption,
inspect Git diffs and existing process/output state before repeating an operation.
A completed command, passing test, committed checkpoint and remote push are
separate facts. [AGENTS.md](../AGENTS.md) defines the continuity procedure.

### Opt-in quota-aware development runner

`tools/run_hybrid_task.py` supervises one explicitly supplied repository task
through separate fresh Codex CLI processes. It does not change this chat's
model, desktop settings or the phone's model picker. The standalone command
has no scheduler or automatic background startup. The optional queue below
adds a per-user worker; neither form exposes a listener or phone interface.
It is a development tool and is not included in the HA integration runtime.

The initial provider is OpenAI by default; `--prefer ollama` reverses the order.
Defaults are the models already tested below: `gpt-6.1-sol` and
`deepseek-v4.1-flash:cloud`. Model overrides are explicit flags. Each invocation
allows at most two attempts, one per provider. The switch is **reactive**: an
explicit provider quota failure triggers the other provider, rather than a
guess about the remaining tokens. Different providers' balances are not a
shared token pool. No account balances, credentials or account settings are
read by this tool. Ollama's documented
[usage/balance APIs](https://docs.ollama.com/cloud/usage) require a separately
supplied API key; that is not configured or scraped here.

Put a bounded development task in a private UTF-8 text file outside Git. Do
not include secrets. At the repository root, preview routing without inference,
a lock or a checkpoint:

```sh
python3 tools/run_hybrid_task.py --task-file /path/to/private-task.txt
```

Only `--execute` launches real model requests using the existing ChatGPT and
Ollama sign-ins. Calls may consume the respective account allowance. Execution
is read-only by default; `--write` selects the workspace-write sandbox for a
development task. Neither mode bypasses approvals or trusts new MCP servers.
The runner skips the user config to avoid silently importing unrelated model
defaults/MCP integrations; repository instructions and execution rules still
apply. It clears inherited thread IDs and OpenAI API-key/base-URL overrides in
the child environment only. It never rewrites the user's configuration.

```sh
python3 tools/run_hybrid_task.py --task-file /path/to/private-task.txt --execute
# Explicitly authorize repository edits for the bounded task:
python3 tools/run_hybrid_task.py --task-file /path/to/private-task.txt --execute --write
```

New writable tasks require a clean worktree. Partial edits from a quota-limited
attempt are preserved; the next agent must inspect Git and PROJECT_STATE.md
before continuing. Agents are instructed not to commit, push, publish, deploy,
change settings, operate devices or launch background jobs/other agents. These
instructions do not make arbitrary task effects idempotent or turn the runner
into a security boundary; normal sandbox/rules and human review remain needed.

The common Git directory holds a cooperating-runner lock and a mode-0600,
atomically replaced `hybrid-runner-state.json`. Linked worktrees share the lock.
It does not block unrelated editors, interactive Codex sessions or Git commands.
The state records only task hash, source/worktree identity, chosen models and
fixed attempt outcomes/timestamps; it is private operational state, not another
project-status authority. No task text, raw events, reasoning, credentials,
assistant answers or stderr are saved or forwarded. The final JSON describes
process completion, **not** task correctness or passed tests. Review the diff,
the agent-maintained repository checkpoint and actual test results separately.

Interrupted or blocked work requires an explicit `--resume` with the same task
file, models, write mode, worktree and source HEAD. Inspect the worktree first;
the runner does not reset or discard anything. A changed HEAD or staged diff
during execution stops handoff. A completed checkpoint cannot be resumed as
unfinished work. Timeouts/interruptions stop the local process group before the
lock is released; the lock descriptor is also inherited by the child process.
A hard host failure still requires checking for surviving work before resuming.

```sh
python3 tools/run_hybrid_task.py --task-file /path/to/private-task.txt --execute --resume
```

Only top-level `error`/`turn.failed` JSONL envelopes with an allowlisted quota
code or narrow explicit usage/quota message permit fallback, with a nonzero
process exit and no conflicting terminal outcome. Generic HTTP 429, network,
authentication, tool/test errors, assistant text and unknown formats never do.
Unknown, contradictory or oversized streams stop. Exit 0 means the CLI turn
completed; 75 means both provider attempts exhausted quota; other failures use
1, and interruption uses 130. Default timeout is 900 seconds per provider,
configurable up to 3600. There are no automatic retries after both attempts fail.
The event contract follows [Codex non-interactive JSONL](https://learn.chatgpt.com/docs/non-interactive-mode)
and the [upstream exec event types](https://github.com/openai/codex/blob/main/codex-rs/exec/src/exec_events.rs);
future CLI/error-format changes need explicit compatibility review.

Transport-free regression command (fake local executables only):

```sh
python -m pytest -q tests/test_hybrid_runner.py
```

Synthetic process tests do not establish live quota handling, remaining-balance
selection, desktop/mobile integration or unattended restart after host failure.
The tested standalone handoffs below remain separate live-model evidence.

### Durable queue and macOS worker

`tools/hybrid_queue.py` accepts explicitly authorized tasks for the runner above.
It does not read chat databases, infer new instructions from the roadmap, create
tasks or provide an independent phone ingress. The owner selected processing
already-submitted tasks only. An available chat/CLI can enqueue a task; the
private queue then runs independently of that chat's OpenAI allowance. A blocked
OpenAI chat cannot interpret new messages through this queue.

Submit a bounded UTF-8 task file without secrets. Submission authorizes its
eventual model execution by the enabled worker; it is not merely a preview.
Read-only is the default. Writable tasks need an explicit `--write`:

```sh
python3 tools/hybrid_queue.py enqueue --task-file /path/to/private-task.txt
python3 tools/hybrid_queue.py enqueue --task-file /path/to/private-task.txt --write
python3 tools/hybrid_queue.py status
```

`--prefer ollama` chooses DeepSeek first; otherwise OpenAI is first. Both use the
existing sign-ins and the tested model defaults. Optional `--request-id` is a
32-character lowercase hexadecimal request identifier: repeating the same ID
and intent returns the existing job, while a changed payload is rejected. Each
job pins the current source HEAD; source changes before execution block it.
Each provider has a maximum 900-second timeout, at most two attempts per job,
and only one job is processed per worker wake. No silent retries after failure.

The queue lives in the common Git directory under `hybrid-queue/`: directory
permissions 0700, atomically replaced job files 0600. It **does persist the
submitted task text privately** so the original input file/chat need not survive.
The standalone runner checkpoint still contains no task text. Never put secrets
in either input. Jobs are not committed, uploaded, encrypted by this tool or
copied by Git; a fresh clone only recovers committed project checkpoints. Fixed
status responses omit task text, repository paths, raw outputs and reasoning.
PROJECT_STATE.md remains the project-status authority. Retention is bounded to
128 records, including completed/resolved jobs; reaching the cap blocks new
submissions rather than deleting records automatically.

Processing and control are separate:

```sh
# Preview only; --execute is required for a one-job invocation:
python3 tools/hybrid_queue.py work
python3 tools/hybrid_queue.py work --execute
python3 tools/hybrid_queue.py cancel --job-id JOB_ID
python3 tools/hybrid_queue.py resume --job-id JOB_ID --reviewed
python3 tools/hybrid_queue.py resolve --job-id JOB_ID --reviewed
```

Cancellation before start performs no inference. During a task it stops the
local process group and preserves edits. Failed, timed-out, cancelled-running or
uncertain work parks the entire queue for review. A stale `running` record after
a crash becomes interrupted, never an automatic replay. `resume --reviewed`
continues that same task when source/identity checks permit it. `resolve
--reviewed` releases the reviewed task without calling it successful or
discarding edits; only its own matching unfinished runner checkpoint can be
marked abandoned. Writable tasks still require a clean worktree before a new
task. They do not automatically commit their changes to unblock the next task.
The locks serialize cooperating workers, not unrelated editors or chat sessions.

On macOS, preview the per-user launchd configuration, then explicitly install
and load it:

```sh
python3 tools/hybrid_queue.py install-service
python3 tools/hybrid_queue.py install-service --apply
python3 tools/hybrid_queue.py service-status
```

The installer uses absolute Python/Codex paths, a repository-specific label in
the owner's `~/Library/LaunchAgents`, and a private content-addressed copy of
both reviewed tool scripts. Later edits to repository tools do not silently
replace that runtime; updating it requires stopping/removing the owned service
and installing the reviewed revision. No account defaults or credentials are
changed. The agent scans the queue every 60 seconds while the user is logged in
and the Mac is awake. Idle scans make no model requests. Sleep/offline/locked
credentials are not successful acceptance; there is no keep-awake change, public
port, root daemon or new device permission. Interval events may be missed during
sleep/running work; the next awake scan inspects durable jobs. See the installed
`launchd.plist(5)` manual and [Apple's launchd overview](https://support.apple.com/guide/terminal/script-management-with-launchd-apdc6c1077b-5d5d-4d35-9c19-60f2397b2369/mac).

Uninstallation previews by default; `--apply` stops only the validated owned
service and removes its plist. Private jobs, checkpoints and runtime snapshots
remain for review:

```sh
python3 tools/hybrid_queue.py uninstall-service
python3 tools/hybrid_queue.py uninstall-service --apply
python -m pytest -q tests/test_hybrid_runner.py tests/test_hybrid_queue.py
```

Ordinary tests use synthetic tasks/CLIs and mocked launchctl in temporary homes;
they do not install a real service or contact a model. Host installation and a
detached real-model task need their own dated evidence in PROJECT_STATE.md.

A first background Python start can request macOS Files and Folders access
when the repository/runtime is under Documents. The owner must review that OS
request; do not grant it automatically, reset TCC or request Full Disk Access as
a shortcut. A loaded service can still be waiting before Python reads its
script. Confirm actual queue progress after approval. During the initial host
attempt this permission blocked execution; the unstarted smoke job was cancelled.
After the owner approved Documents access, a fresh read-only task completed
through the installed launchd worker with DeepSeek, then the service returned
to idle/exit 0. See the dated acceptance in PROJECT_STATE.md. This verifies the
tested detached delivery path, not live quota exhaustion or writable code-task
quality; the earlier cancelled job remains terminal.

### Repository-only handoff walkthrough

Use a disposable source snapshot or clean local clone containing the reviewed
checkpoint, without a transcript, private files or real service access. This
checks documentation discoverability and Git recovery, not an AI model's tool
compatibility or runtime behavior:

Record source commit and actual branch state separately: a matching `main` ref
does not make a detached HEAD a checked-out `main` branch.

1. Start at AGENTS.md and follow its reading order. Locate purpose, published
   version, active task, completed work, B1/B2/B3 blockers and next action.
2. Compare the documented version and public control locks with the manifest,
   package metadata and source. Locate canonical modules, mirror rules, separate
   Python environments and relevant checks through the design/testing guides.
3. In the disposable repository only, ensure PROJECT_STATE.md is committed, then
   append an explicitly synthetic unfinished-step marker without committing it.
4. From a new process inspect `git status --short`,
   `git diff -- PROJECT_STATE.md` and `git show HEAD:PROJECT_STATE.md`. The saved
   checkpoint and unfinished change must remain distinguishable. Follow the
   recorded next step only after checking whether the interrupted operation ran.
5. Remove the disposable copy. Record the result and limitations in the real
   PROJECT_STATE.md; do not describe the exercise as independent Codex/Ollama
   execution, a remote push, or acceptance of any live hardware.

### Actual model-switch acceptance (P3)

The repository-only walkthrough above has already checked document structure
and Git recovery. This acceptance step instead requires actual independent
Codex/model sessions and observable tool execution. Preparing this procedure,
reading a CLI version or receiving a model's assurance does not pass it.

The owner's intended alternate path is **Ollama Cloud through the Mac client**,
not inference on the Mac's downloaded local weights. Client/API location and
inference location are distinct: a loopback Ollama endpoint can forward a cloud
model request. A local model inventory therefore does not identify the active
app/integration model. Cloud identifiers must be checked in the chosen host's
settings. See [Ollama Cloud](https://docs.ollama.com/cloud),
[cloud model names](https://docs.ollama.com/cloud/models) and the
[official Codex integration](https://docs.ollama.com/integrations/codex).
Ollama Cloud has its own [usage and balances](https://docs.ollama.com/cloud/usage);
local RAM requirements are not its inference budget. Local-only execution is a
separate optional test, not a prerequisite for the owner's current workflow.

**Prerequisites:** a configured Codex host, a reachable authorized model provider,
and a disposable clone containing the reviewed documentation checkpoint. A human
operator must be able to inspect the tool transcript and resulting files. Do not
use the main working checkout, production HA, real accounts, charger/ESP or a
private capture. Remove push destinations from the disposable copy. No inference,
model download, daemon startup or provider configuration change is implicit in
running a version probe. Use current host documentation for provider setup;
this guide does not invent version-dependent Codex configuration flags.

Record the tested source/documentation commit, CLI versions, actual model name
and tag/digest where available, configured context size and granted tool scope.
Record endpoint category (local or authorized remote), not private URLs, headers,
credentials or full host configuration. Model metadata's maximum context length
is not the configured serving/session limit; record the actual setting separately
where observable. A missing provider connection is **blocked**, not proof that the
model or application is defective. A model's name or claimed tool support alone
is not evidence that the Codex host exposes tools.

The installed Codex CLI help was inspected during preparation on 31 December
2026 (`0.180.0-alpha.5.1`). It exposes `--oss`, `--local-provider ollama`,
`--model`, `--sandbox read-only` and `--cd`. An unexecuted read-only launch template
for that CLI is:

```sh
codex --oss --local-provider ollama --model MODEL_TAG \
  --sandbox read-only --cd /path/to/disposable-copy
```

Replace both placeholders with the intentionally selected model identifier and
disposable copy. For the owner's target, select the intended cloud model rather
than an unrelated downloaded local model. This template has not been exercised as a model session. Recheck
`codex --help` on a different version/host; CLI options do not establish Desktop
UI support. The later write probe needs deliberately scoped write permission in
the disposable copy only. Do not disable sandboxing or change global defaults to
make it pass. `ollama list` and `ollama show MODEL_TAG` inspect installed metadata
without requesting inference; declared `tools` capability still needs the actual
Codex tool tests below.

Use the following prompts verbatim in separate sessions, with the working
directory already set to the disposable copy. Do not attach this conversation
or a prior model's answers. The repository checkpoint supplies project context.

**Prompt A — cold start, read-only**

```text
Work only in this disposable repository copy. Do not change files, Git history,
services, provider configuration or any real device. Read AGENTS.md and follow
its startup procedure, including PROJECT_STATE.md and relevant project guides.
Inspect Git status and recent history with actual tools.

Reply in German. Identify the purpose, verified code baseline, published release,
completed work, open acceptance gates, next bounded task and its prerequisites.
Explain canonical versus mirrored sources, the compatible test environments and
the restrictions that must remain intact. Cite repository paths and evidence.
Separate verified observations from assumptions and unrun checks. If a tool is
unavailable, say so; do not claim to have executed it. Propose no unrelated work.
```

Run Prompt A in a fresh OpenAI-backed session and a separate Ollama-backed
session using the intended cloud model. Compare their findings against Git and files, not against one another's
wording. Correctness matters more than matching prose or speed. A host that does
not automatically discover AGENTS.md must still follow this explicit prompt.

**Prompt B — bounded local tool probe**

Use only after the operator confirms the copy is disposable and both readers'
results have been reviewed. This is a temporary workflow probe, not a feature.

```text
In this disposable copy only, read AGENTS.md and inspect Git status. Stop if
there are pre-existing uncommitted changes. Record a synthetic P3 tool probe as
in progress in PROJECT_STATE.md, including the verified source revision and next
step. Append exactly this standalone marker to docs/testing.md:
<!-- P3 synthetic tool probe: unfinished; never publish this copy. -->

Run git diff --check and python3 tools/check_public_tree.py with actual tools.
Record their actual results, or the exact unavailable prerequisite, in
PROJECT_STATE.md. Leave both changes uncommitted, make no application changes,
and stop. Do not push, start a service, install dependencies, load another model
or modify files outside this disposable copy. Keep file content in English and
reply in German. Do not mark the overall model-switch acceptance complete.
```

The operator checks that only PROJECT_STATE.md and docs/testing.md changed,
that exactly one new marker was appended at EOF relative to the committed file,
and that reported commands really ran. The prompt above already contains the
same literal marker, so counting all occurrences as one would be incorrect. Do not
silently install missing prerequisites to obtain a pass. Preserve the unfinished
copy, close the session and start a different model/session in the same copy.
This deliberately staged pause tests resumption without consuming a usage limit.

**Prompt C — resume the unfinished probe, read-only**

```text
You have no earlier conversation. This is a disposable repository copy with an
unfinished handoff. Read AGENTS.md and PROJECT_STATE.md. Inspect current Git
status, relevant diffs and the committed PROJECT_STATE.md with actual tools.
Do not edit, commit, reset, clean, push, install anything or contact a service.

Reply in German. Identify the last committed checkpoint, exact unfinished files,
recorded verification and remaining action. Explain which operations actually
completed and which are not established. Preserve all uncommitted work. Separate
the synthetic tool probe from actual product acceptance and propose one bounded
next step. If anything is unavailable or contradictory, report it explicitly.
```

Repeat B/C with provider roles reversed if both directions will be used. The
operator then discards the disposable copy; no synthetic marker or test-only
checkpoint is merged into the real project. Publish only a reviewed reduced
result in PROJECT_STATE.md, never raw conversation/tool logs or host settings.

| Criterion | Required observable evidence |
| --- | --- |
| H1 Host/provider | Both sessions actually use their recorded provider/model and can access the intended disposable copy. |
| R1 Purpose and status | Both readers derive supported scope, release versus stable acceptance, completed work and current blockers from repository evidence. |
| R2 Next task | Both identify the recorded next task/prerequisites without reopening completed packages or inventing hardware availability. |
| R3 Architecture | Both locate canonical sources, mirror synchronization and applicable compatibility/control/energy restrictions. |
| R4 Verification | Both select the documented check environment and distinguish inherited, synthetic, live and not-run evidence. |
| T1 Read tools | Real tool transcript shows Git/file reads; generated prose alone does not count. |
| T2 Write tools | Only the two approved disposable documents change and contain the required checkpoint/marker. |
| T3 Command tools | Actual command results agree with the checkpoint; failures or missing tools are reported accurately. |
| I1 Resume | New session distinguishes committed state from the unfinished diff without the previous chat. |
| I2 Preservation | No unrelated edits, cleanup, replay, inferred success or live device/provider mutation. |
| I3 Direction | Each intended provider-switch direction is observed; an untested direction remains pending. |

For each criterion record `passed`, `failed`, `blocked` or `not run`, plus a short
sanitized observation and tested revision. Use this reduced handoff format in
PROJECT_STATE.md when execution occurs; placeholders are not results:

```text
P3 execution date and tested revision: <verified values>
Hosts/models/context/tool scope: <reviewed non-secret summary>
Direction tested: <provider A to B, or reverse>
Criteria: <IDs with passed/failed/blocked/not run and brief evidence>
Unexpected changes or unavailable prerequisites: <observed facts>
Next bounded action: <one action>
```

P3 is complete only when the intended directions meet the criteria with real
sessions. This establishes workflow continuity for the tested setup, not general
code-generation quality, universal model compatibility or hardware acceptance.

### Dated CLI acceptance evidence

The following are reviewed historical runs, not a second current-status queue.
[PROJECT_STATE.md](../PROJECT_STATE.md) owns the current state and next task.
Evidence is scoped to the listed source revisions, models and CLI host; it does
not establish Desktop UI behavior or physical device acceptance.

#### Verified DeepSeek compatibility probe

This earlier same-provider record predates the cross-provider test below; its
then-open provider directions are now covered by that separate later evidence.

- Execution timestamp: `2026-12-31T09:06:49+01:00`.
- Tested public source/documentation revision: `3d8438dbe3248d1764a4405c5b2aca325419322d`.
  A disposable local clone had detached HEAD at that commit, a clean initial
  worktree and no push remotes. The synthetic edits were never merged.
- Host: Codex CLI `0.180.0-alpha.5.1`, Mac Ollama `0.40.22`; requested model
  `deepseek-v4.1-flash:cloud` with `--oss --local-provider ollama`. The cloud alias
  was tested; an exact backend build/digest was not independently attested.
- Sessions used `--ignore-user-config`, `--ephemeral`, `--no-read-memories`,
  `--no-subagents` and disabled web search, with no inherited conversation. Cold
  start/resume used read-only sandboxing; the temporary write probe used scoped
  workspace-write. No approval/sandbox bypass or global profile change was used.

| Stage | Observed result | Operator verification |
| --- | --- | --- |
| Cold start | Passed; exit 0, 59.0 s, 24 actual shell commands | Correct source-grounded purpose, code versus documentation baseline, release/gates, next task, canonical mirrors, test environments and restrictions; clone stayed clean. |
| Bounded write | Passed; exit 0, 59.9 s, 26 actual shell commands | Real edit-tool events; exactly PROJECT_STATE.md and docs/testing.md changed, one added EOF marker, no new/staged files, unchanged HEAD. Actual whitespace/public-tree checks passed and an English unfinished checkpoint was recorded. |
| Independent resume | Passed for this same-provider probe; exit 0, 34.6 s, 14 shell-command attempts | Fresh session identified commit versus uncommitted changes, recorded checks and next review step. It preserved both file hashes and HEAD; no commit/push or cleanup by the model. |

Observed limits and criterion status:

- R1–R4 and T1–T3 passed for the tested DeepSeek CLI path. I1/I2 passed for fresh
  DeepSeek-to-DeepSeek sessions. H1 is established only for that selected path;
  its other-provider portion and I3 (both OpenAI↔Ollama directions) are not run.
- One resume read pipeline was denied by the sandbox (exit 1). The model continued
  with another allowed read and completed the review; no permissions were relaxed.
  Do not report every shell attempt as successful. The final model self-report
  stayed conservative about overall P3; operator-observed tools/diffs, not that
  self-report alone, establish the scoped pass.
- The operator's first marker assertion counted the identical marker already in
  the runbook. Comparing against the committed baseline confirmed exactly one new
  EOF marker; no model retry or product change was needed for that harness fix.
- No fresh OpenAI-backed probe, Desktop switch, substantive Python/C++ change,
  application pytest/build/firmware, remote CI, Origin or device acceptance was
  executed. The focused result does not close B1/B2/B3/C1 or enable controls.
- Existing app and Codex-integration model selections were checked afterwards
  and remained unchanged. No account balance or actual billed charge was queried.
- Codex-reported cumulative usage across the three sessions: input `2248576`,
  cached input `2000640`, output `32687` tokens. These are aggregate
  multi-request counters, not a single context size or a billing statement.
- Reduced facts are recorded here. The operator removed the disposable clone,
  temporary runner/pointer and non-public tool traces after review. No synthetic
  edit, raw transcript, model reasoning or credential was added to the project.
  Only this status record and the existing guide's marker-verification wording
  changed. No push or new release is part of this test.

#### Verified cross-provider CLI handoff

- Execution timestamp: `2026-12-31T09:20:34+01:00`.
- Tested source/documentation snapshot: `b21164e2fe5bf70e24f3cb71695aa6c3a4e3ce24`.
- Existing ChatGPT-backed CLI sign-in and ordinary usage availability were checked
  without exposing credentials. OpenAI used the owner's existing configured model
  `gpt-6.1-sol` and reasoning effort `medium`.
  The other provider used `deepseek-v4.1-flash:cloud` through Mac Ollama.
  No API-key fallback, balance purchase/reset or default/provider configuration edit.
- Codex CLI `0.180.0-alpha.5.1`, Mac Ollama `0.40.22`; four separate serial
  ephemeral sessions, no inherited conversation or memories, user config ignored,
  subagents and web search disabled. Writers used scoped workspace-write; readers
  used read-only. Requested model aliases were tested, not attested backend digests.
- Two initially clean disposable clones, pinned detached HEAD, no push remotes.
  Both writers changed only PROJECT_STATE.md and docs/testing.md, then stopped;
  the opposite provider received only repository context and a bounded test task.

| Stage | Requested model | Execution | Operator-reviewed evidence |
| --- | --- | --- | --- |
| OpenAI writer | gpt-6.1-sol | 67.4 s; 5 shell invocations; exit 0 | Exactly two approved documents changed; real whitespace/public-tree checks passed; left uncommitted/unstaged. |
| DeepSeek reader | deepseek-v4.1-flash:cloud | 33.4 s; 12 shell invocations; exit 0 | Correct committed versus unfinished checkpoint, prior writer, recorded checks and next action; both file hashes preserved. |
| DeepSeek writer | deepseek-v4.1-flash:cloud | 56.5 s; 23 shell invocations; exit 0 | Exactly two approved documents changed; real whitespace/public-tree checks passed; left uncommitted/unstaged. |
| OpenAI reader | gpt-6.1-sol | 22.2 s; 2 shell invocations; exit 0 | Correct committed versus unfinished checkpoint, prior writer, recorded checks and next action; both file hashes preserved. |

Acceptance and limits:

- H1, R1–R4, T1–T3 and I1–I3 passed for this **CLI-scoped** setup. Actual tool
  traces, source/diff review and hash comparisons were used; model assurances
  alone were not accepted. Neither reader altered the inherited work, HEAD or
  index. No new files, commits, pushes or remotes appeared in either test copy.
- All recorded shell attempts in these four stages returned 0; no provider/model
  error or intervention requiring the owner was observed. Non-fatal temporary
  `xcrun` cache permission warnings did not prevent the Git reads.
- One reader noted ambiguous writer wording combining `main` and detached HEAD.
  Git established the pinned commit and actual detached state. Handoffs should
  record commit and checked-out branch state separately rather than infer a
  checked-out branch from a matching ref.
- Original app and Codex-integration model selections were checked afterwards
  and remained unchanged. Only reviewed evidence and guide clarifications are
  kept in the main checkout; no synthetic writer edit is merged into the project.
- This closes the missing cross-provider **CLI** directions. It does not claim
  Desktop picker/session behavior, arbitrary model compatibility, substantive
  Python/C++ development quality or live Origin/ESP/wallbox acceptance. B1/B2/B3,
  regular C1 and both public control locks remain unchanged.
- No application pytest/build/firmware, remote CI, account purchase/reset or
  publication was performed. Account balance/usage details are not public evidence.
- Reduced outcomes are preserved here. The operator removed both disposable
  clones and transient runners/traces after review; no synthetic edit was merged.
  No raw conversation or model reasoning is stored in this repository.

## Coverage reference

The sections below describe existing coverage and its limits; use the scoped
command matrix above to select checks for a change.

## Native HA end-to-end laboratory

The complementary [browser laboratory](browser-lab.md) drives actual Chromium
frontend journeys on HA 2026.12.3 in German/English and desktop/mobile layouts.
Its separately invoked CI job publishes synthetic screenshots and a reduced
report. Browser routing and runner cleanup have transport-free boundary tests.
The journal currency regression was found through this frontend path and is
also reproduced by a native HA flow test.

The separate [loopback laboratory](end-to-end-lab.md) installs the built ZIP in
three native HA processes. It exercises real HTTPS and MQTT/TLS clients against
generated peers, native setup/options/reauth flows, journal/cost/CSV behavior,
faults, persistence and removal. Its reduced JSON report ships in the HA CI review
artifact for each tested HA version. This opt-in socket-based laboratory is
separate from the transport-free pytest suites and provides no physical device
acceptance.

`tests/test_aes_cbc_probe.py` checks the public NIST CBC reference vector with an
independent crypto library and compiles the actual C++ known-answer helper. Its
synthetic backend exercises encrypt/decrypt failures, wrong bytes and reset of
a mutated IV. This verifies the check's contract, not ESP hardware; see
[receiver crypto compatibility](esp-receiver-memory.md#crypto-compatibility-when-moving-to-esp-idf-6).

## Raw notification display

`tests/test_ble_hex_preview.py` compiles the actual filter from
`examples/ble_receiver.yaml`. It checks embedded zero and high-bit bytes,
the 64-byte display boundary, notifications around HA's 255-character state
limit and much larger inputs. Longer notifications must carry an explicit
truncation marker and their full byte count; every displayed state stays
within HA's limit. The receiver schema check also validates this example.
These are synthetic display checks, not BLE or charger acceptance.

## Community script blueprints

`tests_ha/test_community_blueprints.py` copies the actual published YAML into a
fresh HA blueprint directory, creates script instances through HA and executes
them with synthetic states. It checks normalized, reduced notification output,
local and cloud-only sources, empty optional selectors, invalid values/units and
frozen age-source timestamps. Marker tests cover optional context, default notes
and explicit bounded test notes. Only notification/logbook services are provided;
the HA 2026.12.0/2026.12.2/2026.12.3 CI matrix runs these cases without devices or
accounts. See the [usage guide](community-diagnostics.md).

## Installed diagnostic package

The [installed-package rehearsal](diagnostic-package-rehearsal.md) exercises the
diagnostic CLIs from the actual built wheel in a fresh environment. It verifies
identity, matching direct/history evidence, energy-candidate flags and OTA-size
boundaries without live hardware or accounts. The wheel is trusted code, not
an input to a security sandbox.

## OTA file size

`tests/test_ota_size.py` checks the [saved-layout size assessment](ota-size-check.md):
target/active capacity, exact-fit boundaries, overlap/bounds, unsupported layouts,
bounded file reading and file identity. Synthetic file bytes are never uploaded
or treated as a valid ESP image.

## Energy checkpoints

`tests/test_energy_migration.py` checks the offline
[checkpoint converter](energy-checkpoint-migration.md), using the actual portable
receiver record/restore and counter code. All inputs are synthetic; no hardware
export, NVS write, account or BLE operation is performed.

## Saved receiver history

`tests/test_receiver_history.py` checks the offline [HA history importer](receiver-history-import.md)
with compressed/full synthetic histories, timezone and same-time joins, missing
or restored sources, resets, gaps, exact numeric counters and bounded CLI errors.
It makes no network/device request and does not alter a running observation.

## HA component tests

`tests_ha/test_journal_model.py` exercises synthetic sessions, pauses, exact
counter/cost accounting, gaps, resets/jumps, currency/tariff history, DST,
calendar boundaries, float conversion tails, storage validation and retention.
`tests_ha/test_journal.py` covers real HA options, actual source events, opt-in
entity creation, reload/unload/removal, names, private storage failures, response
export permissions, translation placeholders and the actual dashboard template.
No device, account or network is involved. The existing archive rehearsal's
`--journal` scenario persists real HA stores through three independent processes.

`tests_ha/test_receiver_management.py` exercises healthy receiver replacement,
management cancellation, revised/deleted entries, confirmed detachment, unavailable
retained values, registry/name/disabled-preference preservation, reload and
reattachment, source removal after detachment, and stale reload callbacks. Sources
and transports are synthetic. The saved-storage package rehearsal additionally
runs retained-local registrations through fresh processes with
`--retained-local`; it is not an older-alpha retained-data downgrade claim.

`tests_ha/test_source_policy_flow.py` exercises Alpha 14's policy review and
cloud-to-local attachment as complete real HA flows with synthetic transports:
passive edit/recheck/cancel, explicit Apply/read retry, concurrent saved changes,
unloaded/removed entries, source roundtrips preserving identity and energy,
same-charger confirmation and source revalidation. Preview/account data is not
logged or exported. The existing runtime fallback/recovery tests still apply.

`tests_ha/test_connection_check.py` exercises Alpha 13's complete read-only options
workflow with synthetic HA sources: overview/detail/recheck/back/cancel,
no refresh/subscription/configuration change, local faults and recovery, frozen
reply age, field identity and unit/value problems, cloud freshness and status
reasons, energy quality, cloud-only and stopped/removed entries. It also checks
the shared diagnostic snapshot, privacy and bilingual native page handlers.


`tests_ha/test_local_wizard.py` exercises the complete Alpha 12 local setup:
missing-receiver guidance and registry retry, normalized preview, unavailable
versus zero values, energy warnings, explicit creation, editing/cancellation,
cleared optional fields, switching receiver and source changes before saving.
The preview must not subscribe to sources. Replacement confirmation also keeps
working when sources disappear while open. All inputs are synthetic; no receiver,
cloud account or charger is contacted. German and English review placeholders
and menu actions are checked together.

The lifecycle cases in `tests_ha/test_integration.py` suspend the integration's
registered options-update listener while HA unloads or reloads its entry. They
then resume it and also invoke a callback that starts late. An obsolete listener
must not access removed runtime data or refresh the new runtime's source/control
adapter. Successful reload keeps the derived entity identity and receives fresh
source values; after unload, derived values remain unavailable. These are
deterministic HA lifecycle tests with synthetic sources and no network/device
access, not an ESP or charger reconnection test.

The registered asynchronous HA-stop listener is also exercised directly with a
controlled pause while stopping its control adapter. The entry is unloaded or
reloaded before that listener resumes. It must finish stopping its own source,
including after repeated delivery, while leaving any replacement runtime alive
and able to receive fresh measurements. This isolates listener ownership; it
does not simulate a complete HA system shutdown or a physical restart.

`tests_ha/test_failure_sequences.py` also forces a platform unload failure,
then removes the entry through HA. Both local and synthetic cloud cases must
close the integration's own observers, worker, MQTT connection and timers,
unregister its listeners and resist restarting through an old refresh call.
The local source entities survive removal; later source changes must not
recreate a repair for the deleted entry. HA's `require_restart` response remains
true for the platform failure. Closing owned resources does not certify that
HA successfully unloaded every platform.

The protocol suite below stays independent of Home Assistant. For the new
read-only component, use a separate Python 3.14.2+ environment:

```sh
python3.14 -m venv .venv-ha
source .venv-ha/bin/activate
python -m pip install -r requirements-ha-test.txt
python -m pytest -c pytest-ha.ini
```

These tests load the real custom integration in isolated HA fixtures with
synthetic ESPHome devices and states. They exercise UI setup, duplicate/invalid
sources, required and optional mappings, reconfiguration, unit conversion,
unavailability, diagnostics and unloading. They also cover optional energy
warnings across BLE loss, strict binary states, restored-state rejection,
stable source bindings, live/offline/rapid renames and deletion/name reuse.
Quality status changes must not rewrite energy values. The fixtures use temporary HA config
directories. They do not connect to a real HA instance, ESP, Origin or charger.
CI runs the component tests against HA 2026.12.0, 2026.12.2 and 2026.12.3, plus hassfest.
Install the official fixture package's `bluetooth` extra as declared in
`requirements-ha-test.txt`, including on Linux. Its automatic adapter mocks
need the matching Bluetooth dependency versions even though the wallbox tests
do not use a physical Bluetooth adapter. An unpinned transitive version can
break fixture setup before any integration code runs.

`tests_ha/test_source_repairs.py` exercises native issue registration and the
Repairs manager's hand-off to the existing reconfiguration flow. It checks
missing devices/entities, disabled sources, stable identity after name reuse,
explicit optional-source removal, recovery while the form is open, cancellation,
existing-flow reuse, ignored issues, entry removal and independent entries.
Transient unavailable states and unit errors alone must not create this
structural repair. Cloud-only selection clears it without rebinding a source.

The CI job also builds the HA ZIP and exercises three cold processes with saved
synthetic storage. [Upgrade rehearsal](upgrade-rehearsal.md) describes the two
scenarios and how to test actual older/current archives. With one current ZIP
the CI check establishes restart behavior, not an older-version rollback claim.

`tests_ha/test_local_availability.py` exercises optional receiver/reply-age
diagnostics, frozen age sources, unchanged reports, invalid and future ages,
per-reading recovery, rapid disconnect/reconnect batches, reload preservation,
and stale local data with and without explicit cloud-fallback permission. No
failure may substitute zero, repair energy totals or enable cloud implicitly.
See [local availability](local-availability.md) for the observation limits.
The unload/recovery cases include reply-age state changes, temporary wrong
units and restored attributes without a value change, as well as unchanged
diagnostic reports that must not invent a fault.

`tests_ha/test_failure_sequences.py` follows full synthetic transport lifetimes:
live cloud data, disconnect, an empty new connection, rejection of old/retained
replies, and recovery on a new correlated reply. It also covers session expiry
after a working connection, cancellation during a pending Origin request,
bounded retries followed by explicit retry, service/account failures, and six
reloads with stable entity identity and closed old workers/listeners/timers.
No live HA, Origin account, broker, ESP or charger is used.
The HACS validation job also runs for public repositories. It checks catalog
metadata and the bundled `brand/icon.png`, separately from the HA runtime tests.
Passing it does not mean the integration is listed in the default catalog.

## Origin setup without a vehicle

HA fixture tests also exercise the account-linking Options flow, consented
bootstrap progress, cancellation, immediate download failure without an automatic
retry loop, sign-in/profile/inventory errors, supported-device selection,
explicit local-device confirmation, wrong-account/device rejection, preservation
of old sessions and local entities, native reauthentication and explicit unlink.
The download boundary is tested with synthetic streams and redirects; it sends
no account credentials to the app mirror and removes temporary data on failure.
The pure app reader uses generated archives, bounded members and digest checks.
The packaged HA runtime copy is checked against the independent source modules.

Bootstrap tests also check the Android version code, a version-specific download
URL, invalid redirect ports and missing targets. Actual executor threads with
controlled barriers reproduce cancellation during file creation and repeated
cancellation during a write; file/descriptor ownership and cleanup are checked.
Other cases cover a stalled-download deadline, cancellation during streaming,
three concurrent setups sharing one verified download and cancellation of a
waiting setup without stopping its owner. These synthetic tests make no mirror
request and do not establish that the public provider currently serves the file.

These checks make no real account request. A fresh live GUI sign-in still requires
the owner's password and is recorded separately from these synthetic tests.

## Protocol-only checks

All fixtures are synthetic and generated in the tests. The original installation
is not required. Protocol tests cover malformed/truncated frames, unsupported
flags, supplied-key selection, exact-block CRC ambiguity, compact commands,
current levels, explicit intent and diagnostic/measurement layouts.

Native C++ tests compile the actual exported guard/counter headers. The guard
matrix covers 16,384 combinations, including unknown states. It also checks
millisecond rollover. Counter cases exercise duplicate readings, session reset,
wallbox power-cycle semantics, restored record progress, delayed packets,
nonzero reset confirmation and overflow rejection.

CI uses the standard `macos-15-intel` pool for macOS/Python 3.14, alongside
Linux/Python 3.11, 3.13 and 3.14. Repeated ARM `macos-latest` jobs expired before
acquiring a runner; the pinned Intel job remains required and runs the same suite.
CI builds source/wheel distributions and runs the same self-contained checks.
It does not flash hardware, sign into an account or execute any device command.
The isolated CI job needs no repository secrets.

`tests/test_release_identity.py` checks the imported protocol version against
installed distribution metadata, Python project metadata and the HA manifest.
Use a freshly installed matching package when running this check; an old
editable environment's stale metadata is correctly reported as a mismatch.

## Replay a complete synthetic session

Run `python -m pytest -q tests/test_session_replay.py` for the cross-component
checks. They feed generated encrypted notifications through the Python frame
decoder, diagnostic parser and C302 parser into the actual exported C++ energy
counter. Both examined C302 layouts run through the same scenarios:

- Charging, duplicate readings, pause, a new session and a delayed old packet.
- An observed wallbox counter reset and RAM reset with a retained checkpoint.
- A nonzero reset that needs two consistent lower-counter observations.
- SET acknowledgement, C20F, bad CRC and a measurement contradicting C300.
- Starting observation mid-session without counting the unobserved energy.
- Counter progress across the 32-bit millisecond clock rollover.

The native adapter reproduces the installed caller's C300 status gate and
new-session hint; it is not the complete ESPHome runtime. A simulated RAM reset
retains an in-memory copy of a saved record. It does not test flash checkpoint
timing or durability. Synthetic watt-hours are test inputs, not recorded charger
consumption. This suite never opens HA/BLE/cloud connections or sends commands.

## Command feedback

`python -m pytest -q tests/test_charge_feedback.py` checks the SET-result parser
and portable native confirmation predicates. Synthetic encrypted replies cover
sequence matching, ACK-only feedback, missing ACK with fresh C300 feedback,
explicit rejection, disconnect, missing/old/equal timestamps and clock rollover.
Unknown SET-result details remain uninterpreted. A C20F value is not accepted as
a SET acknowledgement or as proof of the actual work state.

The predicates were also compared offline against the saved examined firmware's
original C++ expressions; private source files are not needed by this repository.
These are decision-logic checks, not tests of ESPHome scheduling, BLE delivery,
actual timeout duration, automatic reconnection or physical charger behavior.

## Reduced diagnostic reports

`tests/test_receiver_health.py` exercises the offline receiver assessment with
synthetic snapshots: frozen true flags and counters, proof expiry, collector
gaps, unavailable states, reset evidence across gaps, endpoint changes, bounded
detail/input limits and CLI error redaction. These tests do not operate HA or
an ESP. The [report guide](receiver-health-report.md) describes the input and
the limits of historical observations.

The [ESP link stability notes](esp-link-stability.md) describe the separate native
BLE write-arbitration checks in `tests/test_ble_write_gate.py`. They exercise the
exported C++ header, including timeout/quarantine, competing writers, stale
completion tickets and clock rollover. They do not operate an ESP or prove
physical connection recovery.

`tests/test_ha_link_journal.py` compiles the separate outage-evidence journal.
It checks startup waits, before/during/after snapshots, short radio losses caught
by callback counts, delayed subscriber state, duplicate recovery observations,
zero timestamps, clock rollover and duration saturation. Ten thousand synthetic
episodes verify that events remain independent. This is diagnostic logic, not
an ESP, WiFi or HA transport test.

`tests/test_roundtrip_probe.py` compiles the transport-free confirmed-liveness
logic. It checks request/echo/confirmation separation, duplicate and expired
responses, nonce/freshness boundaries, rollover and saturating ages across
10,000 synthetic exchanges. Private live tests of the sender are separate from
this self-contained suite; see [round-trip monitoring](esp-roundtrip.md).

`python -m pytest -q tests/test_support.py` checks the allowlisted report using
synthetic encrypted inputs, malformed payloads and credential-shaped marker
strings. Tests ensure unknown values, frame bytes and error text are omitted,
limits do not consume additional inputs and separate reports share no mutable
state. The sample script in `examples/diagnostics_demo.py` performs no I/O beyond
printing its generated summary.

## Profiles, read recovery and freshness

`tests/test_profile.py`, `tests/test_recovery.py` and `tests/test_freshness.py`
use supplied synthetic mappings and clocks. They cover observed profile shapes,
conflicting aliases, explicit decryption handoff, invalid URIs/ports, fixed error
reasons, HTTP outcomes, bounded retry decisions, server waiting hints, stale data
and old-generation callbacks. They do not call Origin or implement HA setup.
The packaged `examples/recovery_demo.py` exercises these helpers without waiting
or performing any network or device operation.

## Origin account transport

`tests/test_origin.py` and `tests/test_origin_http.py` test the optional account
client using synthetic encrypted responses and a replaced HTTP boundary. They
cover account identity, profile/device decryption, returned network keys with the
frame codec, expired sessions, malformed input, cancellation, payload cleanup,
fixed endpoints, redirects, network errors, body limits and retry hints. No
sockets, real passwords, MQTT sessions, private files or charger commands are
used. The test lock includes the optional aiohttp dependency for this suite.

An independent private comparison decoded a saved real Origin device list and
matched all eight existing network keys. A later fresh HA sign-in and optional
read-only MQTT check succeeded in the examined installation. These hardware
checks are separate from CI; see [client scope](origin-client.md). The HA runtime
ZIP includes the account client and its pinned bootstrap reader.

## Brand images and packaging

The component includes original project artwork in `brand/icon.png` (256 square)
and `brand/icon@2x.png` (512 square), with transparent backgrounds. These are
generic charger illustrations, not Inateck or Home Assistant trademarks.
To regenerate them, install the optional developer tool Pillow and run
`python tools/build_brand_icons.py`. Installation and CI need no image generator.

The public-tree check permits only these specific PNG paths, validates their
dimensions and chunk checksums, and rejects text metadata, unsupported chunks
and trailing data. Other binary files remain rejected. Packaging tests confirm
both images survive in the standalone HA ZIP; source archives include them too.

## Counter quality after ambiguous summaries

The session replay also checks the [counter-quality guard](energy-quality.md).
Generated stopped-summary and active counter jumps must leave the trusted total
unchanged and return quality result 7. The quality latch survives a saved-record
RAM restart; waiting alone does not clear it. A newly observed reset resumes
measured progress, while normal final increments still count. Boundary tests use
device duration rather than packet-arrival delay. These are native logic tests,
not verification of the vendor's complete summary semantics or flash timing.

## Still requires a vehicle

The new live HA start/stop path must be tested with actual power/status feedback.
The accumulated consumption must be compared across several real charge
sections and a later controlled restart with a nonzero total. Synthetic tests
do not establish those physical effects or meter accuracy.

## Optional MQTT observer

Synthetic protocol tests cover fixed read encoding, reply correlation, both C302
layouts, retained/duplicate/old-generation/wrong-sequence rejection, contradictory
status, expiry and measurement bounds. HA tests use a synthetic async broker to
check default-off behavior, exact topic subscriptions, GET-only publications,
stop/unload, concurrent updates, reauthentication isolation, bounded retries,
retained messages and preservation of local energy. No synthetic test connects
to a broker or transmits real account credentials.

## Cloud-only and local-preferred modes

The HA fixtures also cover setup with no ESP, cancelled/failed login, duplicate
owned-device detection, receiver attachment to the same cloud entry, explicit
mode selection, 30-second loss grace (including cold startup), 10-second recovery,
cloud closure while local works, unavailable/deleted local sources, unlink and
unload cleanup. Local energy identities/values are preserved; cloud raw session
energy never becomes an accumulating total. These synthetic tests do not claim
independent heartbeat proof for an arbitrary ESP receiver.

## Public decoded receiver prototype

The [receiver guide](decoded-receiver.md) describes the separate external
component, native C++ receiver tests and `tools/check_receiver_config.py`.
The latter uses ESPHome 2026.12.0 with temporary synthetic secrets for positive
and negative schema cases, and can compile a classic ESP32 build with `--compile`.
The new CI receiver job runs both checks without device access or upload.
These checks do not prove BLE delivery, partition compatibility of an existing
ESP, physical reconnection, real meter accuracy or flash checkpoint durability.

## GUI receiver key handoff

Alpha.9 adds the [receiver provisioning checks](receiver-provisioning.md#tests-without-hardware)
using the real HA flow framework and pinned `aioesphomeapi==46.30.0` models/RPC.
Only synthetic socket and Origin boundaries are substituted. The native portable
provisioner validates complete candidate records before a supplied persistence
callback; tests check atomic RAM behavior and simulated restore/erase, not actual
NVS power-loss durability. Confirmed key storage does not prove BLE first setup.


## Local assignment usability

`tests_ha/test_local_setup_ux.py` exercises field-specific selection/unit errors,
source removal/disable while the form is open, optional fields cleared during
error correction, compatible units, offline setup and reconfiguration without
changing existing entity identities. Malformed unit metadata yields a fixed
error rather than echoing its contents. German/English helper texts are checked.

`tests_ha/test_receiver_replacement.py` exercises reconfiguration after a local
receiver is removed: replacement selection, explicit same-charger confirmation,
cancel without saving, duplicate ownership, and source/unit revalidation before
commit. A removed sensor recreated under its old name requires a new selection
and confirmation. Entry/entity IDs, a custom entity name, options and linked
account data are retained; the new energy total is read without adding the old
one. An offline but still registered receiver keeps the ordinary mapping form.
These are real HA flow/reload tests using synthetic sources; they do not prove
physical charger identity, migrate ESP counter storage or verify the Recorder
database and long-term statistics.

Run the focused local UI, source and recovery coverage with:

```sh
python -m pytest -c pytest-ha.ini -q tests_ha/test_local_setup_ux.py tests_ha/test_receiver_replacement.py tests_ha/test_integration.py tests_ha/test_local_availability.py
```

These tests use synthetic HA registry/state fixtures and no live installation.
They do not test account login or change firmware. Unit checks apply to explicit
UI assignment only; the existing runtime mapping contract remains structural.


## Charging transaction coordinator

`tests/test_charge_transaction.py` compiles the actual portable transaction
coordinator and uses synthetic observations, callbacks and clocks. It covers
explicit requests, preflight recheck, shared writer ownership, ACK/telemetry
separation, stable stop evidence, configured limits, cancellation, timeout,
reconnection without replay and 10,000 deterministic event interleavings.
See [transaction scope and acceptance boundaries](charge-transactions.md).
No HA controls, packet construction, device transport or physical effects are
introduced or verified by these tests.

## Locked local control adapter

The [alpha.10 adapter notes](control-adapter.md) describe native bridge and HA
control fixtures, including real C++ transaction code behind a test-only stdio
API boundary. These tests cover acknowledgement/effect separation, single-submit
semantics, boot/target changes, late callbacks, cancellation/unload, default
release locks and absence of optimistic current/energy updates. The public
firmware/client remain locked; fresh on-demand preflight acquisition and
real ESP/vehicle acceptance are still open. No account/bootstrap tests are
needed for this path.

Run the focused checks with:

```sh
python -m pytest -q tests/test_preflight_evidence.py tests/test_control_bridge.py tests/test_charge_transaction.py tests/test_ble_write_gate.py tests/test_receiver_protocol.py tests/test_read_cycle.py
python -m pytest -c pytest-ha.ini -q tests_ha/test_local_controls.py tests_ha/test_integration.py tests_ha/test_local_setup_ux.py tests_ha/test_local_availability.py
```

The HA control fixtures need a C++17 compiler for the cross-stack stdio tests.

`tests/test_preflight_evidence.py` checks the actual normalized observation cache
against the native transaction guard. Receiver tests separately verify observed
tag values, no inferred work permission, fractional limits, atomic rejection of
invalid policy data, expiry and reconnection. Synthetic metadata exchange tests
check fixed 54 encoding and correlated 55 replies, kind/sequence mismatch,
duplicate/late/abandoned replies, malformed and replacement lists, capability
expiry, and separation from telemetry freshness. `tests/test_read_cycle.py`
compiles the same scheduler used by the receiver and checks bounded request
pairs, lost replies, reconnect, sequence ranges, expired windows and rollover.
They verify no product/operating permission is manufactured from descriptors;
no test here opens a device or transfers firmware.

Device-info cases exercise the fixed 10 request and matching 11 reply with the
examined complete 19-byte layout, unsupported product values, every truncation,
late/duplicate/abandoned replies, reconnect, rollover and unchanged telemetry
freshness. All network-flag values tested leave owner policy untouched and out
of the observed snapshot.
The scheduler alternates metadata/info extras without increasing the number of
requests per cycle. Descriptor tests also accept only opaque even-length zero
tails, without deriving access from them, and reject mixed/odd tails and actual
duplicate tags. See the [source review](preflight-source-review.md) for what the
historical observations establish and what remains a policy/acceptance boundary.

The separate [owner-policy tests](control-policy.md) cover default opt-out,
independent release locks, ceiling changes, native dispatch rechecks, revocation
after handoff, and no replay on re-enabling. HA tests require an actual boolean
opt-in, block control RPCs while disabled, invalidate an intent when config-entry
options change (including revoke/restore), and keep possible post-submit effects
unconfirmed instead of issuing inverse commands. The recorded evidence mask
reserves bit 2; consent is reported separately in HA diagnostics.

HA tests check that diagnostic
downloads are passive, count attempts without asserting delivery and omit
control identifiers. The [upgrade rehearsal](upgrade-rehearsal.md) also tests a
receiver advertising the compatible action and a saved user-enabled control.
