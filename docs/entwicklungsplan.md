<a id="verbindlicher-entwicklungsplan"></a>

# Detailed development plan and acceptance evidence

This file owns work-package definitions, acceptance/stopping criteria and dated
implementation evidence. [PROJECT_STATE.md](../PROJECT_STATE.md) is the sole
current-status and next-action authority; [AGENTS.md](../AGENTS.md) defines agent
startup/checkpoint rules. [Architecture and decisions](integration-plan.md)
explains the implementation. The historical filename remains for stable links.

English consolidation: 31 December 2026. Original planning baseline: `fdf50aa`,
integration `0.1.0-alpha.11`; the earlier header's Alpha 16 is historical.
Publication and current version are recorded in PROJECT_STATE.md. This plan
superseded the old topic-based roadmap as the order of product acceptance work;
technical guides remain supporting evidence.

<a id="1-das-nächste-produktziel"></a>

## 1. Next product objective

**A new user can install the integration through a GitHub link in Marketplace
and reliably read the examined Inateck VCS-Z4-22S.**

Two paths belong to this objective: Origin without an ESP, and a public ESPHome
receiver. After deliberate setup, the local path should work without ongoing
cloud use. The wallbox itself may independently use manufacturer services.

The first regular version is targeted as **0.1.0, read-only**. This is a target,
not an already granted acceptance. Start/stop and current changes require
separate acceptance. General catalog inclusion is unnecessary for this objective.

Success means installation, setup, actual fresh measurements, reconnection and
understandable error handling work without private developer files. Broker
login, a green BLE icon or passing simulations alone do not establish that.

<a id="2-belegter-ausgangsstand"></a>

## 2. Recorded planning baseline

This is the initial planning snapshot, with the Origin result updated through
29 December. Unverified items and test totals below describe that snapshot, not
current status; later A1/A2 and release results are in their dated records and
PROJECT_STATE.md. Do not reopen completed work from this historical table.

| Area | Already present at the planning baseline | Not yet established in that snapshot |
| --- | --- | --- |
| Distribution | Public repository, Marketplace link, manifest, images, license, instructions | Real first installation through Marketplace in clean HA |
| HA | GUI, local mapping, source selection, repairs, diagnostics, stable entity bindings | Complete first-user sequence with real devices |
| Tests | 479 HA cases; target matrix 2026.12.0/.2/.3; 1,234 Python/C++ cases; synthetic upgrade/rollback | These results do not establish real operating acceptance |
| Origin | Fresh preparation, real GUI sign-in, device selection and broker connection passed on 29 December | Actual new device replies and real measurement verification |
| Public ESP | Firmware builds; mapping/provisioning implemented and synthetically checked | This exact image not yet accepted against the real wallbox |
| Private ESP | Individual real read/current/start/stop tests passed | Recurring failures not fully explained; no passed uninterrupted 24-hour record |
| Charging control | Adapters/tests prepared; independent release locks active | Public preflight and physical control acceptance |

All workflows on `6b26adb` passed. During the original plan reconciliation on
documentation-only `fdf50aa`, HA had passed while protocol/ESP checks were still
running or queued. This is dated evidence, not an evergreen CI badge.

The owner reported wallbox and ESP unavailable during that planning period.
Hardware work was blocked, not replaced by more simulations or repeated polling
of powered-off devices. Availability must be confirmed again for a new test
window; this documentation consolidation did not recheck devices.

<a id="3-reihenfolge-und-abhängigkeiten"></a>

## 3. Order and dependencies

`A1 first installation → A2 fresh Origin access → B1 cloud readings →`
`B2 public ESP → B3 stability → C1 regular read-only release`

A0 improves the workflow once. D1 charging control and D2 catalog inclusion are
later packages. A demonstrated defect interrupts this order only for its fix;
afterwards return to the failed acceptance point. PROJECT_STATE.md records which
of these gates are already complete.

**Decision, 28 December 2026:** At the owner's explicit request for a larger
package during the device pause, L1 was brought forward: complete the existing
local first-user path as one coherent wizard. It needs neither fresh Origin
access nor hardware. It replaces no real acceptance and opens no new protocol
or cloud-research branch.

Budgets below cover a first attempt, not delivery promises. Unknown failures
need separate assessment.

