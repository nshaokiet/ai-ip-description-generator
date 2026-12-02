# CI-ACQUISITION-DIAGNOSTICS-001 — targeted acquisition diagnostics

Version: 0.1.0 | Date: 2026-12-02 | Owner: Human / Product Owner
Status: IMPLEMENTED_DIAGNOSTIC_CANDIDATE; acceptance/merge NOT_AUTHORIZED
Implementer: Codex, explicit current Human authority; role reversal NOT_ACTIVATED.
BASE: e01886e6b6702e3da27899483bbaa0fb52b2c676
BASE TREE: 5a801b91846118f8aefe62f5ba291b0a602e2bd5

## Actual authority and objective

Human “CI-ACQUISITION-DIAGNOSTICS-001 / TARGETED RECOVERY FOR PR178 AND PR179”
authorizes this narrow diagnostic implementation, targeted tests, one commit, one
push, one Draft PR from verified main and exactly one initial pull-request CI run.
Original authorization is retained privately; SHA-256 d0b638a1cce19b5ed26cec6740aa4660f82a289a5ce85ff9df5b16b8d241dbcb.
A hash binds recorded bytes, not authenticated identity or future merge authority.
Codex implements directly under this task exception. No unnecessary Antigravity
implementation/review dispatch; independent review/merge acceptance is NOT claimed.

Establish actual package termination after PR178/PR179 repeated145.469s/145.443s
windows and Get36 output, with native wrapper status previously NOT_OBSERVED.
PR178 attempt2 separately failed9HTTP503 index responses and never ran packages.
The fresh local three-suite signed-metadata200 probe does not prove hosted package
throughput. Existing log/provenance/assessment evidence is reused without re-review
or repeated large downloads. Historical failures remain FAILURE.

## Exact file scope

- `tests/backend/p2_006_snapshot_index.py`
- `tests/backend/p2_006_package_acquisition.py`
- `tests/backend/test_p2_006_snapshot_index.py`
- `tests/backend/test_p2_006_package_acquisition.py`
- `docs/tasks/CI-ACQUISITION-DIAGNOSTICS-001.md`

No additional file, application runtime, workflow configuration, governance candidate,
MCP, dependency lock/pin/mirror/cache or other PR changes. README status is not changed
under this explicit narrow scope; this is an unaccepted diagnostic candidate, not a
merged task closeout. Actual later execution results are externally SHA-bound in the
local packet and Draft PR; do not change candidate merely to record them.

## Implementation and unchanged policy

Both helpers add stderr-only JSON lines prefixed P2-006_ACQUISITION_DIAGNOSTIC,
schema1. Fields identify helper/stage/attempt/event, monotonic helper/command elapsed,
effective command limit, TERM/kill/transport limits, remaining acquisition budget,
actual subprocess wrapper returncode, GNU-timeout/shell-signal indicators, directly
observable wrapper signal, Python TimeoutExpired, classification/disposition and
exception type. The package helper also emits authenticated-plan and last-verified
complete-cache aggregate counts/bytes; partial archives remain unverified and are
not counted as complete. No command, raw environment, token, arbitrary exception
value or private path is copied into structured diagnostics. Existing captured APT
stdout/stderr still follows its existing stderr route; TimeoutExpired CLI command
text is withheld to avoid introducing command/path disclosure.

Native APT exit is explicitly NOT_OBSERVED: package commands are sudo/GNU timeout
wrappers; index commands are sudo wrappers. Exit124 is a wrapper timeout-status
indicator,137 a kill indicator,137/143 shell-style signal indicators, and negative
returncodes identify only the Python child wrapper's signal. Do not invent a native
APT or child-worker signal. Python wrapper exit is separately recorded at CLI return;
Python TimeoutExpired never fabricates a native returncode. Indicators alone do not
claim unobserved process details. Exception paths log and re-raise the same library
failure; no unknown/timeout failure is promoted to transient.

Index has no newly imposed overall/command deadline: those diagnostic values are
null (not configured); existing30s transport limits,3 attempts,2/5s backoff and fresh
lists remain. Its stdout remains ONLY the verified directory path on success and
empty on controlled failure. Package limits remain150s attempt,480s acquisition,
30s plan, TERM(limit-5s),kill-after5s, existing transport30s/max3 attempts/backoff2/5s
and separate120s no-download installation. The480s deadline does not include offline
installation. No installation retry, timing/classification relaxation or limit change.

