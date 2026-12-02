# CI-ACQUISITION-DIAGNOSTICS-001 — controlled acquisition budget experiment

Version:0.2.0 | Date:2026-12-02 | Owner:Human / Product Owner
Status:IMPLEMENTED_EXPERIMENT_CANDIDATE; hosted validation pending; merge NOT_AUTHORIZED.
Implementer:Codex under explicit transition exception. Role reversal:NOT_ACTIVATED.
BASE:e01886e6b6702e3da27899483bbaa0fb52b2c676
BASE TREE:5a801b91846118f8aefe62f5ba291b0a602e2bd5
Existing Draft PR180; continue diagnostic/ci-acquisition-diagnostics-001, not PR179.

## Current authority and preserved history

Human “PR180 CONTROLLED ACQUISITION BUDGET EXPERIMENT” authorizes one additional
commit/push and exactly one new PR-triggered CI execution, scoped implementation
and targeted validation. Original retained privately; SHA256
60a02781d6e4fd7178237ba43c424eed8b179274826af20fea09bfeb405b7bf0.
This supersedes the former observability-only budget restriction for this controlled
experiment. It is not proof300s will suffice, review PASS, merge approval or activation.
No other builder/reviewer session is dispatched during this stage.

Version0.1.0's original diagnostic remains immutable:
HEAD50303d0ea908d2b07e2f9b906ea6716ed211b72e,
TREE1ffb1d8236aafde4438b479ab35f9b8b01c3a327,
CI46830188921 attempt1 FAILURE. Backend1544PASS/2SKIP; MCP158PASS. Signed-index
wrapper0 in205.461457s. Download GNU wrapper124 in145.008683s, TERM145s under150s
limit,kill-grace5s. PythonTimeoutExpired=false; native APT exit/worker signal/kill
escalation NOT_OBSERVED.23/51 complete archives/5,207,760bytes verified against
96,914,282bytes planned. Acquisition budget334.672792s remained; job976s used/824s
unused. DEP-001 NOT_PRODUCED. Underlying transfer delay remains unresolved; complete
archive bytes are not network throughput. Earlier PR178/179/172 FAILURE records and
uncertainty are preserved; none is retried or retroactively relabelled.

## Minimal current scope and integrity invariants

This additional commit changes only:
- tests/backend/p2_006_package_acquisition.py
- tests/backend/test_p2_006_package_acquisition.py
- docs/tasks/CI-ACQUISITION-DIAGNOSTICS-001.md

The cumulative PR also retains the two existing signed-index helper/test diagnostic
changes from0.1.0. No new changes to them are needed. Kernel timing can be read by
the existing package helper, so neither workflow timing propagation nor installer
modification is necessary. Workflow triggers, permissions, runner, job timeout,
mandatory steps and order remain byte-identical. No new file/service/cache design.
Application/backend/frontend/MCP runtime, dependencies/locks, AGENTS/README and
PR179/171/173 remain untouched. README is excluded by explicit narrow scope; this
unmerged candidate is not an accepted task closeout.

Snapshot20261009T000000Z, Ubuntu24.04 amd64, exact pins, official snapshot origin,
Ubuntu keyring, authenticated complete indexes, signed index-to-package trust chain,
SHA256/size/cache checks and fresh isolated indexes remain. No unsigned/stale/live
fallback. Existing package_plan/check_cache/transient_only ASTs are unchanged.
Offline --no-download installation, exact environment/layout/reference/frontend/
browser/security/fixed-compatibility/demo gates remain mandatory.

## Quantified end-to-end reserve

Reuse successful premerge CI46560167205/job142345305540 only as a timing reference,
not current or postmerge acceptance. Total925s: initial setup/checkout/Python setup/
versions/dependencies/consistency27s; backend483s; acquisition/install/environment
step75s; all downstream stages and cleanup340s. Individual downstream observations:
layout11,public references10,Node setup5,frontend install4,lint3,full/production audit
and dependency tree4,DEP artifact1,typecheck2,build6,Chromium setup15,browser134,
fixed-source checkout1,fixed compatibility127,demo export5,secret-marker check0,
demo E2E10,post-job tail2 seconds. Optional skipped QA uploads were0,not a future bound.
The75s aggregate lacks native command start/end instrumentation; do not invent
separate plan/download/install times from buffered output timestamps.

The more recent diagnostic measured backend607.05s,index205.461457s,plan0.312804s;
job prefix before plan827.639103s. Older PR179 prefix955.275653s. Reserve separately:
- Offline installation maximum120s (outside480s acquisition clock).
- Downstream400s: observed340s plus60s allowance including environment/font work,
  optional uploads and variance.
- Additional safety60s for further timing/cleanup variability.

Thus safe acquisition allowance = min(480,1800 - actual job elapsed -120 -400 -60).
Current reference prefix allows392.360897s; older slow prefix264.724347s. A meaningful
increase above150s is feasible, but the older case must cap the300s maximum. These
are estimates from past prefixes, not fixed future allowances. Reserves are planning
bounds, not guaranteed downstream durations; all gates must actually pass.

## Timing source and trust boundary

