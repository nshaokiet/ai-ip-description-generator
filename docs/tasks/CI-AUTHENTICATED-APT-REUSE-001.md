# CI-AUTHENTICATED-APT-REUSE-001

Version: 0.1.0. Status: candidate; hosted acceptance and independent review pending.
Owner: Human. Implementer: Codex under the scoped transition exception.
Created: 2026-12-03. Breaking change: No product/API change; CI bootstrap changes.

## Authority and immutable boundaries

Human authorized secure bootstrap without premature main merge, then confirmed the
zero-new-spend preflight on 2026-12-03. This extends existing Draft PR180 from parent
`afc828424de4b50ab3bb0baa46a3728d9496dc30`, tree
`84fa163aeae5dfec8250d193e116fc242cfe88d9`. Main remains
`e01886e6b6702e3da27899483bbaa0fb52b2c676`, tree
`5a801b91846118f8aefe62f5ba291b0a602e2bd5`. PR179 remains
`b5af110e3a08e3c381548e61a99283815df3596e`, tree
`63764cc96d416a722a14bb434d3f1c74f4877b94`.

Authority allows one additional commit, one push to PR180 and one new PR-triggered
workflow containing seed and acceptance jobs. No dispatch, retry, merge or review
dispatch. Full exact-candidate CI must succeed before independent review handoffs:
Security Gemini 4 Neon Medium; Quality Gemini 4 Hydrogen Medium. No review PASS is
claimed here. Historical PR172/178/179/180 failures retain their actual outcomes.

The seven-file allowlist is this task record, `.github/workflows/ci.yml`,
`tests/backend/p2_006_apt_bundle.py`, `test_p2_006_apt_bundle.py`,
`install_p2_006_qa.sh`, `p2_006_package_acquisition.py` and
`test_p2_006_package_acquisition.py` (the latter five under `tests/backend`).
Application/frontend/MCP runtime, AGENTS.md, snapshot, pins and mirrors are outside
scope. USD0, Claims OFF, live provider NOT_RUN, synthetic inputs only, production
NOT_APPROVED, Render auto-deploy OFF. Combined compatibility, website precommit
and role activation remain unexecuted. No task/lease evidence is fabricated.

## Selected bootstrap

The existing workflow first attempts exact-key read-only cache restore. There is
no save action or broad restore key. No complete approved shared cache has been
observed. A miss/eviction/expiry therefore selects one bounded isolated producer
on the existing standard `ubuntu-24.04` amd64 runner. Corruption is a hard failure,
not a reason to overwrite or silently reseed. Main cache publication requires
separate postmerge authorization and is not implemented.

Producer resolves a native plan with an empty dpkg status for a broader dependency
closure. This does not promise coverage of every possible consumer image. Only a
complete authenticated bundle that also passes offline installation and exact
environment verification is uploaded. The same-run artifact ID and ZIP digest
are job outputs, together with the inner bundle SHA-256. Artifact retention is
one day, compression level zero, bundle cap 256 MiB and expanded cap 1 GiB.
Bounds are conservative storage limits, not measured final bundle sizes.

Consumer uses read-only Actions permission to verify exact repository/run/attempt,
checkout SHA, artifact ID/name/API digest, actual ZIP digest/CRC/single member and
inner digest. The token is never forwarded to the storage redirect. Extraction
accepts regular files from a fixed layout only; traversal, duplicate entries,
links, devices, FIFOs, extras and excessive expansion are rejected. Failure of the
producer makes the mandatory acceptance guard fail rather than skip green.

## Ubuntu authentication and restore

The OS Ubuntu archive keyring verifies each original InRelease. Its complete bytes
must also match the previously authenticated exact-snapshot SHA-256 anchors in the
helper. This prevents substitution of another valid Ubuntu-signed historical
snapshot. Anchor provenance is retained in the isolated authenticated metadata
lineage evidence; digest alone does not replace signature verification.

All three suites (noble, noble-updates, noble-security), both components (main,
universe), amd64 indexes and exact six root package pins are required. APT's local
lz4 representation is not asserted identical to a downloaded xz/gz object.
Producer decodes it with apt-helper, verifies the uncompressed Packages size/SHA
against signed InRelease, then stores a canonical gzip representation. Consumer
verifies the decompressed bytes again and rebuilds fresh native lists. Each archive
must match signed Filename, Package, Version, Architecture, SHA-256 and size.
Manifest/key/artifact hashes are supplementary provenance only.