| ID | Priority | Outcome | Prerequisite | Initial budget |
| --- | --- | --- | --- | --- |
| A0 | P0, once | Scoped CI and maintained working state | No hardware | 30–45 minutes |
| A1 | P0 | Real Marketplace installation evidence | Separate HA instance, GitHub connection | 45–60 minutes |
| L1 | P1, brought forward | Guided local setup with checked reading preview | Synthetic HA sources; no devices/accounts | One coherent software package |
| L2 | P1, brought forward | Operation/self-diagnosis in existing HA flow | Synthetic HA sources; no devices/accounts | One coherent software package |
| L3 | P1, brought forward | Source review and confirmed cloud-to-local mapping | Synthetic HA sources; no devices/accounts | One coherent software package |
| L4 | P1, brought forward | Complete receiver lifecycle preserving history binding | Synthetic HA/storage checks; no hardware | One coherent software package |
| L5 | P2, optional brought forward | Local journal with energy, dated prices, costs and CSV | Synthetic HA/storage checks; no hardware | One coherent software package |
| A2 | P0 | Fresh Origin setup or precise demonstrated blocker | Clean test instance; owner sign-in if needed | 30-minute diagnosis, then decision |
| B1 | P1 | Real cloud measurements through the public path | A2, wallbox powered; no car/ESP | 45–60 minutes |
| B2 | P1 | Public ESP firmware actually configured | A2, ESP/wallbox; USB if needed | 90–120 minutes |
| B3 | P1 | Targeted recovery and operating stability | B2, fixed setup | 60–90 minutes active plus 24-hour observation |
| C1 | P1 | First regular read-only release | A1/A2/B1/B2/B3 passed | 60–90 minutes |
| D1 | P2, later | Publicly accepted charging control | Stable basis, public preflight, car | Separate prepared test window |
| D2 | P3, optional | General catalog discoverability | Suitable published release | Short submission; external review time unknown |

**Further owner request:** L2 followed L1 as a coherent operating package:
explain existing observations inside HA settings and connect them to diagnostic
downloads. It remains independent of devices/fresh Origin access; physical
acceptance requirements remain unchanged.

<a id="4-arbeitspakete-mit-abnahme-und-stoppregel"></a>

## 4. Work packages, acceptance and stopping rules

<a id="a0--arbeitsaufwand-begrenzen"></a>

### A0 — Bound development effort

Split CI triggers by change scope. Documentation changes should not compile ESP
firmware. Receiver/toolchain/shared-protocol changes must retain relevant checks.
HA, release/packaging and shared changes must not silently escape necessary
verification. Retain manual full-suite dispatch.

**Acceptance:** Document change classes and checks; verify documentation-only
and relevant-code examples. Remove no test content. Keep one current-state record
(now PROJECT_STATE.md); do not implement another project-management application.

**Stop:** No further CI optimization after 45 minutes; A1 matters more than a
perfect pipeline. The original plan itself did not execute this package.

**Evidence, 27 December 2026:** `5b59006` and `5729687` split workflows.
Eighteen representative path cases plus the native HA bridge dependency were
checked; push/PR filters matched and all four manual triggers remained.
Repository validation, HA, Python/native and ESPHome passed on `5729687`.
The first Marketplace fetch returned no content for unchanged `hacs.json`; the
same public URL subsequently returned HTTP 200 and valid JSON. The bounded
rerun passed without schema changes or ignored checks. See [CI](ci.md).
Documentation-only push `b0ab46f` then started only Repository validation and
passed; no HA/protocol tests or ESP compile ran for that push. A0 completed.

<a id="a1--einen-echten-neuen-nutzer-nachstellen"></a>

### A1 — Reproduce a real new-user installation

Use a separate HA instance without an existing Inateck installation, private
files or Origin cache. Do not clear production HA. Record the source commit.
Add the GitHub link through Marketplace, install and open configuration. Record
UI language, chosen source and installed version. Check normal reload/restart
and removal once.

**Acceptance:** Runtime files come from the repository; no shell copying,
installed developer package or private imports. The form opens without import
or dependency errors. Removal preserves ESPHome sources. Record environment,
commit and outcome.

**Stop:** Reproduce/fix an installation fault specifically. Do not redesign
login, firmware and distribution together. A fixture/ZIP rehearsal is not a
passed real Marketplace UI path.

**Evidence, 27 December 2026:** The [real installation probe](marketplace-install-test.md)
passed: GitHub link, installation on `2e90308`, wizard, restart, Marketplace
update to `952ba7f`, second restart/wizard and uninstall. A registry compatibility
warning found in the probe was fixed and disappeared in the updated real process.
Local GitHub test access was removed and the instance stopped. A1 completed
installation/removal, not B1/B2 data-source acceptance.

**Targeted follow-up:** Marketplace hid the README warning about unconfirmed
cloud first setup. That distinction belongs outside the installation exclusion
in the visible description. German/English setup text explains installation,
existing local sources and then-unconfirmed fresh setup separately; no new
source or device acceptance was granted.