On GitHub Actions the helper walks its own Linux /proc ancestor chain, at most64
processes, to find the executable Runner.Worker. Read kernel /proc/PID/stat field22
(start since boot in clock ticks) and compare CLOCK_BOOTTIME, including suspended
time. The worker starts for the job before setup; its earlier origin conservatively
covers checkout, dependency setup, backend regression and signed-index acquisition.
Subtract one clock tick for conservative quantization. Do not start at helper entry
or accept an environment/wall-clock timestamp as elapsed-job evidence.

References:
https://github.com/actions/runner/blob/main/docs/contribute/vscode.md
https://github.com/actions/runner/blob/main/src/Runner.Listener/JobDispatcher.cs
https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html
https://man7.org/linux/man-pages/man2/clock_gettime.2.html

Require GitHub Actions=true,job=build-and-test,runner OS=Linux. Missing/inconsistent
CI context, inaccessible/malformed process data, cycles, a younger ancestor, missing
worker, invalid tick frequency, future/nonfinite origin or clock rollback fails
closed before further APT. Runner topology is a platform implementation assumption,
not a supported GitHub timing API; a changed topology must fail rather than fall
back to full1800s. Trust the existing ephemeral runner/kernel/environment; this is
not cryptographic job identity or isolation against arbitrary runner compromise.
Supported local invocations without GitHub context keep the independent480s clock.
No workflow/env timing input or permissions change is needed.

## Effective limits and diagnostics

Download maximum300s. Recalculate before every relevant command:
min(300,remaining acquisition,remaining CI minus120installation/400downstream/60safety).
Plan remains at most30s and consumes the same acquisition/job allowance. Existing
max3 package attempts,2/5s backoff,transport30s,480s total and retry classifier remain.
Backoff must fit remaining acquisition and CI allowance with safe termination room.
No automatic exit124 retry or timeout-as-HTTP classification is introduced.

GNU TERM remains effective limit minus5s,kill-grace5s,Python timeout=effective limit.
Preserve fractional deadline precision in the command string. Limits<=5s fail closed.
Offline installation is at most120s,also capped by remaining CI minus400downstream+
60safety,never retried. Recheck budget after commands and before installation; reserve
overrun fails closed rather than consuming downstream time silently.

Existing stderr schema1 diagnostics retain stage/attempt/monotonic elapsed, actual
wrapper status, Python timeout/CLI exit, retry disposition and verified complete
archive counts. Add enum/numeric CI timing source, job elapsed/remaining/cap, reserve
and safe acquisition allowance. No PID, paths, commands, credentials or sensitive
environment values enter structured records. Native APT exit stays NOT_OBSERVED.
Signed-index stdout remains only its verified directory path on success.

## Validation, execution and stop boundary

Targeted existing index/package regressions plus deterministic fake-proc/fake-clock
cases cover300max/TERM295,acquisition precedence,job precedence,reserves,insufficient
budget,missing/malformed/inconsistent timing,clock rollback,retry/backoff caps,124/
Python timeout status,unchanged HTTP/permanent/integrity classification,origin/hash/
cache/pin validation,no install retry,and stdout/stderr/privacy contracts. Fake runners
execute no real APT/sudo/network.147 targeted tests PASS in3.26s on the final helper;
any final source change requires applicable targeted validation before the one commit.

Inspect final diff and workflow triggers before committing/pushing. One additional
commit,one push to this existing Draft PR,one pull_request synchronize execution.
No new PR,manual dispatch or retry of any workflow. Record exact final HEAD/TREE,
actual run/attempt,logs,limits,exit/timing/integrity/artifact evidence externally;
do not mutate candidate solely to record later CI outcomes.

Full SUCCESS: verify all gates and DEP-001; return CI_ACQUISITION_BUDGET_EXPERIMENT_PASS
and PR180_READY_FOR_INDEPENDENT_REVIEW. Prepare separate read-only Security Neon Medium
and Quality Hydrogen Medium handoffs on the exact immutable candidate; actual review
execution is a separate stage. No merge. Changed BASE/HEAD/TREE requires applicable
fresh review attribution; PR179's existing PASS does not approve a rebased candidate.

Failure: return CI_ACQUISITION_BUDGET_EXPERIMENT_FAIL, preserve actual timeout/HTTP/
budget/unknown result and uncertainty. No further increase or retry. Authenticated
dependency reuse can only be proposed,not implemented. Stop at Human decision.

Role reversalNOT_ACTIVATED;PR179 unchanged/Draft/acceptanceBLOCKED. Successful PR180 CI
alone does not accept PR178/172/179. USD0,ClaimsOFF,providerNOT_RUN,synthetic only,
productionNOT_APPROVED,Render auto-deployOFF/no deployment. No combined compatibility,
website precommit runtime,Computer Use,codex-chatgpt-web or fabricated MCP/review evidence.

Version history:0.1.0->0.2.0,2026-12-02,Codex,Human-authorized controlled300s maximum
and remaining-job reserve guard; original diagnostic failure retained. Breaking
change:No product/API change; CI acquisition budget behavior explicitly authorized.
