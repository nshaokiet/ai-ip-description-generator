# CI-PACKAGE-DOWNLOAD-RESILIENCE-001

Version 0.1.1, 2026-12-01 Asia/Saigon. Authority: current Human “CODEX — CI-PACKAGE-DOWNLOAD-RESILIENCE-001”, Sections1–13: investigate/design/implement/test/commit/push/one Draft PR. Merge explicitly NOT AUTHORIZED. Task-specific V1 scope; no MCP enrollment/lease/freeze/state claimed. BASEdd2762da3dc680ed2f283260066d801fae39afe2 / TREEad984d05ae94e728faef69104ef0e9de2426c8c8. Owner Codex; current roles unchanged.

## Version history

| Version | Date / author | Change and reason | Breaking change |
|---|---|---|---|
| 0.1.0 | 2026-12-01 / Codex | Initial authorized candidate; helper 1.0.0. | No product contract change |
| 0.1.1 | 2026-12-01 / Codex | Helper procedure 1.0.0 to 1.0.1; use traversable isolated /tmp directory and require actual _apt access. First hosted CI exposed restrictive RUNNER_TEMP ancestors. Keep warning rejection and all trust gates. Add two regressions; fresh exact-head CI/reviews required. | No |

## Problem and implementation

PR172 is merged, postmerge acceptance BLOCKED. CI46375452103 attempts1/2 remain FAILURE; attempt2 backend1484 PASS/2 SKIP, MCP SUCCESS retained, then46 package downloads returned503/apt100. Signed metadata and three representative manual package integrity checks passed; reuse these, never relabel runner failures or infer global availability. PR177 covers signed-index acquisition only. Do not retry old CI under this task.

Installer keeps existing index acquisition, exact snapshot20261009T000000Z, six package pins, Ubuntu24.04/amd64 guards and signed-by keyring. One CI-only helper1.0.1 uses native APT to resolve the identical installation request (`--print-uris --download-only`, forced SHA256) and download packages. No custom HTTP downloader, package resolver or Debian installer. Validate exact planned origin/snapshot/main-or-universe URI, basename, positive size and SHA256. A new isolated per-session archive cache starts empty; its partial directory is owned by `_apt`. The fresh QA directory lives under Ubuntu /tmp with mode755; explicit _apt traversal/write checks precede index/package acquisition. No foreign write permission is granted, and root-fallback warnings remain failures. Completed cached packages are independently sized/hashed against the APT plan before reuse, after acquisition and before install. Corrupt, unexpected or incomplete completed archives cannot qualify. No shared external cache.

Maximum 3 total package attempts; 2/5-second backoff; 150 seconds per attempt; 480-second acquisition budget including 30-second resolution; native transport timeout 30 seconds, built-in retries 0. Each command runs under root GNU timeout, reserving its final 5 seconds for termination of the APT process group; Python also bounds its wait. Retry only explicit 500/502/503/504 for exact planned URLs. Permanent/unknown/mixed/auth/signature/hash/size/TLS errors, timeouts or exhaustion fail closed. Partial download files never count as completed packages. APT remains responsible for authenticated metadata and acquisition. Signed index helper and pin definition are byte-identical to BASE.

After all archives are complete, install once with the same sources/indices/versions and `--no-download`,120-second limit. No implicit APT archive network fallback and no install retry. This does not claim to sandbox arbitrary trusted package maintainer scripts. Existing environment version verification, font setup and all layout/reference/frontend/security/browser gates remain mandatory. No workflow/timeout/threshold changes. Slow index acquisition or upstream outage can still fail the30-minute hosted job.

