# DEP-SEC-SEMVER-20261221-001 — frontend lockfile remediation

**Open · independent Security and Quality reviews pending · no merge.** Human task instruction dated 2026-12-21 authorizes this separate candidate, local checks, evidence and Draft PR. Codex implements. The seven-file A5 scope remains unchanged.

## Evidence and scope

[PR #184](https://github.com/nshaokiet/ai-ip-description-generator/pull/184) at `32811f9bd032b92a8294660797f622c4cfd9350f` and base `61896c01bb0767e9164b56e5c4a34b7c7bd55167` share frontend/package-lock.json blob `6ebdbe2bd3e4248c46dfdef6079dec6bdf43c198`. [Run 50753612756](https://github.com/nshaokiet/ai-ip-description-generator/actions/runs/50753612756) passed backend regression (1841 passed, 2 skipped) and failed DEP-001 full audit before production audit. Separate baseline lockfile audits reproduced one Moderate package in each graph.

[GHSA-rfgr-cjwv-66j6](https://github.com/advisories/GHSA-rfgr-cjwv-66j6) identifies the patched releases below. Node 24.18.0 and npm 11.16.0 resolved them with `npm update semver --package-lock-only --ignore-scripts --no-audit --no-fund`. No manifest, override, workflow or threshold changes. Four lock entries changed only in version, resolved URL and registry integrity.

| Graph | Parent and declared range | Before → after |
|---|---|---|
| Full, development under eslint-config-next | @babel/core, @babel/helper-compilation-targets, eslint-plugin-import, eslint-plugin-react and node-exports-info each require ^6.3.1 | 6.3.1 → 6.3.2 |
| Full, development under eslint-config-next | typescript-eslint → @typescript-eslint/typescript-estree ^7.7.3 and eslint-import-resolver-typescript → is-bun-module ^7.7.1 (ranges apply to semver) | 7.8.5 → 7.8.6 |
| Full and production | next 16.4.6 → sharp 0.35.5 → semver ^7.8.5 | 7.8.5 → 7.8.6 |

## Acceptance and handoff

Clean npm ci, npm ls --all and both independent audit commands exited 0. Both graphs reported zero vulnerabilities. The DEP-001 suites passed 73 + 2 + 60 cases with no skips. All eight installed parent ranges and four registry integrity values matched. A synthetic sharp PNG smoke test passed. npm warned about the existing ESLint deprecation and unrs-resolver script policy. No policy changes were made.

Require clean npm ci, valid dependency tree, separate zero full and production audits, DEP-001 checker, lint, typecheck, build, browser checks, exact-head required CI and independent fixed-SHA Security and Quality reports. Keep raw logs and final Git identity in the separate review packages. Any changed candidate requires fresh checks. Do not merge on missing evidence.

Only after authorized merge and exact-main CI and security verification may A5 integrate accepted main without rewriting history. Revalidate A5 and obtain both reviews on the new SHA. Five A5 findings await confirmation. Phase A stays 4/7 (57.1%). A6/A7 pending. Synthetic only, USD 0, Provider NOT_RUN, Claims OFF, Production NOT_APPROVED, Render auto-deploy OFF. No MCP lease or transition asserted.

Version 0.1.0 · 2026-12-21 · Codex · new task record for GHSA-rfgr-cjwv-66j6 · breaking change No.