This follow-up completed in `5bc5846`: warning outside both README exclusions,
feature table clarified and four descriptions adjusted; menu/flow unchanged.
Existing 60 setup/mapping cases passed on HA .0/.3, plus 1,234 Python/C++ cases.
Repository/Marketplace/hassfest, full HA matrix and Python/native CI passed.
Verification used sources/structure and existing tests; no new live GUI probe
was claimed as extra evidence.

<a id="l1--lokale-einrichtung-für-neue-nutzer-fertigstellen"></a>

### L1 — Complete local first-user setup

**User objective:** Explain prerequisites, select an existing receiver, inspect
its mapped readings and deliberately create the entry. Correct errors within
the same wizard.

**Alpha 12 scope:**

1. Local entry remains visible without an ESP; preparation explains requirements
   and Continue rechecks HA's device inventory.
2. Sensor assignment leads to a preview of power, current/limit, voltage,
   temperature, session/total energy and reply age in runtime units. Missing
   readings remain distinguishable from zero.
3. Separate explanations for unavailable required sources and reported energy
   issues. Edit mapping, choose another receiver, recheck and explicitly save
   are complete wizard paths.
4. Revalidate source identity, units and receiver ownership before saving.
   Existing confirmed replacement uses the same preview; saved data and entry
   version remain compatible.
5. German/English UI, complete HA flows, guide, version metadata and upgrade/
   rollback evidence belong to one coherent package.

**Acceptance:** Complete cancel/edit/deliberately-empty/replacement/source-change
paths through real HA flow managers. Preview reads HA states only, opens no
connection and creates no entry before confirmation. Also exercise the German
UI in a separate HA instance with artificial sources through a running entry.
That is a local-component GUI probe, not repeated Marketplace acceptance.

**Limit:** An offline receiver may be deliberately configured. Preview proves
neither measurement accuracy, physical connectivity nor independent freshness
without suitable diagnostic sources. No firmware installer, automatic cloud
sign-in or charging-control release belongs to this package.

[Alpha 12 evidence](release-notes-alpha12.md), [local setup](local-setup.md),
[tests](testing.md).

<a id="l2--betrieb-und-selbstdiagnose-für-erstnutzer"></a>

### L2 — First-user operation and self-diagnosis

**Objective:** Without raw logs, explain the observation and the existing place
to inspect next.

**Alpha 13 scope:** Diagnostic menu in existing options; active-source overview;
separate local/cloud/energy explanations; all local field roles; recheck/back
paths; the same bounded observation in normal HA diagnostics (schema 8);
German/English UI, complete flows, guide and package compatibility rehearsal.

**Acceptance:** Complete passive UI paths; loss/recovery, frozen reply age,
invalid units/readings, removed/reused/renamed sensors, cloud-only entries,
setup error, unload/removal during a dialog. Snapshot contains fixed codes,
booleans and counts, not private names, readings or secrets. Broker connection
is separate from fresh replies; unknown energy quality is not a healthy counter.
The UI explains its evidence limits.

**Limit:** No new monitor, device query, reconnect/retry/login, automatic repair
or charging control. Existing sources/freshness rules do not replace physical
acceptance. [Scope](release-notes-alpha13.md), [operation](connection-check.md).

<a id="l3--datenquellen-sicher-wechseln"></a>

### L3 — Change sources deliberately

**Objective:** Change existing mode/local source without creating a second
wallbox entry or overwriting newer configuration.

**Alpha 14 scope:** Preview five distinct source policies, local availability
before Apply, edit/recheck/cancel without transport refresh, explicit Apply
including the existing deliberate read retry, conflict detection for changed
data/options. Cloud-to-local adds preview, explicit same-physical-wallbox
confirmation, source revalidation and local preferred with fallback off.

**Acceptance:** Complete HA flows with synthetic transports. Cancellation changes
nothing; conflicts retain newer settings; preview performs no early login or
connection. Roundtrip preserves entry/entity identities, names, options and local
energy baseline. Cloud energy is not imported into local counters. Stopped/removed
entry cases are covered.

**Limit:** No automatic physical identification, firmware/counter transfer, new
cloud first setup or charging-control release. Existing freshness/fallback rules
stay unchanged. No replacement for live source acceptance.
[Scope](release-notes-alpha14.md), [operation](source-switching.md).

<a id="l4--vollständiger-empfänger-lebenszyklus"></a>

### L4 — Complete receiver lifecycle