Exact snapshot20261009T000000Z, Ubuntu24.04 amd64, official origin, signing keyring,
full SHA256/size/cache checks, exact pins and mandatory environment/layout/reference/
frontend/browser/security/demo gates remain. Classifier, plan validation and cache/
index-completeness function ASTs match BASE. Diagnostics observe, never supply policy.

## Targeted offline validation and self-check

Both existing regression files and new cases cover success, wrapper failure/124/
137/143/negative signal, Python timeout in plan/download/install/index, exhaustion,
unchanged allowed classification, integrity/permanent/mixed denial, exact backoff/
limits, stdout handoff, CLI status/redaction, no install retry and structured-data
privacy. Fake runners invoke no sudo/APT/dpkg/network. No unrelated local full suite.

Final targeted command (actual PASS118 in0.98s before commit):

```text
python -B -m pytest -p no:cacheprovider --basetemp <isolated-local-evidence-scratch> tests/backend/test_p2_006_snapshot_index.py tests/backend/test_p2_006_package_acquisition.py -q
```

Local env PYTHONUTF8=1/PYTHONDONTWRITEBYTECODE=1; no CI/env/config change. Direct Codex
self-check is not independent Security/Quality PASS or permission to merge. The one
hosted run is authorized specifically to obtain real diagnostics, not to waive gates.

## Single-execution ledger and interpretation

Verified workflow triggers: ci.yml pull_request into main and push on main only;
qa-artifact-cleanup is manual workflow_dispatch only. Dedicated branch push triggers
no CI; opening this one Draft PR creates one initial pull_request execution (its two
jobs are one workflow run). Do not dispatch, rerun old workflows or retry a failed
diagnostic run. Stop before trigger if configuration/identities would create duplicates.
Record actual BASE/HEAD/TREE, PR, run/event/attempt, logs, diagnostics, elapsed, status,
security artifact and remaining job budget privately and in public-safe PR metadata.

SUCCESS: preserve acquisition/install/native wrapper status, full downstream/security
and actual DEP-001 artifact; no timeout increase merely because old attempts failed.
Wrapper timeout: retain exact actual exit/timing/plan/verified-complete-byte evidence;
quantify unverified remainder (partial bytes/throughput NOT_OBSERVED unless directly
available), plan/retry/installation/downstream reserve and backend duration against
30-minute cap. Propose, do not implement, a minimum budget adjustment.
HTTP502/503/upstream: preserve actual response/classification/fail-closed; no budget
increase as availability substitute. Unknown/mixed: keep uncertainty; no inferred
specific cause, automatic retry or remediation loop.

## PR179 and publication boundary

PR179 HEADb5af110e3a08e3c381548e61a99283815df3596e /
TREE63764cc96d416a722a14bb434d3f1c74f4877b94 remains OPEN/DRAFT and unchanged.
Human accepts both reconciled independent PASS and acknowledges LOW opt-in validator
ACCEPTABLE_WITH_FOLLOW_UP, INFO static limits ACKNOWLEDGED_DESIGN_LIMITATION and
hosted CI MANDATORY_ACCEPTANCE_GATE_BLOCKED. No PR179 remediation, native GitHub
APPROVE, Ready transition, merge or role activation. Section10 separately authorizes
one public-safe PR179 receipt independent of CI success; prior PR178 permission is
not its basis. If publication guard rejects, preserve local copy-ready receipt and
report the blocker without alternative-tool bypass.

## Stop/handoff

Return CI_ACQUISITION_DIAGNOSTICS_IMPLEMENTED and actual ACQUISITION_COMPLETED /
WRAPPER_TIMEOUT_CONFIRMED / UPSTREAM_FAILURE_CONFIRMED / TERMINATION_CAUSE_UNRESOLVED /
DIAGNOSTIC_EXECUTION_BLOCKED. No budget/remediation/merge/review cycle starts
without separate actual authority after this single execution.

APIUSD0; ClaimsOFF; providerNOT_RUN; synthetic only; productionNOT_APPROVED; Render
OFF/no deployment. No Computer Use/codex-chatgpt-web, PR171/173 changes, historical
CI retries, authenticated cache implementation, PR172 acceptance, combined C1–C8/
11-probe execution, precommit runtime or formal role activation.

Version history: none ->0.1.0,2026-12-02,Codex,actual Human diagnostic authorization;
scoped stderr observability and tests, no acquisition policy/product/API change.