Consumer resolves its actual native package plan against authenticated lists and
an empty isolated archive directory before copying archives (APT omits cached
files from --print-uris). Every required identity must exist in the verified
bundle. All bundle extras are authenticated; only currently required archives are
copied. Missing closure fails closed. No live delta or fallback mirror is allowed.
Installation uses mandatory --no-download, followed by exact environment, layout,
reference, security, browser, compatibility and demo gates. Temporary directories
are isolated and owned; root/_apt partial directories may be left for ephemeral
runner disposal when unprivileged cleanup is denied. Persistent runners are not
approved by this design.

## Finite budgets and seed-only resumption

Seed job cap: 2700 seconds (45 minutes); acquisition cap: 2100 seconds (35 minutes),
including index acquisition, planning and package work. Commands remain at most
300 seconds; GNU timeout sends TERM five seconds before the limit with a five
second kill grace. At most eight seed passes, ten-second bounded backoff and two
consecutive zero-progress passes stop. The native kernel Runner.Worker clock
reserves 600 seconds of seed job budget. These limits are authorization ceilings,
not a throughput prediction. Budget exhaustion never increases them.

Only the isolated seed child may resume untrusted partials. Exact HTTPS origin,
Content-Range offset/end/total, identity encoding and Content-Length are checked.
HTTP200 ignoring Range restarts the untrusted partial. A complete file must pass
size/SHA before becoming a trusted archive. Partial bytes are labeled unverified
in diagnostics and are never installed or published. Seed-only HTTP transient or
timeout continuation does not alter normal acceptance retry classification.

Acceptance retains its 2400-second job cap, 300-second maximum download command,
480-second acquisition budget, 120-second install reserve, 400-second downstream
reserve and 60-second safety reserve. Normal exit124 remains nonretryable. The
verified restore path performs no acquisition; dynamic budget and offline install
checks remain mandatory. Native APT exit codes remain NOT_OBSERVED where wrappers
do not expose them.

## Evidence and acceptance

Targeted Windows offline validation: 197 PASS across the snapshot-index,
package-acquisition and new bundle suites. Synthetic fixtures cover complete
chain orchestration, transfer/restore, signature failure and keyring selection,
index/archive corruption, missing/current closure, snapshot/pins/schema/version/
architecture, partials, extraction safety, artifact binding, cache corruption/
miss, publication restrictions, seed exhaustion, unchanged normal timeout retry
rejection, offline install/environment invocation and workflow gate preservation.
Positive fixture signatures are injected; actual Ubuntu signature validation,
package downloads and native installation must pass on hosted CI. No large real
package downloads were repeated locally.

Neon feasibility investigation is preserved without rerunning it: session
`81ea0689-d101-4868-8f20-93c8ea9be5ea`, report 43,694 bytes/SHA-256
`d5bede2bf6da1e180e3e033fd28ffb3661fdabc0310ef2322cb3d520f85e2053`,
transcript 111,849 bytes/39 lines/SHA-256
`4a790c58fcdd8cb55eb4f535c40498c510210b74837cabdecf720347fdb7de4c`.
Model/session provenance is procedural, not authenticated identity. The estimated
115 MB size, tiny delta and runner-drift explanation are not implementation facts.
Historical 49/51 plans used the same image version; no image change was proved.
The missing prior Codex archival has been reconciled from immutable logs; attempt
failure outcomes and native-exit uncertainty are preserved.

Local HTTP200 billing evidence showed net amount USD0. The later Human confirmation
that no payment method has ever been added supplies the remaining no-spend guard,
under GitHub's documented blocking of excess usage without a payment method.
This does not promise quota availability; quota exhaustion must fail, not enable
paid service. Private billing/source transcripts and local absolute paths remain
outside Git. No payment, plan or spending-limit changes are authorized.

Hosted CI, DEP-001 evidence and independent reviews are pending at this commit.
A seed-only success is insufficient. If the one hosted workflow fails, preserve
actual logs and report SEED_INCOMPLETE, RESTORE_FAILED or ACCEPTANCE_BLOCKED as
appropriate; do not enter another remediation/retry loop. After full CI success,
prepare separate exact-SHA review handoffs and stop for Human. PR172/178 acceptance
and PR179 activation do not follow automatically from this candidate.