**Objective:** Edit local sources, replace a still-present ESP, deliberately
detach and later reattach within the existing entry while preserving history
binding and user preferences.

**Alpha 15 scope:** Management menu; replacement without deleting old ESP;
confirmed detachment only with an account link; inactive roles retain stable
registrations/names/disabled preferences; existing confirmed reattachment flow;
parallel-revision protection. Runtime-bound reload for topology changes and
unchanged reconfiguration; Repairs opens the appropriate edit. Diagnostics
schema 9 contains only fixed retained roles. Existing package rehearsal checks
persistence across separate processes and CI uses that variant.

**Acceptance:** Complete synthetic cycles through replacement, cloud switch,
reload and return. Do not delete ESPHome sources or provide zero/cloud replacement
energy for inactive local roles. Preserve names/UUIDs/disabled state. Conflicts
and old callbacks cannot change a newer runtime. Include package/GUI evidence,
updated guides and a coherent commit.

**Limit:** No ESP key erasure, firmware/counter transfer, physical identification
or control release. Retained roles need Alpha 15; before downgrading further,
restore a backup from before detachment. The separate older package rehearsal
covers common old configurations, not new retained states running on old code.
[Scope](release-notes-alpha15.md), [operation](receiver-management.md).

<a id="l5--ladejournal-energie-und-kosten"></a>

### L5 — Charging journal, energy and costs

**Owner request, 29 December 2026:** Optional local session/energy/cost package
during the device pause. It is not a new prerequisite for the first read-only
release, replaces no B1/B2/B3 acceptance and adds no charging control.

**Alpha 16 scope:** Explicit opt-in; power threshold and merged short pauses;
reviewed local total counters, Decimal calculations and dated prices; unknown
rather than invented values; day/month boundaries and tariff transitions;
bounded HA storage, stable journal entities, standard dashboard template and
CSV through GUI/read-only response action. German/English UI. No device polls,
cloud-counter import, history backfill or retrospective tariff rewriting.

**Acceptance:** Synthetic complete flows with pauses, restart, gaps, counter
faults, DST, tariff changes and storage errors; native GUI/dashboard; preserve
custom names after disable/reload; three cold processes with actual HA storage
formats. CSV excludes account data/device addresses but remains private local
activity data, not a diagnostic attachment.

**Limit:** Actual meter accuracy, radio connectivity, public firmware and physical
charging still need hardware. Recording starts at opt-in; do not guess an
interrupted physical session or bridge unknown time intervals.
[Scope](release-notes-alpha16.md), [operation/limits](charging-journal.md).

<a id="a2--den-origin-erststart-als-hauptblocker-klären"></a>

### A2 — Resolve fresh Origin setup

Check the existing path once under clean conditions: consent, required download,
sign-in and device selection separately. Exclude developer caches. Enter
credentials in the GUI, never passwords/account replies in chat, Git or fixtures.

At failure, record the exact boundary: unavailable download, rejected login,
unexpected response or failed selection. Work only on a demonstrated fault in
the existing implementation. Distribution needs a normally accessible authorized
path; private developer data is not a new-user prerequisite solution.

**Acceptance:** A fresh environment reaches supported-device selection with
public code; cancellation/expected login error remain understandable without
leaving apparently completed setup. New HTTP error handling alone does not pass.

**Stop:** At most 30 minutes initial diagnosis. Do not repeat the same blocked
download without changed conditions. Record externally blocked A2 with reason
and needed evidence; do not claim downstream cloud/provisioning acceptance.
Name any release-scope change as a product decision.

**Evidence, 29 December 2026:** The existing public preparation reads a fixed
plaintext constant from a hash/version-verified app file; it does not decrypt
the app or execute manufacturer code. In completely empty HA storage, unchanged
code passed: HTTP 302 → 200, 51,725,573 bytes, all existing checks, valid newly
written cache. The previous HTTP 403 was not reproduced that day. A second empty
native HA instance followed the normal GUI through owner sign-in, VCS-Z4-22S
selection and entry creation. UI confirmed broker connection but no fresh device
reply. A2 completed first access; B1 remains the separate measurement check.
Browser/HA stopped; test session, cache and local test login removed.
See [first-setup evidence](first-setup-check.md).

**Owner clarification, 27 December 2026:** The owner had already contacted
support and reported confirmation that no official interfaces/APIs exist or are
planned. The extra prepared inquiry was withdrawn, never sent and its body
removed; see [access status](origin-vendor-request.md). Do not repeat the same
API search or wait for another manufacturer response.

An official API is not itself required for a community integration. The
independently successful first setup completes A2. A0/A1 evidence remains valid;
B1/B2/B3 still need their own measurement/device evidence.