Native options: [APT configuration](https://github.com/Debian/apt/blob/main/doc/examples/configure-index), [apt-get manual](https://manpages.debian.org/bookworm/apt/apt-get.8.en.html). Unsupported URI/hash output fails closed instead of accepting weaker hashes.

## Scope and tests

Changed scope: installer, one helper, focused new regressions, existing index-test installer-wiring assertion, this task and README status. No application/frontend/MCP/auth/custody/patent/export/dependency changes, no AGENTS or PR171/173 changes. Helper procedure1.0.1; task new0.1.1; no released product contract change. No paid API/Claims/production/role activation/precommit runtime.

T01–T15 map to named tests in test_p2_006_package_acquisition.py: first success;503 and500/502/504 recovery; exhaustion; signature/hash/permanent/unknown/mixed denial; safe cache reuse; corrupt/incomplete/foreign files; pins/origins; acquisition-before-install; no-download install; mandatory verifier; unchanged index behavior; explicit budgets/backoff. Existing index regressions run, with only the installer-wiring assertion adjusted. Offline mocked responses are not hosted APT/CI PASS. First local run encountered Windows temp ACL setup errors; subsequent runs use isolated workspace temp and preserve actual logs. Final exact SHA/tests/CI status belong in PR receipt; current record does not invent hosted results.

## Separate independent review handoffs

Initial candidate 9583c37 local validation: **96/96 in 1.02 seconds**, Bash syntax and diff check PASS. Actual CI46557616191 then FAILED: backend **1522 PASS / 2 SKIP**, MCP **158 PASS**; signed index acquisition passed, APT downloaded all 51 archives (96.9 MB in 59s), and cache size/SHA256 validation passed before strict warning classification stopped installation. APT warned that _apt could not traverse RUNNER_TEMP ancestors and downloaded as root. This is a candidate path-permission defect, not a demonstrated upstream HTTP outage. No installation/downstream QA/security PASS is claimed; mandatory security artifact was absent. Preserve this failure. The corrective /tmp allocation and explicit _apt access checks require fresh local and exact-head hosted validation; results belong in the PR receipt. Logs/JUnit remain outside the Git tree under `_local_evidence_backups/ci-package-resilience-20261201/`.

Two actual fresh independent STRICT READ-ONLY Security and Quality sessions must review the same final BASE/HEAD/TREE and task 0.1.1. Model authority needs reconciliation: AGENTS.md section 6.1 and GOV-REVIEWER-001 select Gemini 3.8 Flash High, while later Control Center entries describe Gemini 4 Argon (High) as standing without linking a superseding decision there. Verify the actual later Human decision before choosing a conflicting profile. Prior 169/170/172 task-specific Medium overrides DO NOT extend here. No direct Antigravity dispatch tool exposed; prepare copy-ready manual prompts with actual immutable target after commit. Reviews NOT_RUN; no self-approval or inferred model approval. Require actual model/profile/session, original report+identical backup/digests/transcript provenance and real commands/results. Scratch only; no tracked writes/remediation/commit/push/merge/deploy/approval-state change; neither consumes the other's verdict as proof.

Security prompt: verify signed metadata trust, APT URI-plan provenance, exact origin/version restrictions, SHA256/size/cache revalidation, `_apt` isolation, transient classifier, bounded retries and offline-install failure paths. Probe foreign paths/origins/versions, corrupted/partial cache, permanent/unknown/mixed errors and fallback attempts. Return independently authored exact-SHA verdict/findings and full provenance.

Quality prompt: verify minimal implementation, actual Ubuntu24.04 APT print-uris/SHA256 semantics, acquisition/install sequencing, budget/backoff, T01–T15 reproducibility, preserved PR177/environment/layout behavior and actual candidate CI. Mocks cannot establish native APT compatibility; report limitations and real execution. Return separate exact-SHA verdict/findings/provenance.

## PR172 acceptance reconciliation proposal — Human decision required

Original dd2762da CI46375452103 attempts1/2 remain FAILURE permanently. Remediation needs final-SHA independent dual review, actual exact-head CI/security and a separate Human merge decision. Codex MUST NOT merge this PR under current authorization.

If approved and merged later, record actual new main SHA/TREE/parents/ancestry. Prove application/runtime/frontend/MCP/custody/patent/export content remains identical to PR172 main by complete allowlist diff. Require full new-main CI and security ZIP/original+identical backup/digest/CRC/members/audits/tree plus fresh Render no/off/no-deploy evidence. This is superseding combined-baseline evidence, NOT historical exact-main success. Obtain explicit Human acceptance of that named superseding baseline for PR172's outstanding postmerge gate; preserve all failures. Only afterward execute combined C1–C8/probes and readiness. No role activation or runtime permission inferred.

```text
Task ID: CI-PACKAGE-DOWNLOAD-RESILIENCE-001
Agent: Codex — authorized implementation owner
Reviewer: independent Security AND Quality required; actual sessions NOT_RUN
Status: IMPLEMENTED_CANDIDATE / LOCAL_98_PASS / DRAFT_PR178_OPEN / NEW_EXACT_HEAD_CI_PENDING
Version: task0.1.1 / helper1.0.1
Work completed: native APT staged acquisition, verified cache, bounded transient retry and offline install; focused regressions
Files affected: installer/helper/tests/task/README only
Evidence checked: Human authorization, exact baseline/failed attempts, existing index/environment/CI and preserved package receipts
Findings: native hosted APT behavior and independent review remain required; upstream can still fail after bounded retries
Decisions: exact pins/signed metadata/index/QA contracts preserved; no self-approval or merge
Issues: exact candidate CI/security, actual dual review/model authority reconciliation and Human merge/acceptance decisions
Security impact: fail-closed origin/hash/size/cache boundaries; APIUSD0/ClaimsOFF/production NOT_APPROVED
Recommended next action: publish the locally verified correction to existing Draft PR178, observe fresh exact-head CI and obtain independent dual review; await Human merge decision
```