<a id="b1--cloud-allein-verifizieren-ohne-auto"></a>

### B1 — Verify cloud alone, without a car

After A2, read the powered wallbox with public code and fresh setup, initially
without ESP dependence. Compare status, current limit and available measurements
with manufacturer display/app. Establish at least three consecutive valid,
correlated replies over approximately five minutes. Check normal HA restart
and recovery of current data.

**Acceptance:** Not just a connected broker: actual new device replies provide
plausible values. Without fresh replies, measurements become unavailable. No
switching/current commands. Reduced report excludes credentials; local energy
history remains independent.

**Stop:** For missing replies, test one hypothesis per attempt: wallbox online,
account assignment, transport or reply correlation. After two failed attempts
without new information, stop and evaluate the evidence.

<a id="b2--den-öffentlichen-esp-pfad-abnehmen"></a>

### B2 — Accept the public ESP path

Before installation, back up firmware, configuration, partition layout and
energy/entity state; establish a verified rollback. Prefer a separate ESP if
available, otherwise agree a migration window. If OTA or suitable partitions
are unavailable, explain the one required owner USB step precisely.

Install exactly the public build and associate commit/image. Connect through
normal ESPHome integration and test the implemented setup. New correlated
measurements must arrive continuously for at least ten minutes. Check normal
ESP restart and loading saved setup. Where intended, verify local data selection
without an ongoing cloud connection.

**Acceptance:** Public firmware/setup works with this wallbox. Saved-setup
acknowledgement alone is insufficient: real readable replies must follow.
No private firmware dependencies or silently imported old totals. Control stays
locked. Document different energy starting points explicitly.

**Stop:** Missing public-setup prerequisites or valid replies block B2. Success
with the old private ESP does not replace it. Do not develop a second firmware
in parallel.

<a id="b3--verbindungsfehler-gezielt-erklären-und-betrieb-prüfen"></a>

### B3 — Explain connection failures and verify operation

One power supply, cable, location and firmware. First check 20–30 minutes of
baseline operation. Then test HA reload, ESP restart and wallbox power cycle
separately, marking each intervention first. Initial project target: valid data
returns within three minutes after restoring the relevant connection. Measure
and explain overruns; never hide them with invented zeros.

On faults, correlate existing diagnostics: Wi-Fi events, actually confirmed
HA–ESP exchanges, BLE link, valid-reply age, uptime/boot reason, free heap/largest
block and active write/read state. Identify a failure class and demonstrated
trigger, not another blanket watchdog. Opening USB can reset the ESP: mark it
as intervention, not spontaneous failure.

After short checks pass, record a fixed 24-hour window on unchanged hardware
placement/configuration. Give an interim assessment around twelve hours and a
final analysis afterwards. Reuse existing recording; no Codex conversation must
remain continuously active.

**Acceptance:** No unexplained resets or persistently stuck API/BLE links; valid
replies and confirmed HA communication advance. Observe resources under real
load. Separate planned interventions and observation gaps. Do not automatically
repeat charging intent. A failed test remains failed.

**Stop:** Fix short-baseline failures before starting an unpromising 24-hour run.
After a targeted fix, repeat the failed short case first, then a new long window.
Relocation/reset interrupts continuous evidence. Earlier data remains useful but
is not a passed uninterrupted run. Twenty-four hours is our release criterion,
not a Marketplace requirement.

<a id="c1--erste-reguläre-lesende-version"></a>

### C1 — First regular read-only release

**Bounded preparation without devices:** Make existing HA review archives and
synthetic storage reports available as 30-day Actions artifacts. Include commit,
HA version and run attempt in names; actual component SHA-256 in the report;
normalize ZIP metadata independently of checkout times/permissions. Acceptance
of this preparation: green CI and actual download/content/hash review. It is not
a release and replaces none of the acceptance below.

Historical preparation on `e05ee38` passed all three HA jobs and produced three
review downloads; HA 2026.12.3 was actually downloaded. Two then-expected outer
files, 38 matching component files and report hashes passed. The native laboratory
report was added later; [CI](ci.md#downloadable-ha-review-packages) documents the
current three-file contract. Regular release/device acceptance remained open.

Record the accepted commit and receiver image if applicable. Bring installation,
both sources and limits together in a short user guide. Align version metadata
and package content; run synthetic upgrade/rollback and a real update from the
accepted predecessor. Preserve HA history and entity bindings.

**Acceptance:** A1/A2/B1/B2/B3 completed with evidence, required CI green, no open
fault in the promised read-only core. A new GitHub release matches the manifest
and describes measurements, prerequisites and limits without promising controls.
A targeted prerelease may go to an external tester earlier; their feedback adds
evidence but does not replace our own checks.

**Stop:** No regular release merely for catalog formalities. If only one path
passes, explicitly decide/document that narrower scope; keep the two-path goal
visibly incomplete.

<a id="d1--ladesteuerung-separat-freigeben"></a>

### D1 — Release charging control separately

Only after a reliable read-only basis, complete acceptance of the prepared public
control adapter. Actual fresh preflight, reported current offers, installation
ceiling and explicit owner opt-in must agree independently. Do not change the
two release locks as a substitute for that verification.

With a vehicle: low limit, start, current change, stop, restart and normal finish.
Device state/electrical effect must agree, plus vehicle confirmation. Each
request once; missing confirmation means unconfirmed, not blind repetition.

**Acceptance/stop:** Follow [hardware acceptance](hardware-acceptance.md), including
faults and no replay after connection loss. On contradictory stop results, end
the test and stop normally through manufacturer/vehicle controls. Plan a separate
control release only after its own public acceptance.

<a id="d2--katalogaufnahme-falls-später-gewünscht"></a>

### D2 — Catalog inclusion if requested later

After a suitable published release, recheck requirements, complete the unchanged
catalog checklist and submit to `hacs/default`. No fabricated tests or requested
reviews. Acceptance/timing belongs to maintainers. The agreed distribution path
remains the GitHub link; allocate no active development time unless requested.

<a id="5-arbeitsregeln-gegen-unnötigen-aufwand"></a>

## 5. Working rules and their rationale

The active agent procedure is in [AGENTS.md](../AGENTS.md), not a parallel
session policy here. These retained planning rules explain how to bound product
work and acceptance:

1. **One package and concrete question.** State objective, environment and
   acceptance point first. Completion is evidence, not more files/test counts.
2. **Use known state first.** Read PROJECT_STATE.md, last commit and existing
   evidence. Open relevant files/log excerpts, not repeated whole-repository
   discovery or research into completed questions.
3. **Bound diagnosis.** One justified attempt per hypothesis; repeats need new
   conditions/evidence. Budget analysis and report external blockers early.
4. **Blocked means blocked.** Do not repeatedly ping unavailable devices or
   replace missing hardware with protocol abstractions. Bring forward only
   independent work necessary for the agreed goal.
5. **Reuse tools.** No second monitor, diagnostic app or prototype when existing
   tools suffice. A new helper needs a specific missing evidence requirement.
6. **Match checks to scope.** Targeted tests during change, required checks at
   the logical milestone. Regressions for real faults, not inflated totals.
   Compile firmware only for relevant changes or a designated acceptance build.
7. **Finish coherent work.** One meaningful commit per package/bounded fix when
   authorized; no large unrecorded intermediate state. No long CI polling loops;
   batch status reads and name pending checks explicitly.
8. **Usability before expansion.** More models, dashboards, automatic PV charging,
   OTA conveniences, additional cloud providers and catalog submission wait for
   the promised first-user path or a separate explicit product decision.
9. **Checkpoint during work and hand off.** AGENTS.md defines the incremental
   procedure and PROJECT_STATE.md stores outcome, verified baseline, checks,
   evidence, blocker and next step. Do not depend on session-end execution.
   No credentials/private captures in the public repository.
10. **No invented effort certainty.** Token/credit cost is not reliably predictable.
    Control scope, attempt count and visible outcomes. Name a large new research
    branch as a decision before starting it.

<a id="6-aktueller-arbeitsstand-und-nächster-auftrag"></a>

## 6. Historical package ledger and dated follow-ups

**Current status and next action have moved to
[PROJECT_STATE.md](../PROJECT_STATE.md).** The following ledger preserves the
software/acceptance record assembled before Beta 1 publication. It is frozen
history, not a second live status table. In particular, its L8 preparation record
predates publication on 30 December; current publication is recorded in the
state file and [Beta 1 notes](releases/0.1.0-beta.1.md).

| Package | Historical result | Evidence boundary at that checkpoint |
| --- | --- | --- |
| Plan | Prepared | Shared planning reference |
| A0 | Complete: four workflows green on `5729687`; docs-only `b0ab46f` ran/passed only Repository validation | Retain checks for relevant later code changes |
| A1 | Complete: real installation, update, restart/wizard, removal on HA 2026.12.3; test access cleaned | B1/B2 still need actual sources; installation record linked above |
| L1 | Alpha 12 software acceptance: complete local wizard, preview/edit paths; HA tests, German GUI and Alpha 11/12 upgrade/rollback | Commit-specific CI; hardware remains B2/B3 |
| L2 | Alpha 13 software acceptance: diagnostic flow, field coverage, shared snapshot; 372 HA cases each on .0/.3, German GUI/HTTP and Alpha 12/13 storage rehearsal | Commit-specific CI; hardware remains B2/B3 |
| L3 | Alpha 14 software acceptance: source-policy preview, explicit Apply, confirmed attachment; 399 HA cases each on .0/.3, German GUI, native listener reload and Alpha 13/14 storage rehearsal | Commit-specific CI; hardware remains B2/B3 |
| L4 | Alpha 15 software acceptance: full receiver cycle, 427 HA cases each on .0/.3, German GUI, retained roles across fresh processes and Alpha 14/15 old-format rehearsal; 1,234 Python/C++ cases | Commit-specific CI; hardware remains B2/B3 |
| L5 | Alpha 16 software acceptance: 479 HA cases each on .0/.3, 1,234 Python/C++ cases, native GUI/dashboard, five scenarios across three cold processes and Alpha 15/16 old-format rehearsal | Real meter/device acceptance still separate |
| L6 | Software acceptance: 60 checkpoints in three native HA processes each on .0/.3, 26 new lab-boundary cases; 1,260 Python/C++ and 479 HA cases each on .0/.3; package/storage rehearsal passed | Full .0/.2/.3 CI matrix; no replacement for B1/B2/B3 |
| L7 | Alpha 17 software acceptance: four real German/English desktop/mobile journeys locally and on Linux CI, 108 checkpoints/twelve screenshots; 1,293 Python/C++ cases, 480 HA cases each on .0/.2/.3 and Alpha 16/17 storage rehearsal; journal input-loss defect fixed | [Browser/backend CI](https://github.com/zoid1988/ha-inateck-wallbox/actions/runs/52617913527) confirmed; no physical acceptance |
| L8 | Beta 1 delivery prepared: aligned versions, reviewed ZIP with hashes/commit/CI evidence, manual preparation and explicit prerelease publishing; local Alpha 17/Beta 1 storage/browser acceptance | Preparation record only; publication happened subsequently, as recorded in PROJECT_STATE.md |
| A2 | Complete 29 December: fresh preparation, real GUI sign-in, supported-device choice and broker connection using public code; test access cleaned | B1 still needs actual new replies; no manufacturer inquiry pending |
| B1/B2 | Blocked at that checkpoint: devices unavailable | Required agreed powered-device test window |
| B3 | Waiting for B2 at that checkpoint | Public build and unchanged setup |
| C1 | Waiting for acceptance; technical CI review download confirmed | Full read-only first-user acceptance still required |
| D1/D2 | Deferred | Separate later acceptance/owner request |

At that checkpoint, A0/A1/A2 were complete and B1 was the next missing live gate,
followed by B2/B3. The extra manufacturer inquiry was closed. L1–L4 completed
onboarding, operation, deliberate source switching and receiver lifecycle on
successive owner requests; see [Alpha 12](release-notes-alpha12.md),
[Alpha 13](release-notes-alpha13.md), [Alpha 14](release-notes-alpha14.md) and
[Alpha 15](release-notes-alpha15.md). L5 added the optional
[Alpha 16 journal](release-notes-alpha16.md). L6 added only test infrastructure,
CI and documentation through the [native laboratory](end-to-end-lab.md), without
changing Alpha 16 runtime/hardware acceptance. L7 added
[browser acceptance](browser-lab.md) and the demonstrated
[Alpha 17 journal-form fix](release-notes-alpha17.md). L8 prepared
[Beta 1](releases/0.1.0-beta.1.md) and separated packaging from publication in the
[manual workflow](prereleases.md). Beta software scope did not complete B1/B2/B3,
regular C1 or control acceptance. Private paths, tokens and captures were excluded.

**Targeted diagnostic fix, 28 December 2026:** After setup failure/unload,
`runtime_data` could be absent while the diagnostics handler still accessed it,
causing HTTP 500. Schema 7 returns bounded entry/settings state, normalizes
unknown adapter values and omits unavailable runtime values. Normal reports
remain. The actual local HTTP endpoint failed for three synthetic cases before
the fix and succeeded afterwards. Durable regressions invoke the handler without
network, including private placeholders, unchanged configuration and a partial
runtime object. All 301 HA cases each on .0/.3, 1,234 Python/C++ cases and cold
package rehearsal on .3 passed locally. No device/account access or new acceptance;
then return to the missing product gate.

**Concurrent receiver assignment, 28 December 2026:** Two open local dialogs
could claim the same receiver: existing-entry replacement saved first, then an
older new-setup dialog saved its obsolete choice. Mapping is now rechecked
immediately before every local save. A regression uses two real HA flows and
synthetic sources: the second aborts and the first binding stays unchanged.
Before the fix a second entry was created; afterwards the test passes. All 302
HA cases each on .0/.3, 1,234 Python/C++ and cold .3 rehearsal passed. No
account/device/firmware changes or new acceptance. CI on `1c1b3b6` passed fully,
including the initially queued macOS job.

**Entry deleted during open dialog, 28 December 2026:** Reconfiguration could
continue showing forms after deletion or raise `UnknownEntry` on save. A shared
check now ends the obsolete dialog with a translated notice. Five real HA flow
cases cover local selection, mapping and all replacement stages: no recreation,
leftover flow or ESPHome-source change. All five failed before and pass after.
All 307 HA cases each on .0/.3, 1,234 Python/C++ and cold .3 rehearsal passed.
No account/device/firmware changes or new acceptance. CI on `04a38ef` passed fully,
including macOS.

**Repair after local setup error, 28 December 2026:** Source recovery ended a
repair even though the entry remained stopped in `SETUP_ERROR`. Confirmed repair
now opens existing reconfiguration; saving reloads even unchanged mapping. Two
complete HA cases cover recovery before/during the dialog through a running
entry and fresh readings, preserving entry/entity IDs and custom names. Energy
and new power reports again come from the source. Another case preserves deliberate
cloud choice. Already-loaded entries retain normal completion without forced
reconfiguration. All 310 HA cases each on .0/.3, 1,234 Python/C++ and cold .3
rehearsal passed. No account/device/firmware changes or new acceptance.

**Replacement after setup error, 28 December 2026:** Two full HA flows cover
replacement from `SETUP_ERROR` through Repairs, receiver/sensor selection and
confirmation. Cancellation preserves the old mapping/notice; confirmation reloads
the same entry. HA device identity, entity/registry IDs, custom name and options
remain; device linkage points to the new receiver. Its actual energy is displayed
and new power arrives via restored subscriptions. Both cases already passed
with existing runtime logic; tests/docs were added, not runtime changes. Sources
were synthetic, not a wallbox/ESP. Real receiver/BLE, counter migration and
stability stayed open. All 312 HA cases each on .0/.3 and 1,234 Python/C++ cases
passed locally, plus Ruff, public-tree and diff checks. Runtime/firmware unchanged.

**Options callback across unload/reload, 28 December 2026:** A suspended callback
could access missing runtime data after unload or change a replacement control
adapter after reload. It is now bound to its registered runtime and rechecks
ownership before and after awaiting source refresh. Two controlled HA cases
cover suspended/late old callbacks, unchanged identities, fresh readings after
reload and unavailability after unload. Both failed before and pass after.
Synthetic only, no account/device access or new acceptance. All 314 HA cases
each on .0/.3, 1,234 Python/C++ and cold .3 rehearsal passed, plus Ruff,
public-tree and diff checks.

**Removal after failed unload, 28 December 2026:** HA removed an entry after a
platform-unload error but its local observers/cloud connection could remain.
Removal now idempotently unregisters callbacks and stops monitoring, source and
cloud worker; source stop also occurs after earlier cleanup failure. Two HA
cases cover local/synthetic-cloud resources, closed MQTT, removed timers,
preserved ESPHome sources and no orphan repair. HA `require_restart` stays true
for the stuck platform. Both cases failed before and pass after. No device,
account, firmware or new acceptance. All 316 HA cases each on .0/.3, 1,234
Python/C++ and cold .3 rehearsal passed, plus Ruff/public-tree/diff checks.

**HA stop-callback ownership, 28 December 2026:** A suspended stop callback could
access removed runtime data or stop a reloaded runtime's source after awaiting
control stop. It now consistently uses its originally registered runtime. Two
controlled cases capture that listener, unload/reload while it waits and verify
its own stopped source plus untouched new source with fresh readings. Both
failed before and pass after. Not complete system-shutdown or hardware acceptance;
no account/device/firmware changes or new acceptance. All 318 HA cases each on
.0/.3, 1,234 Python/C++ and cold .3 rehearsal passed, plus Ruff/public-tree/diff.

Add future dated evidence beside its work package as
`date – source commit/image – environment – result – evidence – next step`.
Update current status only in PROJECT_STATE.md. Retain historical failures in
the linked records instead of converting them into later success claims.
